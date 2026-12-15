"""대시보드 문구 테스트 — Dixon-Coles · LightGBM 이 '베팅 사이트'로 오해되지 않게.

    python3 -m unittest tests.test_build_site -v

템플릿(문자열)과 상단 요약 문구만 검사한다(데이터·네트워크 없음).
"""
from __future__ import annotations

import unittest

from pipeline import build_site
from pipeline.run import footer_html, model_note


class TemplateExplainTest(unittest.TestCase):
    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_top_box_names_our_models(self):
        """상단 요약: 두 모델이 '우리가 직접 돌리는' 모델이고 '베팅 사이트가 아니다'라고 밝힌다."""
        self.assertIn("우리가 직접 돌리는 두 가지 예측 모델", self.t)
        self.assertIn("베팅 사이트가 아닙니다", self.t)
        self.assertIn("Dixon-Coles", self.t)
        self.assertIn("LightGBM", self.t)
        self.assertIn("득점 통계", self.t)
        self.assertIn("AI(머신러닝) 모델", self.t)

    def test_top_box_market_is_bookmaker(self):
        """시장 배당은 실제 베팅 업체 값으로 대비해 표기한다."""
        self.assertIn("실제 북메이커(베팅 업체)", self.t)
        self.assertIn("DraftKings", self.t)

    def test_card_line_labels(self):
        """카드 본문 한 줄에도 괄호 설명이 붙는다."""
        self.assertIn('Dixon-Coles<span class="mt">(득점통계)</span>', self.t)
        self.assertIn('LightGBM<span class="mt">(AI모델)</span>', self.t)

    def test_why_table_labels(self):
        """판단 근거 2번 표는 모델 종류까지 풀어 쓴다."""
        self.assertIn('Dixon-Coles<span class="mo2">(득점 통계 모델)</span>', self.t)
        self.assertIn('LightGBM<span class="mo2">(AI 지표 모델)</span>', self.t)

    def test_glossary_defines_both_as_own_models(self):
        self.assertIn("베팅 사이트가 아니라 우리가 직접 돌리는 자체 예측 모델", self.t)
        self.assertIn("베팅 사이트가 아닌 자체 AI 예측 모델", self.t)

    def test_formula_and_sources_box(self):
        """모델 원리·공식 & 출처 — 공식과 참고 링크가 함께 있다."""
        self.assertIn("모델 원리·공식 &amp; 출처", self.t)
        self.assertIn("λ<sub>홈</sub> = exp(홈 공격력 + 원정 수비력 + 홈 이점 γ)", self.t)
        self.assertIn("Poisson(i; λ<sub>홈</sub>)", self.t)
        self.assertIn("ξ = 0.0018", self.t)
        self.assertIn("F(x) = Σ<sub>m</sub> η · h<sub>m</sub>(x)", self.t)
        self.assertIn("P<sub>최종</sub> = 0.6 × P<sub>Dixon-Coles</sub> + 0.4 × P<sub>LightGBM</sub>", self.t)

    def test_source_links(self):
        for url in ("https://doi.org/10.1111/1467-9876.00065",
                    "https://lightgbm.readthedocs.io/",
                    "https://www.football-data.co.uk/englandm.php",
                    "https://fantasy.premierleague.com/",
                    "https://www.espn.com/soccer/league/_/name/eng.1",
                    "http://clubelo.com/"):
            self.assertIn(url, self.t)

    def test_chance_of_playing_wording(self):
        """부상 목록은 '의심 N%' 대신 '출전 가능 N%' / '결장 확정'으로 적고, %의 뜻을 병기한다."""
        self.assertIn("출전 가능 ${a.chance}%", self.t)
        self.assertIn("결장 확정", self.t)
        self.assertIn("FPL이 매긴 다음 경기", self.t)
        self.assertNotIn("의심 ${a.chance}%", self.t)

    def test_glossary_has_chance_and_ensemble(self):
        self.assertIn("<dt>출전 가능 %</dt>", self.t)
        self.assertIn("<dt>앙상블</dt>", self.t)


class FooterTest(unittest.TestCase):
    """하단 데이터 출처 — 링크 + 역할 설명."""

    def test_footer_lists_sources_with_roles(self):
        f = footer_html()
        for url, role in (("https://www.football-data.co.uk/englandm.php", "경기 결과"),
                          ("https://fantasy.premierleague.com/", "출전가능률"),
                          ("https://www.espn.com/soccer/league/_/name/eng.1", "선발 XI"),
                          ("http://clubelo.com/", "Elo")):
            self.assertIn(f'href="{url}"', f)
            self.assertIn(role, f)
        self.assertIn("데이터 출처", f)
        self.assertIn("보장하지 않습니다", f)


class NoteTest(unittest.TestCase):
    def test_model_note_labels(self):
        note = model_note()
        self.assertIn("Dixon-Coles(득점 통계)", note)
        self.assertIn("LightGBM(AI 지표)", note)
        self.assertIn("앙상블", note)
        self.assertIn("시장 배당", note)


class RenderTest(unittest.TestCase):
    def test_render_keeps_explanations(self):
        html = build_site.render({"gameweek": {"name": "Gameweek 16"}, "season": "2026-27",
                                  "teams": {}, "matches": []})
        self.assertIn("베팅 사이트가 아닙니다", html)
        self.assertIn("Dixon-Coles", html)
        self.assertIn("Gameweek 16 2026-27", html)


if __name__ == "__main__":
    unittest.main()
