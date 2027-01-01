"""Run with: python -m unittest discover tests"""
import itertools
import json
import tempfile
import unittest
from pathlib import Path

import shapely
from shapely.geometry import LineString, Point, box, mapping, shape

from mgt_map_gen_py.core.generator import WarningCollector, generate_provinces
from mgt_map_gen_py.core.geo_utils import settlement_point
from mgt_map_gen_py.core.geometry_ops import finish_coverage

WORLD = box(0, 40, 12, 50)
# A peninsula that separates two seas, and a continent in the north with a lake in it.
LAND = shapely.union_all([box(0, 46, 12, 50), box(5.5, 41, 6.5, 46)])
LAKE = box(2, 47.5, 3, 48)


def collection(*items):
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": props, "geometry": mapping(geom)} for geom, props in items
    ]}


class BorderTest(unittest.TestCase):
    def generate(self, folder, borders=True, sea_seeds=(), **options):
        def save(name, *items):
            path = Path(folder) / name
            path.write_text(json.dumps(collection(*items)))
            return str(path)

        cities = [(1, 47, "A"), (3, 49, "A"), (5, 47, "A"), (6, 43, "A"), (7.5, 47.2, "B"), (9, 49, "B"), (11, 47, "B")]
        return generate_provinces({
            "citiesPath": save("in_cities.json", *[(Point(x, y), {"name": f"C{i}", "country": c}) for i, (x, y, c) in enumerate(cities)]),
            "landPath": save("in_land.json", (LAND, {})),
            "oceansPath": save("in_oceans.json", (WORLD.difference(LAND), {})),
            "lakesPath": save("in_lakes.json", (LAKE, {})),
            "riversPath": save("in_rivers.json", (LineString([(4, 46), (4.2, 50)]), {})),
            # The borders stop 0.1 degrees short of the coast.
            "bordersPath": save("in_borders.json", (box(0, 40, 7, 50).intersection(LAND.buffer(-0.1)), {"NAME": "A"}),
                                (box(7, 40, 12, 50).intersection(LAND.buffer(-0.1)), {"NAME": "B"})) if borders else None,
            "seaCitiesPath": save("in_sea.json", *[(Point(p), {"name": "S"}) for p in sea_seeds]) if sea_seeds else None,
            "useBorders": borders,
            "bbox": list(WORLD.bounds),
            "outPath": str(Path(folder) / "out.json"),
            "riverInfluenceEnabled": True,
            "smoothingEnabled": True,
            "seaAutoCellScale": 1.0,
            **options,
        })

    def check(self, result):
        regions = [(f["properties"], shape(f["geometry"])) for f in result["output"]["features"]]
        self.assertEqual(result["diagnostics"]["landRegionCount"], 7)
        for props, geom in regions:
            self.assertTrue(geom.is_valid)
            self.assertEqual(geom.geom_type, "Polygon", props["name"])  # no region lies on two sides of the peninsula
        geoms = [geom for _, geom in regions]
        whole = shapely.union_all(geoms, grid_size=1e-7)
        self.assertLess(sum(g.area for g in geoms) - whole.area, 1e-4)
        holes = [shapely.Polygon(ring) for part in shapely.get_parts(whole) for ring in part.interiors]
        holes = [h for h in holes if h.area > 1e-6]
        self.assertEqual(len(holes), 1)  # only the lake is open
        self.assertTrue(holes[0].contains(LAKE.centroid))
        by_key = {props["key"]: geom for props, geom in regions}
        for node in result["layers"]["movementNodes"]["features"]:
            point, geom = shape(node["geometry"]), by_key[node["properties"]["sourceKey"]]
            self.assertTrue(geom.contains(point))
            self.assertGreater(point.distance(geom.boundary), 0.1)

    def test_regions_tile_the_map(self):
        cases = itertools.chain(
            ({"smoothingMethod": m, "borders": b, "projectionMode": p} for m in ("chaikin", "bezier") for b in (True, False) for p in ("lcc", "lonlat")),
            [{"smoothingEnabled": False, "riverInfluenceEnabled": False}, {"lloydEnabled": True, "lloydIterations": 2}, {"sea_seeds": [(2, 43), (5, 41.5), (9, 43), (11, 45)]}],
        )
        for options in cases:
            with self.subTest(**options), tempfile.TemporaryDirectory() as folder:
                self.check(self.generate(folder, **options))

    def test_settlement_point_avoids_lakes(self):
        land = box(0, 0, 10, 10)
        self.assertTrue(settlement_point(land).equals(Point(5, 5)))
        lake = box(4, 4, 6, 6)
        point = settlement_point(land.difference(lake))
        self.assertGreater(point.distance(lake), 0.9)
        self.assertLess(point.distance(Point(5, 5)), 4)

    def test_finish_coverage_removes_overlaps_and_detail_without_gaps(self):
        wave = [(5 + 0.01 * (i % 2), i / 100) for i in range(1001)]
        regions = [{"geom": shapely.Polygon([(0, 10), (0, 0), *wave])}, {"geom": shapely.Polygon([*wave, (10, 10), (10, 0)])}, {"geom": box(-1, 0, 1, 2)}]
        before = shapely.union_all([r["geom"] for r in regions]).area
        finish_coverage(regions, 300, WarningCollector())
        geoms = [r["geom"] for r in regions]
        self.assertTrue(shapely.coverage_is_valid(geoms))
        self.assertLess(shapely.get_num_coordinates(geoms).sum(), 300)
        self.assertAlmostEqual(shapely.area(geoms).sum(), before, delta=0.1)


if __name__ == "__main__":
    unittest.main()
