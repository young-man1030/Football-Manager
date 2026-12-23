import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import replay as R
import watch as W

SHOTS = [[10, 0, 0, 20, 0]] * 10


class WatchTest(unittest.TestCase):
    def test_late_comeback_beats_blowout(self):
        comeback = W.raw([[20, 0, 1], [80, 0, 0], [90, 3, 0]], SHOTS)
        blowout = W.raw([[5, 0, 0], [15, 0, 0], [30, 0, 0]], SHOTS)
        self.assertGreater(comeback, blowout)

    def test_more_chances_is_better(self):
        self.assertGreater(W.raw([], SHOTS * 2), W.raw([], SHOTS[:2]))

    def test_first_half_added_time_comes_before_second_half(self):
        self.assertLess(W.clock(45, 6), W.clock(46, 0))

    def test_percentiles(self):
        self.assertEqual(W.percentiles({"a": 1, "b": 2}), {"a": 25, "b": 75})
        self.assertEqual(W.percentiles({"a": 1, "b": 1}), {"a": 50, "b": 50})

    def test_goals_from_events(self):
        e = lambda m, h, a: {"event_type": "Goal", "minute": m, "score_home": h, "score_away": a}
        self.assertEqual(R.goals_from_events([e(50, 1, 1), e(9, 0, 1)], [1, 1]), [[9, 0, 1], [50, 0, 0]])
        self.assertIsNone(R.goals_from_events([e(9, 0, 1)], [1, 1]))

    def test_own_goal_either_way(self):
        own_by_home = [[30, 0, 0, True], [60, 0, 0, False]]            # 홈팀이 자책골 하나, 골 하나
        self.assertEqual(R.fit_goals(own_by_home, [1, 1]), [[30, 0, 1], [60, 0, 0]])
        self.assertEqual(R.fit_goals([[30, 0, 1, True], [60, 0, 0, False]], [1, 1]), [[30, 0, 1], [60, 0, 0]])
        self.assertIsNone(R.fit_goals(own_by_home, [3, 0]))

    def test_pairs_teams_without_names(self):
        ours = [{"id": i, "h": h, "a": a, "date": f"2026-10-{d:02}T15:00:00Z", "hg": x, "ag": y} for i, (h, a, d, x, y) in enumerate(
            [("1", "2", 1, 1, 0), ("3", "1", 8, 2, 2), ("2", "3", 15, 0, 3), ("2", "1", 22, 1, 1), ("1", "3", 25, 4, 0), ("3", "2", 28, 2, 1)])]
        name = {"1": "t_x", "2": "t_y", "3": "t_z"}
        theirs = [{"id": f"m{m['id']}", "home_team": {"id": name[m["h"]]}, "away_team": {"id": name[m["a"]]}, "time_utc": m["date"],
                   "score_home": m["hg"], "score_away": m["ag"]} for m in ours]
        self.assertEqual({k: v["id"] for k, v in R.pair_up(ours, theirs).items()}, {i: f"m{i}" for i in range(6)})


if __name__ == "__main__":
    unittest.main()
