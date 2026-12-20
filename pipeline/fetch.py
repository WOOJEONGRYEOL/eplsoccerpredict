"""외부 데이터 수집 (API 키 불필요).

소스
- Football-Data.co.uk E0/SP1/I1/D1.csv : 결과·슈팅·코너·배당(최신 시즌은 xG 포함)
- FPL 공식 API (EPL)                 : 팀/선수 상태(부상·출전가능률·xGI), 경기 일정
- ClubElo 미러(xgabora)              : 일자별 Elo (ENG·ESP·ITA 등 국가별 필터)
- ESPN 공개 API                     : 일정·선발 XI·포메이션, 참고 배당
- SportsGambler (라리가·세리에 A·분데스리가) : 부상·징계 목록(포지션·경기/골/도움·결장 사유·복귀일)
"""
from __future__ import annotations

import io
import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape

import pandas as pd

from . import config as C

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")

FPL_API = "https://fantasy.premierleague.com/api"
# site.api.espn.com 은 AkamaiGHost 403 을 돌려줄 때가 있어 web 호스트로 통일한다(둘은 같은 응답).
ESPN_BASE = "https://site.web.api.espn.com/apis/site/v2/sports/soccer/{league}"
ESPN_CORE = "https://sports.core.api.espn.com/v2/sports/soccer/leagues/{league}/events"
FD_URL = "https://www.football-data.co.uk/mmz4281/{code}/{slug}.csv"
ELO_URL = "https://raw.githubusercontent.com/xgabora/Club-Football-Match-Data/main/data/EloRatings.csv"

# Football-Data 팀명 -> ClubElo 팀명 (다른 이름만)
CLUBELO_ALIAS = {"Nott'm Forest": "Nottm Forest", "Coventry": "Coventry", "Hull": "Hull",
                 "MGladbach": "M'gladbach"}          # ClubElo 는 뮌헨글라트바흐를 옛 표기(MGladbach)로도 적는다


class SourceError(RuntimeError):
    pass


# 마지막 FPL 요청 결과 — run.py 가 '실시간/캐시/실패'를 로그·경고에 남긴다.
FPL_STATUS: dict = {"source": None, "fetched_at": None, "error": None}
# SportsGambler 요청 결과(리그별)
SG_STATUS: dict[str, dict] = {}


def fpl_status() -> dict:
    return dict(FPL_STATUS)


def sg_status(league: str) -> dict:
    return dict(SG_STATUS.get(league, {"source": None, "fetched_at": None, "error": None}))


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _read_cache(path: str) -> dict | None:
    """저장된 마지막 성공 응답. 없거나 깨졌으면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(obj, dict) or "data" not in obj:
        return None
    return obj


def _write_cache(path: str, data) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"fetched_at": _now_iso(), "data": data}, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass          # 캐시는 보조 수단 — 실패해도 파이프라인은 계속한다.


def get(url: str, tries: int = 3, timeout: int = 45) -> str:
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Accept": "application/json,text/csv,*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8-sig", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise SourceError(f"GET 실패 {url}: {last}")


def season_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


# ---------------------------------------------------------------- Football-Data
def fd_results(code: str, slug: str = "E0") -> pd.DataFrame:
    """Football-Data 한 시즌 CSV. 결과·xG(있으면)·슈팅·코너·평균 배당을 함께 돌려준다."""
    txt = get(FD_URL.format(code=code, slug=slug)).lstrip("\ufeff")
    df = pd.read_csv(io.StringIO(txt))
    df.columns = [c.strip() for c in df.columns]
    need = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]
    for c in need:
        if c not in df.columns:
            raise SourceError(f"Football-Data 컬럼 누락: {c}")
    df["Time"] = df.get("Time", pd.Series([""] * len(df))).fillna("").astype(str)
    df["date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
    df = df[df["date"].notna()].copy()
    df["Time"] = df["Time"].replace("", "00:00")
    df["kickoff"] = pd.to_datetime(df["date"].dt.strftime("%Y-%m-%d") + " " + df["Time"],
                                   errors="coerce").fillna(df["date"])
    for c in ("HxG", "AxG", "HST", "AST", "HS", "AS", "HC", "AC", "AvgH", "AvgD", "AvgA",
              "B365H", "B365D", "B365A"):
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    df["FTHG"] = pd.to_numeric(df["FTHG"], errors="coerce")
    df["FTAG"] = pd.to_numeric(df["FTAG"], errors="coerce")
    out = df[["date", "kickoff", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HxG", "AxG",
              "HST", "AST", "HS", "AS", "HC", "AC", "AvgH", "AvgD", "AvgA",
              "B365H", "B365D", "B365A"]].copy()
    # 배당은 마감 평균(Avg)이 없으면 Bet365 로 대신한다(오래된 시즌).
    for k, alt in (("AvgH", "B365H"), ("AvgD", "B365D"), ("AvgA", "B365A")):
        out[k] = out[k].where(out[k].notna(), out[alt])
    return out


# ---------------------------------------------------------------- FPL
def _fpl_json(endpoint: str, cache_path: str):
    """FPL 응답을 받아 캐시에 남기고, 실패(403·타임아웃 등)하면 마지막 캐시로 대체한다."""
    url = f"{FPL_API}/{endpoint}/"
    try:
        data = json.loads(get(url))
    except Exception as e:  # noqa: BLE001
        cached = _read_cache(cache_path)
        if cached is None:
            FPL_STATUS.update(source="fail", fetched_at=None, error=str(e))
            raise SourceError(f"FPL {endpoint} 수집 실패({e}) — 캐시 없음") from e
        FPL_STATUS.update(source="cache", fetched_at=cached.get("fetched_at"), error=str(e))
        return cached["data"]
    _write_cache(cache_path, data)
    FPL_STATUS.update(source="live", fetched_at=_now_iso(), error=None)
    return data


def fpl_bootstrap() -> dict:
    return _fpl_json("bootstrap-static", C.FPL_BOOT_CACHE)


def fpl_fixtures() -> list[dict]:
    return _fpl_json("fixtures", C.FPL_FIX_CACHE)


# ---------------------------------------------------------------- ClubElo
def clubelo(country: str = "ENG") -> pd.DataFrame:
    txt = get(ELO_URL, timeout=90).lstrip("\ufeff")
    df = pd.read_csv(io.StringIO(txt))
    df.columns = [c.strip('"') for c in df.columns]
    df = df[df["country"] == country][["date", "club", "elo"]].copy()
    df["club"] = df["club"].replace(CLUBELO_ALIAS)
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values(["club", "date"]).reset_index(drop=True)


def clubelo_clubs(clubs: set[str]) -> pd.DataFrame:
    """ClubElo 미러에서 지정한 클럽들만 골라 돌려준다(UEFA 구단 Elo — 국가 필터 대신 클럽 필터)."""
    txt = get(ELO_URL, timeout=90).lstrip("\ufeff")
    df = pd.read_csv(io.StringIO(txt))
    df.columns = [c.strip('"') for c in df.columns]
    df["club"] = df["club"].astype(str).str.strip()
    df = df[df["club"].isin(clubs)][["date", "club", "elo"]].copy()
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values(["club", "date"]).reset_index(drop=True)


# ---------------------------------------------------------------- ESPN
def espn_scoreboard(date_str: str, league: str = "eng.1") -> list[dict]:
    try:
        d = json.loads(get(ESPN_BASE.format(league=league) + f"/scoreboard?dates={date_str}"))
    except Exception:  # noqa: BLE001
        return []
    return d.get("events", []) or []


def espn_summary(event_id: str, league: str = "eng.1") -> dict:
    try:
        return json.loads(get(ESPN_BASE.format(league=league) + f"/summary?event={event_id}"))
    except Exception:  # noqa: BLE001
        return {}


def _parse_espn_event(ev: dict, league: str) -> dict | None:
    """ESPN scoreboard 이벤트 -> 표준 경기 정보. 팀명은 Football-Data 표기로 바꾼다."""
    mp = C.LEAGUES[league]["espn2fd"]
    try:
        comp = ev["competitions"][0]
        sides: dict[str, dict] = {}
        for c in comp["competitors"]:
            nm = (c.get("team") or {}).get("displayName") or ""
            ha = c.get("homeAway")
            if not nm or ha not in ("home", "away"):
                continue
            sides[ha] = {
                "fd": mp.get(nm, nm), "espn": nm,
                "logo": (c.get("team") or {}).get("logo") or "",
                "form": c.get("form") or "",
                "score": c.get("score"),
                "winner": bool(c.get("winner")),
            }
        if "home" not in sides or "away" not in sides:
            return None
        st = ((ev.get("status") or {}).get("type") or {})
        return {
            "id": str(ev.get("id")),
            "kickoff_utc": ev.get("date"),
            "home": sides["home"]["fd"], "away": sides["away"]["fd"],
            "home_logo": sides["home"]["logo"], "away_logo": sides["away"]["logo"],
            "home_espn": sides["home"]["espn"], "away_espn": sides["away"]["espn"],
            "state": st.get("state") or "pre",
            "completed": bool(st.get("completed")),
            "home_score": sides["home"].get("score"), "away_score": sides["away"].get("score"),
            "short": ev.get("shortName") or ev.get("name") or "",
            "season_year": (ev.get("season") or {}).get("year"),
            "stage_slug": (ev.get("season") or {}).get("slug") or "",
        }
    except (KeyError, IndexError, TypeError):
        return None


def espn_upcoming_round(league: str, now: datetime, horizon_days: int = 12,
                        size: int = 10) -> list[dict]:
    """지금 이후 가장 가까운 라운드(기본 10경기) 일정을 ESPN 스코어보드에서 모은다."""
    days = [(now + timedelta(days=d)).strftime("%Y%m%d") for d in range(0, horizon_days + 1)]
    events: dict[str, dict] = {}
    for day in days:
        for ev in espn_scoreboard(day, league):
            p = _parse_espn_event(ev, league)
            if not p:
                continue
            try:
                ko = datetime.fromisoformat(p["kickoff_utc"].replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if ko < now or p["state"] != "pre":
                continue
            events[p["id"]] = p
    out = sorted(events.values(), key=lambda x: x["kickoff_utc"])
    return out[:size]


def espn_regular_score(summary: dict, final_home: int, final_away: int) -> tuple[int, int] | None:
    """연장(AET)·승부차기(PEN) 경기의 90분 정규시간 스코어를 summary 에서 뽑는다.

    ESPN 의 competitors[].score 는 연장 골까지 더해져 있어 그대로 쓰면 승무패가 왜곡된다.
    1) keyEvents 의 득점(period 1·2=정규, 3·4=연장, shootout 제외) 합이 최종 점수와 맞으면 그 정규시간 득점.
    2) 아니면 linescores(전·후반 합)가 최종 점수와 맞을 때 그 합.
    둘 다 맞지 않으면 None(해석 불가).
    """
    hdr = (summary.get("header") or {}).get("competitions") or []
    if not hdr:
        return None
    c0 = hdr[0]
    ids: dict[str, str] = {}
    sides: dict[str, dict] = {}
    for c in c0.get("competitors") or []:
        ha = c.get("homeAway")
        if ha not in ("home", "away"):
            continue
        tid = str((c.get("team") or {}).get("id") or "")
        if tid:
            ids[tid] = ha
        sides[ha] = c
    if "home" not in sides or "away" not in sides:
        return None
    # 1) keyEvents
    reg = {"home": 0, "away": 0}
    et = {"home": 0, "away": 0}
    has_keys = False
    for k in summary.get("keyEvents") or []:
        if not k.get("scoringPlay"):
            continue
        has_keys = True
        side = ids.get(str((k.get("team") or {}).get("id") or ""))
        if side not in reg:
            continue
        per = (k.get("period") or {}).get("number")
        if k.get("shootout"):
            continue
        if per in (1, 2):
            reg[side] += 1
        elif per in (3, 4):
            et[side] += 1
    if has_keys and reg["home"] + et["home"] == final_home and reg["away"] + et["away"] == final_away:
        return reg["home"], reg["away"]
    # 2) linescores
    ls = {}
    for ha in ("home", "away"):
        vals = []
        for x in sides[ha].get("linescores") or []:
            try:
                vals.append(float(x.get("displayValue")))
            except (TypeError, ValueError):
                vals.append(None)
        ls[ha] = vals
    hl, al = ls["home"], ls["away"]
    if (len(hl) >= 4 and len(al) >= 4
            and all(v is not None and v >= 0 for v in hl[:4] + al[:4])
            and sum(hl[:4]) == final_home and sum(al[:4]) == final_away):
        return int(sum(hl[:2])), int(sum(al[:2]))
    return None


def _stage_group(slug: str) -> str:
    s = str(slug or "").lower()
    if s in ("knockout-round-playoffs", "round-of-32", "round-of-16", "quarterfinals", "semifinals",
             "final", "round-of-16-playoffs", "third-place") or any(w in s for w in ("round-of", "quarter", "semi", "final", "knockout")):
        return "knockout"
    if any(w in s for w in ("qualifying", "preliminary", "playoff", "play-off")):
        return "qualifying"
    if any(w in s for w in ("group-stage", "league-phase")):
        return "league"
    return "other"


def _leg_of(comp: dict) -> int:
    notes = comp.get("notes") or []
    note = ""
    if notes:
        note = str(notes[0].get("headline") or notes[0].get("text") or "")
    if note.startswith("1st Leg"):
        return 1
    if note.startswith("2nd Leg"):
        return 2
    return 0


def espn_uefa_results(league: str, now: datetime, days_back: int = 10) -> list[dict]:
    """최근 며칠 사이 끝난 UEFA 경기 — 90분 정규시간 스코어로. history 갱신과 채점에 같이 쓴다.

    track.grade 가 받는 FPL 모양 키(id·kickoff_time·team_h_score·team_a_score·finished)와
    history 에 넣을 팀명·단계 정보를 함께 담는다.
    """
    mp = C.LEAGUES[league]["espn2fd"]
    days = [(now - timedelta(days=d)).strftime("%Y%m%d") for d in range(0, days_back + 1)]
    seen: dict[str, dict] = {}
    for day in days:
        for ev in espn_scoreboard(day, league):
            p = _parse_espn_event(ev, league)
            if not p or p["id"] in seen:
                continue
            if p["state"] != "post" or not p["completed"]:
                continue
            if p["home_score"] in (None, "") or p["away_score"] in (None, ""):
                continue
            try:
                fh, fa = int(float(p["home_score"])), int(float(p["away_score"]))
            except (TypeError, ValueError):
                continue
            status = ((ev.get("status") or {}).get("type") or {}).get("name") or "STATUS_FULL_TIME"
            rh, ra = fh, fa
            if status != "STATUS_FULL_TIME":
                summary = espn_summary(p["id"], league)
                rs = espn_regular_score(summary, fh, fa)
                if rs is None:
                    continue          # 90분 스코어 해석 불가 — 건너뛴다(지어내지 않는다)
                rh, ra = rs
            comp = (ev.get("competitions") or [{}])[0]
            season = ev.get("season") or {}
            notes = comp.get("notes") or []
            note = ""
            if notes:
                note = str(notes[0].get("headline") or notes[0].get("text") or "")
            try:
                ko = datetime.fromisoformat(p["kickoff_utc"].replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
            except (TypeError, ValueError):
                continue
            seen[p["id"]] = {
                "id": p["id"],
                "kickoff_time": p["kickoff_utc"],
                "kickoff": ko,
                "team_h_score": int(rh), "team_a_score": int(ra),
                "final_home": fh, "final_away": fa,
                "finished": True, "started": True,
                "status": status,
                "home": mp.get(p["home"], p["home"]), "away": mp.get(p["away"], p["away"]),
                "stage_slug": season.get("slug") or "",
                "stage_group": _stage_group(season.get("slug") or ""),
                "leg": _leg_of(comp), "note": note,
                "season_year": int(season.get("year") or ko.year),
            }
    return list(seen.values())


def espn_upcoming_uefa(league: str, now: datetime, horizon_days: int = 12,
                       round_span_days: int = 3) -> list[dict]:
    """UEFA 다가오는 라운드 — ESPN 스코어보드를 하루씩 조회해 가장 이른 경기일 묶음(한 라운드)만 돌려준다.

    휴식기에는 응답이 정상적으로 비어 있을 수 있어 빈 목록을 돌려준다(오류와 구분).
    통신 오류는 SourceError 로 올린다 — 부르는 쪽이 저장된 페이로드로 대체하게.
    """
    days = [(now + timedelta(days=d)).strftime("%Y%m%d") for d in range(0, horizon_days + 1)]
    events: dict[str, tuple[datetime, dict]] = {}
    for day in days:
        txt = get(ESPN_BASE.format(league=league) + f"/scoreboard?dates={day}")
        d = json.loads(txt)
        for ev in d.get("events") or []:
            p = _parse_espn_event(ev, league)
            if not p:
                continue
            try:
                ko = datetime.fromisoformat(p["kickoff_utc"].replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if ko < now or p["state"] != "pre":
                continue
            events[p["id"]] = (ko.astimezone(timezone.utc), p)
    if not events:
        return []
    ordered = sorted(events.values(), key=lambda x: x[0])
    first = ordered[0][0]
    return [p for ko, p in ordered if ko - first <= timedelta(days=round_span_days)]


def espn_results(league: str, now: datetime, days_back: int = 3) -> list[dict]:
    """최근 며칠 사이 끝난 ESPN 경기 — FPL fixtures 모양(id·kickoff_time·스코어·finished)으로."""
    days = [(now - timedelta(days=d)).strftime("%Y%m%d") for d in range(0, days_back + 1)]
    seen: dict[str, dict] = {}
    for day in days:
        for ev in espn_scoreboard(day, league):
            p = _parse_espn_event(ev, league)
            if not p or p["id"] in seen:
                continue
            if p["state"] == "post" and p["home_score"] not in (None, "") and p["away_score"] not in (None, ""):
                try:
                    seen[p["id"]] = {
                        "id": int(p["id"]),
                        "kickoff_time": p["kickoff_utc"],
                        "team_h_score": int(float(p["home_score"])),
                        "team_a_score": int(float(p["away_score"])),
                        "finished": True, "started": True,
                    }
                except (TypeError, ValueError):
                    continue
    return list(seen.values())


# ---------------------------------------------------------------- SportsGambler
def _sg_text(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def parse_sportsgambler(html: str, league: str) -> dict[str, list[dict]]:
    """SportsGambler 부상 페이지 -> {Football-Data 팀명: [선수...]}.

    inj-type 클래스로 상태를 가른다 — injury-plus=부상(결장), redcard=징계(결장),
    injury-questionmark=출전 의심. 경기·골·도움은 올 시즌 누적값이다.
    리그 페이지는 팀 제목이 <a> 링크이고 UEFA 페이지는 제목 글자만 있다 — 둘 다 받는다.
    """
    mp = C.LEAGUES[league].get("sg2fd") or {}
    out: dict[str, list[dict]] = {}
    blocks = re.split(r'<div class="injury-block">', html)[1:]
    for b in blocks:
        m = re.search(r'<h3 class="injuries-title"[^>]*>\s*(?:<a[^>]*>(.*?)</a>|([^<]+))', b, re.S)
        if not m:
            continue
        team_raw = _sg_text(m.group(1) if m.group(1) is not None else m.group(2))
        team = mp.get(team_raw, team_raw)
        rows = re.split(r'<div class="inj-row">', b)[1:]
        players: list[dict] = []
        for r in rows:
            cls = re.search(r'<span class="inj-type ([^"]*)"', r)
            name = re.search(r'<span class="inj-player">(.*?)</span>', r, re.S)
            if not cls or not name:
                continue
            def col(key: str) -> str:
                mm = re.search(rf'<span class="inj-{key}(?: h-sm)?">(.*?)</span>', r, re.S)
                return _sg_text(mm.group(1)) if mm else ""
            typ = cls.group(1)
            info = col("info")
            ret = col("return")
            if typ == "redcard":
                status, chance = "s", 0
            elif typ == "injury-questionmark":
                status, chance = "d", 50
            else:
                status, chance = "i", 0
            def num(v: str) -> float:
                try:
                    return float(str(v).replace("-", "0") or 0)
                except ValueError:
                    return 0.0
            players.append({
                "name": _sg_text(name.group(1)),
                "pos": col("position") or "?",
                "status": status,
                "chance": chance,
                "info": info,
                "return": "" if ret in ("", "-") else ret,
                "matches": int(num(col("game"))),
                "goals": int(num(col("goals"))),
                "assists": int(num(col("assist"))),
                "news": (info + (f" · 복귀 {ret}" if ret not in ("", "-") else ""))[:70],
            })
        if players:
            # 같은 선수가 부상과 징계에 동시에 올라 두 번 나올 수 있다 — 더 무거운 상태(출전 0%) 하나로 합친다.
            uniq: dict[str, dict] = {}
            for p in players:
                q = uniq.get(p["name"])
                if q is None or p["chance"] < q["chance"]:
                    if q:
                        p["return"] = p["return"] or q.get("return", "")
                        p["info"] = p["info"] or q.get("info", "")
                        p["news"] = (p["info"] + (f" · 복귀 {p['return']}" if p["return"] else ""))[:70]
                    uniq[p["name"]] = p
            out[team] = list(uniq.values())
    return out


# ---------------------------------------------------------------- 부상자 풀네임
# SportsGambler 는 일부 선수를 'M. ter Stegen'처럼 머리글자로 줄여 적는다.
# ESPN 팀 명단(없으면 ESPN 검색)에서 같은 팀·같은 성·같은 머리글자를 찾아 풀네임으로 바꾼다.
# 확인된 것만 바꾸고, 못 찾으면 원래 표기를 그대로 둔다(지어내지 않는다).
ESPN_NAME_CACHE = "espn_names_{key}.json"


def _norm_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _is_abbreviated(name: str) -> bool:
    """'M. ter Stegen' 처럼 이름(머리글자)이 줄어든 표기인지. 'Pedri' 같은 단일 이름은 아니다."""
    toks = [t for t in str(name or "").split() if t]
    return len(toks) > 1 and toks[0].endswith(".") and len(toks[0]) <= 3


def _name_parts(name: str) -> tuple[str, str]:
    """('M.', 'ter Stegen') -> ('m', 'terstegen')"""
    toks = [t for t in str(name or "").split() if t]
    if not toks:
        return "", ""
    if _is_abbreviated(name):
        return toks[0][:1].lower(), _norm_name(" ".join(toks[1:]))
    return "", _norm_name(" ".join(toks))


def _match_full(name: str, candidates: list[dict]) -> str:
    """같은 성(또는 성의 일부) + 같은 머리글자인 후보 하나의 풀네임. 없으면 빈 문자열."""
    init, rest = _name_parts(name)
    if not rest:
        return ""
    for a in candidates:
        full = str(a.get("fullName") or a.get("displayName") or "").strip()
        if not full:
            continue
        last = _norm_name(a.get("lastName") or (full.split()[-1] if full.split() else ""))
        first = _norm_name(a.get("firstName") or (full.split()[0] if full.split() else ""))
        if not last:
            continue
        if rest == last or rest.endswith(last) or last in rest:
            if not init or first.startswith(init):
                return full
    return ""


def _get_json(url: str, tries: int = 2, timeout: int = 30) -> dict:
    try:
        obj = json.loads(get(url, tries=tries, timeout=timeout))
    except Exception as e:  # noqa: BLE001
        raise SourceError(f"JSON 아님 {url}: {e}") from e
    return obj if isinstance(obj, dict) else {}


def _espn_team_ids(league: str) -> dict[str, str]:
    """Football-Data 팀명 -> ESPN 팀 id."""
    mp = C.LEAGUES[league].get("espn2fd") or {}
    d = _get_json(ESPN_BASE.format(league=league) + "/teams")
    out: dict[str, str] = {}
    sports = d.get("sports") or []
    leagues = (sports[0].get("leagues") if sports else []) or []
    for row in (leagues[0].get("teams") if leagues else []) or []:
        tm = row.get("team") or {}
        name = str(tm.get("displayName") or "").strip()
        if tm.get("id") and name:
            out[mp.get(name, name)] = str(tm["id"])
    return out


def _espn_roster(league: str, team_id: str) -> list[dict]:
    d = _get_json(ESPN_BASE.format(league=league) + f"/teams/{team_id}/roster")
    return [a for a in (d.get("athletes") or []) if isinstance(a, dict)]


def _espn_search(name: str) -> list[dict]:
    """ESPN 선수 검색 — 다른 리그로 옮겼거나 팀 명단에 없는 선수의 풀네임 확인용.

    ESPN 검색은 'M. ter Stegen' 처럼 머리글자가 붙으면 결과가 없다 — 성만으로 찾는다.
    """
    toks = [t for t in str(name or "").split() if t]
    if len(toks) > 1 and toks[0].endswith(".") and len(toks[0]) <= 3:
        toks = toks[1:]
    q = urllib.parse.quote(" ".join(toks).replace(".", " ").strip())
    d = _get_json(f"https://site.web.api.espn.com/apis/search/v2?query={q}&type=player&limit=5")
    out: list[dict] = []
    for block in d.get("results") or []:
        if (block or {}).get("type") != "player":
            continue
        for c in block.get("contents") or []:
            disp = str((c or {}).get("displayName") or "").strip()
            if disp:
                toks = disp.split()
                out.append({"fullName": disp, "firstName": toks[0], "lastName": toks[-1]})
    return out


def expand_injury_names(teams: dict[str, list[dict]], league: str) -> dict[str, list[dict]]:
    """SportsGambler 부상자 이름을 풀네임으로 — ESPN 명단·검색으로 확인된 것만 바꾼다.

    변환 결과는 data/cache/espn_names_{리그}.json 에 남겨 다음 실행부터는 요청하지 않는다.
    ESPN 이 막히면 바꾸지 못한 이름은 소스 표기 그대로 두고 파이프라인은 계속한다.
    """
    cache_path = os.path.join(C.CACHE, ESPN_NAME_CACHE.format(key=league.replace(".", "")))
    mapping: dict[str, str] = {}
    cached = _read_cache(cache_path) or {}
    if isinstance(cached.get("data"), dict):
        mapping = {str(k): str(v) for k, v in cached["data"].items() if k and v}

    todo = {t: [p.get("name", "") for p in ps if _is_abbreviated(p.get("name", ""))]
            for t, ps in (teams or {}).items()}
    todo = {t: [n for n in ns if n and n not in mapping] for t, ns in todo.items() if ns}
    todo = {t: ns for t, ns in todo.items() if ns}      # 캐시에 다 있으면 ESPN 을 부르지 않는다
    if todo:
        try:
            ids = _espn_team_ids(league)
        except Exception:  # noqa: BLE001
            ids = {}
        searches = 0
        for team, names in todo.items():
            athletes: list[dict] = []
            team_id = ids.get(team)
            if team_id:
                try:
                    athletes = _espn_roster(league, team_id)
                except Exception:  # noqa: BLE001
                    athletes = []
            for n in names:
                if n in mapping:
                    continue
                full = _match_full(n, athletes) if athletes else ""
                if not full and searches < 5:
                    searches += 1
                    try:
                        full = _match_full(n, _espn_search(n))
                    except Exception:  # noqa: BLE001
                        full = ""
                if full and _norm_name(full) != _norm_name(n):
                    mapping[n] = full
        if mapping:
            _write_cache(cache_path, mapping)

    out: dict[str, list[dict]] = {}
    for team, ps in (teams or {}).items():
        rows = []
        for p in ps:
            full = mapping.get(p.get("name", ""))
            rows.append({**p, "name": full} if full else p)
        out[team] = rows
    return out


def sportsgambler_injuries(league: str) -> dict[str, list[dict]]:
    """SportsGambler 부상·징계 목록. 실패하면 마지막 성공 캐시로 대체한다."""
    meta = C.LEAGUES[league]
    url = meta.get("sg_url")
    cache_path = os.path.join(C.CACHE, f"sg_{league.replace('.', '')}.json")
    try:
        html = get(url, timeout=45)
        teams = parse_sportsgambler(html, league)
        if not teams:
            raise SourceError("SportsGambler 파싱 결과 0팀")
        _write_cache(cache_path, teams)
        SG_STATUS[league] = {"source": "live", "fetched_at": _now_iso(), "error": None}
        return teams
    except Exception as e:  # noqa: BLE001
        cached = _read_cache(cache_path)
        if cached is None:
            SG_STATUS[league] = {"source": "fail", "fetched_at": None, "error": str(e)}
            raise SourceError(f"SportsGambler 수집 실패({e}) — 캐시 없음") from e
        SG_STATUS[league] = {"source": "cache", "fetched_at": cached.get("fetched_at"), "error": str(e)}
        return cached["data"]
