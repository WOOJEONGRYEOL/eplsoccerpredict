"""외부 데이터 수집 (API 키 불필요).

소스
- Football-Data.co.uk E0.csv  : 결과·xG(Opta)·배당
- FPL 공식 API                 : 팀/선수 상태(부상·출전가능률·xGI), 경기 일정
- ClubElo 미러(xgabora)        : 일자별 Elo  (api.clubelo.com 직접 접속은 막혀 있음)
- ESPN 공개 API                : 경기 1시간 전 선발 XI·포메이션, 참고 배당
"""
from __future__ import annotations

import io
import json
import os
import time
import urllib.request
from datetime import datetime, timezone

import pandas as pd

from . import config as C

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")

FPL_API = "https://fantasy.premierleague.com/api"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1"
FD_URL = "https://www.football-data.co.uk/mmz4281/{code}/E0.csv"
ELO_URL = "https://raw.githubusercontent.com/xgabora/Club-Football-Match-Data/main/data/EloRatings.csv"


class SourceError(RuntimeError):
    pass


# 마지막 FPL 요청 결과 — run.py 가 '실시간/캐시/실패'를 로그·경고에 남긴다.
FPL_STATUS: dict = {"source": None, "fetched_at": None, "error": None}


def fpl_status() -> dict:
    return dict(FPL_STATUS)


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
def fd_results(code: str) -> pd.DataFrame:
    txt = get(FD_URL.format(code=code)).lstrip("\ufeff")
    df = pd.read_csv(io.StringIO(txt))
    df.columns = [c.strip() for c in df.columns]
    need = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]
    for c in need:
        if c not in df.columns:
            raise SourceError(f"Football-Data 컬럼 누락: {c}")
    df["Time"] = df.get("Time", pd.Series(["00:00"] * len(df))).fillna("00:00").astype(str)
    df["date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
    df = df[df["date"].notna()].copy()
    df["kickoff"] = pd.to_datetime(df["date"].dt.strftime("%Y-%m-%d") + " " + df["Time"],
                                   errors="coerce").fillna(df["date"])
    for c in ("HxG", "AxG"):
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    df["FTHG"] = pd.to_numeric(df["FTHG"], errors="coerce")
    df["FTAG"] = pd.to_numeric(df["FTAG"], errors="coerce")
    return df[["date", "kickoff", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HxG", "AxG"]]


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
def clubelo() -> pd.DataFrame:
    txt = get(ELO_URL, timeout=90).lstrip("\ufeff")
    df = pd.read_csv(io.StringIO(txt))
    df.columns = [c.strip('"') for c in df.columns]
    df = df[df["country"] == "ENG"][["date", "club", "elo"]].copy()
    df["club"] = df["club"].replace({"Nottm Forest": "Nott'm Forest"})
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values(["club", "date"]).reset_index(drop=True)


# ---------------------------------------------------------------- ESPN
def espn_scoreboard(date_str: str) -> list[dict]:
    try:
        d = json.loads(get(f"{ESPN}/scoreboard?dates={date_str}"))
    except Exception:  # noqa: BLE001
        return []
    return d.get("events", []) or []


def espn_summary(event_id: str) -> dict:
    try:
        return json.loads(get(f"{ESPN}/summary?event={event_id}"))
    except Exception:  # noqa: BLE001
        return {}
