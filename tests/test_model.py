import random
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import model as M
import sample
import update
from names import korean

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def league(rounds=6):
    """'강'은 많이 넣고 '약'은 많이 먹는 가상 리그"""
    rng, power, out = random.Random(1), {"강": 2.0, "중": 1.0, "약": 0.5}, []
    for n in range(rounds * 6):
        h, a = rng.sample(list(power), 2)
        out.append({"id": n, "h": h, "a": a, "status": "FINISHED",
                    "date": (NOW - timedelta(days=rounds * 6 - n)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "hg": sample.goals(rng, 1.5 * power[h] / power[a] ** .5), "ag": sample.goals(rng, 1.1 * power[a] / power[h] ** .5)})
    return out


class ModelTest(unittest.TestCase):
    def test_probabilities_sum_to_one(self):
        p = M.predict(M.fit(league(), NOW), "강", "약")
        self.assertAlmostEqual(sum(p["p"]), 1, places=3)
        self.assertGreater(p["p"][0], p["p"][2])

    def test_known_value(self):
        # 양 팀 예상 득점이 1.0이면 무승부 확률은 약 30.85%
        m = {"home": 1, "away": 1, "att": {}, "def": {}, "games": {}}
        p = M.predict(m, "x", "y")["p"]
        self.assertAlmostEqual(p[1], .3085, places=3)
        self.assertAlmostEqual(p[0], p[2], places=3)

    def test_strength_order(self):
        f = M.fit(league(20), NOW)
        self.assertGreater(f["att"]["강"], f["att"]["중"])
        self.assertGreater(f["att"]["중"], f["att"]["약"])

    def test_no_matches(self):
        self.assertIsNone(M.fit([], NOW))
        self.assertEqual(M.backtest([])["model"]["n"], 0)

    def test_backtest_never_sees_the_future(self):
        games = league(10)
        before = M.backtest(games[:40])["model"]
        changed = games[:40] + [{**g, "hg": 9, "ag": 0} for g in games[40:]]
        seen = []
        real = M.fit
        try:
            M.fit = lambda ms, now: (seen.append(max(m["date"] for m in ms) < now.strftime("%Y-%m-%dT%H:%M:%SZ")), real(ms, now))[1]
            M.backtest(changed)
        finally:
            M.fit = real
        self.assertTrue(seen and all(seen))
        self.assertGreater(before["n"], 0)


class NameTest(unittest.TestCase):
    def test_espanyol_is_not_barcelona(self):
        self.assertEqual(korean("RCD Espanyol de Barcelona", ""), "에스파뇰")
        self.assertEqual(korean("FC Barcelona", ""), "바르셀로나")

    def test_same_name_falls_back_to_english(self):
        t = lambda i, s: {"id": i, "name": f"Arsenal {s}", "shortName": s}
        teams, _ = update.clean({"matches": [{"id": 1, "utcDate": "2026-12-25T15:00:00Z", "status": "TIMED",
                                              "homeTeam": t(1, "A"), "awayTeam": t(2, "B")}]})
        self.assertEqual([x["name"] for x in teams.values()], ["A", "B"])


class ScorerTest(unittest.TestCase):
    def test_missing_numbers_become_zero(self):
        got = update.scorers({"scorers": [{"player": {"name": "A"}, "team": {"id": 7}, "goals": 3, "assists": None}]})
        self.assertEqual(got, [{"n": "A", "t": "7", "g": 3, "a": 0, "pk": 0}])


class LogTest(unittest.TestCase):
    def game(self, **k):
        return {"id": 999, "h": "강", "a": "약", "date": "2026-12-25T15:00:00Z", "status": "TIMED", **k}

    def test_prediction_is_frozen_after_kickoff(self):
        log = {}
        update.analyse("PL", league() + [self.game()], log, NOW)
        saved = list(log["999"]["p"])
        later = datetime(2026, 12, 25, 16, tzinfo=timezone.utc)
        update.analyse("PL", league() + [self.game(status="IN_PLAY")], log, later)
        self.assertEqual(log["999"]["p"], saved)
        out = update.analyse("PL", league() + [self.game(status="FINISHED", hg=2, ag=0)], log, later)
        self.assertEqual(log["999"]["p"], saved)
        self.assertEqual((log["999"]["r"], out["live"]["n"]), (0, 1))

    def test_far_match_is_not_logged(self):
        log = {}
        update.analyse("PL", league() + [self.game(date="2027-03-01T15:00:00Z")], log, NOW)
        self.assertEqual(log, {})


if __name__ == "__main__":
    unittest.main()
