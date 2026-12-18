"""계산 과정·라벨·용어 UI 테스트 — 스코어 격자, TreeSHAP 표, 앙상블 수식, 홈 승/무승부/원정팀 승 라벨, 용어 풀이.

    python3 -m unittest tests.test_process_ui -v

템플릿 문자열과 페이로드 렌더만 검사한다(네트워크 없음).
"""
from __future__ import annotations

import json
import re
import unittest

from pipeline import build_site
from pipeline.run import model_note


def _extract_main_script(template: str) -> str:
    """<script id="payload"> 뒤의 메인 JS 블록을 꺼낸다(문법 검사용)."""
    m = re.search(r'<script id="payload" type="application/json">__DATA__</script>\s*<script>(.*)</script>\s*</body>', template, re.S)
    return m.group(1) if m else ""


class ProcessDataUiTest(unittest.TestCase):
    """🔍 판단 근거 보기 — 2-1 Dixon-Coles 격자 · 2-2 LightGBM TreeSHAP · 2-3 최종 앙상블."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_new_blocks_exist_in_order_between_lambda_and_market(self):
        wb = self.t[self.t.index("function whyBlock"):self.t.index("function card")]
        i_lam = wb.index("1. 기대득점(λ) 분해")
        i_grid = wb.index('data-stage="3">${grid}')
        i_shap = wb.index('data-stage="4">${shap}')
        i_ens = wb.index("2-3. 모델 내부 비교 · 최종 앙상블")
        i_mkt = wb.index("3. 시장 배당과의 차이")
        i_risk = wb.index("4. 변수·리스크")
        self.assertEqual([i_lam < i_grid < i_shap < i_ens < i_mkt < i_risk], [True])

    def test_dc_grid_renders_cells_regions_and_tau(self):
        for needle in ("function dcGridBlock", '<table class="sgrid"', 'aria-label="Dixon-Coles 스코어 확률 격자',
                       "tau", "sg-legend", "홈 승 영역", "무승부 (동점)", "원정팀 승 영역",
                       "0~4골 칸 합", "+ 5골 이상", "= 통계 모델",
                       "const s = G.sums, t = G.tail, tot = G.total;",
                       'data-r="${reg}"'):
            self.assertIn(needle, self.t)
        # 격자 5×5 루프 (n = G.n)
        self.assertIn("for(let i=0;i<n;i++){", self.t)
        self.assertIn("for(let j=0;j<n;j++){", self.t)
        # ρ 보정 칸은 네 곳
        self.assertIn("new Set(['0,0','0,1','1,0','1,1'])", self.t)

    def test_dc_grid_axes_labels_percent_and_region_borders(self):
        """행=홈 골·열=원정 골 축 표시, 칸 숫자 %, 영역 경계선, 범례와 같은 색조."""
        grid = self.t[self.t.index("function dcGridBlock"):self.t.index("function shapBlock")]
        # 축 머리글: 위(가로)=원정 골 →, 왼쪽(세로)=홈 골 ↓ + 두 팀 이름
        self.assertIn('class="sg-y"', grid)
        self.assertIn('class="sg-x"', grid)
        self.assertIn('class="sg-corner"', grid)
        self.assertIn('원정 ${ak} 골 <span class="arw">→</span>', grid)
        self.assertIn('<span class="ch">홈 골 ↓</span>', grid)
        self.assertIn('<span><b>${hk}</b></span>', grid)
        # 두 축은 폭을 고정해 5×5 칸이 모바일에서도 같은 폭을 갖는다
        self.assertIn('<colgroup><col class="c0"><col class="c1"><col span="5"></colgroup>', grid)
        self.assertIn("writing-mode:vertical-rl;text-orientation:upright", self.t)
        # 칸 숫자에 % (숫자보다 작은 span)
        self.assertIn('<span class="sgpc">%</span>', grid)
        self.assertIn("b .sgpc{font-size:.78em", self.t)
        # 무승부 대각선 칸에 계단식 경계선
        self.assertIn("(i===j ? ' dg' : '')", grid)
        self.assertIn("td.dg{position:relative;z-index:1;box-shadow:0 0 0 2px var(--sg-bnd)}", self.t)
        # 칸 색은 범례·막대와 같은 변수(--home/--draw/--away)에서 나온다
        self.assertIn('--sg-c:var(--home)', self.t)
        self.assertIn('--sg-c:var(--draw)', self.t)
        self.assertIn('--sg-c:var(--away)', self.t)
        self.assertIn("color-mix(in oklab, var(--sg-c)", self.t)
        # 격자 두 축 설명이 글 설명과 어긋나지 않게(가로/세로)
        self.assertNotIn("홈 골(가로) × 원정 골(세로)", self.t)

    def test_shap_table_and_bar(self):
        for needle in ("function shapBlock", "shap-bar", "나머지 ${SH.rest_n}개 지표 합",
                       "비선형 상호작용(softmax)", "= LightGBM 최종 확률", "기준 확률",
                       "ppTxt", "홈 승 ${pct1(SH.base.h)}% · 무승부 ${pct1(SH.base.d)}% · 원정팀 승 ${pct1(SH.base.a)}%"):
            self.assertIn(needle, self.t)

    def test_shap_rest_toggle_button_and_list(self):
        """'나머지 N개 지표 합'을 누르면 바로 아래 행에 지표 이름 목록이 열리고 다시 누르면 닫힌다."""
        sb = self.t[self.t.index("let shapSeq = 0;"):self.t.index("function ensembleBlock")]
        for needle in ("let shapSeq = 0;", "SH.rest_features", "class=\"shap-rest-btn\"",
                       'aria-expanded="false"', 'aria-controls="${rid}"',
                       'class="sr-arw" aria-hidden="true">▾',
                       'class="shap-rest-row" id="${rid}" hidden',
                       'class="shap-rest-list"', 'class="shap-rest-chip"',
                       "${rest.map(x=>`<span class=\"shap-rest-chip\">${esc(x)}</span>`).join('')}",
                       "${restBtn}</td>", "${restRow}"):
            self.assertIn(needle, sb, needle)
        # 토글 동작: 버튼 클릭 → aria-expanded 반전 + 다음 형제 행 hidden 반전
        for needle in ("closest('.shap-rest-btn')", "const row = tr ? tr.nextElementSibling : null;",
                       "const on = btn.getAttribute('aria-expanded') === 'true';",
                       "btn.setAttribute('aria-expanded', String(!on));",
                       "if(row && row.classList.contains('shap-rest-row')) row.hidden = on;"):
            self.assertIn(needle, self.t, needle)
        # 스타일: 목록 줄바꿈(flex-wrap)으로 390px에서도 가로 넘침 없음, 숨김 행은 표시 안 함
        for needle in (".shap-rest-btn{", ".shap-rest-btn[aria-expanded=\"true\"]",
                       ".shap-rest-row[hidden]{display:none}",
                       ".shap-rest-list{display:flex;flex-wrap:wrap", ".shap-rest-chip{",
                       "overflow-wrap:anywhere"):
            self.assertIn(needle, self.t, needle)
        # 나머지 목록이 없으면(예전 데이터) 일반 텍스트로 안전하게 표시
        self.assertIn(": `나머지 ${SH.rest_n}개 지표 합`;", sb)

    def test_ensemble_formula_and_06_04_terms(self):
        for needle in ("function ensembleBlock",
                       "P<sub>최종</sub> = 0.6 × P<sub>Dixon-Coles</sub>(통계 모델) + 0.4 × P<sub>LightGBM</sub>(AI 모델)",
                       "tok('0.6','통계 비중','ctok')", "tok('0.4','AI 비중','ctok')",
                       "앙상블 계산 — 결과별로 0.6 × 통계 모델 + 0.4 × AI 모델",
                       "ctok ctok-final"):
            self.assertIn(needle, self.t)
        # 앙상블 토큰은 λ 체인의 data-step(0~4)을 넘기지 않는다 — 단계 애니메이션 지연이 늘어나지 않게
        ens = self.t[self.t.index("function ensembleBlock"):self.t.index("function whyBlock")]
        self.assertNotIn("data-step", ens)


class OutcomeLabelUiTest(unittest.TestCase):
    """통계 모델·AI 모델 확률 — 슬래시 나열 대신 홈 승·무승부·원정팀 승 라벨."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_slash_only_model_probabilities_removed(self):
        self.assertNotIn("<b>${pct(m.p_dc.h)}/${pct(m.p_dc.d)}/${pct(m.p_dc.a)}</b>", self.t)
        self.assertNotIn("<b>${pct(m.p_lgbm.h)}/${pct(m.p_lgbm.d)}/${pct(m.p_lgbm.a)}</b>", self.t)
        self.assertNotIn("pct(p.h)}/${pct(p.d)}/${pct(p.a)}", self.t)

    def test_model_prob_labels_on_card(self):
        self.assertIn("const OUT_LBL = {h:'홈 승', d:'무승부', a:'원정팀 승'};", self.t)
        self.assertIn("const pch = (cls, lbl, v) => `<span class=\"pchip ${cls}\">${lbl} <b>${pct(v)}%</b></span>`;", self.t)
        self.assertIn("${pch('h','홈 승',m.p_dc.h)}${pch('d','무승부',m.p_dc.d)}${pch('a','원정팀 승',m.p_dc.a)}", self.t)
        self.assertIn("${pch('h','홈 승',m.p_lgbm.h)}${pch('d','무승부',m.p_lgbm.d)}${pch('a','원정팀 승',m.p_lgbm.a)}", self.t)
        self.assertIn('<div class="mprobs">', self.t)
        self.assertIn(".pchip{display:inline-flex", self.t)

    def test_main_bar_and_market_use_full_labels(self):
        self.assertIn("<span>홈 승 <b>${pct(p.h)}%</b></span><span>무승부 <b>${pct(p.d)}%</b></span><span>원정팀 승 <b>${pct(p.a)}%</b></span>", self.t)
        self.assertIn("<b>홈 승 ${pct(m.market.h)}% · 무승부 ${pct(m.market.d)}% · 원정팀 승 ${pct(m.market.a)}%</b>", self.t)

    def test_why_tables_use_labeled_outcome_headers(self):
        self.assertIn("const OUT_TH = '<th class=\"wout\">홈 승</th><th class=\"dout\">무승부</th><th class=\"aout\">원정팀 승</th>';", self.t)
        self.assertNotIn("<th></th><th>홈</th><th>무</th><th>원정</th>", self.t)
        self.assertIn("<th>지표</th><th class=\"wout\">홈 승</th><th class=\"dout\">무승부</th><th class=\"aout\">원정팀 승</th>", self.t)
        self.assertIn("<th>영역 합계</th><th>0~4골 칸 합</th><th>+ 5골 이상</th><th>= 통계 모델</th>", self.t)

    def test_track_result_row_uses_labels(self):
        self.assertIn("예측 ${esc(pickKo)} — 홈 승 ${pct(p.h)}% · 무승부 ${pct(p.d)}% · 원정팀 승 ${pct(p.a)}%", self.t)


class OutcomeColorTokenTest(unittest.TestCase):
    """홈 승·무승부·원정팀 승 색은 가로바·확률 칩 점·스코어 격자 범례 모두 같은 토큰(--home/--draw/--away) 단색."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_tokens_are_single_source(self):
        self.assertIn("--home:#2f6df6; --draw:#9aa4b8; --away:#f4772e;", self.t)
        # 가로바: 그라데이션 없이 토큰 단색
        self.assertIn(".bar .h{background:var(--home)}", self.t)
        self.assertIn(".bar .d{background:var(--draw)}", self.t)
        self.assertIn(".bar .a{background:var(--away)}", self.t)
        self.assertNotIn("linear-gradient(90deg,#2f6df6", self.t)
        self.assertNotIn("linear-gradient(90deg,#ffa166", self.t)
        # 모델 확률 칩 점
        self.assertIn(".pchip.h:before{background:var(--home)}", self.t)
        self.assertIn(".pchip.d:before{background:var(--draw)}", self.t)
        self.assertIn(".pchip.a:before{background:var(--away)}", self.t)
        # 스코어 격자 범례: 희석 없이 토큰 단색
        sq = self.t[self.t.index(".sq{display:inline-block"):self.t.index(".sg-tau{")]
        self.assertIn("background:var(--sg-c)}", sq)
        self.assertNotIn("color-mix", sq)
        self.assertIn(".sq.h{--sg-c:var(--home)}", self.t)
        self.assertIn(".sq.d{--sg-c:var(--draw)}", self.t)
        self.assertIn(".sq.a{--sg-c:var(--away)}", self.t)


class TermTipCoverageTest(unittest.TestCase):
    """핵심 용어 풀이 + 본문 탭/클릭 팝오버(모바일 필수)."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_glossary_has_core_terms(self):
        for dt in ("<dt>Elo</dt>", "<dt>xG / xGA</dt>", "<dt>Dixon-Coles</dt>", "<dt>LightGBM</dt>",
                   "<dt>기여도 (TreeSHAP)</dt>", "<dt>ρ (저득점 보정)</dt>", "<dt>포아송 분포 (Poisson)</dt>",
                   "<dt>스코어 격자</dt>", "<dt>softmax</dt>", "<dt>%p (퍼센트 포인트)</dt>",
                   "<dt>Log-loss / Brier</dt>", "<dt>앙상블</dt>"):
            self.assertIn(dt, self.t)
        self.assertIn("팀 전력 지수", self.t)
        self.assertIn("기대득점(xG)", self.t)

    def test_body_term_chips_are_buttons_not_hover_title(self):
        for term in ("xG", "Elo", "Dixon-Coles", "LightGBM", "기여도(TreeSHAP)", "ρ (저득점 보정)",
                     "포아송 분포", "softmax", "%p (퍼센트 포인트)", "Log-loss"):
            self.assertIn(f'data-term="{term}"', self.t, term)
        self.assertNotIn('title="xG', self.t)
        self.assertNotIn('title="기여도', self.t)
        self.assertNotIn('title="ρ', self.t)

    def test_note_has_logloss_popover(self):
        note = model_note()
        self.assertIn("data-term='Log-loss'", note)
        self.assertIn("class='term-tip'", note)
        self.assertIn("Log-loss 눈금", note)      # 기존 문구 유지

    def test_click_tap_popover_mechanism(self):
        """hover 전용이 아니라 click(탭)으로 열고 닫고, 바깥 탭·Esc로 닫힌다."""
        for needle in ("document.addEventListener('click'", "closest('.term-tip')",
                       "tipPop.hidden = false", "tipPop.hidden = true", "aria-expanded",
                       "Escape", "calc(100vw - 20px)"):
            self.assertIn(needle, self.t)
        # 버튼은 type="button" 으로 폼·details 토글과 분리
        self.assertIn('class="term-tip" aria-expanded="false"', self.t)


class RenderProcessPayloadTest(unittest.TestCase):
    """렌더된 index.html 에 격자·SHAP 데이터와 새 UI가 그대로 들어간다."""

    def _payload(self):
        return {
            "gameweek": {"name": "17라운드"}, "season": "2026-27",
            "teams": {"H": {"name": "H", "ko": "홈팀"}, "A": {"name": "A", "ko": "원정팀"}},
            "matches": [{
                "id": 1, "kst": "12.19 (토) 21:00", "home": "H", "away": "A",
                "p": {"h": 0.44, "d": 0.27, "a": 0.29},
                "p_dc": {"h": 0.47, "d": 0.25, "a": 0.28},
                "p_lgbm": {"h": 0.40, "d": 0.30, "a": 0.30},
                "lambda": {"h": 1.5, "a": 1.0}, "scores": [{"s": "1-1", "p": 0.12}],
                "market": {"h": 0.45, "d": 0.27, "a": 0.28},
                "explain": {
                    "summary": "요약", "score": {}, "risks": [],
                    "lam": {"base": {"h": 1.3, "a": 1.1}, "att": {"h": 1.1, "a": 1.0},
                            "dfn": {"h": 1.0, "a": 0.95}, "adj": {"h": 1.0, "a": 1.0},
                            "raw": {"h": 1.4, "a": 1.0}, "final": {"h": 1.5, "a": 1.0},
                            "params": {"gamma": 0.2, "rho": -0.05, "dbar": 0.1, "teams": 20}},
                    "models": {"dc": {"h": 0.47, "d": 0.25, "a": 0.28},
                               "lgbm": {"h": 0.40, "d": 0.30, "a": 0.30},
                               "blend": {"h": 0.44, "d": 0.27, "a": 0.29}, "note": "설명"},
                    "market": {"available": False, "note": "배당 없음"},
                    "dc_grid": {"n": 5, "cells": [[0.08] * 5 for _ in range(5)],
                                "sums": {"h": 0.46, "d": 0.24, "a": 0.27},
                                "tail": {"h": 0.01, "d": 0.01, "a": 0.01},
                                "total": {"h": 0.47, "d": 0.25, "a": 0.28},
                                "rho": -0.05, "lambda": {"h": 1.5, "a": 1.0},
                                "tau_cells": [[0, 0], [0, 1], [1, 0], [1, 1]]},
                    "shap": {"base": {"h": 0.436, "d": 0.265, "a": 0.299},
                             "final": {"h": 0.40, "d": 0.30, "a": 0.30},
                             "items": [{"k": "elo_diff", "label": "Elo 격차",
                                        "e": {"h": 0.045, "d": -0.013, "a": -0.033}}],
                             "rest": {"h": -0.02, "d": 0.02, "a": 0.0},
                             "rest_n": 31, "rest_features": ["홈 Elo", "원정 Elo"],
                             "interaction": {"h": -0.06, "d": 0.028, "a": 0.034},
                             "n_features": 32},
                },
            }],
        }

    def test_render_embeds_process_json_and_ui(self):
        html = build_site.render(self._payload())
        m = re.search(r'<script id="payload" type="application/json">(.*?)</script>', html, re.S)
        data = json.loads(m.group(1))
        ex = data["matches"][0]["explain"]
        self.assertEqual(ex["dc_grid"]["n"], 5)
        self.assertEqual(ex["dc_grid"]["tau_cells"], [[0, 0], [0, 1], [1, 0], [1, 1]])
        self.assertEqual(ex["shap"]["items"][0]["label"], "Elo 격차")
        self.assertEqual(ex["shap"]["rest_n"], 31)
        self.assertEqual(ex["shap"]["rest_features"], ["홈 Elo", "원정 Elo"])
        for needle in ("dcGridBlock", "shapBlock", "ensembleBlock", "P<sub>최종</sub> = 0.6 ×"):
            self.assertIn(needle, html)

    def test_three_league_payload_uses_same_template(self):
        """세 리그 탭 모두 같은 템플릿·JS를 쓴다(리그별 분기 없음)."""
        pls = {}
        for code, ko in (("eng.1", "EPL"), ("esp.1", "라리가"), ("ita.1", "세리에 A")):
            p = self._payload()
            p["league"] = {"code": code, "ko": ko}
            pls[code] = p
        html = build_site.render_multi(pls)
        data = json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>', html, re.S).group(1))
        for code in ("eng.1", "esp.1", "ita.1"):
            self.assertIn("dc_grid", data["leagues"][code]["matches"][0]["explain"])
            self.assertIn("shap", data["leagues"][code]["matches"][0]["explain"])
        self.assertEqual(html.count("function dcGridBlock"), 1)
        self.assertEqual(html.count("function shapBlock"), 1)


class ScriptSyntaxTest(unittest.TestCase):
    """템플릿의 메인 JS가 문법 오류 없이 파싱되는지(quickjs 있으면)."""

    def test_main_script_parses(self):
        try:
            import quickjs
        except ImportError:
            self.skipTest("quickjs 없음")
        js = _extract_main_script(build_site.TEMPLATE)
        self.assertGreater(len(js), 1000)
        # 함수 식으로 감싸 실행하지 않고 파싱만 한다.
        ctx = quickjs.Context()
        try:
            fn = ctx.eval("(function(){\n" + js + "\n})")
        except quickjs.JSException as e:      # pragma: no cover
            self.fail(f"템플릿 JS 문법 오류: {e}")
        self.assertTrue(callable(fn) or fn is not None)


if __name__ == "__main__":
    unittest.main()
