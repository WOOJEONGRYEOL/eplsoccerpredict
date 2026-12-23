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
        self.assertIn("우리가 직접 돌리는 자체 예측 모델", self.t)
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

    def test_form_badges_pinned_to_right(self):
        """팀 이름 길이와 무관하게 최근 5경기 승·무·패 뱃지는 카드 오른쪽 끝에 붙는다."""
        t = build_site.TEMPLATE
        # 이름 영역은 남는 폭을 차지하며 줄어들고(null 허용), 뱃지 묶음은 오른쪽으로 밀린다.
        self.assertIn(".panel h4 .th{flex:1 1 auto;min-width:0", t)
        self.assertIn(".form{display:inline-flex;gap:3px;margin-left:auto;flex:0 0 auto", t)
        # 마크업도 이름을 한 덩어리(.th)로 감싸 뱃지 앞에서 끊어 준다.
        self.assertIn('<span class="th">${esc(t.ko)}<span class="en">${esc(t.name)}</span></span>${formPills(t.form)}', t)

    def test_glossary_has_chance_and_ensemble(self):
        self.assertIn("<dt>출전 가능 %</dt>", self.t)
        self.assertIn("<dt>앙상블</dt>", self.t)

    def test_no_jargon_walk_forward(self):
        """전문 용어 '워크포워드'는 화면 문구에서 '실전형 테스트' 같은 쉬운 말로 바꿨다."""
        self.assertNotIn("워크포워드", self.t)
        self.assertIn("실전형 테스트", self.t)


class TermTipTest(unittest.TestCase):
    """용어 설명 — title 호버 대신 탭·클릭·키보드로 여는 팝오버(모바일 대응)."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_terms_are_tap_buttons(self):
        for term in ("Elo", "최근 5경기 xG", "결손 전력", "최빈 스코어", "기대득점(λ)",
                     "Dixon-Coles", "LightGBM", "시장 배당"):
            self.assertIn(f'data-term="{term}"', self.t)
        self.assertIn('class="term-tip"', self.t)

    def test_tips_use_data_tip_not_hover_only_title(self):
        self.assertIn('data-tip="상대 전력 점수', self.t)
        self.assertNotIn('title="상대 전력 점수', self.t)
        self.assertNotIn('title="부상·출전 불가', self.t)
        self.assertNotIn('title="Dixon-Coles —', self.t)

    def test_popover_script_and_style(self):
        self.assertIn("term-pop", self.t)
        self.assertIn("term-tip", self.t)
        self.assertIn("aria-expanded", self.t)
        self.assertIn("closest('.term-tip')", self.t)
        self.assertIn("Escape", self.t)

    def test_glossary_card_still_there(self):
        self.assertIn('details class="gloss"', self.t)


class SelfImplementationTest(unittest.TestCase):
    """상단 문구 — 외부 예측 사이트에서 값을 가져오는 것이 아니라 자체 구현·학습이라는 점."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_top_box_says_self_implemented(self):
        self.assertIn("외부 예측 사이트에서 결과값을 가져온 게 아닙니다", self.t)
        self.assertIn("논문 공식과 오픈소스 알고리즘을 코드로 직접 구현", self.t)
        self.assertIn("매번 새로 계산", self.t)
        self.assertIn('class="n-train"', self.t)   # 실제 학습 경기 수로 채움

    def test_howto_lead_says_not_prediction_site(self):
        self.assertIn("예측값은 <b>외부 예측 사이트에서 가져온 값이 아닙니다</b>", self.t)

    def test_reference_links_marked_as_not_prediction_sites(self):
        self.assertIn("예측값을 가져오는 사이트가 아니라 참고 논문·라이브러리 공식 문서", self.t)
        self.assertIn("원본 데이터 출처", self.t)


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

    def test_backtest_table_is_readable(self):
        """숫자를 모르는 사람도 읽을 수 있게 — 열 제목·기준선 설명·적중률을 함께 적는다."""
        note = model_note()
        self.assertIn("모델 / 비교 대상", note)
        self.assertIn("낮을수록 정확", note)
        self.assertIn("실제 적중률", note)
        self.assertIn("사후에 몰래 보지 않고", note)
        self.assertIn("동전 던지기", note)
        self.assertIn("1.099", note)
        self.assertNotIn("워크포워드", note)
        for acc in ("52.3%", "53.2%", "53.7%", "55.3%"):
            self.assertIn(acc, note)

    def test_backtest_numbers_match_report(self):
        """/workspace/epl-model/backtest_report.md — 6시즌 2,040경기 수치 그대로."""
        note = model_note()
        for v in ("0.9913", "0.9943", "0.9836", "0.9616", "1.0986"):
            self.assertIn(v, note)

    def test_logloss_scale_is_explained(self):
        """점수가 얼마나 낮아야 정확한지 — 4단계 눈금으로 기준선을 보여 준다."""
        note = model_note()
        self.assertIn("Log-loss 눈금", note)
        self.assertIn("꼴찌 기준", note)
        self.assertIn("현실 최고치", note)
        self.assertIn("이론상", note)
        for v in ("1.10", "0.98", "0.96", "0.00"):
            self.assertIn(f'<span class="v">{v}</span>', note)


class LiveScaleTest(unittest.TestCase):
    """하단 Live 누적 적중도도 같은 Log-loss 눈금을 짧게 붙인다."""

    def test_track_has_logloss_scale_line(self):
        t = build_site.TEMPLATE
        self.assertIn("metric-scale", t)
        self.assertIn("찍기 1.10", t)
        self.assertIn("현실 최고치 0.96", t)
        self.assertIn("시장 마감 배당(현실 최고치)", t)
        # 템플릿 문자열이 그대로 화면에 새지 않도록(연결 연산자가 문자로 찍히는 일 방지)
        self.assertNotIn("' + '", t)


class WhyAnimationTest(unittest.TestCase):
    """판단 근거 — 계산 과정 수식이 단계별로 출현하는 애니메이션."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_calc_chain_is_one_line_builder(self):
        """리그 평균 → ×공격 → ×상대 수비 → ×보정 → =최종 λ 토큰 체인."""
        self.assertIn("function calcChain", self.t)
        self.assertIn("label:'리그 평균'", self.t)
        self.assertIn("label:'공격', mult:true", self.t)
        self.assertIn("label:'상대 수비', mult:true", self.t)
        self.assertIn("label:'보정', mult:true", self.t)
        self.assertIn("label:'최종 λ', fin:true", self.t)

    def test_tokens_carry_step_and_final_is_highlighted(self):
        self.assertIn('class="cop" data-step="${i}"', self.t)
        self.assertIn('data-step="${i}"><b>${it.v.toFixed(2)}</b>', self.t)
        self.assertIn("ctok ctok-final", self.t)
        self.assertIn(".ctok-final{background:var(--accent)", self.t)

    def test_home_and_away_rows_in_calc_block(self):
        self.assertIn("function calcBlock", self.t)
        self.assertIn("${calcChain('h', h.ko, L)}", self.t)
        self.assertIn("${calcChain('a', a.ko, L)}", self.t)
        self.assertIn("↻ 계산 과정 다시 보기", self.t)
        self.assertIn("${calcBlock(h, a, L)}", self.t)

    def test_why_blocks_are_staged_in_order(self):
        """1~4번 블록이 data-stage 순서대로 감싸져 있다."""
        for n in range(6):
            self.assertIn(f'data-stage="{n}"', self.t)
        self.assertIn('<section class="why-stage" data-stage="2">', self.t)
        self.assertIn('<div class="why-h">4. 변수·리스크</div>', self.t)

    def test_timing_gaps_and_toggle_replay(self):
        self.assertIn("const TOK_MS = 165", self.t)
        self.assertIn("const STAGE_MS = 120", self.t)
        self.assertIn("addEventListener('toggle'", self.t)
        self.assertIn("function playWhy(det)", self.t)
        self.assertIn("closest('.calc-replay')", self.t)
        self.assertIn("classList.remove('play')", self.t)

    def test_animation_only_when_playing(self):
        """JS가 .play를 붙였을 때만 재생 — 없으면 전부 즉시 표시."""
        for rule in ("@keyframes ctokIn", "@keyframes copIn", "@keyframes ctokRing",
                     "@keyframes stageIn", "details.why.play .ctok{",
                     "details.why.play .why-stage{"):
            self.assertIn(rule, self.t)
        self.assertIn("translateY(8px) scale(.9)", self.t)   # 살짝 떠오르며
        self.assertIn("scale(1.08)", self.t)                 # 강조 펄스

    def test_reduced_motion_shows_everything_at_once(self):
        self.assertIn("@media (prefers-reduced-motion: reduce)", self.t)
        self.assertIn("animation:none!important", self.t)
        self.assertIn("reduceMQ.matches", self.t)

    def test_replay_button_hidden_for_reduced_motion(self):
        self.assertIn(".calc-replay{display:none}", self.t)


class LayoutOrderTest(unittest.TestCase):
    """페이지 순서 — 헤더 → 경기 카드 → 용어 풀이 → 누적 적중도 → 모델 설명 → 푸터.

    모델 설명·공식·Log-loss 성적표 박스는 접어 둔 참고 자료라, 페이지를 열자마자
    경기 카드가 먼저 보이도록 누적 적중도 아래·푸터 바로 위에 둔다.
    """

    def setUp(self):
        self.t = build_site.TEMPLATE

    def _idx(self, needle):
        self.assertIn(needle, self.t)
        return self.t.index(needle)

    def test_match_list_comes_before_model_note(self):
        self.assertLess(self._idx('<main id="list"></main>'),
                        self._idx('<div class="note" id="models">'))

    def test_full_page_order(self):
        order = [
            '<header class="top">',
            '<div class="strip" id="strip"></div>',
            '<main id="list"></main>',
            '<details class="gloss" id="gloss">',
            '<section id="track"></section>',
            '<div class="note" id="models">',
            '<footer id="foot"></footer>',
        ]
        positions = [self._idx(s) for s in order]
        self.assertEqual(positions, sorted(positions), "페이지 블록 순서가 어긋났다")

    def test_note_box_keeps_its_contents(self):
        """옮긴 박스에 모델 설명·공식·성적표가 그대로 들어 있다."""
        start = self._idx('<div class="note" id="models">')
        end = self._idx('<footer id="foot"></footer>')
        note = self.t[start:end]
        self.assertIn("우리가 직접 돌리는 자체 예측 모델", note)
        self.assertIn("모델 원리·공식 &amp; 출처", note)
        self.assertIn('<div id="note" class="notebody"></div>', note)


class SiteTitleTest(unittest.TestCase):
    """사이트 이름 — 탭 제목·링크 미리보기(og/twitter)·상단 h1 모두 '유럽 4대 리그 · UEFA 승부 예측'."""

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_html_title(self):
        self.assertIn("<title>유럽 4대 리그 · UEFA 승부 예측</title>", self.t)

    def test_open_graph_and_twitter(self):
        self.assertIn('<meta property="og:title" content="유럽 4대 리그 · UEFA 승부 예측">', self.t)
        self.assertIn('<meta property="og:site_name" content="유럽 4대 리그 · UEFA 승부 예측">', self.t)
        self.assertIn('<meta property="og:url" content="https://woojeongryeol.github.io/eplsoccerpredict/">', self.t)
        self.assertIn('<meta property="og:type" content="website">', self.t)
        self.assertIn('<meta name="twitter:card" content="summary">', self.t)
        self.assertIn('<meta name="twitter:title" content="유럽 4대 리그 · UEFA 승부 예측">', self.t)

    def test_share_descriptions_name_four_leagues(self):
        for tag in ('<meta name="description" content="',
                    '<meta property="og:description" content="',
                    '<meta name="twitter:description" content="'):
            start = self.t.index(tag)
            desc = self.t[start:self.t.index('">', start)]
            for league in ("EPL", "라리가", "세리에 A", "분데스리가", "챔피언스리그", "유로파리그"):
                self.assertIn(league, desc)
            self.assertIn("유럽 4대", desc)
            self.assertNotIn("유럽 3대", desc)
            self.assertNotIn("__", desc)   # 템플릿 자리표시자가 새지 않는다

    def test_h1_matches_title(self):
        self.assertIn('<h1><span class="ball">⚽</span>유럽 4대 리그 · UEFA 승부 예측</h1>', self.t)

    def test_old_name_gone(self):
        self.assertNotIn("축구 승부예측", self.t)
        self.assertNotIn("유럽 3대", self.t)
        self.assertNotIn("__TITLE_ROUND__", self.t)

    def test_runtime_title_keeps_round(self):
        """탭 제목은 새 이름에 라운드·시즌을 붙여 JS가 갱신한다."""
        self.assertIn("document.title = '유럽 4대 리그 · UEFA 승부 예측 · '", self.t)


class ModelProbAlignTest(unittest.TestCase):
    """모델별 확률 — Dixon-Coles 행과 LightGBM 행의 홈 승·무승부·원정팀 승 시작선을 맞춘다.

    카드는 JS가 그리므로(generateCards) 마크업은 템플릿 문자열로, 정렬은 CSS 계약으로 검사한다.
    두 행을 한 그리드에 묶어 라벨 열·확률 3열을 공유하면 모델 이름 길이와 무관하게
    칩의 시작 X 좌표가 위아래로 같아진다.
    """

    def setUp(self):
        self.t = build_site.TEMPLATE

    def test_rows_share_one_grid(self):
        t = self.t
        # 두 행이 같은 열을 쓰도록 .mprobs 가 그리드이고, 행(.mprow)은 그리드에 흡수된다.
        self.assertIn(".mprobs{display:grid;grid-template-columns:max-content repeat(3,max-content);\n"
                      "  justify-content:start;align-items:center;gap:4px 5px;margin-top:9px}", t)
        self.assertIn(".mprow{display:contents}", t)
        # 양 끝으로 벌리지 않고(space-between 금지) 라벨 열 바로 뒤에서 칩이 시작한다.
        self.assertNotIn(".mprobs{display:flex;flex-direction:column", t)

    def test_mobile_label_owns_a_row(self):
        """390px: 라벨은 한 줄을 다 쓰고 확률 3개가 다음 줄에 나란히 — 두 행 구조가 같다."""
        t = self.t
        self.assertIn("@media (max-width:560px){\n"
                      "  /* 좁은 화면: 라벨이 한 줄을 다 쓰고 확률 3개가 다음 줄에 나란히 — 두 행이 같은 구조로 접힌다. */\n"
                      "  .mprobs{grid-template-columns:repeat(3,max-content);gap:5px 5px}\n"
                      "  .mprobs .mplabel{grid-column:1/-1}", t)

    def test_both_rows_have_same_cell_order(self):
        """두 행 모두 [라벨] + [홈 승, 무승부, 원정팀 승] 순서 — 열이 어긋날 수 없다."""
        rows = [ln for ln in self.t.splitlines() if '<div class="mprow">' in ln]
        self.assertEqual(len(rows), 2, "카드에는 모델 행이 둘(Dixon-Coles·LightGBM)이다")
        for ln, model in zip((r.strip() for r in rows), ("Dixon-Coles", "LightGBM")):
            self.assertIn(f'data-term="{model}"', ln)
            self.assertTrue(ln.startswith('<div class="mprow"><span class="mplabel">'))
            i_h = ln.index("${pch('h','홈 승'")
            i_d = ln.index("${pch('d','무승부'")
            i_a = ln.index("${pch('a','원정팀 승'")
            self.assertTrue(i_h < i_d < i_a, f"{model} 행의 칩 순서가 홈·무·원정 순서가 아니다")


class RenderTest(unittest.TestCase):
    def test_render_keeps_explanations(self):
        html = build_site.render({"gameweek": {"name": "Gameweek 16"}, "season": "2026-27",
                                  "teams": {}, "matches": []})
        self.assertIn("베팅 사이트가 아닙니다", html)
        self.assertIn("Dixon-Coles", html)
        self.assertIn("<title>유럽 4대 리그 · UEFA 승부 예측</title>", html)
        self.assertIn('<meta property="og:title" content="유럽 4대 리그 · UEFA 승부 예측">', html)
        self.assertIn("Gameweek 16", html)
        self.assertIn("2026-27", html)
        self.assertIn("판단 근거 단계별 출현 애니메이션", html)
        # 경기 카드가 모델 설명 박스보다 먼저 온다(첫 화면에 카드가 바로 보이게)
        self.assertLess(html.index('<main id="list"></main>'),
                        html.index('<div class="note" id="models">'))


class EmptyScheduleNoticeTest(unittest.TestCase):
    """경기가 0경기인 리그 — 12일 자동 수집 창 안내와 분데스리가 겨울 휴식기 안내."""

    def test_common_window_sentence_everywhere(self):
        self.assertEqual(build_site.AUTO_WINDOW_NOTE,
                         "앞으로 12일 내에 열리는 경기만 자동으로 불러옵니다.")
        # JS 폴백에도 같은 문구가 있다(empty_html 없는 예전 페이로드 대비).
        self.assertIn("앞으로 12일 내에 열리는 경기만 자동으로 불러옵니다.", build_site.TEMPLATE)

    def test_bundesliga_winter_break_notice(self):
        h = build_site.empty_state_html("ger.1", "2026-27", "15라운드")
        self.assertIn("2026-27 겨울 휴식기", h)
        self.assertIn("15라운드", h)
        self.assertIn("2027년 1월 8일(금)", h)
        self.assertIn("12월 27일경", h)
        self.assertIn("앞으로 12일 내에 열리는 경기만 자동으로 불러옵니다.", h)
        self.assertIn('class="breakbox"', h)
        self.assertIn('class="bt-auto"', h)

    def test_winter_break_note_is_season_and_league_bound(self):
        # 다른 리그·다른 시즌에는 분데스리가 전용 문구가 붙지 않는다(공통 12일 안내만).
        other = build_site.empty_state_html("eng.1", "2026-27", "18라운드")
        next_season = build_site.empty_state_html("ger.1", "2027-28", "15라운드")
        for h in (other, next_season):
            self.assertIn("앞으로 12일 내에 열리는 경기만 자동으로 불러옵니다.", h)
            self.assertNotIn("겨울 휴식기", h)
        self.assertIn("다음 라운드 일정 대기 중", other)

    def test_empty_subtitle_hides_zero_matches(self):
        self.assertNotIn("0경기", build_site.empty_subtitle("ger.1", "2026-27", "15라운드"))
        self.assertIn("겨울 휴식기", build_site.empty_subtitle("ger.1", "2026-27", "15라운드"))
        self.assertIn("다음 라운드 대기", build_site.empty_subtitle("eng.1", "2026-27", "18라운드"))

    def test_card_names_wrap_two_lines_without_overlap(self):
        t = build_site.TEMPLATE
        self.assertIn(".teams{display:grid;grid-template-columns:minmax(0,1fr) 44px minmax(0,1fr)", t)
        self.assertIn(".team .tn{display:block;flex:1 1 auto;min-width:0}", t)
        self.assertIn("-webkit-line-clamp:2", t)
        self.assertIn("overflow-wrap:break-word;word-break:keep-all", t)
        self.assertIn('<span class="tn"><span class="nm">${esc(h.ko)}</span><span class="en">${esc(h.name)}</span></span>', t)
        self.assertIn('<span class="tn"><span class="nm">${esc(a.ko)}</span><span class="en">${esc(a.name)}</span></span>', t)


if __name__ == "__main__":
    unittest.main()
