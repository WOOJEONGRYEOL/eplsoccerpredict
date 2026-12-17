"""ESPN 선발 라인업 추출 — 등번호·formationPlace·짧은 이름이 함께 남는지.

    python3 -m unittest tests.test_injuries -v

네트워크 없이 만든 ESPN summary 모양의 dict 로만 확인한다.
"""
from __future__ import annotations

import unittest

from pipeline import injuries as INJ


def _player(pos: str, place, jersey="", full="Test Player", short=""):
    return {
        "starter": True,
        "jersey": jersey,
        "formationPlace": place,
        "position": {"abbreviation": pos},
        "athlete": {"displayName": full, "shortName": short or None,
                    "lastName": full.split()[-1]},
    }


def _side(team: str, formation: str, roster: list[dict]) -> dict:
    return {"team": {"displayName": team}, "formation": formation, "roster": roster}


class EspnLineupFieldsTest(unittest.TestCase):
    def setUp(self):
        self.home = _side("Chelsea", "4-2-3-1", [
            _player("G", "1", "1", "Robert Sanchez", "R. Sanchez"),
            _player("RB", "2", "24", "Reece James", "R. James"),
            _player("LB", "3", "3", "Marc Cucurella", "M. Cucurella"),
            _player("LM", "4", "25", "Moises Caicedo", "M. Caicedo"),
            _player("CD-R", "5", "6", "Levi Colwill", "L. Colwill"),
            _player("CD-L", "6", "4", "Tosin Adarabioyo", "T. Adarabioyo"),
            _player("AM-R", "7", "11", "Noni Madueke", "N. Madueke"),
            _player("RM", "8", "8", "Enzo Fernandez", "E. Fernandez"),
            _player("F", "9", "15", "Nicolas Jackson", "N. Jackson"),
            _player("AM", "10", "20", "Cole Palmer", "C. Palmer"),
            _player("AM-L", "11", "10", "Mykhailo Mudryk", "M. Mudryk"),
        ])
        self.away = _side("Everton", "4-4-2", [
            _player("G", "1", "1", "Jordan Pickford", "J. Pickford"),
            _player("RB", "2", "2", "Nathan Patterson", "N. Patterson"),
            _player("LB", "3", "19", "Vitaliy Mykolenko", "V. Mykolenko"),
            _player("RM", "4", "11", "Demarai Gray", "D. Gray"),
            _player("CD-R", "5", "6", "James Tarkowski", "J. Tarkowski"),
            _player("CD-L", "6", "4", "Jarrad Branthwaite", "J. Branthwaite"),
            _player("LM", "7", "7", "Dwight McNeil", "D. McNeil"),
            _player("CM-R", "8", "16", "Abdoulaye Doucoure", "A. Doucoure"),
            _player("CM-L", "9", "8", "Amadou Onana", "A. Onana"),
            _player("CF-R", "10", "9", "Dominic Calvert-Lewin", "D. Calvert-Lewin"),
            _player("CF-L", "11", "10", "Iliman Ndiaye", "I. Ndiaye"),
        ])

    def test_fields_are_extracted(self):
        lu = INJ.espn_lineup({"rosters": [self.home, self.away]}, {})
        self.assertIsNotNone(lu)
        xi = lu["Chelsea"]["xi"]
        self.assertEqual(len(xi), 11)
        first = xi[0]
        self.assertEqual(first["name"], "Robert Sanchez")
        self.assertEqual(first["pos"], "G")
        self.assertEqual(first["jersey"], "1")          # 등번호
        self.assertEqual(first["place"], 1)             # formationPlace → int
        self.assertEqual(first["short"], "R. Sanchez")  # 짧은 이름
        self.assertEqual(lu["Chelsea"]["formation"], "4-2-3-1")

    def test_missing_jersey_and_place_are_safe(self):
        side = _side("Everton", "", [
            _player("G", None, None, "Jordan Pickford", ""),
        ] + [_player("CD", None, None, f"Player {i}", "") for i in range(10)])
        lu = INJ.espn_lineup({"rosters": [self.home, side]}, {})
        e = lu["Everton"]["xi"][0]
        self.assertIsNone(e["place"])
        self.assertEqual(e["jersey"], "")
        self.assertEqual(e["short"], "Pickford")        # shortName 없음 → 성
        self.assertEqual(lu["Everton"]["formation"], "")

    def test_bad_formation_place_is_none(self):
        side = _side("Everton", "4-4-2", [
            _player("G", "keeper", "", "Jordan Pickford", "J. Pickford"),
        ] + [_player("CD", "12", "", f"P{i}", f"P {i}") for i in range(10)])
        lu = INJ.espn_lineup({"rosters": [self.home, side]}, {})
        self.assertIsNone(lu["Everton"]["xi"][0]["place"])   # 1~11 밖 → None

    def test_lineup_needs_eleven_starters_each(self):
        short = _side("Everton", "4-4-2", [_player("G", "1", "1", "J P", "J. P")])
        self.assertIsNone(INJ.espn_lineup({"rosters": [self.home, short]}, {}))

    def test_no_rosters(self):
        self.assertIsNone(INJ.espn_lineup({}, {}))


class FplFullNameTest(unittest.TestCase):
    """부상자 목록은 화면용으로 풀네임(first_name + second_name)을 쓴다."""

    def _boot(self, **el):
        base = {"team": 1, "element_type": 4, "status": "i", "chance_of_playing_next_round": 0,
                "news": "Hamstring injury", "expected_goal_involvements": 5.0, "minutes": 900}
        base.update(el)
        return {"teams": [{"id": 1, "name": "Liverpool"}], "elements": [base]}

    def test_absences_use_first_and_second_name(self):
        boot = self._boot(first_name="Mohamed", second_name="Salah", web_name="Salah")
        players, _ = INJ.players_by_team(boot)
        av = INJ.team_availability(players[1])
        self.assertEqual(av["absences"][0]["name"], "Mohamed Salah")   # 'Salah' 가 아니라 풀네임

    def test_full_name_survives_multi_part_surname(self):
        boot = self._boot(first_name="David", second_name="Raya Martín", web_name="Raya")
        players, _ = INJ.players_by_team(boot)
        self.assertEqual(players[1][0].full, "David Raya Martín")
        self.assertEqual(players[1][0].name, "Raya")                   # 선발 XI 맞추기용 짧은 이름은 그대로

    def test_falls_back_to_web_name_without_first_name(self):
        boot = self._boot(first_name="", second_name="", web_name="J.Timber")
        players, _ = INJ.players_by_team(boot)
        self.assertEqual(players[1][0].full, "J.Timber")
        self.assertEqual(INJ.team_availability(players[1])["absences"][0]["name"], "J.Timber")


if __name__ == "__main__":
    unittest.main()
