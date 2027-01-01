from collections import Counter

import numpy as np
import shapely

from .geo_utils import clean_geom

GRID = 1e-6  # snap-rounding grid in work units (~0.1 m)
DETAIL = 1e-3  # shaped borders drop vertices that matter less than this (~100 m), to keep the files small
CUT_STEP = 0.08  # vertex spacing on generated province borders, in work units
RIVER_RADIUS = 0.45
# Water narrower than ~22 km (Bosphorus, Dardanelles, Gibraltar, Kerch, Danish straits) separates two basins.
STRAIT_HALF_WIDTH = 0.1
MAX_SLIVER_AREA = 0.016  # work units squared (~200 km2): gaps this small come from input layers that do not line up
MIN_BASIN_AREA = 0.6  # work units squared (~7400 km2, so the Sea of Marmara is its own basin)


def _shared_length(a, b):
    """Length of the border a shares with b; the small buffer absorbs float noise between separately clipped cells.

    a is the small piece: buffering b, which can be a whole ocean, takes far longer.
    """
    return b.boundary.intersection(a.buffer(GRID * 10)).length


def absorb_fragments(regions, split=shapely.get_parts):
    """Give every detached piece of a region to the neighbour it shares its longest border with.

    A cell clipped by a coast can end up on both sides of it. Pieces that touch no other region
    (islands) stay where they are. Regions are changed in place.
    `split` decides what counts as a piece.
    """
    pieces, owner, fragments = [], [], []
    for index, region in enumerate(regions):
        parts = sorted(split(region["geom"]), key=lambda part: -part.area)
        fragments.extend(range(len(pieces) + 1, len(pieces) + len(parts)))
        pieces.extend(parts)
        owner.extend([index] * len(parts))
    if not fragments:
        return
    tree = shapely.STRtree(pieces)
    joined = {}

    def root(piece):
        while piece in joined:
            piece = joined[piece]
        return piece

    for piece in sorted(fragments, key=lambda i: pieces[i].area):
        best, best_length = None, 1e-3  # ignore point contacts
        for other in tree.query(pieces[piece], predicate="dwithin", distance=GRID * 10):
            if root(other) == piece:
                continue
            length = _shared_length(pieces[piece], pieces[other])
            if length > best_length:
                best, best_length = other, length
        if best is not None:
            joined[piece] = best
    if not joined:
        return
    members = {}
    for index, piece in enumerate(pieces):
        members.setdefault(owner[root(index)], []).append(piece)
    for index, geoms in members.items():
        regions[index]["geom"] = clean_geom(shapely.union_all(shapely.set_precision(geoms, GRID)))


def split_at_straits(mask):
    """Split a sea area into basins that are only connected through narrow straits."""
    if len(shapely.get_parts(mask)) > 1:
        return [basin for part in shapely.get_parts(mask) for basin in split_at_straits(part)]
    cores = [
        core for core in shapely.get_parts(mask.buffer(-STRAIT_HALF_WIDTH))
        if core.buffer(STRAIT_HALF_WIDTH).area >= MIN_BASIN_AREA
    ]
    if len(cores) < 2:
        return [mask]
    basins = []
    rest = mask
    for core in sorted(cores, key=lambda g: -g.area):
        grown = clean_geom(rest.intersection(core.buffer(STRAIT_HALF_WIDTH * 1.01)))
        rest = clean_geom(rest.difference(grown))
        basins.append({"geom": grown})
    # Straits and small bays are left over: hand them to the basin they open into.
    basins.append({"geom": shapely.MultiPolygon([shapely.Polygon(), *shapely.get_parts(rest)])})
    absorb_fragments(basins)
    return [b["geom"] for b in basins if not b["geom"].is_empty]


def smooth_line(coords, closed, method, iterations, strength):
    """Chaikin or Bezier smoothing of a polyline. Open lines keep their end points."""
    for _ in range(max(1, int(iterations))):
        a, b = coords[:-1], coords[1:]
        if method == "bezier":
            before = np.vstack([a[-1:] if closed else a[:1], a[:-1]])
            after = np.vstack([b[1:], b[:1] if closed else b[-1:]])
            length = np.linalg.norm(b - a, axis=1, keepdims=True)

            def handle(direction):
                norm = np.linalg.norm(direction, axis=1, keepdims=True)
                return direction / np.where(norm == 0, 1, norm) * length * float(strength)

            c1, c2 = a + handle(b - before), b - handle(after - a)
            third = (8 * a + 12 * c1 + 6 * c2 + b) / 27
            two_thirds = (a + 6 * c1 + 12 * c2 + 8 * b) / 27
            coords = np.vstack([np.stack([a, third, two_thirds], axis=1).reshape(-1, 2), coords[-1:]])
        else:
            cut = np.stack([0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b], axis=1).reshape(-1, 2)
            coords = np.vstack([cut, cut[:1]] if closed else [coords[:1], cut[1:-1], coords[-1:]])
    return coords


def _shape_cut(line, rivers, river_strength, wobble, scale):
    """Bend a generated border toward nearby rivers and take away its ruler-straight look. Ends stay fixed."""
    line = shapely.segmentize(line, CUT_STEP)
    coords = shapely.get_coordinates(line)
    steps = np.linalg.norm(np.diff(coords, axis=0), axis=1)
    along = np.concatenate([[0], np.cumsum(steps)])
    total = along[-1]
    taper = np.sqrt(np.clip(np.sin(np.pi * along / total), 0, 1))[:, None]
    taper[[0, -1]] = 0  # exact: sin(pi) is not quite zero and a moved end would tear the network
    offset = np.zeros_like(coords)
    if rivers is not None and river_strength > 0:
        links = shapely.get_coordinates(shapely.shortest_line(shapely.points(coords), rivers)).reshape(-1, 2, 2)
        pull = links[:, 1] - links[:, 0]
        distance = np.linalg.norm(pull, axis=1, keepdims=True)
        pull = pull * np.clip(1 - distance / RIVER_RADIUS, 0, 1) * min(1.0, river_strength)
        # The nearest river can switch between two vertices; averaging keeps the border from jumping.
        padded = np.pad(pull, ((2, 2), (0, 0)), mode="edge")
        offset += np.stack([np.convolve(padded[:, i], np.ones(5) / 5, mode="valid") for i in (0, 1)], axis=1)
    if wobble > 0:
        chord = coords[-1] - coords[0]
        normal = np.array([-chord[1], chord[0]]) / (np.linalg.norm(chord) or 1.0)
        phase = coords[0] @ [12.9898, 78.233]  # position-based, so the same input gives the same map
        wave = np.sin(along * 4.3 + phase) + 0.6 * np.sin(along * 11.0 + phase * 1.7) + 0.35 * np.sin(along * 23.0 + phase * 2.3)
        offset += normal * (wave * wobble * min(0.1, total * 0.06))[:, None]
    return coords + offset * taper * scale


def _conflicts(lines):
    """Indexes of lines that cross themselves or touch another line anywhere but at a common end point."""
    bad = set(np.flatnonzero(~shapely.is_simple(lines)))
    left, right = shapely.STRtree(lines).query(lines, predicate="intersects")
    keep = left < right
    left, right = left[keep], right[keep]
    ends = shapely.multipoints([shapely.get_coordinates(line)[[0, -1]] for line in lines])
    shared = shapely.intersection(lines[left], lines[right])
    stray = ~shapely.is_empty(shapely.difference(shared, shapely.intersection(ends[left], ends[right])))
    return bad.union(left[stray], right[stray])


def _border_network(geoms, reserved):
    """Turn region polygons into shared border lines: (lines, set of region indexes per line).

    Small gaps and overlaps between regions are closed on the way; gaps inside `reserved` (lakes,
    countries left empty) are real and stay open.
    """
    lines = shapely.get_parts(shapely.line_merge(shapely.union_all(shapely.boundary(geoms), grid_size=GRID)))
    faces = shapely.get_parts(shapely.polygonize(lines))
    points = shapely.point_on_surface(faces)
    inside = [set() for _ in faces]
    for face, region in zip(*shapely.STRtree(geoms).query(points, predicate="intersects")):
        inside[face].add(int(region))
    sides = [[] for _ in lines]
    middles = shapely.line_interpolate_point(lines, 0.5, normalized=True)
    for line, face in zip(*shapely.STRtree(shapely.boundary(faces)).query(middles, predicate="dwithin", distance=GRID * 1e-3)):
        sides[line].append(int(face))

    small = shapely.area(faces) < MAX_SLIVER_AREA
    is_reserved = shapely.intersects(reserved, points)
    for face in np.flatnonzero(small):
        if len(inside[face]) > 1:
            inside[face] = {min(inside[face])}
    gaps = {int(f) for f in np.flatnonzero(small & ~is_reserved) if not inside[f]}
    neighbours = {face: Counter() for face in gaps}
    for line, pair in zip(lines, sides):
        if len(pair) == 2:
            for face, other in (pair, pair[::-1]):
                if face in gaps:
                    neighbours[face][other] += line.length
    while gaps:
        filled = {}
        for face in gaps:
            owned = [other for other, _ in neighbours[face].most_common() if inside[other]]
            if owned:
                filled[face] = inside[owned[0]]
        if not filled:
            break
        for face, region in filled.items():
            inside[face] = set(region)
        gaps -= filled.keys()

    # A region owns a line when it lies on exactly one side of it.
    owners = []
    for pair in sides:
        owner = set()
        for face in pair:
            owner ^= inside[face]
        owners.append(owner)
    used = np.array([bool(owner) for owner in owners])
    kept, kept_owners = lines[used], [owner for owner in owners if owner]
    merged = shapely.get_parts(shapely.line_merge(shapely.multilinestrings(list(kept))))
    middles = shapely.line_interpolate_point(merged, 0.5, normalized=True)
    nearest = shapely.STRtree(kept).nearest(middles)
    return merged, [kept_owners[i] for i in nearest]


def refine_borders(regions, river_items, reserved, options, warnings):
    """Shape all borders of the finished map at once.

    The outlines are turned into one network of border lines. Every line is shaped a single time and
    both neighbours are rebuilt from it, so no gaps or overlaps can open between them.
    Regions are changed in place.
    """
    if not regions:
        return
    smoothing = bool(options.get("smoothingEnabled"))
    method = options.get("smoothingMethod", "chaikin")
    iterations = options.get("smoothingIterations", 1)
    strength = float(options.get("smoothingStrength", 0.24))
    river_strength = float(options.get("riverInfluenceStrength", 0.32)) if options.get("riverInfluenceEnabled") else 0.0
    rivers = shapely.union_all([geom for geom, _ in river_items]) if river_items and river_strength > 0 else None
    if rivers is not None:
        shapely.prepare(rivers)

    lines, owners = _border_network([region["geom"] for region in regions], reserved)
    end_count = Counter()
    for line in lines:
        end_count.update(map(tuple, shapely.get_coordinates(line)[[0, -1]]))

    # Candidates per line, best first; the last one is the untouched line.
    candidates = []
    for line, regions_here in zip(lines, owners):
        options_here = [line]
        coords = shapely.get_coordinates(line)
        ring = tuple(coords[0]) == tuple(coords[-1])
        free_ring = ring and end_count[tuple(coords[0])] == 2
        if smoothing:
            smoothed = shapely.LineString(smooth_line(coords, free_ring, method, iterations, strength)).simplify(DETAIL)
            # Corner cutting eats small islands; keep those as they are.
            if not ring or shapely.Polygon(smoothed).area >= 0.96 * shapely.Polygon(line).area:
                options_here.insert(0, smoothed)
        groups = {(regions[i]["properties"].get("regionType"), regions[i].get("group")) for i in regions_here}
        if not ring and len(regions_here) == 2 and len(groups) == 1 and next(iter(groups))[0] == "land":
            for scale in (0.25, 0.5, 1.0):  # weaker bends are the fallback where the full one hits another border
                cut = _shape_cut(line, rivers, river_strength, strength / 0.24 if smoothing else 0.0, scale)
                if smoothing:
                    cut = smooth_line(cut, False, method, iterations, strength)
                options_here.insert(0, shapely.LineString(cut).simplify(DETAIL))
        candidates.append(options_here)

    level = [0] * len(lines)
    while True:
        current = np.array([c[min(i, len(c) - 1)] for c, i in zip(candidates, level)], dtype=object)
        retry = [i for i in _conflicts(current) if level[i] < len(candidates[i]) - 1]
        if not retry:
            break
        for i in retry:
            level[i] += 1
    kept = sum(1 for c, i in zip(candidates, level) if i and i == len(c) - 1)
    if kept:
        warnings.push("border_shaping_fallback", f"{kept} of {len(lines)} border lines were kept unshaped because shaping made them cross another border.")

    own_lines = [[] for _ in regions]
    for line, regions_here in zip(current, owners):
        for i in regions_here:
            own_lines[i].append(line)
    for region, mine in zip(regions, own_lines):
        rebuilt = clean_geom(shapely.build_area(shapely.multilinestrings(mine))) if mine else None
        if rebuilt is None or rebuilt.is_empty or abs(rebuilt.area - region["geom"].area) > 0.25 * region["geom"].area:
            warnings.push("border_rebuild_failed", "A region could not be rebuilt from the shared borders; its original shape was kept.", {"city": region["properties"].get("name", "")})
            continue
        region["geom"] = rebuilt


def finish_coverage(regions, max_vertices, warnings):
    """Remove overlaps left by border lines that could not be shaped, then thin out very detailed maps.

    Shared borders are simplified once for both neighbours, so no gaps open. Regions are changed in place.
    """
    geoms = [r["geom"] for r in regions]
    if not shapely.coverage_is_valid(geoms):
        for a, b in shapely.STRtree(geoms).query(geoms, predicate="overlaps").T:
            if a < b:
                small, large = sorted((a, b), key=lambda i: geoms[i].area)
                rest = clean_geom(geoms[large].difference(geoms[small]))
                if not rest.is_empty:
                    # Cut and rejoined so that it gets a vertex wherever the new border of the other one starts or ends.
                    noded = clean_geom(shapely.union(geoms[small].intersection(geoms[large]), geoms[small].difference(geoms[large])))
                    geoms[small] = geoms[small] if noded.is_empty else noded
                    geoms[large] = rest
    tolerance = 0.002
    simple = geoms
    while shapely.get_num_coordinates(simple).sum() > max_vertices and tolerance < 0.2:
        simple = shapely.coverage_simplify(geoms, tolerance)
        tolerance *= 1.5
    if simple is not geoms:
        warnings.push("detail_reduced", f"Borders and coasts were simplified to stay under {max_vertices} vertices.")
    for region, geom in zip(regions, simple):
        region["geom"] = geom


def clip_region(cell, country_mask, land_mask, lakes_mask, warnings, context):
    current = cell
    if country_mask is not None:
        current = clean_geom(current.intersection(country_mask))
        if current.is_empty:
            warnings.push("country_clip_empty", "Province disappeared after country clipping.", context)
            return None
    current = clean_geom(current.intersection(land_mask))
    if current.is_empty:
        warnings.push("land_clip_empty", "Province disappeared after land clipping.", context)
        return None
    if lakes_mask is not None and not lakes_mask.is_empty:
        diff = clean_geom(current.difference(lakes_mask))
        if not diff.is_empty:
            current = diff
        else:
            warnings.push("lake_difference_failed", "Lake subtraction failed; province was kept as-is.", context)
    return current
