"""UEFA 챔피언스리그(uefa.champions) · 유로파리그(uefa.europa) 단위 테스트.

    python3 -m unittest tests.test_uefa -v

네트워크는 타지 않는다. 백테스트 데이터 파일(data/uefa_history.csv 등)은 읽기만 한다.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

import numpy as np
import pandas as pd

from pipeline import build_site as B
from pipeline import config as C
from pipeline import explain as EX
from pipeline import fetch
from pipeline import run as R
from pipeline import track as T
from pipeline import uefa as U

DATA = C.DATA


def _payload(code, ko, matches=None, empty_html=None):
    p = {"league": {"code": code, "ko": ko}, "season": "2026-27",
         "gameweek": {"name": "7라운드", "id": 7}, "subtitle": f"{ko} 테스트",
         "updated_kst": "2026-12-20 21:00", "tags": [], "note": "", "footer": "",
         "teams": {}, "matches": matches or [], "track": None, "counts": {"train": 10}}
    if empty_html:
        p["empty_html"] = empty_html
    return p


class UefaConfigTest(unittest.TestCase):
    def test_two_uefa_leagues_are_fifth_and_sixth_tabs(self):
        self.assertEqual(C.LEAGUE_ORDER,
                         ["eng.1", "esp.1", "ita.1", "ger.1", "uefa.champions", "uefa.europa"])
        ucl, uel = C.LEAGUES["uefa.champions"], C.LEAGUES["uefa.europa"]
        self.assertEqual((ucl["ko"], ucl["full_ko"], ucl["competition"]), ("챔피언스리그", "UEFA 챔피언스리그", "UCL"))
        self.assertEqual((uel["ko"], uel["full_ko"], uel["competition"]), ("유로파리그", "UEFA 유로파리그", "UEL"))
        self.assertEqual(ucl["latest"], "latest_ucl.json")
        self.assertEqual(uel["latest"], "latest_uel.json")
        self.assertEqual(ucl["backtest"], "backtest_ucl.json")
        self.assertEqual(uel["backtest"], "backtest_uel.json")
        self.assertEqual(ucl["sg_url"], "https://www.sportsgambler.com/injuries/football/uefa-champions-league/")
        self.assertEqual(uel["sg_url"], "https://www.sportsgambler.com/injuries/football/uefa-europa-league/")
        self.assertEqual(ucl["espn_url"], "https://www.espn.com/soccer/league/_/name/uefa.champions")
        self.assertEqual(uel["espn_url"], "https://www.espn.com/soccer/league/_/name/uefa.europa")

    def test_korean_names_exist_for_current_season_teams(self):
        path = os.path.join(DATA, "uefa_history.csv")
        if not os.path.exists(path):
            self.skipTest("uefa_history.csv 없음")
        h = pd.read_csv(path)
        for code in ("UCL", "UEL"):
            s = h[(h.code == code) & (h.season == "2026-27")]
            for t in sorted(set(s.home) | set(s.away)):
                ko = C.KO_NAME.get(t)
                self.assertTrue(ko, f"한글 팀명 누락: {t}")
                self.assertRegex(ko, r"[가-힣]")

    def test_sportsgambler_mapping_targets_are_teams(self):
        for key in ("uefa.champions", "uefa.europa"):
            mp = C.LEAGUES[key]["sg2fd"]
            self.assertGreaterEqual(len(mp), 30)
            for sg, espn in mp.items():
                self.assertNotIn("-", espn[-1:])      # 표시명이 기호로 끝나지 않는다
                self.assertTrue(sg and espn)

    def test_backtest_json_has_uefa_baselines(self):
        for fn, lg, ll, acc in (("backtest_ucl.json", "uefa.champions", 0.9146, 0.5877),
                                ("backtest_uel.json", "uefa.europa", 0.9805, 0.5469)):
            path = os.path.join(DATA, fn)
            if not os.path.exists(path):
                self.skipTest(f"{fn} 없음")
            with open(path, encoding="utf-8") as fh:
                bt = json.load(fh)
            self.assertEqual(bt["league"], lg)
            self.assertEqual(bt["log_loss"], ll)
            self.assertEqual(bt["accuracy"], acc)
            self.assertIn("elo_log_loss", bt)
            self.assertLess(bt["log_loss"], 1.0986)

    def test_model_note_footer_howto_are_uefa_specific(self):
        note = R.model_note("uefa.champions")
        self.assertIn("90분 정규시간", note)
        self.assertIn("ClubElo", note)
        self.assertIn("자체 Elo", note)
        self.assertIn("1/3", note)
        self.assertIn("0.9146", note)
        self.assertIn("챔피언스리그", note)
        f = R.footer_html("uefa.europa")
        self.assertIn("uefa-europa-league", f)
        self.assertIn("ESPN 유로파리그", f)
        self.assertNotIn("football-data", f.lower())
        ht = R.howto_for("uefa.champions")
        self.assertIn("uefa.champions", ht["src"])
        self.assertIn("0.9146", ht["ens"])


class RegularTimeScoreTest(unittest.TestCase):
    """연장·승부차기 경기에서도 90분 정규시간 스코어를 뽑는다."""

    @staticmethod
    def _summary(home_id, away_id, linescores=None, events=None):
        comp = {"competitors": [
            {"homeAway": "home", "team": {"id": home_id}, "linescores": linescores or []},
            {"homeAway": "away", "team": {"id": away_id}, "linescores": linescores or []},
        ]}
        # linescores 를 side 별로 나눠 다시 넣는다
        if linescores:
            comp["competitors"][0]["linescores"] = [{"displayValue": str(v)} for v in linescores["home"]]
            comp["competitors"][1]["linescores"] = [{"displayValue": str(v)} for v in linescores["away"]]
        return {"header": {"competitions": [comp]}, "keyEvents": events or []}

    def test_key_events_regular_time(self):
        # 2025-26 UCL 결승: 연장 포함 최종 1-1, keyEvents 정규시간 1-1 (연장 득점 없음)
        ev = [
            {"scoringPlay": True, "team": {"id": "1"}, "period": {"number": 1}},
            {"scoringPlay": True, "team": {"id": "2"}, "period": {"number": 2}},
            {"scoringPlay": False, "team": {"id": "1"}, "period": {"number": 3}},
        ]
        su = self._summary("1", "2", linescores={"home": [0, 2, -1, 0, 4], "away": [1, 1, -1, 0, 3]}, events=ev)
        self.assertEqual(fetch.espn_regular_score(su, 1, 1), (1, 1))

    def test_key_events_extra_time_goals_are_excluded(self):
        # 2024-25 PSV-Juventus AET 3-1 → 정규시간 2-1: 정규 2-1 + 연장 1-0
        ev = [
            {"scoringPlay": True, "team": {"id": "1"}, "period": {"number": 1}},
            {"scoringPlay": True, "team": {"id": "1"}, "period": {"number": 2}},
            {"scoringPlay": True, "team": {"id": "2"}, "period": {"number": 2}},
            {"scoringPlay": True, "team": {"id": "1"}, "period": {"number": 3}},
            {"scoringPlay": True, "team": {"id": "1"}, "period": {"number": 4}, "shootout": True},
        ]
        su = self._summary("1", "2", events=ev)
        self.assertEqual(fetch.espn_regular_score(su, 3, 1), (2, 1))

    def test_linescores_fallback_when_no_key_events(self):
        su = self._summary("1", "2", linescores={"home": [1, 1, 1, 0], "away": [0, 1, 0, 0]})
        self.assertEqual(fetch.espn_regular_score(su, 3, 1), (2, 1))    # 전·후반 합 2-1

    def test_unresolvable_returns_none_instead_of_guessing(self):
        su = self._summary("1", "2", linescores={"home": [0, 2, -1, 0, 4], "away": [1, 1, -1, 0, 3]})
        self.assertIsNone(fetch.espn_regular_score(su, 5, 5))            # linescores 합이 최종과 불일치


class SportsGamblerUefaHtmlTest(unittest.TestCase):
    HTML = """
<div class="injury-block">
  <h3 class="injuries-title" id="aek-athens">AEK</h3>
  <div class="inj-row"><div class="inj-container">
      <span class="inj-type injury-questionmark"></span>
      <span class="inj-player">Barnabas Varga</span>
      <span class="inj-position h-sm">F</span>
      <span class="inj-game h-sm">5</span><span class="inj-goals h-sm">-</span><span class="inj-assist h-sm">-</span>
      <span class="inj-info">Muscle</span><span class="inj-return h-sm">-</span>
  </div></div>
</div>
<div class="injury-block">
  <h3 class="injuries-title" id="arsenal">Arsenal</h3>
  <div class="inj-row"><div class="inj-container">
      <span class="inj-type redcard"></span>
      <span class="inj-player">Player Two</span>
      <span class="inj-position h-sm">M</span>
      <span class="inj-game h-sm">6</span><span class="inj-goals h-sm">1</span><span class="inj-assist h-sm">0</span>
      <span class="inj-info">Yellow cards</span><span class="inj-return h-sm">-</span>
  </div></div>
</div>
"""

    def test_plain_text_title_parsed_and_mapped(self):
        teams = fetch.parse_sportsgambler(self.HTML, "uefa.champions")
        self.assertIn("AEK Athens", teams)          # SG 'AEK' -> ESPN 'AEK Athens'
        self.assertIn("Arsenal", teams)
        self.assertEqual(teams["AEK Athens"][0]["status"], "d")
        self.assertEqual(teams["AEK Athens"][0]["chance"], 50)
        self.assertEqual(teams["Arsenal"][0]["status"], "s")   # 징계 = 결장

    def test_old_linked_title_format_still_works(self):
        html = ('<div class="injury-block"><h3 class="injuries-title" id="sevilla">'
                '<a href="/news/sevilla/">Sevilla</a></h3>'
                '<div class="inj-row"><div class="inj-container">'
                '<span class="inj-type injury-plus"></span><span class="inj-player">Player One</span>'
                '<span class="inj-position h-sm">F</span><span class="inj-game h-sm">15</span>'
                '<span class="inj-goals h-sm">7</span><span class="inj-assist h-sm">2</span>'
                '<span class="inj-info">Hamstring</span><span class="inj-return h-sm">-</span>'
                '</div></div></div>')
        teams = fetch.parse_sportsgambler(html, "esp.1")
        self.assertIn("Sevilla", teams)


class MarketOddsTest(unittest.TestCase):
    def test_picks_valid_book_and_skips_fractional_or_live(self):
        summary = {"odds": [
            {"provider": {"name": "Bet 365"}, "homeTeamOdds": {"moneyLine": "1/80"},
             "drawOdds": {"moneyLine": "1/80"}, "awayTeamOdds": {"moneyLine": "1/80"}},
            {"provider": {"name": "Live Odds"}, "homeTeamOdds": {"moneyLine": 150},
             "drawOdds": {"moneyLine": 230}, "awayTeamOdds": {"moneyLine": 195}},
            {"provider": {"name": "DraftKings"}, "homeTeamOdds": {"moneyLine": 230},
             "drawOdds": {"moneyLine": 340}, "awayTeamOdds": {"moneyLine": 130}},
        ]}
        m = U.market_prob_uefa(summary)
        self.assertEqual(m["book"], "DraftKings")
        self.assertAlmostEqual(m["h"] + m["d"] + m["a"], 1.0, places=9)
        self.assertGreater(m["a"], m["h"])   # 원정팀이 더 강한 배당(낮은 배당 = 높은 확률)

    def test_none_when_no_usable_odds(self):
        self.assertIsNone(U.market_prob_uefa({"odds": [{"provider": {"name": "Bet 365"}}]}))
        self.assertIsNone(U.market_prob_uefa({}))


class UefaBreakRunTest(unittest.TestCase):
    """휴식기(다가오는 경기 0건)에도 파이프라인이 에러 없이 latest_ucl/uel 을 만들고 안내를 담는다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._a, self._r = T.ARCHIVE, T.RESULTS
        T.ARCHIVE = os.path.join(self.tmp.name, "archive.json")
        T.RESULTS = os.path.join(self.tmp.name, "results.json")
        self._write = U._write_payload
        self.written = {}
        U._write_payload = lambda lg, p: self.written.__setitem__(lg, p)
        U._ELO_CACHE.clear()
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        T.ARCHIVE, T.RESULTS = self._a, self._r
        U._write_payload = self._write
        self.tmp.cleanup()

    def _run(self, league):
        elo = pd.read_csv(os.path.join(DATA, "elo_uefa.csv"), parse_dates=["date"])
        with mock.patch.object(fetch, "clubelo_clubs", return_value=elo), \
             mock.patch.object(fetch, "espn_uefa_results", return_value=[]), \
             mock.patch.object(fetch, "espn_upcoming_uefa", return_value=[]), \
             mock.patch.object(fetch, "sportsgambler_injuries", return_value={}), \
             mock.patch.object(fetch, "expand_injury_names", side_effect=lambda sg, lg: sg), \
             mock.patch.object(fetch, "sg_status", return_value={"source": "live"}):
            p = U.run(league, self.now)
        self.assertIn(league, self.written)
        return p

    def test_ucl_break_payload(self):
        p = self._run("uefa.champions")
        self.assertEqual(p["season"], "2026-27")
        self.assertEqual(p["gameweek"], {"id": 7, "name": "7라운드"})
        self.assertEqual(p["matches"], [])
        self.assertIn("휴식기", p["subtitle"])
        self.assertIn("7R", p["subtitle"])
        self.assertIn("다음 라운드(7R) 1월 말 재개 예정", p["empty_html"])
        self.assertIn("경기 일정이 열리면 자동으로 예측과 선발 라인업이 올라옵니다", p["empty_html"])
        self.assertIn("0.9146", p["empty_html"])
        self.assertIn("시장 배당", p["empty_html"])
        self.assertEqual(p["sources"]["warnings"], [])
        self.assertIsNotNone(p["league"]["code"])
        self.assertEqual(p["league"]["ko"], "챔피언스리그")
        self.assertEqual(len(p["teams"]), 36)
        self.assertIsNone(p["teams"]["Arsenal"]["xgf5"])
        self.assertGreater(len(p["teams"]["Arsenal"]["form"]), 0)

    def test_uel_break_payload(self):
        p = self._run("uefa.europa")
        self.assertEqual(p["league"]["ko"], "유로파리그")
        self.assertEqual(p["matches"], [])
        self.assertIn("0.9805", p["empty_html"])
        self.assertIn("다음 라운드(7R) 1월 말 재개 예정", p["empty_html"])
        self.assertEqual(len(p["teams"]), 36)

    def test_break_payload_with_archived_fixtures_does_not_fail(self):
        # 아카이브에 기록이 있으면 track.pending 이 그대로 실린다
        T.save_archive({"fixtures": {"1001": {"fixture_id": 1001, "locked": False, "gameweek": 7,
                                              "gw_label": "7R", "kickoff_utc": "2027-01-19T17:45Z"}}},
                       league="uefa.champions")
        p = self._run("uefa.champions")
        self.assertIn("7R", p["track"]["pending"]["label"])

    def test_espn_upcoming_failure_falls_back_to_stored_matches(self):
        prev = {"matches": [{"id": 999, "kickoff_utc": "2027-01-19T17:45Z", "home": "Arsenal",
                             "away": "Real Madrid"}],
                "teams": {"Arsenal": {"badge": "https://example.com/a.png"}}}
        with mock.patch.object(U, "_load_prev_payload", return_value=prev), \
             mock.patch.object(fetch, "espn_upcoming_uefa", side_effect=fetch.SourceError("boom")):
            # 이력·Elo·SG 는 정상, 일정만 실패 → 저장된 일정(1경기)으로 예측을 이어간다
            elo = pd.read_csv(os.path.join(DATA, "elo_uefa.csv"), parse_dates=["date"])
            with mock.patch.object(fetch, "clubelo_clubs", return_value=elo), \
                 mock.patch.object(fetch, "espn_uefa_results", return_value=[]), \
                 mock.patch.object(fetch, "sportsgambler_injuries", return_value={}), \
                 mock.patch.object(fetch, "expand_injury_names", side_effect=lambda sg, lg: sg), \
                 mock.patch.object(fetch, "sg_status", return_value={"source": "live"}):
                p = U.run("uefa.champions", self.now)
        self.assertEqual(len(p["matches"]), 1)
        self.assertEqual(p["matches"][0]["home"], "Arsenal")
        self.assertTrue(any("일정 수집 실패" in w for w in p["sources"]["warnings"]))


def _synthetic_history(n_teams=4, rounds=14):
    pairs = [("Arsenal", "Real Madrid"), ("Liverpool", "Bayern Munich"),
             ("Arsenal", "Liverpool"), ("Real Madrid", "Bayern Munich"),
             ("Arsenal", "Bayern Munich"), ("Real Madrid", "Liverpool")]
    rows = []
    start = datetime(2026, 8, 1, 18, 0)
    for r in range(rounds):
        for i, (h0, a0) in enumerate(pairs):
            h, a = (h0, a0) if (r + i) % 2 == 0 else (a0, h0)
            ko = pd.Timestamp(start + pd.Timedelta(days=7 * r + i))
            gh, ga = (r * 3 + i) % 4, (r * 2 + i * 3) % 3
            rows.append({
                "code": "UCL", "slug": "uefa.champions", "event_id": f"e{len(rows)}",
                "match_id": f"UCL_e{len(rows)}", "season": "2026-27", "season_year": 2026,
                "date": (ko + pd.Timedelta(hours=9)).strftime("%Y-%m-%d"),
                "kickoff": ko.to_pydatetime(), "date_utc": ko.tz_localize("UTC"),
                "home": h, "away": a, "fthg": gh, "ftag": ga,
                "stage_slug": "league-phase", "stage_group": "league", "leg": 0,
                "elo_h": 1800.0 + 50 * i, "elo_a": 1790.0 + 40 * ((i + 1) % n_teams),
                "clubelo_h": 1800.0, "clubelo_a": 1790.0,
                "int_elo_h": 1500.0, "int_elo_a": 1500.0,
                "elo_matched": True, "elo_hyb_is_estimated": 0,
                "outcome_map": 0 if gh > ga else (1 if gh == ga else 2),
            })
    return pd.DataFrame(rows)


class UefaModelTest(unittest.TestCase):
    """UEFA 3모델 동일가중(1/3씩) — p_elo 추가·equal 가중·판단 근거·그라운드 렌더."""

    def test_features_and_3model_ensemble(self):
        h = _synthetic_history()
        h["kickoff"] = pd.to_datetime(h["kickoff"])
        h["date_utc"] = pd.to_datetime(h["date_utc"])
        upcoming = pd.DataFrame([{
            "id": "e999", "kickoff": pd.Timestamp("2027-01-19 17:45"), "home": "Arsenal",
            "away": "Real Madrid", "stage_slug": "league-phase", "season_year": 2026,
            "code": "UCL", "slug": "uefa.champions", "season": "2026-27", "date": "2027-01-20",
        }])
        lookup = U.EloLookup(pd.DataFrame({"date": [pd.Timestamp("2026-09-01")], "club": ["Arsenal"], "elo": [1850.0]}))
        final_ratings = {t: 1550.0 for t in set(h.home) | set(h.away)}
        adj = {t: {"mult": 1.0, "why": "부상·징계"} for t in final_ratings}
        ev, dc, preds, train, lgbm, elo_model = U.train_and_predict(
            h, final_ratings, (1500.0, 1.0), upcoming, datetime(2027, 1, 16, tzinfo=timezone.utc),
            adj, lookup, [])
        self.assertEqual(len(preds), 1)
        pr = preds[0]
        self.assertIn("p_elo", pr)
        self.assertIn("p_dc", pr)
        self.assertIn("p_lgbm", pr)
        for k in ("h", "d", "a"):
            want = (pr["p_dc"][k] + pr["p_elo"][k] + pr["p_lgbm"][k]) / 3.0
            self.assertAlmostEqual(pr["p"][k], want, places=9)
        self.assertAlmostEqual(sum(pr["p"].values()), 1.0, places=9)
        self.assertEqual(pr["grid"]["n"], 5)
        self.assertEqual(pr["shap"]["n_features"], 46)
        self.assertEqual(len(pr["shap"]["items"]), 7)
        self.assertEqual(pr["shap"]["rest_n"], 39)
        # lambda 분해(Elo 보정 포함)가 goal_rates 와 곱으로 맞는다
        dc.team_elo = {"Arsenal": 1850.0, "Real Madrid": 1700.0}
        L = EX.lambda_split(dc, "Arsenal", "Real Madrid", pr, adj)
        self.assertIn("elo", L)
        for side in ("h", "a"):
            got = L["base"][side] * L["att"][side] * L["dfn"][side] * L["elo"][side]
            self.assertAlmostEqual(got, L["raw"][side], places=9)
        lh, la = dc.goal_rates("Arsenal", "Real Madrid")
        self.assertAlmostEqual(lh, L["raw"]["h"], places=9)
        self.assertAlmostEqual(la, L["raw"]["a"], places=9)

        ex = EX.match_explanation("Arsenal", "Real Madrid",
                                  {"h_elo": 1850.0, "a_elo": 1700.0, "h_rest_days": 6.0, "a_rest_days": 3.0},
                                  pr, dc, adj, None, {"Arsenal": {"ko": "아스널"}, "Real Madrid": {"ko": "레알 마드리드"}},
                                  "injury", scores=pr["scores"])
        self.assertIn("Elo 로지스틱", ex["models"]["note"])
        self.assertIn("1/3", ex["models"]["note"])
        self.assertIn("elo", ex["models"])
        self.assertEqual(ex["shap"]["n_features"], 46)
        for it in ex["shap"]["items"]:
            self.assertNotEqual(it["label"], it["k"])       # UEFA 지표도 한국어 이름으로
        for lb in ex["shap"]["rest_features"]:
            self.assertRegex(lb, r"[가-힣]")

    def test_every_uefa_feature_has_korean_name(self):
        self.assertEqual(set(EX.FEATURE_KO_UEFA), set(U.FEATURES_UEFA))
        for f in U.FEATURES_UEFA:
            ko = EX.FEATURE_KO_UEFA[f]
            self.assertRegex(ko, r"[가-힣]")
            self.assertNotEqual(ko, f)
        self.assertEqual(len(EX.FEATURE_KO_UEFA), len(set(EX.FEATURE_KO_UEFA.values())))


class UefaRenderSixTabsTest(unittest.TestCase):
    def test_render_multi_has_six_tabs_in_order(self):
        pls = {}
        for code in C.LEAGUE_ORDER:
            pls[code] = _payload(code, C.LEAGUES[code]["ko"])
        html = B.render_multi(pls)
        data = json.loads(re.search(
            r'<script id="payload" type="application/json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(data["order"], ["eng.1", "esp.1", "ita.1", "ger.1", "uefa.champions", "uefa.europa"])
        self.assertEqual(data["leagues"]["uefa.champions"]["league"]["ko"], "챔피언스리그")
        self.assertEqual(data["leagues"]["uefa.europa"]["league"]["ko"], "유로파리그")
        self.assertIn("<title>유럽 4대 리그 · UEFA 승부 예측</title>", html)
        self.assertIn("D.empty_html", html)
        self.assertIn(".breakbox", html)
        self.assertIn("flex-wrap:wrap", html)       # 390px 에서 6개 탭 줄바꿈

    def test_break_html_is_rendered_through_empty_html_path(self):
        b = U.break_html("uefa.champions", 7,
                         {"n": 861, "log_loss": 0.9146, "accuracy": 0.5877, "dc_log_loss": 0.9247,
                          "dc_accuracy": 0.5749, "elo_log_loss": 0.9227, "elo_accuracy": 0.59,
                          "lgbm_log_loss": 0.9365, "lgbm_accuracy": 0.5842, "market_log_loss": 0.8883,
                          "market_accuracy": 0.6098}, None)
        html = B.render_multi({"uefa.champions": _payload("uefa.champions", "챔피언스리그", empty_html=b)})
        self.assertIn("다음 라운드(7R) 1월 말 재개 예정", html)
        self.assertIn("0.9146", html)
        self.assertIn("58.8%", html)
        self.assertIn("최근 채점 요약", html)
        self.assertIn("앞으로 12일 내에 열리는 경기만 자동으로 불러옵니다.", html)
        self.assertIn('class="bt-auto"', html)

    def test_uefa_card_markup_has_optional_elo_row_and_3model_ensemble(self):
        t = B.TEMPLATE
        self.assertIn("class=\"mprow elo\"", t)
        self.assertIn("${m.p_elo ?", t)
        self.assertIn("if(M.elo){", t)
        self.assertIn("⅓ × P<sub>Dixon-Coles+Elo</sub>", t)
        self.assertIn("tok('1/3','DC+Elo 비중','ctok')", t)
        self.assertIn("L.elo[side]", t)
        self.assertIn("Elo 보정 (β·z)", t)


class UefaArchiveSplitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._a, self._r = T.ARCHIVE, T.RESULTS
        T.ARCHIVE = os.path.join(self.tmp.name, "archive.json")
        T.RESULTS = os.path.join(self.tmp.name, "results.json")

    def tearDown(self):
        T.ARCHIVE, T.RESULTS = self._a, self._r
        self.tmp.cleanup()

    def test_archive_and_results_split_by_uefa_league(self):
        T.save_archive({"fixtures": {"401915364": {"fixture_id": 401915364, "locked": False}}},
                       league="uefa.champions")
        T.save_archive({"fixtures": {"401915500": {"fixture_id": 401915500, "locked": False}}},
                       league="uefa.europa")
        T.save_results([{"fixture_id": 401915364, "hit": True}], league="uefa.champions")
        T.save_results([{"fixture_id": 401915500, "hit": False}], league="uefa.europa")
        with open(T.ARCHIVE, encoding="utf-8") as fh:
            raw = json.load(fh)
        self.assertIn("uefa.champions", raw["leagues"])
        self.assertIn("uefa.europa", raw["leagues"])
        self.assertEqual(list(T.load_archive("uefa.champions")["fixtures"]), ["401915364"])
        self.assertEqual(list(T.load_archive("uefa.europa")["fixtures"]), ["401915500"])
        self.assertEqual(len(T.load_results("uefa.champions")), 1)
        self.assertEqual(len(T.load_results("uefa.europa")), 1)


if __name__ == "__main__":
    unittest.main()
