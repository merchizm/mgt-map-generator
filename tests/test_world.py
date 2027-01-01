import unittest

from shapely.geometry import Point, box

from mgt_map_gen_py.core.generator import auto_sea_seeds, coast_points
from mgt_map_gen_py.core.projection import build_projection
from mgt_map_gen_py.core.sea_names import sea_name


class WorldTest(unittest.TestCase):
    def test_projection_follows_the_area(self):
        for bbox, kind in [([-12, 34, 42, 71], "lcc"), ([-20, -36, 53, 38], "equirectangular"), ([-169, -56, 179.9, 78], "equirectangular")]:
            with self.subTest(bbox=bbox):
                proj = build_projection("lcc", bbox)
                self.assertEqual(proj.declaration()["kind"], kind)
                point = proj.to_lonlat(proj.to_work(Point(30, 36)))
                self.assertAlmostEqual(point.x, 30, places=6)
                self.assertAlmostEqual(point.y, 36, places=6)

    def test_sea_cells_are_denser_along_the_coast(self):
        ocean, land = box(0, 0, 40, 20), box(-5, 0, 0, 20)
        seeds = auto_sea_seeds({"mask": ocean, "area": ocean.area, "index": 0}, 4.0, 1, coast_points(ocean, land))
        x = [s["geom"].x for s in seeds]
        self.assertGreater(sum(v < 10 for v in x), 1.5 * sum(v > 30 for v in x))

    def test_sea_names(self):
        for lon, lat, name in [(34, 43, "Black Sea"), (28.2, 40.7, "Sea of Marmara"), (25, 38.5, "Aegean Sea"), (3, 56, "North Sea"), (-90, 25, "Gulf of Mexico")]:
            self.assertEqual(sea_name(lon, lat), name)


if __name__ == "__main__":
    unittest.main()
