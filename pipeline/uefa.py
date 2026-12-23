"""UEFA 챔피언스리그(uefa.champions) · 유로파리그(uefa.europa) 파이프라인.

백테스트(/workspace/uefa-backtest)와 같은 방식으로 계산한다.

- 데이터: ESPN `uefa.champions` / `uefa.europa` — 일정·90분 정규시간 결과·선발 XI·배당.
  연장(AET)·승부차기(PEN) 경기는 summary 의 keyEvents(period 1·2) 또는 linescores(전·후반 합)로
  90분 스코어를 따로 뽑는다(연장 골이 섞이면 승무패가 왜곡된다).
- 부상·징계: SportsGambler `uefa-champions-league` / `uefa-europa-league`.
- Elo: ClubElo 미러(국가 필터 없이 클럽 필터) + 미매칭 구단은 UEFA 경기 결과로 계산한 자체 Elo 를
  웜업(2021년 이전) ClubElo 매칭쌍으로 선형 보정한 값으로 대체(하이브리드 Elo).
- 모델: Dixon-Coles+Elo(ξ=0.0008, L2=0.2, 1500일 창) · Elo 로지스틱(하이브리드) · LightGBM(46 지표)의
  3모델 동일가중(1/3씩) 앙상블. 학습은 UCL·UEL·UECL 세 대회 과거 경기 전체로 한다(백테스트와 동일).
- 휴식기: 다가오는 경기가 0건이어도 정상 완료 — `latest_ucl.json`/`latest_uel.json` 에 휴식기 안내를 담는다.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from . import build_site, config as C, data as D, explain as EX, fetch, injuries as INJ, model as M, track as TR

KST = timezone(timedelta(hours=9))
WEEKDAY = ["월", "화", "수", "목", "금", "토", "일"]

HISTORY = os.path.join(C.DATA, "uefa_history.csv")
ELO_FILE = os.path.join(C.DATA, "elo_uefa.csv")

XI_UEFA = 0.0008
REG_UEFA = 0.2
DC_WINDOW_DAYS = 1500
ENSEMBLE_WEIGHTS = {"dc": 1.0 / 3.0, "elo": 1.0 / 3.0, "lgbm": 1.0 / 3.0}

# ESPN displayName -> ClubElo(xgabora 미러) 클럽명 — 백테스트 uefa-backtest/src/elo.py 와 같은 표.
CLUBELO_ALIAS = {
    # ENG
    "AFC Bournemouth": "Bournemouth", "Arsenal": "Arsenal", "Aston Villa": "Aston Villa",
    "Brighton & Hove Albion": "Brighton", "Chelsea": "Chelsea", "Crystal Palace": "Crystal Palace",
    "Leicester City": "Leicester", "Liverpool": "Liverpool", "Manchester City": "Man City",
    "Manchester United": "Man United", "Newcastle United": "Newcastle",
    "Nottingham Forest": "Nott'm Forest", "Sunderland": "Sunderland",
    "Tottenham Hotspur": "Tottenham", "West Ham United": "West Ham",
    "Burnley": "Burnley", "Everton": "Everton", "Fulham": "Fulham", "Leeds United": "Leeds",
    "Wolverhampton Wanderers": "Wolves", "Brentford": "Brentford",
    # ESP
    "Athletic Club": "Ath Bilbao", "Atlético Madrid": "Ath Madrid", "Barcelona": "Barcelona",
    "Celta Vigo": "Celta", "Getafe": "Getafe", "Girona": "Girona",
    "Rayo Vallecano": "Vallecano", "Real Betis": "Betis", "Real Madrid": "Real Madrid",
    "Real Sociedad": "Sociedad", "Sevilla": "Sevilla", "Villarreal": "Villarreal", "Valencia": "Valencia",
    # ITA
    "AC Milan": "Milan", "AS Roma": "Roma", "Atalanta": "Atalanta", "Bologna": "Bologna",
    "Como": "Como", "Fiorentina": "Fiorentina", "Internazionale": "Inter", "Juventus": "Juventus",
    "Lazio": "Lazio", "Napoli": "Napoli",
    # GER
    "1. FC Heidenheim 1846": "Heidenheim", "1. FC Union Berlin": "Union Berlin",
    "Bayer Leverkusen": "Leverkusen", "Bayern Munich": "Bayern Munich",
    "Borussia Dortmund": "Dortmund", "Eintracht Frankfurt": "Ein Frankfurt",
    "FC Cologne": "FC Koln", "Mainz": "Mainz", "RB Leipzig": "RB Leipzig",
    "SC Freiburg": "Freiburg", "TSG Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart",
    "VfL Wolfsburg": "Wolfsburg",
    # FRA
    "AS Monaco": "Monaco", "Brest": "Brest", "Lens": "Lens", "Lille": "Lille", "Lyon": "Lyon",
    "Marseille": "Marseille", "Nantes": "Nantes", "Nice": "Nice",
    "Paris Saint-Germain": "Paris SG", "Stade Rennais": "Rennes", "Strasbourg": "Strasbourg",
    "Toulouse": "Toulouse",
    # NED
    "AZ Alkmaar": "AZ Alkmaar", "Ajax Amsterdam": "Ajax", "FC Twente": "Twente",
    "FC Utrecht": "Utrecht", "Feyenoord Rotterdam": "Feyenoord", "Go Ahead Eagles": "Go Ahead Eagles",
    "NEC Nijmegen": "Nijmegen", "PSV Eindhoven": "PSV Eindhoven", "Vitesse": "Vitesse",
    # POR
    "Benfica": "Benfica", "Braga": "Sp Braga", "FC Porto": "Porto", "Sporting CP": "Sp Lisbon",
    "Vitória de Guimaraes": "Guimaraes",
    # BEL
    "Anderlecht": "Anderlecht", "Antwerp": "Antwerp", "Cercle Brugge KSV": "Cercle Brugge",
    "Club Brugge": "Club Brugge", "KAA Gent": "Gent", "Racing Genk": "Genk",
    "Sint-Truidense": "St Truiden", "Union St.-Gilloise": "St. Gilloise",
    # TUR
    "Besiktas": "Besiktas", "Fenerbahce": "Fenerbahce", "Galatasaray": "Galatasaray",
    "Istanbul Basaksehir": "Buyuksehyr", "Samsunspor": "Samsunspor", "Sivasspor": "Sivasspor",
    "Trabzonspor": "Trabzonspor",
    # GRE
    "AEK Athens": "AEK", "OFI Crete": "OFI Crete", "Olympiacos": "Olympiakos", "PAOK": "PAOK",
    "Panathinaikos": "Panathinaikos",
    # AUT
    "Austria Vienna": "Austria Wien", "LASK Linz": "LASK", "RB Salzburg": "Salzburg",
    "Rapid Vienna": "Rapid Wien", "SK Sturm Graz": "Sturm Graz",
    # DEN
    "AGF": "Aarhus", "Brøndby IF": "Brondby", "F.C. København": "FC Kobenhavn",
    "FC Midtjylland": "Midtjylland", "FC Nordsjælland": "Nordsjaelland", "Randers FC": "Randers",
    "Silkeborg IF": "Silkeborg",
    # NOR
    "Bodo/Glimt": "Bodoe Glimt", "Lillestrom": "Lillestrom", "Molde": "Molde",
    "SK Brann": "Brann", "Viking FK": "Viking",
    # SWE
    "BK Häcken": "Haecken", "Djurgården": "Djurgarden", "IF Elfsborg": "Elfsborg",
    "Malmö FF": "Malmoe", "Mjällby AIF": "Mjaellby",
    # FIN
    "HJK Helsinki": "HJK Helsinki", "KuPS Kuopio": "Kuopio",
    # POL
    "Jagiellonia Bialystok": "Jagiellonia", "Lech Poznan": "Lech", "Legia Warsaw": "Legia",
    "Raków Czestochowa": "Rakow",
    # ROM
    "CFR Cluj-Napoca": "CFR Cluj", "FCSB": "Steaua", "Universitatea Craiova": "Craiova",
    # RUS
    "Lokomotiv Moscow": "Lok Moskva", "Spartak Moscow": "Spartak Moskva", "Zenit St Petersburg": "Zenit",
    # SCO
    "Aberdeen": "Aberdeen", "Celtic": "Celtic", "Heart of Midlothian": "Hearts", "Rangers": "Rangers",
}

# UEFA 3모델 앙상블의 LightGBM 지표 46개 — 백테스트 features.py FEATURES 와 같은 순서.
FEATURES_UEFA = [
    "elo_h", "elo_a", "elo_diff", "elo_sum", "elo_exp_home", "elo_hyb_is_estimated",
    "h_rest_days", "a_rest_days", "rest_diff", "h_cong14", "a_cong14",
    "h_pts5", "a_pts5", "h_pts10", "a_pts10",
    "h_gd5", "a_gd5", "h_gd10", "a_gd10",
    "h_gf5", "h_ga5", "a_gf5", "a_ga5",
    "h_team_home_pts5", "a_team_away_pts5", "h_team_away_pts5", "a_team_home_pts5",
    "h_opp_elo5", "a_opp_elo5",
    "h_season_n", "a_season_n", "h_season_ppg", "a_season_ppg",
    "h_ko_exp", "a_ko_exp", "h_n_prev", "a_n_prev",
    "is_knockout", "is_league", "leg2", "is_final", "tie_agg_diff", "tie_first_total",
    "is_UCL", "is_UEL", "is_UECL",
]

_ELO_CACHE: dict = {}


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- Elo 미러
class EloLookup:
    """클럽별 일자별 ClubElo as-of 조회(경기일 이전 가장 최근 날짜)."""

    def __init__(self, df: pd.DataFrame):
        self.series: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        d = df.copy()
        d["date"] = pd.to_datetime(d["date"])
        d["club"] = d["club"].astype(str).str.strip()
        for club, g in d.groupby("club"):
            g = g.sort_values("date").drop_duplicates("date", keep="last")
            self.series[club] = (g["date"].to_numpy(dtype="datetime64[ns]"),
                                 g["elo"].to_numpy(dtype=float))

    def resolve(self, espn_name: str) -> str | None:
        cand = CLUBELO_ALIAS.get(espn_name)
        if cand and cand in self.series:
            return cand
        if espn_name in self.series:
            return espn_name
        return None

    def elo_at(self, espn_name: str, ts, max_stale_days: int = 400) -> float | None:
        club = self.resolve(espn_name)
        if club is None:
            return None
        dates, elos = self.series[club]
        t0 = pd.Timestamp(ts)
        t0 = t0.tz_localize(None) if t0.tzinfo else t0
        t = np.datetime64(t0.normalize(), "ns")
        idx = np.searchsorted(dates, t, side="left") - 1
        if idx < 0:
            return None
        stale = (t - dates[idx]) / np.timedelta64(1, "D")
        if stale > max_stale_days:
            return None
        return float(elos[idx])


def load_elo_lookup(warnings: list[str]) -> EloLookup:
    """ClubElo 미러(클럽 필터)를 받아 저장하고 조회기를 만든다. 실패하면 저장된 스냅샷 사용."""
    keep: set[str] = set(CLUBELO_ALIAS.values())
    try:
        old = pd.read_csv(ELO_FILE, usecols=["club"])
        keep |= set(old["club"].astype(str))
    except (OSError, ValueError):
        pass
    try:
        hist = pd.read_csv(HISTORY, usecols=["home", "away"])
        espn_names = set(hist["home"].astype(str)) | set(hist["away"].astype(str))
        keep |= {CLUBELO_ALIAS.get(n, n) for n in espn_names}
    except (OSError, ValueError):
        pass
    key = ("clubs", len(keep))
    if key not in _ELO_CACHE:
        try:
            df = fetch.clubelo_clubs(keep)
            if len(df):
                df.to_csv(ELO_FILE, index=False)
            _ELO_CACHE[key] = df
            log(f"[Elo:UEFA] ClubElo {df.date.min().date()}~{df.date.max().date()} ({df.club.nunique()}개 클럽)")
        except Exception as e:  # noqa: BLE001
            warnings.append(f"ClubElo 수집 실패({e}) — 저장된 스냅샷 사용")
            log("[경고]", warnings[-1])
            _ELO_CACHE[key] = pd.read_csv(ELO_FILE, parse_dates=["date"])
    return EloLookup(_ELO_CACHE[key])


# ---------------------------------------------------------------- 이력
def load_history() -> pd.DataFrame:
    h = pd.read_csv(HISTORY)
    h["event_id"] = h["event_id"].astype(str)
    h["season_year"] = pd.to_numeric(h["season_year"], errors="coerce").fillna(0).astype(int)
    h["leg"] = pd.to_numeric(h.get("leg"), errors="coerce").fillna(0).astype(int)
    for c in ("fthg", "ftag", "clubelo_h", "clubelo_a"):
        if c in h.columns:
            h[c] = pd.to_numeric(h[c], errors="coerce")
    h["date_utc"] = pd.to_datetime(h["kickoff"], utc=True)
    h["kickoff"] = h["date_utc"].dt.tz_convert(None)
    for c in ("home", "away", "code", "season", "stage_slug", "stage_group", "note", "status"):
        if c not in h.columns:
            h[c] = ""
    h["note"] = h["note"].fillna("").astype(str)
    return h


def _season_of(dt: datetime) -> str:
    y = dt.year if dt.month >= 7 else dt.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def add_espn_results(hist: pd.DataFrame, results: list[dict], league: str,
                     lookup: EloLookup) -> tuple[pd.DataFrame, int]:
    """ESPN 종료 경기(90분 정규시간 스코어) 중 이력에 없는 경기를 덧붙인다."""
    meta = C.LEAGUES[league]
    code = meta["competition"]
    known = set(zip(hist["code"].astype(str), hist["event_id"].astype(str)))
    rows = []
    for r in results or []:
        eid = str(r.get("id") or "")
        if not eid or (code, eid) in known:
            continue
        ko = r.get("kickoff")
        if not isinstance(ko, datetime):
            continue
        ko_kst = ko + timedelta(hours=9)
        year = int(r.get("season_year") or (ko.year if ko.month >= 7 else ko.year - 1))
        rows.append({
            "code": code, "slug": league, "event_id": eid,
            "match_id": f"{code}_{eid}", "season": _season_of(ko),
            "season_year": year, "date": ko_kst.strftime("%Y-%m-%d"),
            "kickoff": ko.strftime("%Y-%m-%d %H:%M:%S"),
            "home": r.get("home"), "away": r.get("away"),
            "fthg": int(r.get("team_h_score")), "ftag": int(r.get("team_a_score")),
            "final_home": r.get("final_home"), "final_away": r.get("final_away"),
            "status": r.get("status") or "STATUS_FULL_TIME",
            "stage_slug": r.get("stage_slug") or "", "stage_group": r.get("stage_group") or "",
            "leg": int(r.get("leg") or 0), "note": r.get("note") or "",
            "clubelo_h": lookup.elo_at(r.get("home") or "", ko) if lookup else np.nan,
            "clubelo_a": lookup.elo_at(r.get("away") or "", ko) if lookup else np.nan,
            "elo_matched": False,
        })
        known.add((code, eid))
    if not rows:
        return hist, 0
    add = pd.DataFrame(rows)
    out = pd.concat([hist, add], ignore_index=True)
    out["elo_matched"] = out["clubelo_h"].notna() & out["clubelo_a"].notna()
    return out, len(rows)


def save_history(hist: pd.DataFrame) -> None:
    cols = ["code", "slug", "event_id", "match_id", "season", "season_year", "date", "kickoff",
            "home", "away", "fthg", "ftag", "final_home", "final_away", "status", "stage_slug",
            "stage_group", "leg", "note", "clubelo_h", "clubelo_a", "elo_matched"]
    out = hist.sort_values(["kickoff", "code", "event_id"]).copy()
    for c in cols:
        if c not in out.columns:
            out[c] = ""
    out[cols].to_csv(HISTORY, index=False)


def compute_internal_elo(h: pd.DataFrame, k: float = 20.0, ha: float = 60.0):
    """UEFA 경기 결과 전체로 자체 Elo — 경기 전 값(홈·원정)과 마지막 갱신 후 ratings."""
    ratings: dict[str, float] = {}
    ih, ia = [], []
    for r in h.itertuples(index=False):
        rh = ratings.get(r.home, 1500.0)
        ra = ratings.get(r.away, 1500.0)
        ih.append(rh)
        ia.append(ra)
        exp_h = 1.0 / (1.0 + 10 ** (-(rh + ha - ra) / 400.0))
        gh, ga = float(r.fthg), float(r.ftag)
        s_h = 1.0 if gh > ga else (0.5 if gh == ga else 0.0)
        gd = abs(gh - ga)
        mult = 1.0 if gd <= 1 else (1.5 if gd == 2 else (1.75 if gd == 3 else 2.0))
        delta = k * mult * (s_h - exp_h)
        ratings[r.home] = rh + delta
        ratings[r.away] = ra - delta
    return ih, ia, ratings


def prepare_history(hist: pd.DataFrame, lookup: EloLookup):
    """내부 Elo·하이브리드 Elo 를 계산해 이력에 붙이고 현재 ratings 를 돌려준다."""
    h = hist.sort_values(["date_utc", "code", "event_id"]).reset_index(drop=True)
    h = h[h.fthg.notna() & h.ftag.notna()].reset_index(drop=True)
    h["clubelo_h"] = h["clubelo_h"] if "clubelo_h" in h.columns else np.nan
    h["clubelo_a"] = h["clubelo_a"] if "clubelo_a" in h.columns else np.nan
    # 새로 붙은 경기에 ClubElo 가 비어 있으면 경기일 기준으로 채운다.
    miss = h["clubelo_h"].isna() | h["clubelo_a"].isna()
    if miss.any():
        for i in h.index[miss]:
            if pd.isna(h.at[i, "clubelo_h"]):
                h.at[i, "clubelo_h"] = lookup.elo_at(h.at[i, "home"], h.at[i, "date_utc"])
            if pd.isna(h.at[i, "clubelo_a"]):
                h.at[i, "clubelo_a"] = lookup.elo_at(h.at[i, "away"], h.at[i, "date_utc"])
    ih, ia, final_ratings = compute_internal_elo(h)
    h["int_elo_h"] = ih
    h["int_elo_a"] = ia
    fit = h[(h.season_year < 2021) & h.clubelo_h.notna() & h.clubelo_a.notna()]
    xh = np.r_[fit.int_elo_h.values, fit.int_elo_a.values]
    xc = np.r_[fit.clubelo_h.values, fit.clubelo_a.values]
    b, a0 = np.polyfit(xh, xc, 1) if len(xh) else (1.0, 1500.0)
    h["elo_h"] = np.where(h.clubelo_h.notna(), h.clubelo_h, a0 + b * h.int_elo_h)
    h["elo_a"] = np.where(h.clubelo_a.notna(), h.clubelo_a, a0 + b * h.int_elo_a)
    h["elo_matched"] = h.clubelo_h.notna() & h.clubelo_a.notna()
    h["elo_hyb_is_estimated"] = (~h.elo_matched).astype(int)
    return h, final_ratings, (float(a0), float(b))


# ---------------------------------------------------------------- 피처 (백테스트 features.py 와 같은 식)
def _rolling_shift(g: pd.Series, w: int) -> pd.Series:
    return g.shift(1).rolling(w, min_periods=1).mean()


def build_features(m: pd.DataFrame) -> pd.DataFrame:
    """경기 1행 피처 46개 — 백테스트 features.py 의 build_features 와 같은 계산(미래 누수 없음)."""
    m = m.sort_values(["date_utc", "code", "event_id"]).reset_index(drop=True)
    m["y"] = m["outcome_map"].astype(float) if "outcome_map" in m.columns else np.nan
    home = pd.DataFrame({
        "mi": m.index, "date": m.date_utc, "season": m.season, "team": m.home, "opp": m.away,
        "is_home": 1, "gf": m.reg_home.astype(float), "ga": m.reg_away.astype(float),
        "elo": m.elo_h, "opp_elo": m.elo_a, "is_ko": (m.stage_group == "knockout").astype(int),
    })
    away = pd.DataFrame({
        "mi": m.index, "date": m.date_utc, "season": m.season, "team": m.away, "opp": m.home,
        "is_home": 0, "gf": m.reg_away.astype(float), "ga": m.reg_home.astype(float),
        "elo": m.elo_a, "opp_elo": m.elo_h, "is_ko": (m.stage_group == "knockout").astype(int),
    })
    lg = pd.concat([home, away], ignore_index=True)
    lg["pts"] = np.select([lg.gf > lg.ga, lg.gf == lg.ga], [3.0, 1.0], 0.0)
    lg["gd"] = lg.gf - lg.ga
    lg = lg.sort_values(["team", "date", "is_home", "mi"]).reset_index(drop=True)
    grp = lg.groupby("team", sort=False)
    for w in (5, 10):
        lg[f"pts{w}"] = grp["pts"].transform(lambda s: _rolling_shift(s, w))
        lg[f"gf{w}"] = grp["gf"].transform(lambda s: _rolling_shift(s, w))
        lg[f"ga{w}"] = grp["ga"].transform(lambda s: _rolling_shift(s, w))
        lg[f"gd{w}"] = grp["gd"].transform(lambda s: _rolling_shift(s, w))
    lg["opp_elo5"] = grp["opp_elo"].transform(lambda s: _rolling_shift(s, 5))
    lg["ko_exp"] = grp["is_ko"].transform(lambda s: s.shift(1).cumsum().fillna(0.0))
    lg["n_prev"] = grp.cumcount().astype(float)
    prev_date = grp["date"].shift(1)
    lg["rest_days"] = (lg["date"] - prev_date).dt.total_seconds() / 86400.0
    lg["rest_days"] = lg["rest_days"].fillna(30.0).clip(0, 200).astype(float)

    def _cong(sub: pd.DataFrame) -> pd.Series:
        d = sub["date"].to_numpy()
        cnt = np.zeros(len(d))
        j = 0
        for i in range(len(d)):
            while j < i and (d[i] - d[j]) / np.timedelta64(1, "D") > 14:
                j += 1
            cnt[i] = i - j
        return pd.Series(cnt, index=sub.index)

    lg["cong14"] = lg.groupby("team", group_keys=False).apply(_cong).reindex(lg.index)
    sg = lg.groupby(["team", "season"], sort=False)
    lg["season_n"] = sg.cumcount().astype(float)
    lg["season_pts"] = sg["pts"].transform(lambda s: s.cumsum().shift(1).fillna(0.0))
    lg["season_ppg"] = np.where(lg.season_n > 0, lg.season_pts / lg.season_n.clip(lower=1), np.nan)

    def _venue_form(venue: int, name: str):
        sub = lg[lg.is_home == venue].sort_values(["team", "date"]).copy()
        sub[f"{name}"] = sub.groupby("team", sort=False)["pts"].transform(lambda s: _rolling_shift(s, 5))
        sub = sub[["team", "date", f"{name}"]].sort_values("date")
        return pd.merge_asof(
            lg[["mi", "is_home", "team", "date"]].sort_values("date"),
            sub.sort_values("date"), on="date", by="team", direction="backward", allow_exact_matches=False,
        ).sort_index()

    lg = lg.sort_values(["mi", "is_home"]).reset_index(drop=True)
    hv = _venue_form(1, "team_home_pts5")
    av = _venue_form(0, "team_away_pts5")
    lg["team_home_pts5"] = hv["team_home_pts5"].to_numpy()
    lg["team_away_pts5"] = av["team_away_pts5"].to_numpy()
    cols = ["pts5", "pts10", "gf5", "ga5", "gd5", "gf10", "ga10", "gd10", "opp_elo5", "ko_exp",
            "n_prev", "rest_days", "cong14", "season_n", "season_ppg", "team_home_pts5", "team_away_pts5"]
    lg = lg.sort_values(["mi", "is_home"]).reset_index(drop=True)
    hrows = lg[lg.is_home == 1].set_index("mi")
    arows = lg[lg.is_home == 0].set_index("mi")
    f = m.copy()
    for c in cols:
        f[f"h_{c}"] = hrows[c].reindex(f.index)
        f[f"a_{c}"] = arows[c].reindex(f.index)
    f["elo_diff"] = f["elo_h"] - f["elo_a"]
    f["elo_sum"] = (f["elo_h"] + f["elo_a"]) / 2.0
    f["elo_exp_home"] = 1.0 / (1.0 + 10 ** (-(f["elo_diff"] + 60.0) / 400.0))
    f["rest_diff"] = f["h_rest_days"] - f["a_rest_days"]
    f["is_knockout"] = (f["stage_group"] == "knockout").astype(int)
    f["is_league"] = (f["stage_group"] == "league").astype(int)
    f["leg2"] = (f["leg"] == 2).astype(int)
    f["is_final"] = (f["stage_slug"] == "final").astype(int)
    f["is_UCL"] = (f["code"] == "UCL").astype(int)
    f["is_UEL"] = (f["code"] == "UEL").astype(int)
    f["is_UECL"] = (f["code"] == "UECL").astype(int)
    f["tie_agg_diff"] = 0.0
    f["tie_first_total"] = 0.0
    idx_by_season: dict = {}
    for i, r in f.iterrows():
        key = (r["season"], frozenset((r["home"], r["away"])))
        if r["leg"] == 2:
            prev = None
            for j in reversed(idx_by_season.get(key, [])):
                if f.at[j, "date_utc"] < r["date_utc"] and (r["date_utc"] - f.at[j, "date_utc"]).days <= 45:
                    prev = j
                    break
            if prev is not None:
                if f.at[prev, "away"] == r["home"]:
                    f.at[i, "tie_agg_diff"] = float(f.at[prev, "reg_away"] - f.at[prev, "reg_home"])
                else:
                    f.at[i, "tie_agg_diff"] = float(f.at[prev, "reg_home"] - f.at[prev, "reg_away"])
                f.at[i, "tie_first_total"] = float(f.at[prev, "reg_home"] + f.at[prev, "reg_away"])
        idx_by_season.setdefault(key, []).append(i)
    return f


# ---------------------------------------------------------------- 모델
def _fit_elo_logit(tr: pd.DataFrame, cutoff: pd.Timestamp) -> dict:
    import warnings as _w
    from sklearn.linear_model import LogisticRegression
    d = tr[(tr["date_utc"] < cutoff) & tr["elo_h"].notna() & tr["elo_a"].notna()]
    X = np.column_stack([(d["elo_h"] - d["elo_a"]).to_numpy(float) / 100.0,
                         (d["elo_h"] + d["elo_a"]).to_numpy(float) / 100.0])
    y = d["target"].astype(int).to_numpy()
    age = (cutoff - d["date_utc"]).dt.total_seconds().to_numpy(float) / 86400.0
    w = np.exp(-age / 900.0)
    with _w.catch_warnings():
        _w.simplefilter("ignore", FutureWarning)
        clf = LogisticRegression(C=1.0, max_iter=500, solver="lbfgs")
        clf.fit(X, y, sample_weight=w)
    return {"clf": clf}


def _predict_elo_logit(model: dict, ev: pd.DataFrame) -> np.ndarray:
    X = np.column_stack([(ev["elo_h"] - ev["elo_a"]).to_numpy(float) / 100.0,
                         (ev["elo_h"] + ev["elo_a"]).to_numpy(float) / 100.0])
    X = np.where(np.isnan(X), 0.0, X)
    P = model["clf"].predict_proba(X)
    return P


def train_and_predict(hist_prep: pd.DataFrame, final_ratings: dict, calib: tuple[float, float],
                      upcoming: pd.DataFrame, now_utc: datetime, adj: dict, lookup: EloLookup,
                      warnings: list[str]):
    """UEFA 3모델(동일가중) 학습·예측. upcoming 은 ESPN 이벤트에서 만든 행(최소 home/away/kickoff)."""
    a0, b = calib
    now_naive = now_utc.replace(tzinfo=None)
    # 학습용 경기 프레임 — 백테스트 features.py 와 같은 열 이름(date_utc·reg_home·reg_away·elo_h·elo_a).
    tr = hist_prep.copy()
    tr["reg_home"] = tr["fthg"].astype(float)
    tr["reg_away"] = tr["ftag"].astype(float)
    tr["outcome_map"] = np.where(tr.fthg > tr.ftag, 0, np.where(tr.fthg == tr.ftag, 1, 2))
    tr["_up"] = False
    tr["_ev"] = ""
    up_rows = []
    for r in upcoming.itertuples(index=False):
        ko = pd.Timestamp(r.kickoff)
        ko_utc = ko.tz_localize("UTC") if ko.tzinfo is None else ko.tz_convert("UTC")
        eh = lookup.elo_at(r.home, ko_utc)
        ea = lookup.elo_at(r.away, ko_utc)
        i_elo_h = final_ratings.get(r.home, 1500.0)
        i_elo_a = final_ratings.get(r.away, 1500.0)
        up_rows.append({
            "code": r.code, "slug": r.slug, "event_id": str(r.id), "match_id": f"{r.code}_{r.id}",
            "season": r.season, "season_year": int(r.season_year), "date": r.date,
            "kickoff": r.kickoff, "date_utc": ko_utc,
            "home": r.home, "away": r.away, "stage_slug": r.stage_slug or "league-phase",
            "stage_group": "knockout" if "final" in str(r.stage_slug).lower() or "knockout" in str(r.stage_slug).lower()
            or "round-of" in str(r.stage_slug).lower() or "quarter" in str(r.stage_slug).lower()
            or "semi" in str(r.stage_slug).lower() else "league",
            "leg": 0, "reg_home": np.nan, "reg_away": np.nan, "outcome_map": np.nan,
            "int_elo_h": i_elo_h, "int_elo_a": i_elo_a,
            "clubelo_h": eh if eh is not None else np.nan,
            "clubelo_a": ea if ea is not None else np.nan,
            "elo_h": eh if eh is not None else a0 + b * i_elo_h,
            "elo_a": ea if ea is not None else a0 + b * i_elo_a,
            "elo_matched": (eh is not None and ea is not None),
            "elo_hyb_is_estimated": 0 if (eh is not None and ea is not None) else 1,
            "_up": True, "_ev": str(r.id),
        })
    up = pd.DataFrame(up_rows)
    for c in ("int_elo_h", "int_elo_a", "clubelo_h", "clubelo_a"):
        if c not in tr.columns:
            tr[c] = np.nan
    m = pd.concat([tr, up], ignore_index=True)
    f = build_features(m)

    train = f[~f["_up"].astype(bool)].copy()
    ev = f[f["_up"].astype(bool)].copy().reset_index(drop=True)
    train["date"] = pd.to_datetime(train["date"])
    train["target"] = train["outcome_map"].astype(int)
    # 결측은 학습 구간 중앙값으로 채운다(백테스트 fit_lgbm/predict_lgbm 과 같은 처리).
    med = train[FEATURES_UEFA].median()
    train[FEATURES_UEFA] = train[FEATURES_UEFA].fillna(med).fillna(0.0)
    ev[FEATURES_UEFA] = ev[FEATURES_UEFA].fillna(med).fillna(0.0)

    # 백테스트와 같이 웜업(2017-18~2020-21)까지 포함한 모든 이전 경기로 학습한다.
    lgbm = M.train_lgbm(train, feats=FEATURES_UEFA)
    dc = M.DixonColes(xi=XI_UEFA, reg=REG_UEFA, use_elo=True, window_days=DC_WINDOW_DAYS)
    dc.fit(hist_prep, teams=None, cutoff=now_naive)
    # 예측 시점의 하이브리드 Elo 로 Dixson-Coles+Elo 의 z 를 계산한다.
    dc.team_elo = {t: float(a0 + b * final_ratings.get(t, 1500.0)) for t in
                   (set(hist_prep["home"]) | set(hist_prep["away"]))}
    # ClubElo 가 있는 구간은 마지막 스냅샷 값으로(학습 때와 같은 규칙).
    for t in list(dc.team_elo):
        ce = lookup.elo_at(t, now_utc)
        if ce is not None:
            dc.team_elo[t] = ce

    elo_model = _fit_elo_logit(train, pd.Timestamp(now_utc))
    p_elo = _predict_elo_logit(elo_model, ev)

    preds = M.predict(lgbm, dc, ev, adj, feats=FEATURES_UEFA, weights=ENSEMBLE_WEIGHTS, p_elo=p_elo)
    return ev, dc, preds, train, lgbm, elo_model


# ---------------------------------------------------------------- ESPN 도우미
def _ml(v):
    try:
        if v is None or isinstance(v, str) and "/" in v:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def market_prob_uefa(summary: dict) -> dict | None:
    """ESPN summary 배당 — 3-way moneyline 이 있는 정상 북(라이브·이상치 제외)을 마진 제거해 확률로."""
    for o in summary.get("odds") or []:
        pn = ((o.get("provider") or {}).get("name") or "")
        if not pn or "live" in pn.lower() or "bloomberg" in pn.lower():
            continue
        h = _ml((o.get("homeTeamOdds") or {}).get("moneyLine"))
        d = _ml((o.get("drawOdds") or {}).get("moneyLine"))
        a = _ml((o.get("awayTeamOdds") or {}).get("moneyLine"))
        if None in (h, d, a) or 0 in (h, d, a):
            continue
        ph = M.american_to_prob(h)
        pd_ = M.american_to_prob(d)
        pa = M.american_to_prob(a)
        if None in (ph, pd_, pa):
            continue
        s = ph + pd_ + pa
        if not np.isfinite(s) or s <= 0:
            continue
        return {"h": ph / s, "d": pd_ / s, "a": pa / s, "book": pn}
    return None


def standings(hist: pd.DataFrame, season: str) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    for r in hist[hist.season == season].itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            d = rows.setdefault(t, {"pts": 0, "p": 0, "gf": 0, "ga": 0})
            d["p"] += 1
            d["gf"] += int(gf)
            d["ga"] += int(ga)
            d["pts"] += 3 if gf > ga else (1 if gf == ga else 0)
    order = sorted(rows.items(), key=lambda kv: (-kv[1]["pts"], -(kv[1]["gf"] - kv[1]["ga"]), -kv[1]["gf"]))
    out = {}
    for i, (t, d) in enumerate(order, 1):
        out[t] = {**d, "rank": i}
    return out


def recent_form(hist: pd.DataFrame, n: int = 5) -> dict[str, list[str]]:
    f: dict[str, list[str]] = {}
    for r in hist.sort_values("kickoff").itertuples():
        res_h = "W" if r.fthg > r.ftag else ("D" if r.fthg == r.ftag else "L")
        res_a = {"W": "L", "D": "D", "L": "W"}[res_h]
        f.setdefault(r.home, []).append(res_h)
        f.setdefault(r.away, []).append(res_a)
    return {t: v[-n:] for t, v in f.items()}


def _team_totals(hist: pd.DataFrame, season: str) -> tuple[dict[str, int], dict[str, int]]:
    m: dict[str, int] = {}
    g: dict[str, int] = {}
    for r in hist[hist.season == season].itertuples():
        m[r.home] = m.get(r.home, 0) + 1
        m[r.away] = m.get(r.away, 0) + 1
        g[r.home] = g.get(r.home, 0) + int(r.fthg)
        g[r.away] = g.get(r.away, 0) + int(r.ftag)
    return m, g


def _round_no(hist_comp: pd.DataFrame, season: str) -> int:
    sub = hist_comp[hist_comp.season == season]
    if not len(sub):
        return 1
    counts = pd.concat([sub["home"], sub["away"]]).value_counts()
    return int(round(float(np.median(counts.values)))) + 1


def _load_backtest(league: str) -> dict | None:
    meta = C.LEAGUES.get(league) or {}
    fn = meta.get("backtest")
    if not fn:
        return None
    try:
        with open(os.path.join(C.DATA, fn), encoding="utf-8") as f:
            bt = json.load(f)
        return bt if isinstance(bt, dict) and bt.get("log_loss") else None
    except (OSError, ValueError):
        return None


def _write_payload(league: str, payload: dict) -> None:
    path = os.path.join(C.DATA, C.LEAGUES[league]["latest"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                prev = json.load(f)
            comp = {k: v for k, v in prev.items() if k not in ("generated_at", "updated_kst")}
            cur = {k: v for k, v in payload.items() if k not in ("generated_at", "updated_kst")}
            if comp == cur:
                log(f"[출력:{league}] 내용 변화 없음 — 기존 페이로드 유지")
                return
        except (OSError, ValueError):
            pass
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    log(f"[출력:{league}] {path}")


def _lineup_payload(side: dict | None) -> dict | None:
    if not side:
        return None
    xi = []
    for p in side.get("xi") or []:
        xi.append({"name": p.get("name", ""), "pos": p.get("pos", ""),
                   "jersey": p.get("jersey") or "", "place": p.get("place"),
                   "short": p.get("short") or "", "xgi90": p.get("xgi90")})
    return {"formation": side.get("formation", ""), "xi": xi}


# ---------------------------------------------------------------- 휴식기 안내 HTML
def break_html(league: str, rno: int, bt: dict | None, track: dict | None) -> str:
    meta = C.LEAGUES[league]
    hint = "1월 말 재개 예정" if rno in (7, 8) else "재개 예정"
    title = f"다음 라운드({rno}R) {hint}"
    desc = ("리그 페이즈 6라운드가 끝나 휴식기입니다. 경기 일정이 열리면 자동으로 예측과 선발 라인업이 "
            "올라옵니다." if rno == 7 else "다음 라운드 일정이 열리면 자동으로 예측과 선발 라인업이 올라옵니다.")
    parts = [f'<div class="breakbox"><div class="bt-h">{build_site._esc(title)}</div>'
             f'<div class="bt-d">{build_site._esc(desc)}</div>'
             f'<div class="bt-auto">{build_site.AUTO_WINDOW_NOTE}</div>']
    if bt:
        def p1(v):
            return f"{v * 100:.1f}%" if isinstance(v, (int, float)) else "—"

        def f4(v):
            return f"{v:.4f}" if isinstance(v, (int, float)) else "—"

        rows = [
            ("Dixon-Coles+Elo (득점 통계)", bt.get("dc_log_loss"), bt.get("dc_accuracy"), ""),
            ("Elo 로지스틱 (하이브리드 Elo)", bt.get("elo_log_loss"), bt.get("elo_accuracy"), ""),
            ("LightGBM (AI 지표)", bt.get("lgbm_log_loss"), bt.get("lgbm_accuracy"), ""),
            (f"우리 앙상블 — 3모델 동일가중 ({bt.get('n', 0):,}경기 실전형 테스트)",
             bt.get("log_loss"), bt.get("accuracy"), ' class="ours"'),
            ("시장 배당(마감, 베팅 업체) — 비교 기준", bt.get("market_log_loss"), bt.get("market_accuracy"), ""),
        ]
        trs = "".join(
            f"<tr{cls}><td>{build_site._esc(lbl)}</td><td>{f4(ll)}</td><td>{p1(acc)}</td></tr>"
            for lbl, ll, acc, cls in rows)
        parts.append('<div class="bt-sec"><div class="bt-k">백테스트 기준선 — '
                     f'{build_site._esc(meta["ko"])} 과거 경기 실전형 테스트(그 경기 전에 예측)</div>'
                     '<table><tr><th>모델 / 비교 대상</th><th>Log-loss ↓</th><th>적중률 ↑</th></tr>'
                     f'{trs}</table>'
                     '<div class="bt-n">90분 정규시간 승·무·패 기준(연장·승부차기 골 제외) · '
                     'ClubElo가 없는 구단은 UEFA 경기 결과로 계산한 자체 Elo를 ClubElo 스케일로 보정해 대체 · '
                     'Dixon-Coles+Elo·Elo 로지스틱·LightGBM 세 모델 동일가중(1/3씩).</div></div>')
    live = (track or {}).get("live") or {}
    n = int(live.get("evaluated") or 0)
    if n:
        parts.append('<div class="bt-sec"><div class="bt-k">최근 채점 요약</div>'
                     f'<div class="bt-d">실시간 <b>{n}경기</b> 채점 · 적중률 <b>{live.get("accuracy", 0) * 100:.1f}%</b> · '
                     f'Log-loss <b>{float(live.get("log_loss") or 0):.3f}</b></div></div>')
    else:
        parts.append('<div class="bt-sec"><div class="bt-k">최근 채점 요약</div>'
                     '<div class="bt-d">아직 채점된 경기가 없습니다. 다음 라운드가 열리면 예측이 쌓이고 '
                     '결과가 확정되면 자동으로 채점됩니다.</div></div>')
    parts.append("</div>")
    return "".join(parts)


# ---------------------------------------------------------------- 메인
def run(league: str, now: datetime) -> dict:
    meta = C.LEAGUES[league]
    comp = meta["competition"]
    warnings: list[str] = []
    now_utc = now.astimezone(timezone.utc)

    # 1) 이력 + Elo
    hist = load_history()
    lookup = load_elo_lookup(warnings)
    try:
        results = fetch.espn_uefa_results(league, now_utc, days_back=4)
    except Exception as e:  # noqa: BLE001
        results = []
        warnings.append(f"ESPN 경기 결과 수집 실패({e}) — 저장된 이력으로 계산")
        log("[경고]", warnings[-1])
    hist, n_new = add_espn_results(hist, results, league, lookup)
    if n_new:
        save_history(hist)
        log(f"[결과:{league}] ESPN 90분 결과 신규 {n_new}경기")
    hist_prep, final_ratings, calib = prepare_history(hist, lookup)
    a0, b = calib
    hist_comp = hist_prep[hist_prep["code"] == comp]
    season = sorted(hist_comp["season"].dropna().unique())[-1] if len(hist_comp) else "2026-27"
    rno = _round_no(hist_comp, season)

    # 2) 다가오는 라운드 (ESPN) — 휴식기면 빈 목록이 정상
    events: list[dict] = []
    fetch_failed = False
    try:
        events = fetch.espn_upcoming_uefa(league, now_utc, horizon_days=12)
    except Exception as e:  # noqa: BLE001
        fetch_failed = True
        warnings.append(f"ESPN 일정 수집 실패({e}) — 저장된 일정으로 대체")
        log("[경고]", warnings[-1])
    prev = _load_prev_payload(league)
    logos: dict[str, str] = {}
    rows: list[dict] = []
    if events:
        for ev in events:
            try:
                ko = datetime.fromisoformat(ev["kickoff_utc"].replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
            except (TypeError, ValueError):
                continue
            rows.append({"id": str(ev["id"]), "kickoff": ko, "home": ev["home"], "away": ev["away"],
                         "stage_slug": ev.get("stage_slug") or "league-phase",
                         "season_year": ev.get("season_year") or (ko.year if ko.month >= 7 else ko.year - 1)})
            if ev.get("home_logo"):
                logos[ev["home"]] = ev["home_logo"]
            if ev.get("away_logo"):
                logos[ev["away"]] = ev["away_logo"]
    elif fetch_failed and prev:
        for m in prev.get("matches") or []:
            ko = _parse_utc(m.get("kickoff_utc"))
            if ko is None or ko <= now_utc:
                continue
            rows.append({"id": str(m.get("id")), "kickoff": ko.replace(tzinfo=None),
                         "home": m.get("home"), "away": m.get("away"),
                         "stage_slug": "league-phase",
                         "season_year": int(season[:4])})
            for t in (m.get("home"), m.get("away")):
                tinfo = (prev.get("teams") or {}).get(t) or {}
                if tinfo.get("badge"):
                    logos[t] = tinfo["badge"]
    rows.sort(key=lambda r: r["kickoff"])
    if rows:
        rno = _round_no(hist_comp, season)
    gw_name = f"{rno}라운드"
    log(f"[일정:{league}] {gw_name} {len(rows)}경기" + (" (휴식기)" if not rows else ""))

    # 3) 부상·징계 (SportsGambler)
    try:
        sg = fetch.sportsgambler_injuries(league)
        sg = fetch.expand_injury_names(sg, league)
        sstat = fetch.sg_status(league)
        if sstat.get("source") == "cache":
            warnings.append(f"SportsGambler 실패({sstat.get('error')}) — {sstat.get('fetched_at')} 캐시로 계산")
            log("[경고]", warnings[-1])
    except Exception as e:  # noqa: BLE001
        sg = {}
        warnings.append(f"SportsGambler 수집 실패({e}) — 부상 보정 없이 계산")
        log("[경고]", warnings[-1])

    season_hist = hist_comp[hist_comp["season"] == season]
    season_teams = sorted(set(season_hist["home"]) | set(season_hist["away"]))
    tm, tg = _team_totals(hist_comp, season)
    av_all = {t: INJ.sg_team_availability(sg.get(t, []), tm.get(t, 0), tg.get(t, 0)) for t in season_teams}
    base_missing = float(np.mean([v["missing_share"] for v in av_all.values()])) if av_all else 0.10

    # 4) ESPN 선발 XI·배당 (다가오는 경기가 있을 때만)
    lineups: dict[str, dict] = {}
    markets: dict[str, dict | None] = {}
    for r in rows:
        summary = fetch.espn_summary(str(r["id"]), league)
        markets[r["id"]] = market_prob_uefa(summary)
        lu = INJ.espn_lineup(summary, {}, meta["espn2fd"])
        if lu:
            for side_name, side in lu.items():
                lineups[side_name] = side
    if rows:
        log(f"[ESPN:{league}] 선발 XI 공개 {len(lineups)}팀 · 배당 {sum(1 for v in markets.values() if v)}경기")

    adj: dict[str, dict] = {}
    for t in season_teams:
        av = av_all[t]
        mult, _why = INJ.attack_multiplier(av["missing_share"], None, base_missing, 0.965)
        adj[t] = {**av, "mult": mult, "why": "부상·징계", "lineup": lineups.get(t), "lineup_ratio": None}
    flagged = sum(1 for v in av_all.values() if v["n_out"] or v["n_doubt"])
    log(f"[보정:{league}] 리그 평균 결손 {base_missing*100:.1f}% · 결장·의심 {flagged}팀")

    st = standings(hist_comp, season)
    form = recent_form(hist_comp)
    cur_hybrid = {}
    for t in season_teams:
        ce = lookup.elo_at(t, now_utc)
        cur_hybrid[t] = ce if ce is not None else float(a0 + b * final_ratings.get(t, 1500.0))

    matches: list[dict] = []
    if rows:
        up = pd.DataFrame([{"id": r["id"], "kickoff": r["kickoff"], "home": r["home"], "away": r["away"],
                            "stage_slug": r["stage_slug"], "season_year": r["season_year"],
                            "code": comp, "slug": league, "season": season,
                            "date": (r["kickoff"] + timedelta(hours=9)).strftime("%Y-%m-%d")} for r in rows])
        ev, dc, preds, train, lgbm, elo_model = train_and_predict(
            hist_prep, final_ratings, calib, up, now_utc, adj, lookup, warnings)
        log(f"[모델:{league}] 학습 {len(train)}경기 · 예측 {len(ev)}경기 · DC rho={dc.rho:.3f} "
            f"홈이점={dc.gamma:.3f} β={dc.beta:.3f} · Elo coef={elo_model['clf'].coef_.round(3).tolist()}")
        meta_team = {}
        for name in set(up["home"]) | set(up["away"]):
            meta_team[name] = {"ko": C.KO_NAME.get(name, name), "elo": cur_hybrid.get(name),
                               "form": form.get(name, []),
                               "pts": st.get(name, {}).get("pts"), "rank": st.get(name, {}).get("rank")}
        for i, r in ev.iterrows():
            pr = preds[i]
            fid = up.iloc[i]["id"]
            mkt = markets.get(str(fid))
            ko = up.iloc[i]["kickoff"] + timedelta(hours=9)
            h, a = r["home"], r["away"]
            ok = adj.get(h, {}).get("lineup") and adj.get(a, {}).get("lineup")
            state = "lineup" if ok else "injury"
            feat_explain = {"h_elo": r.get("elo_h"), "a_elo": r.get("elo_a"),
                            "h_season_ppg": r.get("h_season_ppg"), "a_season_ppg": r.get("a_season_ppg"),
                            "h_rest_days": r.get("h_rest_days"), "a_rest_days": r.get("a_rest_days")}
            matches.append({
                "id": int(fid) if str(fid).isdigit() else fid,
                "gw": f"{rno}R",
                "kickoff_utc": up.iloc[i]["kickoff"].strftime("%Y-%m-%dT%H:%MZ"),
                "kst": f"{ko.month}.{ko.day} ({WEEKDAY[ko.weekday()]}) {ko:%H:%M}",
                "home": h, "away": a,
                "p": pr["p"], "p_dc": pr["p_dc"], "p_lgbm": pr["p_lgbm"], "p_elo": pr["p_elo"],
                "lambda": pr["lambda"], "scores": pr["scores"],
                "market": mkt if mkt else None,
                "state": state, "adj": pr["adj"],
                "explain": EX.match_explanation(h, a, feat_explain, pr, dc, adj, market=mkt,
                                                meta=meta_team, state=state, scores=pr["scores"]),
            })
        matches.sort(key=lambda m: m["kickoff_utc"])
        for m in matches:
            p = m["p"]
            log(f"  {m['kst']}  {m['home']:>22s} vs {m['away']:<22s} "
                f"H {p['h']*100:.0f}% D {p['d']*100:.0f}% A {p['a']*100:.0f}%  "
                f"xG {m['lambda']['h']:.2f}-{m['lambda']['a']:.2f}  [{m['state']}]")

    # 5) 아카이브·채점
    grading = []
    for r in results or []:
        try:
            grading.append({"id": int(r["id"]), "kickoff_time": r.get("kickoff_time"),
                            "team_h_score": r.get("team_h_score"), "team_a_score": r.get("team_a_score"),
                            "finished": True, "started": True})
        except (TypeError, ValueError, KeyError):
            continue
    bt = _load_backtest(league)
    try:
        track = TR.run(matches, grading, hist_comp, season, rno, now, log=log, league=league, backtest=bt)
    except Exception as e:  # noqa: BLE001
        warnings.append(f"예측 아카이브·채점 실패({e}) — 이전 누적 기록 유지")
        log("[경고]", warnings[-1])
        track = None

    # 6) 페이로드
    teams = {}
    inj_note = ("출전 가능 확률은 SportsGambler 기준 — 결장(부상·징계) 0%, 의심 50% 가중치. "
                "% 표시는 의심 선수의 출전 가능 확률입니다.")
    for name in season_teams:
        a = adj.get(name, {})
        teams[name] = {
            "name": name, "ko": C.KO_NAME.get(name, name), "badge": logos.get(name, ""),
            "elo": cur_hybrid.get(name), "form": form.get(name, []),
            "xgf5": None, "xga5": None,
            "pts": st.get(name, {}).get("pts"), "rank": st.get(name, {}).get("rank"),
            "inj": {"missing_share": a.get("missing_share", 0), "absences": a.get("absences", []),
                    "n_out": a.get("n_out", 0), "n_doubt": a.get("n_doubt", 0), "note": inj_note},
            "mult": a.get("mult", 1.0), "lineup": _lineup_payload(a.get("lineup")),
        }
    upd = now.astimezone(KST)
    n_hist = int(len(hist_prep))
    tags = [
        f"<b>{n_hist:,}</b>UEFA 경기 학습",
        (f"다음 라운드 <b>{len(matches)}</b>경기" if matches else f"<b>{rno}R</b> 1월 말 재개 예정" if rno in (7, 8) else f"다음 <b>{rno}R</b> 대기"),
        f"SportsGambler 부상·징계 <b>{flagged}</b>팀 반영",
        f"ESPN 선발 <b>{len(lineups)}</b>팀",
        "90분 정규시간 · ClubElo+자체 Elo 보완",
    ]
    if rows:
        subtitle = f"{season} · {gw_name} · {len(matches)}경기"
    else:
        hint = "1월 말 재개 예정" if rno in (7, 8) else "재개 예정"
        subtitle = f"{season} · 리그 페이즈 휴식기 · 다음 {rno}R {hint}"
    if warnings:
        subtitle += " · 일부 소스 대체"
    payload = {
        "build": hashlib.sha1(build_site.TEMPLATE.encode("utf-8")).hexdigest()[:10],
        "generated_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "updated_kst": upd.strftime("%Y-%m-%d %H:%M"),
        "mode": "auto" if (os.environ.get("GITHUB_ACTIONS") or os.environ.get("EPL_AUTO")) else "manual",
        "league": {"code": league, "key": meta["key"], "name": meta["name"], "ko": meta["ko"],
                   "full_ko": meta["full_ko"], "inj_source": meta["inj_source"]},
        "season": season, "gameweek": {"id": rno, "name": gw_name},
        "subtitle": subtitle, "tags": tags,
        "note": _model_note(league, bt or {}),
        "footer": _footer(league), "howto": _howto(league, bt or {}),
        "gloss_source": ("부상·징계 목록은 SportsGambler 에서 가져오며, 결장(부상·징계)은 0% · 출전 의심은 50% 가중치로 결손 전력을 계산합니다. "
                         "UEFA 대회는 90분 정규시간 승·무·패 기준(연장·승부차기 골 제외)이며 ClubElo가 없는 구단은 UEFA 경기 결과로 계산한 자체 Elo를 ClubElo 스케일로 보정해 대체합니다."),
        "counts": {"history": len(hist_prep), "train": n_hist, "round": len(matches)},
        "sources": {"warnings": warnings},
        "teams": teams, "matches": matches, "track": track,
    }
    if not matches:
        payload["empty_html"] = break_html(league, rno, bt, track)
    _write_payload(league, payload)
    return payload


def _parse_utc(value) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _load_prev_payload(league: str) -> dict | None:
    path = os.path.join(C.DATA, C.LEAGUES[league]["latest"])
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
        return prev if isinstance(prev, dict) else None
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- 모델 설명 문구 (UEFA)
def _model_note(league: str, bt: dict) -> str:
    meta = C.LEAGUES[league]
    n = bt.get("n")
    n_txt = f"{n:,}" if isinstance(n, int) else "—"

    def f4(v):
        return f"{v:.4f}" if isinstance(v, (int, float)) else "—"

    def p1(v):
        return f"{v * 100:.1f}%" if isinstance(v, (int, float)) else "—"

    def scale_v(v):
        if not isinstance(v, (int, float)):
            return "—"
        return f"{v:.2f}" if round(v, 2) < 1.0 else f"{v:.3f}"

    ens_ll, mk_ll = bt.get("log_loss"), bt.get("market_log_loss")
    ours_v, mkt_v = scale_v(ens_ll), scale_v(mk_ll)
    return (
        "<b>적용</b> — UEFA 대회는 <b>Dixon-Coles+Elo</b>(득점 통계 모델) · <b>Elo 로지스틱</b>(하이브리드 Elo 모델) · "
        "<b>LightGBM</b>(AI 지표 모델) 세 모델의 확률을 <b>1/3씩 동일가중</b>으로 평균하고, "
        "SportsGambler 부상·징계(결장 0% · 의심 50%)를 Dixon-Coles의 기대득점(λ)에 최대 ±15% 반영합니다. "
        "모든 평가는 <b>90분 정규시간 승·무·패</b> 기준(연장·승부차기 골 제외)이고, "
        "ClubElo가 없는 구단은 UEFA 경기 결과로 계산한 자체 Elo를 ClubElo 스케일로 선형 보정해 대체했습니다. "
        "카드의 <b>판단 근거 보기</b>를 펼치면 경기별 계산 과정과 세 모델의 비중, 베팅 업체 배당과의 차이를 볼 수 있습니다."
        f"<div class=\"bt-lead\">아래 표는 <b>과거 {n_txt}경기를 사후에 몰래 보지 않고</b>(그 경기가 열리기 전에 예측해 두고) "
        f"채점한 {meta['ko']} 결과입니다. "
        "<b>오차 점수(<button type='button' class='term-tip' aria-expanded='false' data-term='Log-loss' data-tip='예측 확률이 실제 결과에 얼마나 가까웠는지 재는 오차 점수입니다. 낮을수록 정확하고, 동전 던지기처럼 33%씩 찍으면 1.10입니다.'>Log-loss<span class='ti' aria-hidden='true'>?</span></button>)는 0에 가까울수록 정확</b>하고, "
        "승·무·패를 <b>아무렇게나 동전 던지기(33%씩)로 찍으면 1.099점</b>이 나옵니다. "
        f"세 모델을 같은 비중으로 섞은 앙상블({f4(ens_ll)})이 각 모델 단독({f4(bt.get('dc_log_loss'))}·{f4(bt.get('elo_log_loss'))}·{f4(bt.get('lgbm_log_loss'))})보다 오차가 작고, "
        f"베팅 시장 배당({f4(mk_ll)})보다는 아직 오차가 큽니다.</div>"
        "<table class=\"bt\">"
        "<tr><th>모델 / 비교 대상</th><th>예측 오차 ↓<br>(낮을수록 정확)</th><th>실제 적중률 ↑</th></tr>"
        f"<tr><td>Dixon-Coles+Elo(득점 통계) 단독</td><td>{f4(bt.get('dc_log_loss'))}</td><td>{p1(bt.get('dc_accuracy'))}</td></tr>"
        f"<tr><td>Elo 로지스틱(하이브리드 Elo) 단독</td><td>{f4(bt.get('elo_log_loss'))}</td><td>{p1(bt.get('elo_accuracy'))}</td></tr>"
        f"<tr><td>LightGBM(AI 지표) 단독</td><td>{f4(bt.get('lgbm_log_loss'))}</td><td>{p1(bt.get('lgbm_accuracy'))}</td></tr>"
        f"<tr class=\"ours\"><td>우리 최종 앙상블 (3모델 동일가중 · {n_txt}경기 실전형 테스트)</td><td>{f4(ens_ll)}</td><td>{p1(bt.get('accuracy'))}</td></tr>"
        f"<tr><td>시장 배당(마감, 베팅 업체) — 비교 기준</td><td>{f4(mk_ll)}</td><td>{p1(bt.get('market_accuracy'))}</td></tr>"
        "<tr class=\"ref\"><td>참고 · 동전 던지기처럼 33%씩 찍기</td><td>1.0986</td><td>—</td></tr>"
        "</table>"
        "<div class=\"scale\">"
        "<div class=\"sc-h\">Log-loss 눈금 — 이 숫자가 어느 정도인지</div>"
        "<ul>"
        "<li class=\"worst\"><span class=\"v\">1.10</span>아무렇게나 찍기(승·무·패 33%씩) — <em>꼴찌 기준</em></li>"
        f"<li class=\"ours\"><span class=\"v\">{ours_v}</span><b>우리 앙상블</b>({f4(ens_ll)} · 적중률 {p1(bt.get('accuracy'))}) — <em>단독 모델보다 개선</em></li>"
        f"<li class=\"best\"><span class=\"v\">{mkt_v}</span><b>베팅 시장 마감 배당</b>({f4(mk_ll)} · 적중률 {p1(bt.get('market_accuracy'))}) — <em>UEFA 대회에서 특히 정교함</em></li>"
        "<li class=\"perfect\"><span class=\"v\">0.00</span>100% 전부 맞힘 — <em>이론상 완벽, 실제로는 불가능</em></li>"
        "</ul>"
        f"<div class=\"sc-note\">1.10이 꼴찌 기준이고 {mkt_v}가 현실 최고치입니다. 우리 앙상블은 <b>{ours_v}</b>입니다. "
        "UEFA 경기는 90분 정규시간 결과 기준이며, ClubElo가 중소리그 구단을 다루지 않아 미매칭 구단은 자체 UEFA Elo 보완값을 씁니다(2026-27은 ClubElo 마지막 스냅샷이 9월 1일이라 지연이 있습니다).</div>"
        "</div>"
    )


def _footer(league: str) -> str:
    meta = C.LEAGUES[league]
    rows = [
        ("ESPN " + meta["ko"], meta["espn_url"],
         "일정 · 90분 정규시간 결과 · 선발 XI · 배당"),
        ("SportsGambler", meta["sg_url"],
         "부상 · 징계 목록"),
        ("ClubElo", "http://clubelo.com/",
         "구단별 Elo 전력 점수 (미매칭 구단은 자체 UEFA Elo 보완)"),
    ]
    cards = "".join(
        f'<div><a href="{u}" target="_blank" rel="noopener">{n}</a><span>{d}</span></div>'
        for n, u, d in rows)
    return ('<div class="srch">📚 데이터 출처 — 이 페이지의 예측에 쓴 자료</div>'
            f'<div class="src">{cards}</div>'
            '<div class="lic">참고용 예측이며 결과를 보장하지 않습니다.</div>'
            '<div class="repo"><a href="https://github.com/WOOJEONGRYEOL/eplsoccerpredict" '
            'target="_blank" rel="noopener">WOOJEONGRYEOL/eplsoccerpredict</a>'
            ' · 모델·데이터 설명은 저장소 README</div>')


def _howto(league: str, bt: dict) -> dict:
    meta = C.LEAGUES[league]
    ll = bt.get("log_loss")
    ll_txt = f"{ll:.4f}" if isinstance(ll, (int, float)) else "—"
    n = bt.get("n")
    n_txt = f"{n:,}경기" if isinstance(n, int) else "과거 경기"
    return {
        "ens": (f"과거 <b>{n_txt}</b>를, 결과를 보기 전에 미리 예측해 채점한 실전형 테스트에서 "
                f"세 모델 동일가중 앙상블의 오차(Log-loss)가 <b>{ll_txt}</b>이었습니다 — <b>낮을수록 정확</b>하고, "
                "세 확률을 1/3씩 찍으면 1.099입니다. UEFA 대회는 90분 정규시간 기준이며, "
                "Dixon-Coles+Elo·Elo 로지스틱(하이브리드)·LightGBM 세 모델을 1/3씩 평균합니다."),
        "src": (f'<a href="{meta["espn_url"]}" target="_blank" rel="noopener">ESPN {build_site._esc(meta["ko"])}</a> · '
                f'<a href="{meta["sg_url"]}" target="_blank" rel="noopener">SportsGambler</a> · '
                f'<a href="http://clubelo.com/" target="_blank" rel="noopener">ClubElo</a> '
                f'<span class="ht-ring">(이 사이트들은 예측값을 주는 곳이 아니라 경기 일정·결과·선발·부상·Elo 같은 원본 데이터 출처입니다)</span>'),
        "text": ("일정·선발 XI·배당·90분 정규시간 결과는 ESPN, 부상·징계는 SportsGambler, 팀 전력(Elo)은 ClubElo에서 가져옵니다. "
                 "ClubElo가 다루지 않는 구단은 UEFA 경기 결과로 계산한 자체 Elo를 웜업 구간 ClubElo 매칭쌍으로 선형 보정해 대체하고, "
                 "LightGBM은 하이브리드 Elo·휴식일·최근 5/10경기 성적·시즌 누적 등 46개 지표로 학습합니다."),
    }


def model_note(league: str, bt: dict | None = None) -> str:
    return _model_note(league, bt or _load_backtest(league) or {})


def footer_html(league: str) -> str:
    return _footer(league)


def howto_for(league: str) -> dict:
    return _howto(league, _load_backtest(league) or {})
