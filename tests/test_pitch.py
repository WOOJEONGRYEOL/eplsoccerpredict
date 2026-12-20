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
NAME_TEXTS = re.compile(r'<text x="([-\d.]+)" y="([-\d.]+)"[^>]*>([^<]*)</text>')
TITLE_RE = re.compile(r'<title>(?P<name>[^<]*) \((?P<pos>[^)]*)\)</title>')


def players(svg: str) -> list[dict]:
    """SVG 에서 선수 마커의 (이름, 좌표, 표시 이름)을 뽑는다."""
    out = []
    for chunk in svg.split('<g class="pl">')[1:]:
        name = TITLE_RE.search(chunk)
        pos = PLAYER_RE.search('<g class="pl">' + chunk)
        texts = NAME_TEXTS.findall(chunk)
        lab = texts[-1] if texts else ("", "", "")
        out.append({"name": name.group("name"), "pos": name.group("pos"),
                    "x": float(pos.group("x")), "y": float(pos.group("y")),
                    "label": lab[2], "label_x": float(lab[0] or 0), "label_y": float(lab[1] or 0)})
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

    def test_unknown_positions_do_not_mix_goalkeeper_into_outfield(self):
        """포지션·formationPlace 가 모두 비어도 유일한 등번호 1번은 골키퍼로 빼낸다."""
        xi = xi_4231()
        for p in xi:
            p["pos"] = "?"
            p["place"] = None
        gk, lines = B._lines("4-2-3-1", xi)
        self.assertEqual(gk["name"], "Robert Sanchez")
        self.assertEqual(sum(len(ln) for ln in lines), 10)   # 골키퍼가 야수 줄에 섞이지 않는다
        self.assertEqual([len(ln) for ln in lines], [4, 2, 3, 1])

    def test_truly_unknown_all_eleven_is_still_placed_safely(self):
        """등번호 1번도 없을 만큼 정보가 없으면 전원을 잃지 않고 배치하되 줄 수는 유지."""
        xi = xi_4231()
        for p in xi:
            p["pos"] = "?"
            p["place"] = None
        xi[0]["jersey"] = ""                             # 등번호 1번 단서도 없음
        gk, lines = B._lines("", xi)
        self.assertIsNone(gk)
        self.assertEqual(sum(len(ln) for ln in lines), 11)

    def test_lone_unknown_position_is_goalkeeper(self):
        """10명이 일반 포지션인데 한 명만 포지션 미상이면 그 선수가 골키퍼."""
        xi = xi_4231()
        xi[0]["pos"] = "?"                               # GK 약어만 지워짐
        xi[0]["place"] = None
        gk, lines = B._lines("4-2-3-1", xi)
        self.assertEqual(gk["name"], "Robert Sanchez")
        self.assertEqual(sum(len(ln) for ln in lines), 10)

    def test_sub_placeholder_is_not_a_position(self):
        """'SUB'·'?' 는 ESPN 과도기 자리표시자 — formationPlace 로 깊이를 지어내지 않는다."""
        self.assertEqual(B._pos_layout("SUB", None), (2.0, 0.5))
        self.assertEqual(B._pos_layout("SUB", 5), (2.0, 0.5))
        self.assertEqual(B._pos_layout("?", None), (2.0, 0.5))
        self.assertEqual(B._pos_layout("", None), (2.0, 0.5))
        self.assertFalse(B._is_known_pos("SUB"))
        self.assertFalse(B._is_known_pos("?"))
        self.assertTrue(B._is_known_pos("G"))

    def test_sub_with_place_one_is_goalkeeper(self):
        """포지션이 'SUB' 로 지워져도 formationPlace 1 이면 골키퍼."""
        xi = xi_4231()
        xi[0]["pos"] = "SUB"
        gk, lines = B._lines("4-2-3-1", xi)
        self.assertEqual(gk["name"], "Robert Sanchez")
        self.assertEqual(sum(len(ln) for ln in lines), 10)

    def test_no_players(self):
        gk, lines = B._lines("4-4-2", [])
        self.assertIsNone(gk)
        self.assertEqual(lines, [])


def xi_transitional(team: str) -> list[dict]:
    """ESPN 과도기 응답 — 선발 11명의 place 가 모두 None, pos 는 athlete.position(G·D·M·F)."""
    rows = {
        "fiorentina": [
            ("G", "43", "D. de Gea", "David de Gea"),
            ("D", "33", "Viery", "Viery"),
            ("D", "3", "R. Dragusin", "Radu Dragusin"),
            ("D", "20", "\u00c1. Jim\u00e9nez", "\u00c1lex Jim\u00e9nez"),
            ("D", "2", "Dod\u00f4", "Dod\u00f4"),
            ("M", "42", "C. Inao Oula\u00ef", "Christ Inao Oula\u00ef"),
            ("M", "14", "A. Atta", "Arthur Atta"),
            ("M", "4", "M. Brescianini", "Marco Brescianini"),
            ("F", "32", "M. Pellegrino", "Mateo Pellegrino"),
            ("M", "28", "P. Gon\u00e7alves", "Pedro Gon\u00e7alves"),
            ("F", "29", "W. Gnonto", "Wilfried Gnonto"),
        ],
        "bologna": [
            ("G", "1", "L. Skorupski", "Lukasz Skorupski"),
            ("D", "16", "N. Casale", "Nicol\u00f3 Casale"),
            ("D", "3", "A. Theate", "Arthur Theate"),
            ("D", "36", "M. Darmian", "Matteo Darmian"),
            ("M", "17", "O. El Azzouzi", "Oussama El Azzouzi"),
            ("M", "6", "N. Moro", "Nikola Moro"),
            ("D", "33", "J. Miranda", "Juan Miranda"),
            ("D", "20", "N. Zortea", "Nadir Zortea"),
            ("F", "21", "J. Odgaard", "Jens Odgaard"),
            ("F", "11", "S. Mbangula", "Samuel Mbangula"),
            ("F", "28", "N. Cambiaghi", "Nicol\u00f2 Cambiaghi"),
        ],
    }[team]
    return [{"name": full, "pos": pos, "jersey": j, "place": None, "short": short, "xgi90": None}
            for pos, j, short, full in rows]


class SvgLayoutTest(unittest.TestCase):
    def setUp(self):
        self.svg = B.pitch_svg({"formation": "4-2-3-1", "xi": xi_4231()},
                               {"formation": "3-4-2-1", "xi": xi_3421()})
        self.ps = {p["name"]: p for p in players(self.svg)}

    def test_svg_envelope(self):
        self.assertTrue(self.svg.startswith("<svg"))
        self.assertIn(f'viewBox="0 0 {B.VIEW_W:.0f} {B.VIEW_H:.0f}"', self.svg)
        self.assertIn('role="img"', self.svg)
        self.assertIn("clipPath", self.svg)              # 잔디 밖으로 줄무늬가 새지 않게
        self.assertGreater(B.PW / B.PH, 1.45)             # 가로형 — 실제 그라운드 105:68 비율
        self.assertAlmostEqual(B.PW / B.PH, 105 / 68, places=1)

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

    def test_home_attacks_right_from_left_goal(self):
        """홈은 왼쪽 골문을 지키고 GK → 수비 → 공격 순으로 하프라인(오른쪽)으로 전진한다."""
        ps = self.ps
        self.assertLess(ps["Robert Sanchez"]["x"], B.PX + B.HALF * 0.2)
        self.assertLess(ps["Robert Sanchez"]["x"], ps["Levi Colwill"]["x"])
        self.assertLess(ps["Levi Colwill"]["x"], ps["Cole Palmer"]["x"])
        self.assertLess(ps["Cole Palmer"]["x"], B.PX + B.HALF + 1)      # 하프라인을 넘지 않는다

    def test_away_attacks_left_from_right_goal(self):
        """원정은 오른쪽 골문에서 홈을 마주 보고 왼쪽(하프라인)으로 전진한다."""
        ps = self.ps
        self.assertGreater(ps["Matz Sels"]["x"], B.PX + B.PW - B.HALF * 0.2)
        self.assertGreater(ps["Matz Sels"]["x"], ps["Murillo"]["x"])
        self.assertGreater(ps["Murillo"]["x"], ps["Morgan Gibbs-White"]["x"])
        self.assertGreater(ps["Morgan Gibbs-White"]["x"], B.PX + B.HALF - 1)

    def test_teams_face_each_other_across_halfway(self):
        """두 팀 공격수 사이에 하프라인이 있고, 홈 공격진이 왼쪽·원정 공격진이 오른쪽."""
        ps = self.ps
        self.assertLess(ps["Nicolas Jackson"]["x"], ps["Liam Delap"]["x"])
        self.assertGreater(ps["Nicolas Jackson"]["x"], B.PX)
        self.assertLess(ps["Liam Delap"]["x"], B.PX + B.PW)

    def test_lines_are_vertical(self):
        """한 줄(예: 백4)은 골문과 나란한 세로줄 — x가 같다."""
        xs = [self.ps[n]["x"] for n in ("Reece James", "Marc Cucurella", "Levi Colwill",
                                        "Tosin Adarabioyo")]
        self.assertEqual(len({round(x, 1) for x in xs}), 1)
        xs_away = [self.ps[n]["x"] for n in ("Murillo", "Ousmane Diomande", "Jair Cunha")]
        self.assertEqual(len({round(x, 1) for x in xs_away}), 1)

    def test_away_team_is_mirrored(self):
        """180° 돌려 놓는다 — 홈 왼쪽 수비수는 위쪽, 원정 왼쪽 수비수는 아래쪽에 그려진다."""
        ps = self.ps
        self.assertLess(ps["Marc Cucurella"]["y"], ps["Reece James"]["y"])   # 홈 LB 위
        self.assertGreater(ps["Neco Williams"]["y"], ps["Daniel Muñoz"]["y"])  # 원정 LM 아래

    def test_all_markers_inside_pitch(self):
        for p in players(self.svg):
            self.assertGreater(p["x"], B.PX + 8)
            self.assertLess(p["x"], B.PX + B.PW - 8)
            self.assertGreater(p["y"], B.PY + 8)
            self.assertLess(p["y"], B.PY + B.PH - 8)

    def test_labels_inside_pitch_and_never_overlap(self):
        """가로형은 이름이 옆 줄과 나란히 놓이므로 겹치지 않게 자리를 비켜 놓아야 한다."""
        ps = players(self.svg)
        boxes = []
        for p in ps:
            w = 0.56 * B.NAME_FS * len(p["label"])
            x = p["label_x"]
            y = p["label_y"]
            box = (x - w / 2, y - B.NAME_FS * 0.8, x + w / 2, y + B.NAME_FS * 0.25)
            self.assertGreaterEqual(box[0], B.PX - 0.5, p["label"])
            self.assertLessEqual(box[2], B.PX + B.PW + 0.5, p["label"])
            self.assertGreaterEqual(box[1], B.PY, p["label"])
            self.assertLessEqual(box[3], B.PY + B.PH, p["label"])
            boxes.append((p["label"], box))
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i][1], boxes[j][1]
                hit = not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])
                self.assertFalse(hit, f"이름 겹침: {boxes[i][0]} ↔ {boxes[j][0]}")


class TransitionalLineupLayoutTest(unittest.TestCase):
    """ESPN 이 place=None·'SUB' 로 내려준 과도기 라인업도 골키퍼가 골문 앞에 선다."""

    def setUp(self):
        self.svg = B.pitch_svg(
            {"formation": "4-3-3", "xi": xi_transitional("fiorentina")},
            {"formation": "3-4-3", "xi": xi_transitional("bologna")},
            uid="m401874836")
        self.ps = {p["name"]: p for p in players(self.svg)}

    def test_goalkeepers_stand_in_front_of_goals(self):
        self.assertAlmostEqual(self.ps["David de Gea"]["x"], B.PX + B.GK_DEPTH * B.HALF, places=1)
        self.assertAlmostEqual(self.ps["Lukasz Skorupski"]["x"], B.PX + B.PW - B.GK_DEPTH * B.HALF, places=1)
        self.assertAlmostEqual(self.ps["David de Gea"]["x"], 40.0, places=1)
        self.assertAlmostEqual(self.ps["Lukasz Skorupski"]["x"], 580.0, places=1)

    def test_goalkeepers_are_ahead_of_their_back_lines(self):
        self.assertLess(self.ps["David de Gea"]["x"], self.ps["Viery"]["x"])
        self.assertGreater(self.ps["Lukasz Skorupski"]["x"], self.ps["Nicoló Casale"]["x"])

    def test_formation_rows_are_kept(self):
        gk_h, lines_h = B._lines("4-3-3", xi_transitional("fiorentina"))
        self.assertEqual(gk_h["name"], "David de Gea")
        self.assertEqual([len(ln) for ln in lines_h], [4, 3, 3])
        gk_a, lines_a = B._lines("3-4-3", xi_transitional("bologna"))
        self.assertEqual(gk_a["name"], "Lukasz Skorupski")
        self.assertEqual([len(ln) for ln in lines_a], [3, 4, 3])

    def test_twenty_two_players_and_no_sub_in_titles(self):
        self.assertEqual(len(self.ps), 22)
        for p in self.ps.values():
            self.assertNotIn("SUB", p["pos"])
            self.assertNotEqual(p["pos"], "?")

    def test_all_players_inside_pitch(self):
        for p in self.ps.values():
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
