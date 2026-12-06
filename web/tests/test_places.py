import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from places import is_ancillary_place  # noqa: E402


class PlaceFilterTests(unittest.TestCase):
    def test_obvious_sub_places_are_excluded(self):
        for name in ("武汉光谷为明实验学校(初中部)-北1门", "万通汽修学校食堂",
                     "万通学校学生宿舍", "某公园停车场"):
            with self.subTest(name=name):
                self.assertTrue(is_ancillary_place(name))

    def test_actual_facilities_are_kept(self):
        for name in ("武汉光谷为明实验学校(初中部)", "武汉大学人民医院", "东湖公园"):
            with self.subTest(name=name):
                self.assertFalse(is_ancillary_place(name))


if __name__ == "__main__":
    unittest.main()
