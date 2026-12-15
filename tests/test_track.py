"""예측 아카이브(락킹)와 채점(적중률·log-loss) 단위 테스트.

    python3 -m unittest tests.test_track -v

모두 메모리 안의 임시 딕셔너리로 검증하므로 실제 `data/` 파일은 건드리지 않는다.
"""
from __future__ import annotations

import math
import unittest
from datetime import datetime, timedelta, timezone

import pandas as pd

from pipeline import track as T

UTC = timezone.utc
KO = "2026-12-19T12:30:00Z"                 # 16R 브렌트퍼드-뉴캐슬
T_BEFORE = datetime(2026, 12, 15, 4, 10, tzinfo=UTC)
T_BEFORE2 = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
T_KICK = datetime(2026, 12, 19, 12, 30, tzinfo=UTC)
T_AFTER = T_KICK + timedelta(hours=4)


def match(fid=153, ko=KO, p=None, state="injury", market=None, score="2-1",
          home="Brentford", away="Newcastle"):
    p = p or {"h": 0.44, "d": 0.27, "a": 0.29}
    return {"id": fid, "gw": "16R", "kickoff_utc": ko, "kst": "12.19 (토) 21:30",
            "home": home, "away": away, "p": dict(p), "p_dc": dict(p), "p_lgbm": dict(p),
            "lambda": {"h": 1.71, "a": 1.25}, "scores": [{"s": score, "p": 0.13}],
            "market": dict(market) if market else None, "state": state}


def archive_with(entries: list[dict]) -> dict:
    """잠긴 항목을 가진 아카이브를 만든다(entries: match() 결과 + goals)."""
    a = {"version": T.VERSION, "fixtures": {}}
    for e in entries:
        m = match(fid=e["id"], p=e["p"], market=e.get("market"), score=e.get("score", "2-1"),
                  home=e.get("home", "Brentford"), away=e.get("away", "Newcastle"), ko=e.get("ko", KO))
        T.update_archive(a, [m], "2026-27", 16, T_BEFORE)
    # 킥오프 시각을 지나게 해 잠근다
    T.update_archive(a, [], "2026-27", 16, T_AFTER)
    return a


def fpl(fid, hg, ag, finished=True, ko=KO):
    return {"id": fid, "kickoff_time": ko, "team_h_score": hg, "team_a_score": ag,
            "finished": finished, "started": True}


class ArchiveTest(unittest.TestCase):
    def test_snapshot_then_lock_keeps_pre_kickoff_prediction(self):
        a = {"version": T.VERSION, "fixtures": {}}
        self.assertTrue(T.update_archive(a, [match()], "2026-27", 16, T_BEFORE))
        e = a["fixtures"]["153"]
        self.assertFalse(e["locked"])
        self.assertIsNone(e["locked_at_kst"])
        self.assertEqual(e["p_ensemble"], {"h": 0.44, "d": 0.27, "a": 0.29})
        self.assertEqual(e["predicted_score"], "2-1")
        self.assertIn("injury", e["stages"])
        snap_kst = e["updated_kst"]

        # 킥오프 뒤 예측이 달라져도(재학습·부상 뉴스) 기록은 바뀌지 않는다
        changed = match(p={"h": 0.70, "d": 0.20, "a": 0.10}, state="injury")
        T.update_archive(a, [changed], "2026-27", 16, T_AFTER)
        e = a["fixtures"]["153"]
        self.assertTrue(e["locked"])
        self.assertEqual(e["locked_at_kst"], snap_kst)
        self.assertEqual(e["p_ensemble"], {"h": 0.44, "d": 0.27, "a": 0.29})
        self.assertEqual(e["predicted_score"], "2-1")

    def test_fixture_first_seen_after_kickoff_is_not_recorded(self):
        a = {"version": T.VERSION, "fixtures": {}}
        self.assertFalse(T.update_archive(a, [match()], "2026-27", 16, T_AFTER))
        self.assertEqual(a["fixtures"], {})

    def test_injury_and_lineup_stages_both_preserved(self):
        a = {"version": T.VERSION, "fixtures": {}}
        T.update_archive(a, [match(p={"h": 0.44, "d": 0.27, "a": 0.29})], "2026-27", 16, T_BEFORE)
        T.update_archive(a, [match(p={"h": 0.52, "d": 0.26, "a": 0.22}, state="lineup")],
                         "2026-27", 16, T_BEFORE2)
        e = a["fixtures"]["153"]
        self.assertEqual(e["state"], "lineup")
        self.assertEqual(e["p_ensemble"], {"h": 0.52, "d": 0.26, "a": 0.22})
        self.assertEqual(e["stages"]["injury"]["p_ensemble"], {"h": 0.44, "d": 0.27, "a": 0.29})
        self.assertEqual(e["stages"]["lineup"]["p_ensemble"], {"h": 0.52, "d": 0.26, "a": 0.22})

        # ESPN 응답이 비어 부상 단계로 돌아가도 최종(선발) 예측을 잃지 않는다
        T.update_archive(a, [match(p={"h": 0.41, "d": 0.27, "a": 0.32}, state="injury")],
                         "2026-27", 16, T_BEFORE2 + timedelta(hours=6))
        e = a["fixtures"]["153"]
        self.assertEqual(e["state"], "lineup")
        self.assertEqual(e["p_ensemble"], {"h": 0.52, "d": 0.26, "a": 0.22})

    def test_unchanged_prediction_does_not_rewrite_file(self):
        a = {"version": T.VERSION, "fixtures": {}}
        T.update_archive(a, [match()], "2026-27", 16, T_BEFORE)
        self.assertFalse(T.update_archive(a, [match()], "2026-27", 16, T_BEFORE + timedelta(minutes=30)))


class GradeTest(unittest.TestCase):
    def setUp(self):
        self.a = archive_with([
            {"id": 101, "p": {"h": 0.6, "d": 0.25, "a": 0.15}, "score": "2-1", "home": "Arsenal", "away": "Everton"},
            {"id": 102, "p": {"h": 0.5, "d": 0.3, "a": 0.2}, "score": "1-1", "home": "Chelsea", "away": "Fulham"},
        ])
        self.fx = [fpl(101, 2, 1), fpl(102, 0, 2)]

    def test_accuracy_logloss_brier(self):
        rows, changed = T.grade(self.a, [], self.fx, None, T_AFTER)
        self.assertTrue(changed)
        self.assertEqual(len(rows), 2)
        r101 = next(r for r in rows if r["fixture_id"] == 101)
        r102 = next(r for r in rows if r["fixture_id"] == 102)
        self.assertTrue(r101["hit"])
        self.assertEqual(r101["actual"], "h")
        self.assertTrue(r101["score_exact"])
        self.assertAlmostEqual(r101["log_loss"], round(-math.log(0.6), 4))
        self.assertAlmostEqual(r101["brier"], round(0.4 ** 2 + 0.25 ** 2 + 0.15 ** 2, 4))
        self.assertFalse(r102["hit"])
        self.assertEqual(r102["actual"], "a")
        self.assertFalse(r102["score_exact"])
        self.assertAlmostEqual(r102["log_loss"], round(-math.log(0.2), 4))

        s = T.summarize(self.a, rows, T_AFTER)
        self.assertEqual(s["live"]["evaluated"], 2)
        self.assertEqual(s["live"]["hits"], 1)
        self.assertAlmostEqual(s["live"]["accuracy"], 0.5)
        self.assertAlmostEqual(s["live"]["log_loss"], round((-math.log(0.6) - math.log(0.2)) / 2, 4))
        self.assertAlmostEqual(s["live"]["brier"], round((0.245 + 0.98) / 2, 4))
        self.assertEqual(s["live"]["score_exact"], 1)
        self.assertEqual(s["by_outcome"]["h"]["picks"], 2)     # 둘 다 홈승 예측(1적중 1실패)
        self.assertEqual(s["by_outcome"]["h"]["hits"], 1)
        self.assertEqual(s["by_outcome"]["a"]["picks"], 0)
        self.assertIsNone(s["by_outcome"]["a"]["accuracy"])

    def test_regrade_is_idempotent(self):
        rows, _ = T.grade(self.a, [], self.fx, None, T_AFTER)
        again, changed = T.grade(self.a, rows, self.fx, None, T_AFTER)
        self.assertFalse(changed)
        self.assertEqual(again, rows)

    def test_grace_period_before_grading(self):
        soon = T_KICK + timedelta(hours=1)
        rows, changed = T.grade(self.a, [], [fpl(101, 1, 0, finished=False), fpl(102, 0, 0, finished=False)],
                                None, soon)
        self.assertEqual(rows, [])
        self.assertFalse(changed)

    def test_finished_flag_wins_over_grace(self):
        rows, _ = T.grade(self.a, [], [fpl(101, 2, 1), fpl(102, 0, 2)], None, T_KICK + timedelta(minutes=125))
        self.assertEqual(len(rows), 2)

    def test_hist_fallback_when_fpl_has_no_score(self):
        hist = pd.DataFrame([{
            "kickoff": pd.Timestamp("2026-12-19 12:30"), "home": "Arsenal", "away": "Everton",
            "fthg": 3, "ftag": 0, "season": "2026-27",
        }, {
            "kickoff": pd.Timestamp("2026-12-19 12:30"), "home": "Chelsea", "away": "Fulham",
            "fthg": 1, "ftag": 1, "season": "2026-27",
        }])
        rows, _ = T.grade(self.a, [], [], hist, T_AFTER)
        self.assertEqual(len(rows), 2)
        by = {r["fixture_id"]: r for r in rows}
        self.assertEqual((by[101]["home_goals"], by[101]["away_goals"]), (3, 0))
        self.assertEqual((by[102]["home_goals"], by[102]["away_goals"]), (1, 1))
        self.assertEqual(by[102]["actual"], "d")


class MarketTest(unittest.TestCase):
    def test_market_comparison_uses_same_subset(self):
        a = archive_with([
            {"id": 201, "p": {"h": 0.55, "d": 0.25, "a": 0.20}, "score": "2-0",
             "market": {"h": 0.50, "d": 0.28, "a": 0.22}, "home": "Arsenal", "away": "Everton"},
            {"id": 202, "p": {"h": 0.40, "d": 0.25, "a": 0.35}, "score": "1-0",
             "home": "Chelsea", "away": "Fulham"},          # 배당 없음
        ])
        rows, _ = T.grade(a, [], [fpl(201, 2, 0), fpl(202, 0, 1)], None, T_AFTER)
        s = T.summarize(a, rows, T_AFTER)
        self.assertEqual(s["market"]["evaluated"], 1)
        self.assertEqual(s["market"]["hits"], 1)
        self.assertAlmostEqual(s["market"]["log_loss"], round(-math.log(0.50), 4))
        self.assertAlmostEqual(s["market"]["model_log_loss"], round(-math.log(0.55), 4))
        self.assertEqual(s["live"]["evaluated"], 2)     # 전체 누적은 배당 없는 경기도 포함


class EmptyStateTest(unittest.TestCase):
    def test_zero_graded_round_still_renders_summary(self):
        a = {"version": T.VERSION, "fixtures": {}}
        matches = [match(fid=150 + i, p={"h": 0.4, "d": 0.3, "a": 0.3}) for i in range(10)]
        T.update_archive(a, matches, "2026-27", 16, T_BEFORE)
        s = T.summarize(a, [], T_BEFORE)
        self.assertEqual(s["live"]["evaluated"], 0)
        self.assertIsNone(s["live"]["accuracy"])
        self.assertIsNone(s["live"]["log_loss"])
        self.assertEqual(s["pending"]["unlocked"], 10)
        self.assertEqual(s["pending"]["label"], "16R 10경기 예측 기록 중")
        self.assertIn("자동으로 채점", s["hint"])
        self.assertEqual(s["backtest"]["log_loss"], 0.9836)
        self.assertEqual(s["backtest"]["accuracy"], 0.537)
        self.assertEqual(s["results"], [])

    def test_locked_but_ungraded_is_reported(self):
        a = {"version": T.VERSION, "fixtures": {}}
        T.update_archive(a, [match()], "2026-27", 16, T_BEFORE)
        T.update_archive(a, [], "2026-27", 16, T_AFTER)
        s = T.summarize(a, [], T_AFTER)
        self.assertEqual(s["pending"]["locked_pending"], 1)
        self.assertIn("결과 반영 대기", s["pending"]["label"])


if __name__ == "__main__":
    unittest.main()
