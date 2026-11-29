"""Rejoining raw/custom cells with synthetic OSM roads must not append them twice."""
import copy
import tempfile
import unittest
from unittest import mock
import numpy as np
import mapcells
import mapdata
import mapgeom as mg
import osmtags

class RejoinTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.md = mapdata.MapData(self.tmp.name)
        self.addCleanup(self.md.close)
        self.key = mapcells.cell_of(53.73305, 17.50504)
        self.ways = [
            dict(id=11, highway="busway", coords=[[17.505, 53.733], [17.506, 53.734]], width="7"),
            dict(id=22, highway="raceway", coords=[[17.507, 53.733], [17.508, 53.734]], width="9"),
        ]

    def join(self, f, ways=None, source="W1"):
        ways = self.ways if ways is None else ways
        with mock.patch.object(self.md, "_osm_read", return_value=({}, ways, lambda need: {}, source)):
            return self.md._osm_join(self.key, f, "demand", "W1")

    def raw(self):
        f = osmtags.raceway_features([dict(id=1, coords=[[17.5, 53.73], [17.501, 53.731]])])
        f.ids = mg.text_column(["00000001-0000-4000-8000-000000000000"])
        f.attrs["class"] = mg.text_column(["residential"])
        return f

    def test_repeat_keeps_each_id_once_and_all_arrays(self):
        once, ok, moved = self.join(self.raw())
        self.assertTrue(ok and moved)
        before = {k: v.copy() for k, v in once.to_arrays("").items()}
        twice, ok, moved = self.join(once)
        self.assertTrue(ok and moved)
        self.assertEqual(len(twice), 3)
        self.assertEqual(list(twice.ids), sorted(set(twice.ids)))
        for k, v in before.items():
            np.testing.assert_array_equal(once.to_arrays("")[k], v, err_msg="input " + k)
            np.testing.assert_array_equal(twice.to_arrays("")[k], v, err_msg="repeat " + k)

    def test_replacement_with_same_count_marks_coordinates_changed(self):
        once, _, _ = self.join(self.raw())
        ways = copy.deepcopy(self.ways)
        ways[0]["coords"][0][0] += 0.0001
        twice, ok, moved = self.join(once, ways)
        self.assertTrue(ok and moved)
        self.assertEqual(len(once), len(twice))
        self.assertFalse(np.array_equal(once.lonlat, twice.lonlat))

    def test_removed_extras_do_not_survive_new_source(self):
        once, _, _ = self.join(self.raw())
        twice, ok, moved = self.join(once, [])
        self.assertTrue(ok and moved)
        self.assertEqual(list(twice.ids), list(self.raw().ids))
        self.assertEqual(len(twice.own), 1)

    def test_unavailable_source_stays_incomplete(self):
        once, _, _ = self.join(self.raw())
        twice, ok, moved = self.join(once, [], "none")
        self.assertFalse(ok)
        self.assertTrue(moved)
        self.assertEqual(len(twice), 1)

    def test_clean_input_without_extras_preserves_coordinate_array(self):
        raw = self.raw()
        coords = raw.lonlat
        out, ok, moved = self.join(raw, [])
        self.assertTrue(ok)
        self.assertFalse(moved)
        self.assertIs(out.lonlat, coords)

if __name__ == "__main__":
    unittest.main()
