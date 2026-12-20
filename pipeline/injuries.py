"""FPL 부상·출전가능률 + ESPN 선발 라인업 반영.

- FPL bootstrap: 선수별 status('a' 가용, 'd' 출전 불확실, 'i' 부상, 's' 정지, 'u' 미등록),
  chance_of_playing_next_round, news, 시즌 누적 expected_goal_involvements(xGI)
  → 팀별 '결손 전력 비중' = Σ (1-출전가능률) × 선수 기여도 / Σ 기여도
- ESPN summary: 경기 ~1시간 전 공개되는 선발 11명·포메이션
  → 선발 XI 의 xGI 기반 전력 / 최상 11명 기준 전력 = 선발 비율
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

import numpy as np

from . import config as C

POS = {1: "GK", 2: "DF", 3: "MF", 4: "FW"}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return "".join(ch for ch in s.lower() if ch.isalnum())
STATUS_KO = {"a": "가용", "d": "출전 불확실", "i": "부상", "s": "정지", "u": "결장", "n": "미등록"}


def _num(v, default=0.0) -> float:
    try:
        if v is None or v == "":
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


@dataclass
class Player:
    name: str      # FPL web_name(짧은 표기) — 선발 XI 이름 맞추기에 쓴다
    full: str      # 화면에 보여 줄 풀네임(first_name + second_name)
    last: str
    pos: str
    status: str
    chance: int
    news: str
    xgi: float
    minutes: int
    strength: float


def players_by_team(boot: dict) -> tuple[dict[int, list[Player]], dict[int, dict]]:
    teams = {t["id"]: t for t in boot["teams"]}
    out: dict[int, list[Player]] = {tid: [] for tid in teams}
    for e in boot["elements"]:
        last_name = (e.get("second_name") or e.get("web_name") or "").strip()
        first_name = (e.get("first_name") or "").strip()
        shown = (e.get("web_name") or last_name).strip()
        # 화면에는 풀네임 — FPL 은 이름(first)·성(second)을 따로 준다. 없으면 web_name 그대로.
        full_name = " ".join(x for x in (first_name, last_name) if x).strip() or shown
        xgi = _num(e.get("expected_goal_involvements"))
        mins = int(_num(e.get("minutes")))
        # 기여도: 시즌 xGI + 출전시간 가중(수비수·GK 도 반영) — 시즌 누적 기여도
        strength = xgi + 0.05 * (mins / 90.0)
        status = e.get("status") or "a"
        chance = e.get("chance_of_playing_next_round")
        if chance is None:
            chance = 100 if status == "a" else (50 if status == "d" else 0)
        out[e["team"]].append(Player(
            name=shown, full=full_name, last=last_name, pos=POS.get(e.get("element_type"), "?"),
            status=status, chance=int(chance), news=(e.get("news") or "").strip(),
            xgi=xgi, minutes=mins, strength=strength,
        ))
    return out, teams


def team_availability(players: list[Player]) -> dict:
    """결손 비중·주요 결장자. chance<100 이면 (1-chance) 만큼 전력 손실로 본다."""
    total = sum(p.strength for p in players) or 1.0
    missing = 0.0
    key: list[dict] = []
    for p in players:
        if p.chance >= 100 and p.status == "a":
            continue
        w = (1.0 - p.chance / 100.0) * p.strength
        missing += w
        if w > 0:
            key.append({"name": p.full or p.name, "pos": p.pos, "status": p.status,
                        "chance": p.chance, "news": p.news[:70],
                        "weight": round(w / total, 4)})
    key.sort(key=lambda d: -d["weight"])
    return {
        "missing_share": float(min(missing / total, 0.6)),
        "absences": key[:5],
        "n_out": sum(1 for p in players if p.chance == 0),
        "n_doubt": sum(1 for p in players if 0 < p.chance < 100),
    }


def _int_or_none(value) -> int | None:
    """ESPN 이 문자열('5')로 주는 formationPlace 를 정수로. 없거나 이상하면 None."""
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 11 else None


def _jersey(value) -> str:
    """등번호 — ESPN 은 '1' 같은 문자열로 준다. 등번호가 없으면 빈 문자열."""
    s = str(value if value is not None else "").strip()
    return s if s else ""


_BAD_POS = {"SUB", "?", "N/A", "NA", "-", "NONE"}


def _valid_pos(value) -> str:
    """선발 선수의 포지션 약어 — ESPN 이 세부 배치(formationPlace) 공개 전 과도기
    응답에서 선발 11명 전원의 position.abbreviation 을 'SUB' 로 내려줄 때가 있다.
    'SUB' 같은 자리표시자는 유효한 포지션으로 쓰지 않는다."""
    s = str(value or "").strip()
    return "" if s.upper() in _BAD_POS else s

def _short_name(athlete: dict, full: str) -> str:
    """그라운드에 적을 짧은 이름 — shortName('B. Verbruggen'), 없으면 성, 그다음 마지막 토막."""
    for key in ("shortName", "lastName"):
        v = str(athlete.get(key) or "").strip()
        if v:
            return v
    parts = [t for t in full.split() if t]
    return parts[-1] if parts else full


def espn_lineup(summary: dict, players_by_fd: dict[str, list[Player]],
                espn2fd: dict | None = None) -> dict | None:
    """ESPN summary 에서 선발 11명·포메이션. 미공개면 None.

    선수마다 그라운드 배치에 필요한 것을 함께 남긴다.
      name  전체 이름         pos   ESPN 포지션 약어(G·LB·CD-L·AM·F …)
      jersey 등번호           place formationPlace(1~11, 없으면 None)
      short 그라운드에 적을 짧은 이름
    """
    mapping = espn2fd or C.ESPN2FD
    rosters = summary.get("rosters") or []
    res = {}
    for r in rosters:
        side_name = (r.get("team") or {}).get("displayName")
        roster = r.get("roster") or []
        starters = [x for x in roster if x.get("starter") is True]
        if side_name is None or len(starters) != 11:
            continue
        fd_name = mapping.get(side_name, side_name)
        squad = players_by_fd.get(fd_name, [])
        by_name = {}
        for p in squad:
            for key in {_norm(t) for t in p.last.split()} | {_norm(p.name), _norm(p.last)}:
                if key:
                    by_name.setdefault(key, p)
        played = [p.strength for p in squad if p.minutes > 0]
        default = float(np.mean(played)) if played else 0.3
        xi = []
        strength = 0.0
        for s in starters:
            athlete = s.get("athlete") or {}
            full = (athlete.get("displayName") or "").strip()
            p = None
            for tok in reversed(full.split()):
                p = by_name.get(_norm(tok))
                if p:
                    break
            # 경기 전 ESPN 이 세부 배치를 채우기 전에는 선발 선수의 position 이 "SUB"
            # 로 내려온다 → 그때는 athlete.position(G·D·M·F) → FPL 포지션 순으로 대신한다.
            pos = (_valid_pos((s.get("position") or {}).get("abbreviation"))
                   or _valid_pos((athlete.get("position") or {}).get("abbreviation"))
                   or _valid_pos(p.pos if p else "")
                   or "?")
            xi.append({"name": full, "pos": pos,
                       "jersey": _jersey(s.get("jersey", athlete.get("jersey"))),
                       "place": _int_or_none(s.get("formationPlace")),
                       "short": _short_name(athlete, full),
                       "xgi90": round(p.strength, 3) if p else None})
            strength += p.strength if p else default
        res[side_name] = {"formation": r.get("formation") or "", "xi": xi,
                          "strength": strength}
    if len(res) != 2:
        return None
    return res


def lineup_ratio(lineup_side: dict, players: list[Player]) -> float:
    """선발 XI 전력 / 최상 11명 전력 (0~1). 로테이션·주전 결장이면 1보다 작아진다."""
    if not players:
        return 1.0
    best = sorted((p.strength for p in players), reverse=True)[:11]
    base = sum(best) or 1.0
    return float(np.clip(lineup_side["strength"] / base, 0.5, 1.05))


def sg_team_availability(players: list[dict], team_matches: int, team_goals: int) -> dict:
    """SportsGambler 부상·징계 목록 -> 결손 전력 비중·주요 결장자.

    출전 가능 확률은 결장(부상·징계)=0%, 의심=50%. 선수 기여도는 올 시즌
    경기 수·골·도움에서 추정하고(0.06×경기 + 0.45×골 + 0.30×도움), 팀 전체
    기여도는 시즌 경기 수·팀 득점으로 어림한다(엔트리 16명 기준).
    """
    m = max(int(team_matches or 0), 1)
    squad_total = 0.06 * m * 16 + 0.45 * max(int(team_goals or 0), 0) \
        + 0.30 * 0.7 * max(int(team_goals or 0), 0)
    squad_total = max(squad_total, 1.0)
    missing = 0.0
    key: list[dict] = []
    n_out = n_doubt = 0
    for p in players or []:
        chance = int(p.get("chance") or 0)
        strength = 0.06 * float(p.get("matches") or 0) + 0.45 * float(p.get("goals") or 0) \
            + 0.30 * float(p.get("assists") or 0)
        if p.get("matches"):
            strength = max(strength, 0.15)
        w = (1.0 - chance / 100.0) * strength
        missing += w
        if chance == 0:
            n_out += 1
        elif chance < 100:
            n_doubt += 1
        if w > 0:
            key.append({"name": p.get("name"), "pos": p.get("pos"), "status": p.get("status"),
                        "chance": chance, "news": p.get("news", "")[:70],
                        "weight": round(w / squad_total, 4)})
    key.sort(key=lambda d: -d["weight"])
    return {
        "missing_share": float(min(missing / squad_total, 0.6)),
        "absences": key[:5],
        "n_out": n_out, "n_doubt": n_doubt,
    }


def attack_multiplier(missing_share: float, lineup_ratio_value: float | None,
                      base_missing: float = 0.10, base_ratio: float = 0.965) -> tuple[float, str]:
    """부상·선발을 공격 기대득점(λ) 배수로 환산. 과반응 방지로 제곱근·클립."""
    avail = max(1.0 - missing_share, 0.4)
    m = (avail / (1.0 - base_missing)) ** C.INJURY_POWER
    why = "부상"
    if lineup_ratio_value is not None:
        m *= (max(lineup_ratio_value, 0.6) / base_ratio) ** C.LINEUP_POWER
        why = "부상+선발"
    m = float(np.clip(m, *C.ADJ_CLIP))
    return m, why
