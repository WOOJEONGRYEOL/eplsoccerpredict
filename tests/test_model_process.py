"""계산 과정 추가 단위 테스트 — 스코어 격자·TreeSHAP 기여도·앙상블 연결·판단 근거 데이터.

    python3 -m unittest tests.test_model_process -v

실제 데이터·네트워크·LightGBM 없이 숫자만 검산한다.
"""
from __future__ import annotations

import math
import unittest

import numpy as np
import pandas as pd
from scipy.stats import poisson

from pipeline import explain as EX
from pipeline import model as M


def _softmax(v):
    v = np.asarray(v, dtype=float)
    e = np.exp(v - v.max())
    return e / e.sum()


class ScoreGridTest(unittest.TestCase):
    """Dixon-Coles: 최종 λ → (포아송 + ρ 보정) 득점 행렬 → 5×5 격자 → 영역 합계."""

    def setUp(self):
        self.lh, self.la, self.rho = 1.55, 1.05, -0.05
        self.mat = M.score_matrix(self.lh, self.la, self.rho)
        self.grid = M.score_grid(self.mat, 5, self.rho)

    def test_grid_is_5x5_of_score_probabilities(self):
        self.assertEqual(self.grid["n"], 5)
        cells = np.asarray(self.grid["cells"])
        self.assertEqual(cells.shape, (5, 5))
        self.assertTrue((cells >= 0).all())
        self.assertAlmostEqual(float(cells.sum()), self.grid["sums"]["h"] + self.grid["sums"]["d"] + self.grid["sums"]["a"], places=12)

    def test_region_sums_match_triangles(self):
        cells = np.asarray(self.grid["cells"])
        self.assertAlmostEqual(self.grid["sums"]["h"], float(np.tril(cells, -1).sum()), places=12)
        self.assertAlmostEqual(self.grid["sums"]["d"], float(np.trace(cells)), places=12)
        self.assertAlmostEqual(self.grid["sums"]["a"], float(np.triu(cells, 1).sum()), places=12)
        # i > j 는 홈 승(홈 골 i, 원정 골 j) — (행=홈 골, 열=원정 골)
        self.assertGreater(cells[2, 0], 0)
        self.assertGreater(cells[0, 2], 0)

    def test_sums_plus_tail_equal_stat_model_probabilities(self):
        p = M.probs_from_matrix(self.mat)
        for k, idx in (("h", 0), ("d", 1), ("a", 2)):
            self.assertAlmostEqual(self.grid["total"][k], float(p[idx]), places=12)
            self.assertAlmostEqual(self.grid["sums"][k] + self.grid["tail"][k], self.grid["total"][k], places=12)
            self.assertGreaterEqual(self.grid["tail"][k], 0.0)
        self.assertAlmostEqual(sum(self.grid["total"].values()), 1.0, places=12)

    def test_rho_boost_low_score_cells(self):
        """ρ<0 이면 0-0·1-1 은 올라가고 1-0·0-1 은 낮아진다(τ 보정)."""
        plain9 = np.outer(poisson.pmf(np.arange(9), self.lh), poisson.pmf(np.arange(9), self.la))
        plain9 = plain9 / plain9.sum()
        plain = plain9[:5, :5]
        cells = np.asarray(self.grid["cells"])
        ratio = cells / np.where(plain > 0, plain, np.nan)
        self.assertGreater(ratio[0, 0], 1.0)
        self.assertGreater(ratio[1, 1], 1.0)
        self.assertLess(ratio[1, 0], 1.0)
        self.assertLess(ratio[0, 1], 1.0)
        # 0-0·1-0·0-1·1-1 밖의 칸은 순수 포아송(비율 1)
        self.assertAlmostEqual(ratio[2, 1], 1.0, places=9)
        self.assertAlmostEqual(ratio[1, 2], 1.0, places=9)

    def test_rho_zero_reduces_to_poisson(self):
        m = M.score_matrix(self.lh, self.la, 0.0)
        g = M.score_grid(m, 5, 0.0)
        cells = np.asarray(g["cells"])
        plain9 = np.outer(poisson.pmf(np.arange(9), self.lh), poisson.pmf(np.arange(9), self.la))
        plain9 = plain9 / plain9.sum()
        self.assertTrue(np.allclose(cells, plain9[:5, :5], atol=1e-12))


class ShapBreakdownTest(unittest.TestCase):
    """LightGBM TreeSHAP(pred_contrib) → 기준 확률 + 지표별 %p 효과 + 상호작용 = 최종 확률."""

    def setUp(self):
        self.feats = ["elo_diff", "h_xgf_5", "a_rest_days", "h_elo"]
        self.base_margin = np.array([0.10, -0.20, -0.35])
        # (n_features, 3) 기여도 — 점수(logit) 공간
        self.contrib = np.array([
            [0.90, -0.15, -0.75],   # elo_diff — 홈 승 쪽으로 크게
            [-0.40, 0.30, 0.10],    # h_xgf_5
            [0.10, 0.05, -0.15],    # a_rest_days
            [0.05, -0.02, -0.03],   # h_elo
        ])
        # LightGBM pred_contrib 배열: 클래스마다 [지표 기여도 n개, 기준값]
        raw = np.zeros((3, len(self.feats) + 1))
        raw[:, -1] = self.base_margin
        raw[:, :len(self.feats)] = self.contrib.T
        self.raw_row = raw.reshape(-1)
        self.sh = M.shap_breakdown(self.raw_row, self.feats, top_k=2)

    def test_base_and_final_are_softmax_of_scores(self):
        base = _softmax(self.base_margin)
        final = _softmax(self.base_margin + self.contrib.sum(axis=0))
        for i, k in enumerate(("h", "d", "a")):
            self.assertAlmostEqual(self.sh["base"][k], float(base[i]), places=12)
            self.assertAlmostEqual(self.sh["final"][k], float(final[i]), places=12)

    def test_top_k_sorted_by_biggest_effect_and_rest_counted(self):
        self.assertEqual([it["k"] for it in self.sh["items"]], ["elo_diff", "h_xgf_5"])
        self.assertEqual(self.sh["rest_n"], 2)
        self.assertEqual(self.sh["n_features"], 4)
        self.assertEqual(self.sh["rest_features"], ["a_rest_days", "h_elo"])
        eff = self.sh["items"][0]["e"]
        self.assertGreater(eff["h"], 0)        # Elo 격차가 홈 승을 밀어 올림
        self.assertLess(eff["a"], 0)

    def test_components_add_up_to_final_exactly(self):
        for k in ("h", "d", "a"):
            tot = (self.sh["base"][k] + sum(it["e"][k] for it in self.sh["items"])
                   + self.sh["rest"][k] + self.sh["interaction"][k])
            self.assertAlmostEqual(tot, self.sh["final"][k], places=12)
        # 세 결과 확률의 합은 각각 1
        for part in ("base", "final", "rest", "interaction"):
            self.assertAlmostEqual(sum(self.sh[part][k] for k in ("h", "d", "a")), 1.0 if part in ("base", "final") else 0.0, places=9)

    def test_single_feature_only_effect(self):
        """지표 하나만 더한 효과 = softmax(base + contrib_f) - softmax(base)."""
        base = _softmax(self.base_margin)
        want = _softmax(self.base_margin + self.contrib[0]) - base
        got = self.sh["items"][0]["e"]
        for i, k in enumerate(("h", "d", "a")):
            self.assertAlmostEqual(got[k], float(want[i]), places=12)


class _StubLgbm:
    """predict_proba(X, pred_contrib=True) 를 흉내 내는 작은 스텁(실제 LightGBM 불필요)."""

    def __init__(self, base, contrib, feats):
        self.base = np.asarray(base, float)
        self.contrib = np.asarray(contrib, float)      # (n_matches, n_feats, 3)
        self.feats = list(feats)
        self.calls = []

    def predict_proba(self, X, pred_contrib=False):
        self.calls.append((len(X), pred_contrib))
        n = len(X)
        raw = np.zeros((n, 3, len(self.feats) + 1))
        raw[:, :, -1] = self.base
        raw[:, :, :len(self.feats)] = np.transpose(self.contrib, (0, 2, 1))
        if pred_contrib:
            return raw.reshape(n, -1)
        scores = self.base[None, :] + self.contrib.sum(axis=1)
        e = np.exp(scores - scores.max(axis=1, keepdims=True))
        return e / e.sum(axis=1, keepdims=True)


class _StubDC:
    def __init__(self, rho=-0.04):
        self.rho = rho

    def goal_rates(self, home, away):
        return (1.6 if home == "H" else 1.0, 1.0 if home == "H" else 1.3)


class PredictWiringTest(unittest.TestCase):
    """M.predict 가 격자·SHAP·앙상블을 경기 JSON에 함께 담는다."""

    def setUp(self):
        from pipeline.data import FEATS
        self.feats = FEATS
        n = len(FEATS)
        self.up = pd.DataFrame([{f: 0.5 for f in FEATS} for _ in range(2)])
        self.up["home"] = ["H", "A"]
        self.up["away"] = ["A", "H"]
        base = [0.15, -0.25, -0.40]
        contrib = np.zeros((2, n, 3))
        contrib[0, FEATS.index("elo_diff")] = [0.8, -0.2, -0.6]
        contrib[0, FEATS.index("h_xgf_5")] = [-0.3, 0.2, 0.1]
        contrib[1, FEATS.index("elo_diff")] = [-0.5, 0.1, 0.4]
        contrib[1, FEATS.index("a_rest_days")] = [0.2, 0.0, -0.2]
        self.lgbm = _StubLgbm(base, contrib, FEATS)
        self.dc = _StubDC()
        self.out = M.predict(self.lgbm, self.dc, self.up, {})

    def test_contrib_requested_from_lightgbm(self):
        self.assertEqual(self.lgbm.calls, [(2, False), (2, True)])

    def test_grid_total_equals_dc_probabilities(self):
        for pr in self.out:
            g = pr["grid"]
            self.assertEqual(len(g["cells"]), 5)
            for k in ("h", "d", "a"):
                self.assertAlmostEqual(g["total"][k], pr["p_dc"][k], places=9)
                self.assertAlmostEqual(g["sums"][k] + g["tail"][k], pr["p_dc"][k], places=9)
            self.assertAlmostEqual(g["rho"], self.dc.rho)

    def test_shap_final_equals_lightgbm_probabilities(self):
        for pr in self.out:
            sh = pr["shap"]
            for k in ("h", "d", "a"):
                self.assertAlmostEqual(sh["final"][k], pr["p_lgbm"][k], places=9)
            self.assertEqual(len(sh["items"]), 7)
            self.assertEqual(sh["n_features"], len(self.feats))
            self.assertEqual(sh["rest_n"], len(self.feats) - 7)
            # 상위 7개 + 나머지 N개 목록 = 전체 피처 32개, 빠짐·중복 없음
            rest = sh["rest_features"]
            self.assertEqual(len(rest), sh["rest_n"])
            top = [it["k"] for it in sh["items"]]
            self.assertEqual(set(top) & set(rest), set())
            self.assertEqual(set(top) | set(rest), set(self.feats))
            self.assertEqual(len(top) + len(rest), len(self.feats))

    def test_blend_is_06_stat_plus_04_ai(self):
        for pr in self.out:
            for k in ("h", "d", "a"):
                want = 0.6 * pr["p_dc"][k] + 0.4 * pr["p_lgbm"][k]
                self.assertAlmostEqual(pr["p"][k], want, places=9)


class ExplainProcessTest(unittest.TestCase):
    """match_explanation 이 격자·SHAP 기여도를 라벨과 함께 판단 근거에 담는다."""

    def _pred(self):
        feats = ["elo_diff", "h_xgf_5", "a_rest_days"]
        base = [0.15, -0.25, -0.40]
        contrib = np.zeros((1, len(feats), 3))
        contrib[0, 0] = [0.8, -0.2, -0.6]
        contrib[0, 1] = [-0.3, 0.2, 0.1]
        contrib[0, 2] = [0.1, 0.0, -0.1]
        raw = np.zeros((3, len(feats) + 1))
        raw[:, -1] = base
        raw[:, :len(feats)] = contrib[0].T
        sh = M.shap_breakdown(raw.reshape(-1), feats, top_k=2)
        lh, la, rho = 1.5, 1.0, -0.05
        mat = M.score_matrix(lh, la, rho)
        grid = M.score_grid(mat, 5, rho)
        p_dc = M.probs_from_matrix(mat)
        p_lg = np.array([sh["final"]["h"], sh["final"]["d"], sh["final"]["a"]])
        p = 0.6 * p_dc + 0.4 * p_lg
        dc = type("DC", (), {"idx": {}})()
        return {
            "p": {"h": float(p[0]), "d": float(p[1]), "a": float(p[2])},
            "p_dc": {"h": float(p_dc[0]), "d": float(p_dc[1]), "a": float(p_dc[2])},
            "p_lgbm": {"h": float(p_lg[0]), "d": float(p_lg[1]), "a": float(p_lg[2])},
            "lambda": {"h": lh, "a": la},
            "adj": {"home": 1.0, "away": 1.0},
            "grid": grid, "shap": sh,
        }

    def test_match_explanation_carries_grid_and_shap(self):
        dc = type("DC", (), {"idx": {}, "rho": -0.05})()
        # lambda_split 을 쓰려면 attack/defence/gamma 가 필요하므로 최소 DC 객체를 만든다.
        from types import SimpleNamespace
        dc = SimpleNamespace(idx={"Home": 0, "Away": 1}, attack=[0.1, -0.1],
                             defence=[-0.1, 0.1], gamma=0.2, rho=-0.05, teams=["Home", "Away"])
        pred = self._pred()
        r = EX.match_explanation("Home", "Away", {"h_elo": 1800, "a_elo": 1750}, pred, dc,
                                 {"Home": {"mult": 1.0}, "Away": {"mult": 1.0}}, None,
                                 {"Home": {"ko": "홈팀"}, "Away": {"ko": "원정팀"}}, "injury")
        g = r["dc_grid"]
        self.assertEqual(g["n"], 5)
        self.assertEqual(len(g["cells"]), 5)
        self.assertEqual(g["tau_cells"], [[0, 0], [0, 1], [1, 0], [1, 1]])
        self.assertAlmostEqual(g["lambda"]["h"], 1.5)
        self.assertAlmostEqual(g["rho"], -0.05)
        for k in ("h", "d", "a"):
            self.assertAlmostEqual(g["sums"][k] + g["tail"][k], g["total"][k], places=9)
        sh = r["shap"]
        self.assertEqual([it["label"] for it in sh["items"]], ["Elo 격차", "홈 최근 5경기 xG"])
        self.assertEqual(sh["items"][0]["k"], "elo_diff")
        self.assertEqual(sh["rest_n"], 1)
        self.assertEqual(sh["rest_features"], ["원정 휴식일"])
        # 같은 값이 한 번 더 빠짐없이 더해진다
        for k in ("h", "d", "a"):
            tot = sh["base"][k] + sum(it["e"][k] for it in sh["items"]) + sh["rest"][k] + sh["interaction"][k]
            self.assertAlmostEqual(tot, sh["final"][k], places=12)

    def test_missing_process_data_is_graceful(self):
        """예전 페이로드(격자·SHAP 없음)에서도 판단 근거 생성이 실패하지 않는다."""
        from types import SimpleNamespace
        dc = SimpleNamespace(idx={"Home": 0, "Away": 1}, attack=[0.1, -0.1],
                             defence=[-0.1, 0.1], gamma=0.2, rho=-0.05, teams=["Home", "Away"])
        pred = {"p": {"h": 0.5, "d": 0.27, "a": 0.23},
                "p_dc": {"h": 0.54, "d": 0.25, "a": 0.21},
                "p_lgbm": {"h": 0.44, "d": 0.29, "a": 0.27},
                "lambda": {"h": 1.5, "a": 1.0},
                "adj": {"home": 1.0, "away": 1.0}}
        r = EX.match_explanation("Home", "Away", {}, pred, dc, {}, None, {}, "injury")
        self.assertIsNone(r["dc_grid"])
        self.assertIsNone(r["shap"])
        self.assertIn("models", r)


class ShapRestFeatureNamesTest(unittest.TestCase):
    """나머지 지표 이름 목록 — 모든 피처에 한국어 이름이 있고, 3개 리그 데이터와 개수가 맞는다."""

    def test_every_feature_has_natural_korean_name(self):
        from pipeline.data import FEATS, FEATS_ESP
        self.assertEqual(len(FEATS), 32)
        self.assertEqual(len(FEATS_ESP), 36)
        for f in FEATS_ESP:
            self.assertIn(f, EX.FEATURE_KO, f)
            ko = EX.FEATURE_KO[f]
            self.assertIsInstance(ko, str)
            self.assertTrue(ko.strip(), f)
            self.assertNotEqual(ko, f, f)              # 키를 그대로 쓰지 않는다
            self.assertRegex(ko, r"[가-힣]")          # 한국어 이름
        self.assertEqual(len(EX.FEATURE_KO), len(set(EX.FEATURE_KO.values())))  # 이름 중복 없음
        self.assertEqual(set(EX.FEATURE_KO), set(FEATS_ESP))
        self.assertEqual(len(FEATS_ESP), len(set(FEATS_ESP)))

    def test_league_feature_counts_split_top7_and_rest(self):
        """EPL 32=7+25, 라리가·세리에 A 36=7+29 — 실제 저장된 3개 리그 페이로드에서 확인."""
        import json
        import os
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
        for fn, total in (("latest.json", 32), ("latest_esp1.json", 36), ("latest_ita1.json", 36)):
            path = os.path.join(base, fn)
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            matches = data.get("matches") or []
            if not matches:
                continue
            for m in matches:
                sh = (m.get("explain") or {}).get("shap") or {}
                rest = sh.get("rest_features") or []
                self.assertEqual(sh.get("n_features"), total, fn)
                self.assertEqual(len(sh.get("items") or []), 7, fn)
                self.assertEqual(sh.get("rest_n"), total - 7, fn)
                self.assertEqual(len(rest), total - 7, fn)
                labels = [it["label"] for it in sh["items"]] + rest
                self.assertEqual(len(labels), total, fn)
                self.assertEqual(len(set(labels)), total, fn)   # 중복 없이 전체 피처
                for lb in rest:
                    self.assertNotIn(lb, [it["k"] for it in sh["items"]], fn)
                    self.assertNotEqual(lb, "", fn)


if __name__ == "__main__":
    unittest.main()
