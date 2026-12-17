"""라리가·세리에 A 확장 단위 테스트 — SportsGambler 파싱·리그별 아카이브·탭 렌더.

    python3 -m unittest tests.test_leagues -v

네트워크는 타지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

from pipeline import build_site as B
from pipeline import config as C
from pipeline import fetch, injuries as INJ
from pipeline import run as R
from pipeline import track as T

SG_HTML = """
<div class="injury-block">
  <h3 class="injuries-title" id="sevilla"><a href="/news/sevilla/">Sevilla</a></h3>
  <div class="inj-row">
    <div class="inj-container">
      <span class="inj-type injury-plus"></span>
      <span class="inj-player">Player One</span>
      <span class="inj-position h-sm">F</span>
      <span class="inj-game h-sm">15</span>
      <span class="inj-goals h-sm">7</span>
      <span class="inj-assist h-sm">2</span>
      <span class="inj-info">Hamstring</span>
      <span class="inj-return h-sm">2027-01-10</span>
    </div>
  </div>
  <div class="inj-row">
    <div class="inj-container">
      <span class="inj-type injury-questionmark"></span>
      <span class="inj-player">Player Two</span>
      <span class="inj-position h-sm">M</span>
      <span class="inj-game h-sm">12</span>
      <span class="inj-goals h-sm">-</span>
      <span class="inj-assist h-sm">3</span>
      <span class="inj-info">Knee</span>
      <span class="inj-return h-sm">-</span>
    </div>
  </div>
  <div class="inj-row">
    <div class="inj-container">
      <span class="inj-type redcard"></span>
      <span class="inj-player">Player Three</span>
      <span class="inj-position h-sm">D</span>
      <span class="inj-game h-sm">14</span>
      <span class="inj-goals h-sm">1</span>
      <span class="inj-assist h-sm">1</span>
      <span class="inj-info">Yellow cards</span>
      <span class="inj-return h-sm">2026-12-20</span>
    </div>
  </div>
</div>
"""


class SportsGamblerTest(unittest.TestCase):
    def test_parse_types_and_team_map(self):
        teams = fetch.parse_sportsgambler(SG_HTML, "esp.1")
        self.assertIn("Sevilla", teams)
        players = teams["Sevilla"]
        self.assertEqual(len(players), 3)
        by = {p["name"]: p for p in players}
        self.assertEqual((by["Player One"]["status"], by["Player One"]["chance"]), ("i", 0))
        self.assertEqual((by["Player Two"]["status"], by["Player Two"]["chance"]), ("d", 50))
        self.assertEqual((by["Player Three"]["status"], by["Player Three"]["chance"]), ("s", 0))
        self.assertEqual(by["Player One"]["goals"], 7)
        self.assertEqual(by["Player One"]["return"], "2027-01-10")
        self.assertEqual(by["Player Two"]["return"], "")

    def test_missing_share_weights_doubt_half(self):
        players = fetch.parse_sportsgambler(SG_HTML, "esp.1")["Sevilla"]
        av = INJ.sg_team_availability(players, 16, 25)
        self.assertGreater(av["missing_share"], 0)
        self.assertLessEqual(av["missing_share"], 0.6)
        self.assertEqual(av["n_out"], 2)
        self.assertEqual(av["n_doubt"], 1)
        self.assertEqual(av["absences"][0]["name"], "Player One")   # 기여도 가장 큰 결장자가 맨 위


class ExpandInjuryNamesTest(unittest.TestCase):
    """SportsGambler 의 'M. ter Stegen' 류 줄임 표기를 ESPN 명단으로 확인해 풀네임으로."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._cache = C.CACHE
        C.CACHE = self.tmp.name

    def tearDown(self):
        C.CACHE = self._cache
        self.tmp.cleanup()

    @staticmethod
    def _player(name):
        return {"name": name, "pos": "G", "status": "d", "chance": 50,
                "info": "Other", "return": "", "matches": 0, "goals": 0,
                "assists": 0, "news": "Other"}

    def test_initial_is_expanded_from_roster(self):
        teams = {"Barcelona": [self._player("M. ter Stegen"), self._player("Pedri")]}
        roster = [{"fullName": "Marc-André ter Stegen", "firstName": "Marc-André",
                   "lastName": "ter Stegen"}]
        with mock.patch.object(fetch, "_espn_team_ids", return_value={"Barcelona": "83"}), \
             mock.patch.object(fetch, "_espn_roster", return_value=roster):
            out = fetch.expand_injury_names(teams, "esp.1")
        self.assertEqual(out["Barcelona"][0]["name"], "Marc-André ter Stegen")
        self.assertEqual(out["Barcelona"][1]["name"], "Pedri")          # 단일 이름은 그대로
        # 결과는 캐시에 남아 다음 실행에서 ESPN 을 다시 부르지 않는다.
        with mock.patch.object(fetch, "_espn_team_ids",
                                        side_effect=AssertionError("캐시를 쓰고 다시 부르면 안 된다")):
            again = fetch.expand_injury_names(teams, "esp.1")
        self.assertEqual(again["Barcelona"][0]["name"], "Marc-André ter Stegen")

    def test_unmatched_name_keeps_source_text(self):
        teams = {"Juventus": [self._player("K. Thuram-Ulien")]}
        with mock.patch.object(fetch, "_espn_team_ids", return_value={"Juventus": "111"}), \
             mock.patch.object(fetch, "_espn_roster", return_value=[]), \
             mock.patch.object(fetch, "_espn_search", return_value=[]):
            out = fetch.expand_injury_names(teams, "ita.1")
        self.assertEqual(out["Juventus"][0]["name"], "K. Thuram-Ulien")   # 지어내지 않는다

    def test_roster_names_are_not_rewritten(self):
        teams = {"Sevilla": [self._player("Antonio Sivera")]}
        with mock.patch.object(fetch, "_espn_team_ids",
                                        side_effect=AssertionError("바꿀 것이 없으면 ESPN 을 부르지 않는다")):
            out = fetch.expand_injury_names(teams, "esp.1")
        self.assertEqual(out["Sevilla"][0]["name"], "Antonio Sivera")


class LeagueTrackFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._a, self._r = T.ARCHIVE, T.RESULTS
        T.ARCHIVE = os.path.join(self.tmp.name, "archive.json")
        T.RESULTS = os.path.join(self.tmp.name, "results.json")

    def tearDown(self):
        T.ARCHIVE, T.RESULTS = self._a, self._r
        self.tmp.cleanup()

    def test_v1_epl_archive_migrates_and_other_league_save_keeps_it(self):
        with open(T.ARCHIVE, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "fixtures": {"153": {"fixture_id": 153, "locked": False}}}, f)
        epl = T.load_archive("eng.1")
        self.assertIn("153", epl["fixtures"])
        esp = T.load_archive("esp.1")
        self.assertEqual(esp["fixtures"], {})
        T.save_archive({"fixtures": {"401882758": {"fixture_id": 401882758}}}, league="esp.1")
        with open(T.ARCHIVE, encoding="utf-8") as f:
            raw = json.load(f)
        self.assertEqual(raw["version"], 2)
        self.assertIn("153", raw["leagues"]["eng.1"]["fixtures"])
        self.assertIn("401882758", raw["leagues"]["esp.1"]["fixtures"])
        self.assertEqual(list(T.load_archive("eng.1")["fixtures"]), ["153"])

    def test_results_are_split_by_league(self):
        T.save_results([{"fixture_id": 153, "hit": True}], league="eng.1")
        T.save_results([{"fixture_id": 401882758, "hit": False}], league="esp.1")
        self.assertEqual(len(T.load_results("eng.1")), 1)
        self.assertEqual(len(T.load_results("esp.1")), 1)
        self.assertEqual(T.load_results("ita.1"), [])


class MultiLeagueRenderTest(unittest.TestCase):
    def _payload(self, code, ko):
        return {"league": {"code": code, "ko": ko}, "season": "2026-27",
                "gameweek": {"name": "17라운드", "id": 17}, "subtitle": f"{ko} 테스트",
                "updated_kst": "2026-12-16 22:30", "tags": [], "note": "", "footer": "",
                "teams": {}, "matches": [], "track": None, "counts": {"train": 10}}

    def test_render_multi_embeds_three_leagues_and_tabs(self):
        html = B.render_multi({"eng.1": self._payload("eng.1", "EPL"),
                               "esp.1": self._payload("esp.1", "라리가"),
                               "ita.1": self._payload("ita.1", "세리에 A")})
        m = re.search(r'<script id="payload" type="application/json">(.*?)</script>', html, re.S)
        data = json.loads(m.group(1))
        self.assertEqual(data["order"], ["eng.1", "esp.1", "ita.1"])
        self.assertIn("라리가", data["leagues"]["esp.1"]["league"]["ko"])
        self.assertIn('id="tabs"', html)
        self.assertIn("data-lg", html)
        self.assertIn("renderTabs", html)

    def test_league_model_note_uses_that_league_backtest(self):
        bt = {"n": 1682, "log_loss": 0.976, "accuracy": 0.528, "dc_log_loss": 0.9813,
              "dc_accuracy": 0.52, "lgbm_log_loss": 0.9887, "lgbm_accuracy": 0.51,
              "market_log_loss": 0.9592, "market_accuracy": 0.54}
        note = R.model_note("esp.1", bt)
        self.assertIn("0.9760", note)
        self.assertIn("1,682경기", note)
        self.assertIn("라리가", note)
        self.assertIn("SportsGambler", note)

    def test_footer_adds_sportsgambler_for_new_leagues(self):
        f = R.footer_html("esp.1")
        self.assertIn("https://www.sportsgambler.com/injuries/football/spain-la-liga/", f)
        self.assertIn("spainm.php", f)
        self.assertIn("데이터 출처", f)
        e = R.footer_html("ita.1")
        self.assertIn("italy-serie-a", e)
        self.assertIn("italym.php", e)


if __name__ == "__main__":
    unittest.main()
