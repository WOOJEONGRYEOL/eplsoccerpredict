"""분데스리가(ger.1) 확장 + 경기별 채점 내역 UI(순서·날짜별 아코디언) 단위 테스트.

    python3 -m unittest tests.test_bundesliga -v

네트워크는 타지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import unittest

from pipeline import build_site as B
from pipeline import config as C
from pipeline import injuries as INJ
from pipeline import run as R

DATA = C.DATA

# ESPN ger.1 scoreboard / teams 응답의 team.displayName 실측값 27개
# (2021-22 ~ 2026-27 D1.csv 에 나온 27개 팀 전체를 ESPN 에서 확인한 이름).
ESPN_GER_NAMES = {
    "1. FC Heidenheim 1846": "Heidenheim", "1. FC Union Berlin": "Union Berlin",
    "Arminia Bielefeld": "Bielefeld", "Bayer Leverkusen": "Leverkusen",
    "Bayern Munich": "Bayern Munich", "Borussia Dortmund": "Dortmund",
    "Borussia Mönchengladbach": "M'gladbach", "Eintracht Frankfurt": "Ein Frankfurt",
    "FC Augsburg": "Augsburg", "FC Cologne": "FC Koln", "Hamburg SV": "Hamburg",
    "Hertha Berlin": "Hertha", "Holstein Kiel": "Holstein Kiel", "Mainz": "Mainz",
    "RB Leipzig": "RB Leipzig", "SC Freiburg": "Freiburg", "SC Paderborn 07": "Paderborn",
    "SV Darmstadt 98": "Darmstadt", "SV Elversberg": "Elversberg", "Schalke 04": "Schalke 04",
    "SpVgg Greuther Fürth": "Greuther Furth", "St. Pauli": "St Pauli",
    "TSG Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart", "VfL Bochum": "Bochum",
    "VfL Wolfsburg": "Wolfsburg", "Werder Bremen": "Werder Bremen",
}

# SportsGambler https://www.sportsgambler.com/injuries/football/germany-bundesliga/
# HTML 의 <h3 class="injuries-title"> 실측값 18개(2026-27 시즌).
SG_GER_TEAMS = {
    "Augsburg": "Augsburg", "B. M'gladbach": "M'gladbach", "Bayern Munich": "Bayern Munich",
    "Dortmund": "Dortmund", "Elversberg": "Elversberg", "FC Koln": "FC Koln",
    "Frankfurt": "Ein Frankfurt", "Freiburg": "Freiburg", "Hamburger SV": "Hamburg",
    "Hoffenheim": "Hoffenheim", "Leverkusen": "Leverkusen", "Mainz 05": "Mainz",
    "Paderborn": "Paderborn", "RB Leipzig": "RB Leipzig", "Schalke 04": "Schalke 04",
    "Stuttgart": "Stuttgart", "Union Berlin": "Union Berlin", "Werder Bremen": "Werder Bremen",
}

CURRENT_18 = set(SG_GER_TEAMS.values())


class BundesligaConfigTest(unittest.TestCase):
    def test_league_registered_as_fourth_tab(self):
        self.assertIn("ger.1", C.LEAGUES)
        self.assertEqual(C.LEAGUE_ORDER[:4], ["eng.1", "esp.1", "ita.1", "ger.1"])
        self.assertEqual(C.LEAGUE_ORDER[4:], ["uefa.champions", "uefa.europa"])
        m = C.LEAGUES["ger.1"]
        self.assertEqual(m["code"], "ger.1")
        self.assertEqual(m["ko"], "분데스리가")
        self.assertEqual(m["full_ko"], "독일 분데스리가")
        self.assertEqual(m["fd"], "D1")
        self.assertEqual(m["country"], "GER")
        self.assertEqual(m["history"], "history_ger.csv")
        self.assertEqual(m["elo"], "elo_ger.csv")
        self.assertEqual(m["latest"], "latest_ger1.json")
        self.assertEqual(m["backtest"], "backtest_ger1.json")
        self.assertEqual(m["inj_source"], "SportsGambler")
        self.assertEqual(m["fd_url"], "https://www.football-data.co.uk/germanym.php")
        self.assertEqual(m["espn_url"], "https://www.espn.com/soccer/league/_/name/ger.1")
        self.assertEqual(m["sg_url"],
                         "https://www.sportsgambler.com/injuries/football/germany-bundesliga/")
        self.assertEqual(m["sg_slug"], "germany-bundesliga")

    def test_espn_mapping_covers_every_verified_espn_name(self):
        mp = C.LEAGUES["ger.1"]["espn2fd"]
        for espn, fd in ESPN_GER_NAMES.items():
            self.assertEqual(mp.get(espn), fd, f"ESPN 표기 매핑 누락/불일치: {espn}")
        # 역방향: 매핑 결과는 모두 Football-Data 표기여야 한다.
        self.assertEqual(set(mp.values()), set(ESPN_GER_NAMES.values()))

    def test_sportsgambler_mapping_covers_all_18_current_teams(self):
        mp = C.LEAGUES["ger.1"]["sg2fd"]
        self.assertEqual(mp, SG_GER_TEAMS)
        self.assertEqual(set(mp.values()), CURRENT_18)

    def test_current_season_espn_names_map_into_current_18(self):
        mp = C.LEAGUES["ger.1"]["espn2fd"]
        current_espn = {
            "1. FC Union Berlin", "Bayer Leverkusen", "Bayern Munich", "Borussia Dortmund",
            "Borussia Mönchengladbach", "Eintracht Frankfurt", "FC Augsburg", "FC Cologne",
            "Hamburg SV", "Mainz", "RB Leipzig", "SC Freiburg", "SC Paderborn 07",
            "SV Elversberg", "Schalke 04", "TSG Hoffenheim", "VfB Stuttgart", "Werder Bremen",
        }
        self.assertEqual(len(current_espn), 18)
        mapped = {mp.get(n) for n in current_espn}
        self.assertNotIn(None, mapped)
        self.assertEqual(mapped, CURRENT_18)

    def test_korean_names_exist_for_all_fd_teams(self):
        all_fd = set(ESPN_GER_NAMES.values())
        for team in all_fd:
            ko = C.KO_NAME.get(team)
            self.assertTrue(ko, f"한글 팀명 누락: {team}")
            self.assertRegex(ko, r"[가-힣]")
            self.assertNotEqual(ko, team)

    def test_history_team_names_match_mappings(self):
        """D1.csv 6시즌 팀명(history_ger.csv)이 ESPN·SG 매핑과 빠짐없이 맞는다."""
        import pandas as pd
        path = os.path.join(DATA, "history_ger.csv")
        if not os.path.exists(path):
            self.skipTest("history_ger.csv 없음")
        h = pd.read_csv(path)
        teams = set(h["home"]) | set(h["away"])
        self.assertEqual(teams, set(ESPN_GER_NAMES.values()))
        cur = set(h[h["season"] == h["season"].max()]["home"]) | \
            set(h[h["season"] == h["season"].max()]["away"])
        self.assertEqual(cur, CURRENT_18)
        self.assertEqual(len(cur), 18)


class BundesligaDataTest(unittest.TestCase):
    def test_history_has_six_seasons_with_real_xg_only_latest(self):
        import pandas as pd
        path = os.path.join(DATA, "history_ger.csv")
        if not os.path.exists(path):
            self.skipTest("history_ger.csv 없음")
        h = pd.read_csv(path)
        self.assertEqual(sorted(h["season"].unique()),
                         ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"])
        for s in ("2021-22", "2022-23", "2023-24", "2024-25", "2025-26"):
            self.assertEqual(len(h[h["season"] == s]), 306, s)
        # 엘로·추정 xG 가 빠진 경기가 없다(2024-25 통계 누락 1건만 예외).
        self.assertEqual(int(h["elo_h"].isna().sum()), 0)
        self.assertLessEqual(int(h["xg_h"].isna().sum()), 1)

    def test_backtest_json(self):
        path = os.path.join(DATA, "backtest_ger1.json")
        if not os.path.exists(path):
            self.skipTest("backtest_ger1.json 없음")
        with open(path, encoding="utf-8") as f:
            bt = json.load(f)
        self.assertEqual(bt["league"], "ger.1")
        self.assertGreater(bt["n"], 1000)
        for k in ("log_loss", "accuracy", "dc_log_loss", "lgbm_log_loss",
                  "market_log_loss", "market_accuracy"):
            self.assertIsInstance(bt[k], (int, float))
        self.assertLess(bt["log_loss"], 1.0986)

    def test_model_note_footer_howto_are_bundesliga_specific(self):
        bt = {"n": 1341, "log_loss": 0.9951, "accuracy": 0.5168, "dc_log_loss": 1.013,
              "dc_accuracy": 0.516, "lgbm_log_loss": 1.0053, "lgbm_accuracy": 0.5056,
              "market_log_loss": 0.9726, "market_accuracy": 0.5354}
        note = R.model_note("ger.1", bt)
        self.assertIn("분데스리가", note)
        self.assertIn("0.9951", note)
        self.assertIn(">0.995<", note)          # 0.9951 을 1.00 으로 반올림해 보여 주지 않는다
        self.assertNotIn(">1.00<", note)
        self.assertNotIn("라리가·세리에 A", note)
        f = R.footer_html("ger.1")
        self.assertIn("germanym.php", f)
        self.assertIn("germany-bundesliga", f)
        self.assertIn("ESPN 분데스리가", f)
        ht = R.howto_for("ger.1")
        self.assertIn("soccer/league/_/name/ger.1", ht["src"])
        self.assertIn("0.9951", ht["ens"])

    def test_render_multi_puts_bundesliga_fourth(self):
        def payload(code, ko):
            return {"league": {"code": code, "ko": ko}, "season": "2026-27",
                    "gameweek": {"name": "14라운드", "id": 14}, "subtitle": f"{ko} 테스트",
                    "updated_kst": "2026-12-19 22:30", "tags": [], "note": "", "footer": "",
                    "teams": {}, "matches": [], "track": None, "counts": {"train": 10}}
        html = B.render_multi({"ger.1": payload("ger.1", "분데스리가"),
                               "eng.1": payload("eng.1", "EPL"),
                               "ita.1": payload("ita.1", "세리에 A"),
                               "esp.1": payload("esp.1", "라리가")})
        data = json.loads(re.search(
            r'<script id="payload" type="application/json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(data["order"], ["eng.1", "esp.1", "ita.1", "ger.1"])
        self.assertEqual(data["leagues"]["ger.1"]["league"]["ko"], "분데스리가")
        self.assertIn("유럽 4대 리그 · UEFA 승부 예측", html)


def _js_funcs(template: str) -> str:
    """채점 내역 JS(헬퍼 + resRow + resDateLabel + resDateGroups)를 템플릿에서 꺼낸다."""
    start = template.index("const koName = n =>")
    end = template.index("function trackBlock(T){")
    return template[start:end]


class ResultHistoryUiTest(unittest.TestCase):
    """경기별 채점 내역 — (1) 매치업·라운드·시각 → (2) 예측 → (3) 실제 결과 순서,
    그리고 날짜별 <details> 아코디언(최근 날짜 1개만 open)."""

    def setUp(self):
        self.t = B.TEMPLATE

    def test_res_row_source_order(self):
        body = self.t[self.t.index("function resRow(r){"):self.t.index("function resDateLabel(r){")]
        i_match = body.index("koName(r.home_team)")
        i_pred = body.index("예측 · ")
        i_probs = body.index("홈 승 ${pct(p.h)}% · 무승부 ${pct(p.d)}% · 원정팀 승 ${pct(p.a)}%")
        i_score = body.index("최빈 스코어")
        i_pick = body.index("예측 픽")
        i_actual = body.index("실제 결과")
        i_hit = body.index("O 적중")
        i_ll = body.index("log-loss")
        i_mkt = body.index("${market}", i_ll)      # 실제 결과 줄 끝의 시장 적중/실패
        self.assertTrue(i_match < i_pred < i_probs < i_score < i_pick < i_actual
                        < i_hit < i_ll < i_mkt)
        self.assertIn("r.gw_label", body)
        self.assertIn("· 시장 ${r.market_hit?'적중':'실패'}", body)
        self.assertIn("r.kickoff_kst", body)
        self.assertIn("선발 반영", body)

    def test_track_block_groups_by_date_with_only_latest_open(self):
        tb = self.t[self.t.index("function trackBlock(T){"):self.t.index("/* ------------------------------------------------ 리그 탭 렌더링 */")]
        self.assertIn("resDateGroups(rows)", tb)
        self.assertIn('<details class="resday"${i===0?\' open\':\'\'}>', tb)
        self.assertIn("g.rows.length}경기 · ${g.hits}적중", tb)
        self.assertIn(".resday[open]>summary", self.t)
        self.assertNotIn("resRow(r){", tb)

    def test_res_date_label_and_groups_in_js_runtime(self):
        try:
            import quickjs
        except ImportError:
            self.skipTest("quickjs 없음")
        ctx = quickjs.Context()
        ctx.eval("const D = {teams:{Frosinone:{ko:'프로시노네'},Lazio:{ko:'라치오'},"
                 "Lecce:{ko:'레체'},Inter:{ko:'인터 밀란'}}};"
                 "const pct = x => (x*100).toFixed(0);"
                 "const esc = s => String(s==null?'':s);\n" + _js_funcs(self.t))
        self.assertEqual(ctx.eval("resDateLabel({kickoff_kst:'12.19 (토) 02:30'})"), "12.19 (토)")
        self.assertEqual(ctx.eval("resDateLabel({kickoff_utc:'2026-12-18T17:30Z'})"), "12.18")
        rows = [
            {"fixture_id": 1, "gw_label": "16R", "kickoff_kst": "12.19 (토) 04:45",
             "kickoff_utc": "2026-12-18T19:45Z", "home_team": "Lecce", "away_team": "Inter",
             "p": {"h": 0.1131, "d": 0.1636, "a": 0.7233}, "predicted_score": "0-2",
             "pick": "a", "pick_ko": "원정승", "hit": True, "home_goals": 1, "away_goals": 5,
             "actual_ko": "원정승", "log_loss": 0.3239, "market_hit": True, "state": "injury"},
            {"fixture_id": 2, "gw_label": "16R", "kickoff_kst": "12.19 (토) 02:30",
             "kickoff_utc": "2026-12-18T17:30Z", "home_team": "Frosinone", "away_team": "Lazio",
             "p": {"h": 0.337, "d": 0.2145, "a": 0.4485}, "predicted_score": "1-1",
             "pick": "a", "pick_ko": "원정승", "hit": True, "home_goals": 2, "away_goals": 6,
             "actual_ko": "원정승", "log_loss": 0.8018, "market_hit": True, "state": "lineup"},
            {"fixture_id": 3, "gw_label": "16R", "kickoff_kst": "12.18 (금) 23:30",
             "kickoff_utc": "2026-12-18T14:30Z", "home_team": "Lecce", "away_team": "Lazio",
             "p": {"h": 0.4, "d": 0.3, "a": 0.3}, "predicted_score": "1-0",
             "pick": "h", "pick_ko": "홈승", "hit": False, "home_goals": 0, "away_goals": 1,
             "actual_ko": "원정승", "log_loss": 1.2040, "market_hit": False, "state": "injury"},
        ]
        ctx.eval("const ROWS = " + json.dumps(rows, ensure_ascii=False) + ";")
        self.assertEqual(ctx.eval("resDateGroups(ROWS).length"), 2)
        self.assertEqual(ctx.eval("resDateGroups(ROWS)[0].label"), "12.19 (토)")   # 최신 날짜 먼저
        self.assertEqual(ctx.eval("resDateGroups(ROWS)[0].rows.length"), 2)
        self.assertEqual(ctx.eval("resDateGroups(ROWS)[0].hits"), 2)
        self.assertEqual(ctx.eval("resDateGroups(ROWS)[1].label"), "12.18 (금)")
        self.assertEqual(ctx.eval("resDateGroups(ROWS)[1].hits"), 0)

        row_txt = ctx.eval("resRow(ROWS[1])")
        # (1) 매치업·라운드·시각 → (2) 예측(확률 → 최빈 스코어 → 예측 픽) → (3) 실제 결과
        i_match = row_txt.index("프로시노네")
        i_meta = row_txt.index("16R")
        i_ko = row_txt.index("12.19 (토) 02:30")
        i_pred = row_txt.index("예측 ·")
        i_probs = row_txt.index("홈 승 34% · 무승부 21% · 원정팀 승 45%")
        i_score = row_txt.index("최빈 스코어 <b>1-1</b>")
        i_pick = row_txt.index("예측 픽 원정승")
        i_actual = row_txt.index("실제 결과")
        i_goal = row_txt.index("2 : 6")
        i_hit = row_txt.index("O 적중")
        i_ll = row_txt.index("log-loss 0.802")
        i_mkt = row_txt.index("시장 적중")
        order = [i_match, i_meta, i_ko, i_pred, i_probs, i_score, i_pick,
                 i_actual, i_goal, i_hit, i_ll, i_mkt]
        self.assertEqual(order, sorted(order), row_txt)
        self.assertIn("라치오", row_txt)
        self.assertIn("선발 반영", row_txt)
        self.assertIn("(원정승)", row_txt)
        self.assertNotIn("sub2", row_txt)

    def test_track_block_html_accordion(self):
        try:
            import quickjs
        except ImportError:
            self.skipTest("quickjs 없음")
        ctx = quickjs.Context()
        ctx.eval("const D = {teams:{Frosinone:{ko:'프로시노네'},Lazio:{ko:'라치오'}}};"
                 "const pct = x => (x*100).toFixed(0);"
                 "const esc = s => String(s==null?'':s);\n" + _js_funcs(self.t))
        # trackBlock 만 따로 떼어 실행한다(의존 함수는 위에서 이미 정의).
        start = self.t.index("function trackBlock(T){")
        end = self.t.index("/* ------------------------------------------------ 리그 탭 렌더링 */")
        ctx.eval(self.t[start:end])
        rows = [
            {"gw_label": "16R", "kickoff_kst": "12.19 (토) 04:45", "kickoff_utc": "2026-12-18T19:45Z",
             "home_team": "Frosinone", "away_team": "Lazio", "p": {"h": .4, "d": .3, "a": .3},
             "predicted_score": "1-1", "pick": "a", "pick_ko": "원정승", "hit": True,
             "home_goals": 2, "away_goals": 6, "actual_ko": "원정승", "log_loss": 0.8,
             "market_hit": True, "state": "lineup"},
            {"gw_label": "16R", "kickoff_kst": "12.18 (금) 23:30", "kickoff_utc": "2026-12-18T14:30Z",
             "home_team": "Frosinone", "away_team": "Lazio", "p": {"h": .4, "d": .3, "a": .3},
             "predicted_score": "1-1", "pick": "a", "pick_ko": "원정승", "hit": False,
             "home_goals": 2, "away_goals": 1, "actual_ko": "홈승", "log_loss": 1.2,
             "market_hit": False, "state": "injury"},
            {"gw_label": "16R", "kickoff_kst": "12.17 (목) 23:30", "kickoff_utc": "2026-12-17T14:30Z",
             "home_team": "Frosinone", "away_team": "Lazio", "p": {"h": .4, "d": .3, "a": .3},
             "predicted_score": "1-1", "pick": "h", "pick_ko": "홈승", "hit": True,
             "home_goals": 3, "away_goals": 1, "actual_ko": "홈승", "log_loss": 0.5,
             "market_hit": True, "state": "injury"},
        ]
        T = {"live": {"evaluated": 3, "hits": 2, "accuracy": 0.6667, "log_loss": 0.8333,
                      "brier": 0.2, "score_exact": 0},
             "by_outcome": {}, "market": {"evaluated": 3, "log_loss": 0.9, "accuracy": 0.6667,
                                          "model_log_loss": 0.8333},
             "pending": {"label": ""}, "hint": "", "backtest": {"label": "", "log_loss": 0.99,
                                                                "accuracy": 0.5,
                                                                "market_log_loss": 0.97},
             "results": rows}
        html = ctx.eval("trackBlock(" + json.dumps(T, ensure_ascii=False) + ")")
        # 날짜 아코디언 3개 — 가장 최근 날짜(12.19)만 open, 이전 날짜는 접힘
        self.assertEqual(html.count('<details class="resday" open>'), 1)
        self.assertEqual(html.count('<details class="resday">'), 2)
        self.assertIn('<details class="resday" open>\n        <summary><span class="dsum"><b>12.19 (토)</b> · 1경기 · 1적중</span>', html)
        self.assertIn("<b>12.18 (금)</b> · 1경기 · 0적중", html)
        self.assertIn("<b>12.17 (목)</b> · 1경기 · 1적중", html)
        self.assertLess(html.index("12.19 (토)"), html.index("12.18 (금)"))
        self.assertLess(html.index("12.18 (금)"), html.index("12.17 (목)"))
        # 각 아코디언 안에 경기 행이 들어 있다
        self.assertEqual(html.count('class="res"'), 3)


def _xi_player(pos: str, place: int, full: str) -> dict:
    """ESPN summary rosters[].roster 항목 모양(선발 11명 최소 필드)."""
    return {
        "starter": True, "jersey": str(place), "formationPlace": str(place),
        "position": {"abbreviation": pos},
        "athlete": {"displayName": full, "shortName": None, "lastName": full.split()[-1]},
    }


def _espn_side(team: str, formation: str = "4-2-3-1") -> dict:
    positions = ["G", "RB", "LB", "CD-R", "CD-L", "RM", "CM-L", "CM-R", "AM-L", "AM", "F"]
    roster = [_xi_player(pos, i, f"Player {i}") for i, pos in enumerate(positions, 1)]
    return {"team": {"displayName": team}, "formation": formation, "roster": roster}


class BundesligaLineupKeyMapTest(unittest.TestCase):
    """ESPN displayName 과 Football-Data 팀명이 다른 분데스리가 팀의 선발 XI 키 매핑.

    _run_other_league(run_other)가 espn_lineup 반환값을 espn2fd 로 변환하지 않고 그대로
    lineups.update() 하던 버그(예: 'FC Cologne' → adj['FC Koln'] 에 안 들어가 injury 로 남음)의
    회귀 방지다.
    """

    def setUp(self):
        self.mp = C.LEAGUES["ger.1"]["espn2fd"]

    def _lineups(self, espn_home: str, espn_away: str) -> dict:
        summary = {"rosters": [_espn_side(espn_home), _espn_side(espn_away)]}
        lu = INJ.espn_lineup(summary, {}, self.mp)
        self.assertIsNotNone(lu)
        # espn_lineup 의 반환 키는 ESPN displayName 그대로다.
        self.assertIn(espn_home, lu)
        self.assertIn(espn_away, lu)
        return R._fd_lineups(lu, self.mp), lu

    def _adj(self, teams: list[str], lineups: dict) -> dict:
        return {t: {"lineup": lineups.get(t)} for t in teams}

    def test_cologne_key_maps_to_fc_koln_and_state_becomes_lineup(self):
        # 픽스처 401884695 'Mainz vs FC Koln' — ESPN 은 'FC Cologne' 로 내려온다.
        lineups, lu = self._lineups("FC Cologne", "Mainz")
        self.assertIn("FC Koln", lineups)
        self.assertNotIn("FC Cologne", lineups)
        self.assertIn("Mainz", lineups)
        self.assertEqual(len(lineups["FC Koln"]["xi"]), 11)
        adj = self._adj(["Mainz", "FC Koln"], lineups)
        self.assertIsNotNone(adj["FC Koln"]["lineup"])
        self.assertEqual(R._lineup_state(adj, "Mainz", "FC Koln"), "lineup")
        # 예전처럼 ESPN 키 그대로 넣으면 FC Koln 이 비어 state 가 injury 로 남는다.
        old = self._adj(["Mainz", "FC Koln"], lu)
        self.assertIsNone(old["FC Koln"]["lineup"])
        self.assertEqual(R._lineup_state(old, "Mainz", "FC Koln"), "injury")

    def test_leverkusen_and_frankfurt_keys_map_to_fd_names(self):
        # 픽스처 401884698 'Leverkusen vs Ein Frankfurt'.
        lineups, _ = self._lineups("Bayer Leverkusen", "Eintracht Frankfurt")
        self.assertEqual(set(lineups), {"Leverkusen", "Ein Frankfurt"})
        adj = self._adj(["Leverkusen", "Ein Frankfurt"], lineups)
        self.assertEqual(R._lineup_state(adj, "Leverkusen", "Ein Frankfurt"), "lineup")

    def test_augsburg_and_paderborn_keys_map_to_fd_names(self):
        # 픽스처 401884696 'Augsburg vs Paderborn'.
        lineups, _ = self._lineups("FC Augsburg", "SC Paderborn 07")
        self.assertEqual(set(lineups), {"Augsburg", "Paderborn"})
        adj = self._adj(["Augsburg", "Paderborn"], lineups)
        self.assertEqual(R._lineup_state(adj, "Augsburg", "Paderborn"), "lineup")

    def test_other_leagues_map_their_espn_names_too(self):
        for league, espn_home, espn_away, fd_home, fd_away in (
            ("ita.1", "Internazionale", "AC Milan", "Inter", "Milan"),
            ("esp.1", "Atlético Madrid", "Real Sociedad", "Ath Madrid", "Sociedad"),
        ):
            mp = C.LEAGUES[league]["espn2fd"]
            summary = {"rosters": [_espn_side(espn_home), _espn_side(espn_away)]}
            lu = INJ.espn_lineup(summary, {}, mp)
            lineups = R._fd_lineups(lu, mp)
            self.assertEqual(set(lineups), {fd_home, fd_away}, league)
            adj = self._adj([fd_home, fd_away], lineups)
            self.assertEqual(R._lineup_state(adj, fd_home, fd_away), "lineup", league)

    def test_state_stays_injury_when_only_one_side_has_lineup(self):
        lineups, _ = self._lineups("FC Cologne", "Mainz")
        adj = self._adj(["Mainz", "FC Koln"], lineups)
        adj["FC Koln"]["lineup"] = None
        self.assertEqual(R._lineup_state(adj, "Mainz", "FC Koln"), "injury")


if __name__ == "__main__":
    unittest.main()
