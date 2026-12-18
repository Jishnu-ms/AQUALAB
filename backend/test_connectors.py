import os

os.environ["DEMO"] = "true"
from app.routers.routes import (
    Polygon,
    generate_transects,
    visibility_path,
    LineString,
    HTTPException,
)
import unittest


class Connectors(unittest.TestCase):
    def test_connected(self):
        for coords in [
            [(0, 0), (35, 5), (31, 34), (3, 24)],
            [
                (0, 0),
                (40, 0),
                (40, 40),
                (30, 40),
                (30, 12),
                (10, 12),
                (10, 40),
                (0, 40),
            ],
        ]:
            area = Polygon(coords).buffer(-0.5)
            lines, _ = generate_transects(area, 10)
            self.assertTrue(all(area.covers(LineString(l)) for l in lines))
            for a, b in zip(lines, lines[1:]):
                path = visibility_path(a[-1], b[0], area)
                self.assertEqual((path[0], path[-1]), (a[-1], b[0]))
                self.assertTrue(area.covers(LineString(path)))

    def test_split(self):
        p = Polygon(
            [
                (0, 0),
                (10, 0),
                (10, 4),
                (20, 4),
                (20, 0),
                (30, 0),
                (30, 10),
                (20, 10),
                (20, 4.5),
                (10, 4.5),
                (10, 10),
                (0, 10),
            ]
        ).buffer(-0.5)
        with self.assertRaisesRegex(HTTPException, "disconnected"):
            generate_transects(p, 5)
