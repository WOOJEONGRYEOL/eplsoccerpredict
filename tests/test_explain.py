"""'판단 근거' 생성 단위 테스트 — λ 분해·모델 비교·시장 비교·리스크 문장.

    python3 -m unittest tests.test_explain -v

모든 값은 메모리 안의 가짜 Dixon-Coles 객체와 피처로만 검증한다(실제 데이터·네트워크 없음).
"""
from __future__ import annotations

import math
import unittest
from types import SimpleNamespace

from pipeline import explain as EX


def make_dc():
    """공격/수비 계수를 아는 작은 DC 객체 — λ 를 손으로 검산할 수 있게 한다."""
    teams = ["Home", "Away"]
    return SimpleNamespace(
        idx={"Home": 0, "Away": 1}, teams=teams,
        attack=[0.25, -0.10], defence=[-0.15, 0.30],
        gamma=0.20, rho=-0.05,
    )


def make_pred(mh=1.0, ma=1.0):
    dc = EX.lambda_split(make_dc(), "Home", "Away",
                         {"adj": {"home": mh, "away": ma}})
    return {
        "p": {"h": 0.50, "d": 0.27, "a": 0.23},
        "p_dc": {"h": 0.54, "d": 0.25, "a": 0.21},
        "p_lgbm": {"h": 0.44, "d": 0.29, "a": 0.27},
        "lambda": dc["final"], "lambda_raw": dc["raw"],
        "adj": {"home": mh, "away": ma, "basis": ["부상", "부상"]},
    }


FEAT = {
    "h_elo": 1820.0, "a_elo": 1760.0,
    "h_xgf_5": 1.90, "h_xga_5": 1.10, "a_xgf_5": 1.20, "a_xga_5": 1.45,
    "h_season_ppg": 2.10, "a_season_ppg": 1.30,
    "h_rest_days": 6.0, "a_rest_days": 3.0,
}
META = {"Home": {"ko": "홈팀", "form": ["W", "W", "D", "L", "W"], "rank": 3},
        "Away": {"ko": "원정팀", "form": ["L", "D", "W", "L", "L"], "rank": 11}}
ADJ = {"Home": {"missing_share": 0.04,
                "absences": [{"name": "김선수", "pos": "MF", "chance": 0, "weight": 0.03}],
                "n_out": 1, "n_doubt": 0, "mult": 1.0},
       "Away": {"missing_share": 0.12,
                "absences": [{"name": "벤치", "pos": "DF", "chance": 0, "weight": 0.001},
                             {"name": "주전", "pos": "FW", "chance": 0, "weight": 0.09}],
                "n_out": 2, "n_doubt": 0, "mult": 0.94}}
MARKET = {"h": 0.42, "d": 0.28, "a": 0.30, "book": "DraftKings"}


class LambdaSplitTest(unittest.TestCase):
    def test_components_multiply_to_final_lambda(self):
        dc = make_dc()
        pred = {"adj": {"home": 1.05, "away": 0.93}}
        L = EX.lambda_split(dc, "Home", "Away", pred)
        for side in ("h", "a"):
            got = L["base"][side] * L["att"][side] * L["dfn"][side]
            self.assertAlmostEqual(got, L["raw"][side], places=9)
        self.assertAlmostEqual(L["final"]["h"], L["raw"]["h"] * 1.05, places=9)
        self.assertAlmostEqual(L["final"]["a"], L["raw"]["a"] * 0.93, places=9)

    def test_matches_dixon_coles_goal_rates(self):
        """분해한 λ 가 실제 DC 식 exp(a+d+γ) 와 같아야 한다(반올림 오차 제외)."""
        dc = make_dc()
        L = EX.lambda_split(dc, "Home", "Away", {"adj": {"home": 1.0, "away": 1.0}})
        self.assertAlmostEqual(L["raw"]["h"], math.exp(0.25 + 0.30 + 0.20), places=9)
        self.assertAlmostEqual(L["raw"]["a"], math.exp(-0.10 - 0.15), places=9)

    def test_home_defence_is_not_used_for_home_lambda(self):
        """홈 λ 에는 '원정 수비'가 곱해진다 — 수비 계수가 뒤바뀌면 값이 달라진다."""
        dc = make_dc()
        L = EX.lambda_split(dc, "Home", "Away", {"adj": {"home": 1.0, "away": 1.0}})
        self.assertGreater(L["dfn"]["h"], 1.0)      # 원정 수비가 약함(0.30 > 평균)
        self.assertLess(L["dfn"]["a"], 1.0)         # 홈 수비는 강함(-0.15 < 평균)


class ModelAndMarketTest(unittest.TestCase):
    def test_models_note_names_both_models(self):
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ,
                                 MARKET, META, "injury")
        note = r["models"]["note"]
        self.assertIn("Dixon-Coles", note)
        self.assertIn("LightGBM", note)
        self.assertIn("앙상블", note)
        self.assertEqual(r["models"]["blend"], make_pred()["p"])

    def test_market_edge_and_direction(self):
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ,
                                 MARKET, META, "injury")
        m = r["market"]
        self.assertTrue(m["available"])
        self.assertAlmostEqual(m["edge"]["h"], 0.50 - 0.42, places=9)
        self.assertIn("높게", m["note"])            # 모델이 시장보다 홈을 높게 봄
        self.assertIn("DraftKings", m["book"])

    def test_market_missing_is_graceful(self):
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ,
                                 None, META, "injury")
        self.assertFalse(r["market"]["available"])
        self.assertIn("생략", r["market"]["note"])

    def test_market_close_to_model_says_same(self):
        mkt = {"h": 0.505, "d": 0.265, "a": 0.230, "book": "DraftKings"}
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ,
                                 mkt, META, "injury")
        self.assertIn("사실상 같은", r["market"]["note"])


class ScoreMismatchTest(unittest.TestCase):
    """최빈 스코어(단일)와 승무패(앙상블)가 어긋날 때의 설명."""

    def _pred(self, lambda_h, lambda_a):
        pred = make_pred()
        pred["lambda"] = {"h": lambda_h, "a": lambda_a}
        return pred

    def test_mismatch_explained_first(self):
        pred = self._pred(2.10, 1.01)
        lam = EX.lambda_split(make_dc(), "Home", "Away", {"adj": {"home": 1.0, "away": 1.0}})
        r = EX.score_explanation(pred["p"], "h",
                                 [{"s": "1-1", "p": 0.10}, {"s": "2-1", "p": 0.10},
                                  {"s": "2-0", "p": 0.10}], pred, lam,
                                 "Home", "Away", META)
        self.assertEqual(r["modal"]["o"], "d")
        self.assertIn("Dixon-Coles", r["note"])
        self.assertIn("앙상블", r["note"])
        self.assertIn("무승부", r["note"])
        self.assertEqual(r["pick_score"], "2-1")        # 홈승 쪽 최빈 스코어
        self.assertIn("홈승", r["short"])

    def test_no_note_when_modal_matches_pick(self):
        pred = self._pred(2.10, 1.01)
        lam = EX.lambda_split(make_dc(), "Home", "Away", {"adj": {"home": 1.0, "away": 1.0}})
        r = EX.score_explanation(pred["p"], "h", [{"s": "2-0", "p": 0.12}], pred, lam,
                                 "Home", "Away", META)
        self.assertIsNone(r["note"])
        self.assertIsNone(r["short"])

    def test_korean_particle_follows_team_name(self):
        self.assertEqual(EX._i_ga("브렌트퍼드"), "브렌트퍼드가")
        self.assertEqual(EX._i_ga("리버풀"), "리버풀이")
        self.assertEqual(EX._i_ga("맨체스터 시티"), "맨체스터 시티가")

    def test_explanation_includes_score_block(self):
        scores = [{"s": "1-1", "p": 0.10}, {"s": "2-1", "p": 0.10}]
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ, MARKET, META,
                                 "injury", scores=scores)
        self.assertIn("score", r)
        self.assertIn("note", r["score"])
        self.assertIn("pick_score", r["score"])


class SummaryAndRiskTest(unittest.TestCase):
    def test_summary_leads_with_pick_and_evidence(self):
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ,
                                 MARKET, META, "injury")
        self.assertEqual(r["pick"], "h")
        self.assertIn("홈승 50%", r["summary"])
        self.assertIn("Elo", r["summary"])

    def test_low_prob_side_pick_still_summarised(self):
        pred = make_pred()
        pred["p"] = {"h": 0.20, "d": 0.25, "a": 0.55}
        r = EX.match_explanation("Home", "Away", FEAT, pred, make_dc(), ADJ, MARKET, META)
        self.assertEqual(r["pick"], "a")
        self.assertIn("원정승 55%", r["summary"])

    def test_risks_list_named_absences_and_lineup_note(self):
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ,
                                 MARKET, META, "injury")
        risk = " ".join(r["risks"])
        self.assertIn("주전", risk)
        self.assertNotIn("벤치", risk)          # 기여도가 없는 결장자는 나열하지 않는다
        self.assertIn("선발 XI 미공개", risk)

    def test_risks_say_chance_of_playing_not_doubt(self):
        """FPL chance_of_playing_next_round 는 '출전 가능 확률' — '의심 50%' 같은 모호한 표기를 쓰지 않는다."""
        adj = {"Home": {"missing_share": 0.04,
                        "absences": [{"name": "주전", "pos": "FW", "chance": 50, "weight": 0.03}],
                        "n_out": 0, "n_doubt": 1, "mult": 1.0},
               "Away": {"missing_share": 0.02,
                        "absences": [{"name": "결장선수", "pos": "DF", "chance": 75, "weight": 0.02}],
                        "n_out": 1, "n_doubt": 1, "mult": 1.0}}
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), adj,
                                 MARKET, META, "injury")
        risk = " ".join(r["risks"])
        self.assertIn("출전 가능 50%", risk)
        self.assertIn("출전 가능 75%", risk)
        self.assertNotIn("의심", risk)

    def test_lineup_state_replaces_pending_note(self):
        r = EX.match_explanation("Home", "Away", FEAT, make_pred(), make_dc(), ADJ,
                                 MARKET, META, "lineup")
        self.assertFalse(any("미공개" in x for x in r["risks"]))

    def test_empty_inputs_do_not_crash(self):
        r = EX.match_explanation("Home", "Away", {}, make_pred(), make_dc(), {}, None, {}, "injury")
        self.assertTrue(r["summary"])
        self.assertEqual(len(r["lam"]["final"]), 2)


if __name__ == "__main__":
    unittest.main()
