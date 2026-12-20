"""블로그 카드뉴스·본문 생성기(pipeline.make_blog_cards) 단위 테스트.

    python3 -m unittest tests.test_blog_cards -v

실제 `data/latest*.json` 은 읽기만 하고, 출력은 임시 폴더에만 쓴다.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime

from PIL import Image

from pipeline import make_blog_cards as B


class TestHelpers(unittest.TestCase):
    def test_pct_int_sums_to_100(self):
        for p in (
            {"h": 0.3824, "d": 0.2545, "a": 0.3630},   # 단순 반올림 38+25+36=99
            {"h": 0.5036, "d": 0.2148, "a": 0.2816},
            {"h": 0.1437, "d": 0.1776, "a": 0.6787},
            {"h": 0.3865, "d": 0.2984, "a": 0.3151},
        ):
            pi = B.pct_int(p)
            self.assertEqual(sum(pi.values()), 100, pi)
        self.assertEqual(B.pct_int({"h": 0.3824, "d": 0.2545, "a": 0.3630}),
                         {"h": 38, "d": 26, "a": 36})

    def test_rich_layout_keeps_boundary_space(self):
        parts = [("아스널 결손 9%", 23, "Bold", B.INK), (" — Bukayo\u00a0Saka(MF·결장)", 22, "Regular", B.INK2)]
        lines = B.rich_layout(parts, 900)
        self.assertEqual(len(lines), 1)
        joined = "".join(t for t, *_ in lines[0])
        self.assertIn(" — ", joined)
        self.assertIn("Bukayo\u00a0Saka", joined)

    def test_rich_layout_wraps_long_text(self):
        parts = [("아주 긴 문장 " * 30, 22, "Regular", B.INK2)]
        lines = B.rich_layout(parts, 300)
        self.assertGreater(len(lines), 3)
        for ln in lines:
            w = sum(B.font(sz, wt).getlength(t.rstrip()) for t, sz, wt, _ in ln)
            self.assertLessEqual(w, 300 + 30)

    def test_shap_top_picks_largest_positive_side(self):
        m = {"explain": {"shap": {"items": [
            {"label": "Elo 격차", "e": {"h": -0.02, "d": 0.0, "a": 0.03}},
            {"label": "홈 Elo", "e": {"h": 0.04, "d": 0.0, "a": -0.05}},
        ]}}}
        top = B.shap_top(m, 2)
        self.assertEqual(top[0], {"label": "Elo 격차", "side": "a", "val": 0.03})
        self.assertEqual(top[1], {"label": "홈 Elo", "side": "h", "val": 0.04})

    def test_absence_line_threshold_and_suffix(self):
        league = {"teams": {"X": {"ko": "엑스", "inj": {"missing_share": 0.12, "absences": [
            {"name": "A B", "pos": "MF", "chance": 0, "weight": 0.02},
            {"name": "C D", "pos": "DF", "chance": 50, "weight": 0.015},
            {"name": "E F", "pos": "FW", "chance": 0, "weight": 0.01},
            {"name": "G H", "pos": "GK", "chance": 0, "weight": 0.001},   # 기준 미만 → 제외
        ]}}}}
        ko, share, names = B.absence_line(league, "X", max_names=2)
        self.assertEqual(ko, "엑스")
        self.assertAlmostEqual(share, 0.12)
        self.assertEqual(names, "A B(MF·결장), C D(DF·50%) 외 1명")
        self.assertNotIn("G H", names)


class TestRealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.leagues = B.load_leagues()
        cls.picks = B.build_picks(cls.leagues, n=5)

    def test_four_leagues_loaded(self):
        self.assertEqual([d["_code"] for d in self.leagues], ["eng.1", "esp.1", "ita.1", "ger.1"])
        for d in self.leagues:
            self.assertTrue(d.get("matches"))

    def test_pick_rule(self):
        self.assertEqual(len(self.picks), 5)
        tags = [p["tag"] for p in self.picks]
        self.assertEqual(tags.count("리그 빅매치"), 4)
        self.assertEqual(tags.count("시장-모델 최대 격차"), 1)
        ids = [p["match"]["id"] for p in self.picks]
        self.assertEqual(len(ids), len(set(ids)))
        # 킥오프 오름차순
        kos = [p["match"]["kickoff_utc"] for p in self.picks]
        self.assertEqual(kos, sorted(kos))
        # 리그 빅매치는 리그마다 1경기
        self.assertEqual(sorted(p["league"]["_code"] for p in self.picks if p["tag"] == "리그 빅매치"),
                         ["eng.1", "esp.1", "ger.1", "ita.1"])
        # 와일드카드는 남은 경기 중 모델-시장 격차 최대
        chosen = {p["match"]["id"] for p in self.picks if p["tag"] == "리그 빅매치"}
        rest = [m for d in self.leagues for m in d["matches"] if m["id"] not in chosen]
        wild = max(self.picks, key=lambda p: p["match"]["id"] if p["tag"] == "시장-모델 최대 격차" else -1)
        self.assertAlmostEqual(B.max_edge(wild["match"]), max(B.max_edge(m) for m in rest))

    def test_fixture_override(self):
        code = self.leagues[0]["_code"]
        fid = self.leagues[0]["matches"][0]["id"]
        picks = B.build_picks(self.leagues, fixtures=[f"{code}:{fid}"])
        self.assertEqual(len(picks), 1)
        self.assertEqual(picks[0]["match"]["id"], fid)


class TestGenerate(unittest.TestCase):
    def test_generate_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = B.generate(tmp, do_cards=True, do_posts=True, now=datetime(2026, 12, 20, 19, 0, tzinfo=B.KST))
            names = sorted(os.path.basename(f) for f in res["files"])
            pngs = [n for n in names if n.endswith(".png")]
            self.assertEqual(len(pngs), 7)
            self.assertTrue(pngs[0].startswith("01_cover"))
            self.assertTrue(pngs[-1].endswith("_guide.png"))
            for n in pngs:
                with Image.open(os.path.join(tmp, n)) as im:
                    self.assertEqual(im.size, (B.W, B.H))
                    self.assertEqual(im.mode, "RGB")
            for n in ("post.txt", "post.html", "manifest.json"):
                self.assertIn(n, names)
            with open(os.path.join(tmp, "post.txt"), encoding="utf-8") as fp:
                txt = fp.read()
            with open(os.path.join(tmp, "post.html"), encoding="utf-8") as fp:
                html = fp.read()
            for body in (txt, html):
                self.assertIn(B.DASHBOARD_HOST, body)
                self.assertIn("판단 근거", body)
                self.assertIn("#EPL", body)
                self.assertNotIn("토토", body)
            # 전체 19경기(현재 데이터)가 요약표에 모두 들어간다
            total = sum(len(d["matches"]) for d in B.load_leagues())
            self.assertEqual(txt.count(" | 홈 "), total)
            with open(os.path.join(tmp, "manifest.json"), encoding="utf-8") as fp:
                man = json.load(fp)
            self.assertEqual(man["cards"], 7)
            self.assertEqual(len(man["picks"]), 5)

    def test_card_content_not_overflowing_for_all_upcoming_matches(self):
        """이번 라운드 모든 경기로 카드를 그려도 하단(1252px)을 넘지 않아야 한다."""
        leagues = B.load_leagues()
        for d in leagues:
            for m in d["matches"]:
                _, end_y = B.render_match_card(d, m, 1, 5, page=2, total=7, tag="리그 빅매치")
                self.assertLessEqual(end_y, B.CONTENT_LIMIT, f"{d['_code']} {m['home']} vs {m['away']}")

    def test_post_only_does_not_write_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = B.generate(tmp, do_cards=False, do_posts=True)
            names = [os.path.basename(f) for f in res["files"]]
            self.assertFalse(any(n.endswith(".png") for n in names))
            self.assertIn("post.html", names)


if __name__ == "__main__":
    unittest.main()
