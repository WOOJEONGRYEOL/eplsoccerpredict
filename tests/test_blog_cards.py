"""블로그 카드뉴스·본문 생성기(pipeline.make_blog_cards) 단위 테스트.

    python3 -m unittest tests.test_blog_cards -v

실제 `data/latest*.json` 은 읽기만 하고, 출력은 임시 폴더에만 쓴다.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import unittest
from datetime import datetime

from PIL import Image

from pipeline import make_blog_cards as B


def _synthetic_uefa_league():
    """UEFA 3모델(Dixon-Coles+Elo · Elo 로지스틱 · LightGBM, 1/3씩) 데이터 모양을 흉내 낸 테스트용 리그."""
    leagues = B.load_leagues()
    d = copy.deepcopy(leagues[0])
    m = copy.deepcopy(d["matches"][0])
    m["p_elo"] = {"h": 0.66, "d": 0.21, "a": 0.13}
    m["p_dc"] = {"h": 0.70, "d": 0.19, "a": 0.11}
    m["p_lgbm"] = {"h": 0.68, "d": 0.20, "a": 0.12}
    m["p"] = {"h": 0.68, "d": 0.20, "a": 0.12}
    m["explain"]["lam"]["elo"] = {"h": 1.05, "a": 0.95}
    m["explain"]["models"]["elo"] = dict(m["p_elo"])
    m["home"] = "Arsenal"
    m["away"] = "Real Madrid"
    d["_code"] = "uefa.champions"
    d["league"] = {"code": "uefa.champions", "key": "ucl", "name": "챔피언스리그",
                   "ko": "챔피언스리그", "full_ko": "UEFA 챔피언스리그"}
    d["matches"] = [m]
    return d, m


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

    def test_shap_top_defaults_to_five_items(self):
        items = [{"label": f"지표 {i}", "e": {"h": 0.01 * (i + 1), "d": 0.0, "a": 0.0}} for i in range(7)]
        top = B.shap_top({"explain": {"shap": {"items": items}}})
        self.assertEqual(len(top), 5)
        self.assertEqual([x["label"] for x in top], [f"지표 {i}" for i in range(5)])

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

    def test_market_first_sentence_keeps_decimals(self):
        note = "시장(마진 제거)은 홈승 42%, 모델은 39% — 모델이 4%p 낮게 봅니다. 노팅엄 포리스트에 불리한 지표를 봤습니다."
        self.assertEqual(B.market_first_sentence(note),
                         "시장(마진 제거)은 홈승 42%, 모델은 39% — 모델이 4%p 낮게 봅니다.")
        note2 = "시장과 차이가 2.2%p로 사실상 같은 확률입니다(시장 무승부 17.4% · 모델 19.6%)."
        self.assertEqual(B.market_first_sentence(note2), note2)
        self.assertEqual(B.market_first_sentence(""), "")

    def test_cover_issue_line(self):
        self.assertEqual(B.cover_issue_line(18), "이번 호 전체 18경기 상세 분석 수록")

    def test_grounds_models_lam_and_shap(self):
        leagues = B.load_leagues()
        checked = 0
        for d in leagues:
            for m in d["matches"]:
                G = B.match_grounds(d, m)
                keys = [x["key"] for x in G["models"]]
                self.assertIn("dc", keys)
                self.assertIn("lgbm", keys)
                if not m.get("p_elo"):
                    self.assertEqual(keys, ["dc", "lgbm"])
                    self.assertEqual(G["models"][0]["sub"], "통계 60%")
                    self.assertEqual(G["models"][1]["sub"], "AI 40%")
                for md in G["models"]:
                    self.assertEqual(sum(md["p"].values()), 100)
                # λ 분해: 기준 × 공격 × 상대 수비 × 보정 = 최종 λ
                for side in ("h", "a"):
                    L = G["lam"][side]
                    prod = L["base"] * L["att"] * L["dfn"] * L["adj"]
                    self.assertAlmostEqual(prod, L["final"], delta=0.02,
                                           msg=f"{d['_code']} {m['away']} {side}")
                    self.assertAlmostEqual(L["final"], float(m["lambda"][side]), delta=0.02)
                # Elo · 최근 5경기 폼
                for side in ("h", "a"):
                    t = G["teams"][side]
                    src = d["teams"][m["home"] if side == "h" else m["away"]]
                    self.assertEqual(t["elo"], src.get("elo"))
                    self.assertEqual(t["form"], src.get("form") or [])
                # TreeSHAP 상위 5개
                self.assertEqual(len(G["shap"]), min(5, len(m["explain"]["shap"]["items"])))
                checked += 1
        self.assertGreater(checked, 0)

    def test_grounds_uefa_three_models_equal_weight(self):
        d, m = _synthetic_uefa_league()
        G = B.match_grounds(d, m)
        self.assertTrue(G["uefa"])
        self.assertEqual([x["key"] for x in G["models"]], ["dc", "elo", "lgbm"])
        self.assertEqual([x["sub"] for x in G["models"]], ["1/3", "1/3", "1/3"])
        self.assertEqual(G["models"][0]["name"], "Dixon-Coles+Elo")
        self.assertEqual(G["models"][1]["name"], "Elo 로지스틱")
        self.assertAlmostEqual(G["lam"]["h"]["elo"], 1.05)
        self.assertAlmostEqual(G["lam"]["a"]["elo"], 0.95)


class TestRealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.leagues = B.load_leagues()
        cls.picks = B.build_picks(cls.leagues)
        cls.highlights = B.select_highlights(cls.leagues, n=6)
        cls.total = sum(len(d["matches"]) for d in cls.leagues)

    def test_leagues_loaded(self):
        codes = [d["_code"] for d in self.leagues]
        self.assertEqual(codes[:4], ["eng.1", "esp.1", "ita.1", "ger.1"])
        for d in self.leagues:
            self.assertTrue(d.get("matches"), d["_code"])
            if d["_code"].startswith("uefa"):
                self.assertTrue(d.get("matches"))   # 경기 없는 UEFA 파일은 load_leagues 가 건너뛴다

    def test_picks_include_all_upcoming_matches_in_kickoff_order(self):
        self.assertEqual(len(self.picks), self.total)
        keys = [B.match_key(p["league"], p["match"]) for p in self.picks]
        self.assertEqual(len(keys), len(set(keys)))
        kos = [p["match"]["kickoff_utc"] for p in self.picks]
        self.assertEqual(kos, sorted(kos))
        # 태그는 핵심 6경기에만 붙는다
        tagged = [p for p in self.picks if p["tag"]]
        self.assertEqual(len(tagged), len(self.highlights))
        hl_keys = {B.match_key(p["league"], p["match"]) for p in self.highlights}
        self.assertEqual({B.match_key(p["league"], p["match"]) for p in tagged}, hl_keys)

    def test_highlight_rule(self):
        self.assertEqual(len(self.highlights), min(6, self.total))
        self.assertEqual(len({id(p["match"]) for p in self.highlights}), len(self.highlights))
        kos = [p["match"]["kickoff_utc"] for p in self.highlights]
        self.assertEqual(kos, sorted(kos))
        # 리그별 빅매치(Elo 합 최고)가 빠짐없이 들어간다
        big = [p for p in self.highlights if p["tag"] == "리그 빅매치"]
        self.assertEqual(len(big), len(self.leagues))
        for d in self.leagues:
            best = max(d["matches"], key=lambda m: (B.elo_sum(d, m), max(m["p"].values())))
            self.assertIn(id(best), {id(p["match"]) for p in big}, d["_code"])
        # 나머지 자리는 남은 경기 중 모델-시장 격차(|%p|)가 가장 큰 순서
        big_ids = {id(p["match"]) for p in big}
        rest = [m for d in self.leagues for m in d["matches"] if id(m) not in big_ids]
        edge_hl = sorted([B.max_edge(p["match"]) for p in self.highlights if p["tag"] != "리그 빅매치"], reverse=True)
        edge_rest = sorted([B.max_edge(m) for m in rest], reverse=True)[:len(edge_hl)]
        self.assertEqual(len(edge_hl), len(edge_rest))
        for a, b in zip(edge_hl, edge_rest):
            self.assertAlmostEqual(a, b)
        for p in self.highlights:
            if p["tag"] != "리그 빅매치":
                self.assertEqual(p["tag"], f"최대 격차 {B.max_edge(p['match']) * 100:.1f}%p")

    def test_limit_and_fixture(self):
        five = B.build_picks(self.leagues, limit=5)
        self.assertEqual(len(five), 5)
        self.assertTrue(all(p["tag"] for p in five))
        kos = [p["match"]["kickoff_utc"] for p in five]
        self.assertEqual(kos, sorted(kos))
        code = self.leagues[0]["_code"]
        fid = self.leagues[0]["matches"][0]["id"]
        picks = B.build_picks(self.leagues, fixtures=[f"{code}:{fid}"])
        self.assertEqual(len(picks), 1)
        self.assertEqual(picks[0]["match"]["id"], fid)
        self.assertEqual(picks[0]["tag"], "직접 지정")


class TestGenerate(unittest.TestCase):
    def test_generate_all_matches_with_detailed_grounds(self):
        total = sum(len(d["matches"]) for d in B.load_leagues())
        n_cards = 1 + total + 1
        with tempfile.TemporaryDirectory() as tmp:
            res = B.generate(tmp, do_cards=True, do_posts=True, now=datetime(2026, 12, 20, 19, 0, tzinfo=B.KST))
            names = sorted(os.path.basename(f) for f in res["files"])
            pngs = [n for n in names if n.endswith(".png")]
            self.assertEqual(len(pngs), n_cards)
            self.assertEqual(pngs[0], "01_cover.png")
            self.assertEqual(pngs[-1], f"{n_cards:02d}_guide.png")
            match_pngs = [n for n in pngs if "_match_" in n]
            self.assertEqual(len(match_pngs), total)
            self.assertTrue(match_pngs[0].startswith("02_match_"))
            self.assertTrue(match_pngs[-1].startswith(f"{1 + total:02d}_match_"))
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
                self.assertIn(f"전체 {total}경기", body)
            # 전 경기 각각의 세분화 근거가 본문에 들어간다
            self.assertEqual(txt.count(" | 홈 "), total)
            self.assertEqual(txt.count("    · λ 분해:"), total)
            self.assertEqual(txt.count("    · Elo·최근 5경기:"), total)
            self.assertEqual(txt.count("        - LightGBM TreeSHAP 상위 5개 지표:"), total)
            self.assertEqual(txt.count("        - 결장자:"), total * 2)
            self.assertEqual(html.count("<h3>"), total + len(B.load_leagues()))
            with open(os.path.join(tmp, "manifest.json"), encoding="utf-8") as fp:
                man = json.load(fp)
            self.assertEqual(man["cards"], n_cards)
            self.assertEqual(man["matches"], total)
            self.assertEqual(len(man["picks"]), total)
            self.assertEqual(len(man["highlights"]), min(6, total))
            self.assertEqual(set(man["files"]), set(names) - {"manifest.json"})
            for pk in man["picks"]:
                self.assertIn(pk["file"], names)
                self.assertEqual(len(pk["models"]), 2)
                self.assertIsNotNone(pk["p_dc"])
                self.assertIsNotNone(pk["p_lgbm"])
                self.assertEqual(len(pk["shap"]), 5)
                self.assertIn("lambda", pk)
                self.assertEqual(sum(pk["p"].values()), 100)
            self.assertTrue(any(pk["tag"] for pk in man["picks"]))

    def test_limit_generates_only_highlight_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = B.generate(tmp, do_cards=True, do_posts=False, limit=3,
                             now=datetime(2026, 12, 20, 19, 0, tzinfo=B.KST))
            names = sorted(os.path.basename(f) for f in res["files"])
            pngs = [n for n in names if n.endswith(".png")]
            self.assertEqual(len(pngs), 5)     # 표지 1 + 경기 3 + 안내 1
            self.assertEqual(pngs[0], "01_cover.png")
            self.assertEqual(pngs[-1], "05_guide.png")
            self.assertEqual(res["manifest"]["cards"], 5)
            self.assertEqual(res["manifest"]["matches"], 3)
            self.assertEqual(len(res["manifest"]["picks"]), 3)
            self.assertEqual(len(res["manifest"]["highlights"]), 3)

    def test_card_content_not_overflowing_for_all_matches(self):
        """이번 라운드 모든 경기 + UEFA 3모델 경기 + 안내 카드가 하단(1252px)을 넘지 않아야 한다."""
        leagues = B.load_leagues()
        picks = B.build_picks(leagues)
        total = len(picks) + 2
        for i, pk in enumerate(picks, 1):
            img, end_y = B.render_match_card(pk["league"], pk["match"], i, len(picks),
                                             page=i + 1, total=total, tag=pk["tag"])
            self.assertLessEqual(end_y, B.CONTENT_LIMIT,
                                 f"{pk['league']['_code']} {pk['match']['home']} vs {pk['match']['away']}")
        d, m = _synthetic_uefa_league()
        _, end_y = B.render_match_card(d, m, 1, 1, page=2, total=3, tag="리그 빅매치")
        self.assertLessEqual(end_y, B.CONTENT_LIMIT, "UEFA 3모델 경기")
        img, end_y = B.render_guide(leagues, B.aggregate_live(leagues), B.aggregate_backtest(leagues),
                                    total=total, covered=len(picks))
        self.assertLessEqual(end_y, B.CONTENT_LIMIT, "안내 카드")

    def test_cover_renders_for_all_leagues_and_highlights(self):
        leagues = B.load_leagues()
        hl = B.select_highlights(leagues, n=6)
        img = B.render_cover(leagues, hl, B.aggregate_live(leagues), B.aggregate_backtest(leagues),
                             total=len(B.build_picks(leagues)) + 2, covered=len(B.build_picks(leagues)))
        self.assertEqual(img.size, (B.W, B.H))
        # UEFA 리그가 섞이면 브랜드·제목이 UEFA 포함 표기로 바뀐다
        d, m = _synthetic_uefa_league()
        self.assertEqual(B.brand_text(leagues + [d]), B.BRAND_UEFA)
        self.assertIn("UEFA", "".join(B.cover_title_lines(leagues + [d])))
        self.assertEqual(B.brand_text(leagues), B.BRAND)

    def test_post_only_does_not_write_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = B.generate(tmp, do_cards=False, do_posts=True)
            names = [os.path.basename(f) for f in res["files"]]
            self.assertFalse(any(n.endswith(".png") for n in names))
            self.assertIn("post.html", names)
            self.assertIn("post.txt", names)
            self.assertNotIn("01_cover.png", names)


if __name__ == "__main__":
    unittest.main()
