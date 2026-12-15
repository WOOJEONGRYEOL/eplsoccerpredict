"""그라운드 포메이션 배치 — 선발 XI 를 포메이션대로 초록 그라운드(SVG)에 놓는지.

    python3 -m unittest tests.test_pitch -v

네트워크·데이터 없이 만든 라인업 dict 로만 확인한다.
"""
from __future__ import annotations

import json
import re
import unittest

from pipeline import build_site as B


def xi_4231() -> list[dict]:
    """ESPN 실제 값과 같은 모양 — place 는 formationPlace(1~11)."""
    rows = [
        ("G", 1, "1", "R. Sanchez", "Robert Sanchez"),
        ("RB", 2, "24", "R. James", "Reece James"),
        ("LB", 3, "3", "M. Cucurella", "Marc Cucurella"),
        ("LM", 4, "25", "M. Caicedo", "Moises Caicedo"),
        ("CD-R", 5, "6", "L. Colwill", "Levi Colwill"),
        ("CD-L", 6, "4", "T. Adarabioyo", "Tosin Adarabioyo"),
        ("AM-R", 7, "11", "N. Madueke", "Noni Madueke"),
        ("RM", 8, "8", "E. Fernandez", "Enzo Fernandez"),
        ("F", 9, "15", "N. Jackson", "Nicolas Jackson"),
        ("AM", 10, "20", "C. Palmer", "Cole Palmer"),
        ("AM-L", 11, "10", "M. Mudryk", "Mykhailo Mudryk"),
    ]
    return [{"name": full, "pos": pos, "jersey": j, "place": place, "short": short, "xgi90": None}
            for pos, place, j, short, full in rows]


def xi_3421() -> list[dict]:
    rows = [
        ("G", 1, "26", "M. Sels", "Matz Sels"),
        ("RM", 2, "27", "D. Muñoz", "Daniel Muñoz"),
        ("LM", 3, "3", "N. Williams", "Neco Williams"),
        ("CD-L", 4, "5", "Murillo", "Murillo"),
        ("CD", 5, "2", "O. Diomande", "Ousmane Diomande"),
        ("CD-R", 6, "23", "J. Cunha", "Jair Cunha"),
        ("CM-R", 7, "22", "R. Yates", "Ryan Yates"),
        ("CM-L", 8, "21", "X. Schlager", "Xaver Schlager"),
        ("F", 9, "19", "L. Delap", "Liam Delap"),
        ("CF-R", 10, "14", "D. Ndoye", "Dan Ndoye"),
        ("CF-L", 11, "10", "M. Gibbs-White", "Morgan Gibbs-White"),
    ]
    return [{"name": full, "pos": pos, "jersey": j, "place": place, "short": short, "xgi90": None}
            for pos, place, j, short, full in rows]


PLAYER_RE = re.compile(r'<g class="pl"><title>(?P<name>[^<]*)</title>'
                       r'<circle cx="(?P<x>[-\d.]+)" cy="(?P<y>[-\d.]+)"')
NAME_RE = re.compile(r'stroke-linejoin="round">(?P<label>[^<]*)</text></g>')
TITLE_RE = re.compile(r'<title>(?P<name>[^<]*) \((?P<pos>[^)]*)\)</title>')


def players(svg: str) -> list[dict]:
    """SVG 에서 선수 마커의 (이름, 좌표, 표시 이름)을 뽑는다."""
    out = []
    for chunk in svg.split('<g class="pl">')[1:]:
        name = TITLE_RE.search(chunk)
        pos = PLAYER_RE.search('<g class="pl">' + chunk)
        lab = NAME_RE.search(chunk)
        out.append({"name": name.group("name"), "pos": name.group("pos"),
                    "x": float(pos.group("x")), "y": float(pos.group("y")),
                    "label": lab.group("label") if lab else ""})
    return out


class LineSplitTest(unittest.TestCase):
    def test_formation_rows(self):
        gk, lines = B._lines("4-2-3-1", xi_4231())
        self.assertEqual(gk["name"], "Robert Sanchez")
        self.assertEqual([len(ln) for ln in lines], [4, 2, 3, 1])
        # 수비 줄은 왼쪽(LB) → 오른쪽(RB)
        self.assertEqual([p["pos"] for p in lines[0]], ["LB", "CD-L", "CD-R", "RB"])
        self.assertEqual([p["pos"] for p in lines[2]], ["AM-L", "AM", "AM-R"])

    def test_back_three_rows(self):
        gk, lines = B._lines("3-4-2-1", xi_3421())
        self.assertEqual([len(ln) for ln in lines], [3, 4, 2, 1])
        self.assertEqual([p["pos"] for p in lines[0]], ["CD-L", "CD", "CD-R"])
        self.assertEqual([p["pos"] for p in lines[1]], ["LM", "CM-L", "CM-R", "RM"])

    def test_formation_string_missing_falls_back_to_three_lines(self):
        gk, lines = B._lines("", xi_4231())
        self.assertIsNotNone(gk)
        self.assertEqual(sum(len(ln) for ln in lines), 10)
        self.assertEqual(len(lines), 3)          # 수비 · 미드필드 · 공격
        self.assertEqual(len(lines[0]), 4)
        self.assertEqual(len(lines[-1]), 1)

    def test_formation_counts_mismatch_is_scaled(self):
        """포메이션 문자열과 선수 수가 어긋나도 10명을 모두 배치한다."""
        gk, lines = B._lines("4-4-2", xi_4231())        # 4-4-2 인데 실제는 4-2-3-1 모양
        self.assertEqual(sum(len(ln) for ln in lines), 10)
        self.assertEqual([len(ln) for ln in lines], [4, 4, 2])

    def test_goalkeeper_found_by_place_when_position_unknown(self):
        xi = xi_4231()
        xi[0]["pos"] = "?"                              # 포지션 약어가 없다
        gk, lines = B._lines("4-2-3-1", xi)
        self.assertEqual(gk["name"], "Robert Sanchez")   # formationPlace 1 → 골키퍼
        self.assertEqual(sum(len(ln) for ln in lines), 10)

    def test_unknown_position_still_placed(self):
        xi = xi_4231()
        for p in xi:
            p["pos"] = "?"
            p["place"] = None
        gk, lines = B._lines("", xi)
        self.assertEqual(sum(len(ln) for ln in lines), 11)   # GK 판별 불가 → 전원 야수 취급

    def test_no_players(self):
        gk, lines = B._lines("4-4-2", [])
        self.assertIsNone(gk)
        self.assertEqual(lines, [])


class SvgLayoutTest(unittest.TestCase):
    def setUp(self):
        self.svg = B.pitch_svg({"formation": "4-2-3-1", "xi": xi_4231()},
                               {"formation": "3-4-2-1", "xi": xi_3421()})

    def test_svg_envelope(self):
        self.assertTrue(self.svg.startswith("<svg"))
        self.assertIn('viewBox="0 0 380 600"', self.svg)
        self.assertIn('role="img"', self.svg)
        self.assertIn("clipPath", self.svg)              # 잔디 밖으로 줄무늬가 새지 않게

    def test_twenty_two_markers(self):
        ps = players(self.svg)
        self.assertEqual(len(ps), 22)
        self.assertEqual(len({p["name"] for p in ps}), 22)

    def test_jersey_numbers_are_drawn(self):
        for n in ("24", "3", "15", "26", "19"):        # 홈·원정 등번호
            self.assertIn(f'font-weight="700" fill="#fff">{n}</text>', self.svg)

    def test_names_are_drawn(self):
        labels = {p["name"]: p["label"] for p in players(self.svg)}
        self.assertEqual(labels["Reece James"], "James")
        self.assertEqual(labels["Nicolas Jackson"], "Jackson")
        self.assertEqual(labels["Matz Sels"], "Sels")
        self.assertEqual(labels["Morgan Gibbs-White"], "Gibbs-White")   # 11자까지는 그대로
        self.assertEqual(B._short_label({"short": "K. Dewsbury-Hall"}), "Dewsbury-H…")

    def test_home_is_on_top_away_on_bottom(self):
        ps = {p["name"]: p for p in players(self.svg)}
        self.assertLess(ps["Robert Sanchez"]["y"], 60)          # 홈 GK 위쪽
        self.assertGreater(ps["Matz Sels"]["y"], 540)           # 원정 GK 아래쪽
        self.assertLess(ps["Levi Colwill"]["y"], ps["Cole Palmer"]["y"])   # 수비 < 공격
        self.assertGreater(ps["Murillo"]["y"], ps["Morgan Gibbs-White"]["y"])

    def test_lines_are_horizontal(self):
        ps = {p["name"]: p for p in players(self.svg)}
        back_four = [ps[n]["y"] for n in ("Reece James", "Marc Cucurella", "Levi Colwill",
                                         "Tosin Adarabioyo")]
        self.assertEqual(len(set(round(y, 1) for y in back_four)), 1)

    def test_away_team_is_mirrored(self):
        """원정 팀 왼쪽 수비수는 관중석 기준 오른쪽에 그려진다(같은 골문 쪽에서 본 배치)."""
        ps = {p["name"]: p for p in players(self.svg)}
        self.assertGreater(ps["Neco Williams"]["x"], ps["Daniel Muñoz"]["x"])   # LM vs RM
        home_lb, home_rb = ps["Marc Cucurella"]["x"], ps["Reece James"]["x"]
        self.assertLess(home_lb, home_rb)

    def test_all_markers_inside_pitch(self):
        for p in players(self.svg):
            self.assertGreater(p["x"], B.PX + 8)
            self.assertLess(p["x"], B.PX + B.PW - 8)
            self.assertGreater(p["y"], B.PY + 8)
            self.assertLess(p["y"], B.PY + B.PH - 8)


class PitchBlockTest(unittest.TestCase):
    def test_notice_when_lineup_missing(self):
        block = B.pitch_block(1, None, None)
        self.assertIn("선발 XI 공개 시(킥오프 약 70분 전)", block)
        self.assertIn("그라운드 포메이션 배치가 여기에 자동 표시됩니다", block)
        self.assertNotIn("<svg", block)

    def test_block_has_title_formation_and_legend(self):
        block = B.pitch_block(152, {"formation": "4-2-3-1", "xi": xi_4231()},
                              {"formation": "3-4-2-1", "xi": xi_3421()},
                              home_name="첼시", away_name="노팅엄 포리스트")
        self.assertIn("🏟 그라운드 포메이션", block)
        self.assertIn("등번호 · 이름", block)
        self.assertIn("<svg", block)
        self.assertIn("첼시", block)
        self.assertIn("4-2-3-1", block)
        self.assertIn("3-4-2-1", block)
        self.assertEqual(len(players(block)), 22)

    def test_one_side_only_draws_eleven(self):
        block = B.pitch_block(153, {"formation": "4-2-3-1", "xi": xi_4231()}, None,
                              home_name="첼시", away_name="에버턴")
        self.assertEqual(len(players(block)), 11)
        self.assertIn("포메이션 미상", block)      # 원정 쪽은 라인업 없음

    def test_unique_clip_ids_per_match(self):
        a = B.pitch_block(1, {"formation": "4-2-3-1", "xi": xi_4231()}, None)
        b = B.pitch_block(2, {"formation": "4-2-3-1", "xi": xi_4231()}, None)
        self.assertIn("clipm1", a)
        self.assertIn("clipm2", b)


class RenderPitchTest(unittest.TestCase):
    def _payload(self):
        return {
            "gameweek": {"name": "Gameweek 16", "id": 16}, "season": "2026-27",
            "updated_kst": "2026-12-15 22:00", "matches": [
                {"id": 152, "home": "Chelsea", "away": "Everton", "kst": "12.20 (일) 00:00",
                 "p": {"h": .4, "d": .3, "a": .3}, "p_dc": {"h": .4, "d": .3, "a": .3},
                 "p_lgbm": {"h": .4, "d": .3, "a": .3}, "lambda": {"h": 1.4, "a": 1.2},
                 "scores": [], "state": "lineup", "market": None},
                {"id": 153, "home": "Leeds", "away": "Fulham", "kst": "12.20 (일) 00:00",
                 "p": {"h": .4, "d": .3, "a": .3}, "p_dc": {"h": .4, "d": .3, "a": .3},
                 "p_lgbm": {"h": .4, "d": .3, "a": .3}, "lambda": {"h": 1.4, "a": 1.2},
                 "scores": [], "state": "injury", "market": None},
            ],
            "teams": {
                "Chelsea": {"name": "Chelsea", "ko": "첼시", "form": [], "inj": {"absences": []},
                            "lineup": {"formation": "4-2-3-1", "xi": xi_4231()}},
                "Everton": {"name": "Everton", "ko": "에버턴", "form": [], "inj": {"absences": []},
                            "lineup": {"formation": "3-4-2-1", "xi": xi_3421()}},
                "Leeds": {"name": "Leeds", "ko": "리즈", "form": [], "inj": {"absences": []},
                          "lineup": None},
                "Fulham": {"name": "Fulham", "ko": "풀럼", "form": [], "inj": {"absences": []},
                           "lineup": None},
            },
        }

    def test_render_embeds_pitch_for_lineup_matches_only(self):
        html = B.render(self._payload())
        m = re.search(r'<script id="pitches" type="application/json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(m)
        pitches = json.loads(m.group(1))
        self.assertEqual(list(pitches), ["152"])
        self.assertIn("clipm152", pitches["152"])
        self.assertIn("첼시", pitches["152"])

    def test_render_without_lineups_has_empty_pitch_map(self):
        p = self._payload()
        for t in p["teams"].values():
            t["lineup"] = None
        html = B.render(p)
        m = re.search(r'<script id="pitches" type="application/json">(.*?)</script>', html, re.S)
        self.assertEqual(json.loads(m.group(1)), {})
        self.assertIn("선발 XI 공개 시(킥오프 약 70분 전)", html)   # 안내 문구는 템플릿에 있음

    def test_card_inserts_pitch_box(self):
        html = B.render(self._payload())
        self.assertIn("${pitchBox(m)}", html)
        self.assertIn("const PITCH = ", html)
        self.assertIn("PITCH[m.id] ||", html)


if __name__ == "__main__":
    unittest.main()
