"""경기 이력 갱신 + Elo(as-of) + 폼 피처.

history.csv 는 '이미 끝난 경기'만 담는다. 매 실행마다
  1) Football-Data 최신 결과를 덧붙이고(없으면 그대로),
  2) ClubElo 스냅샷(2026-09-01까지) 이후 구간을 동일 규칙 Elo 업데이트로 이어붙이고,
  3) 다가오는 경기용 피처(직전 5·10경기 폼, 휴식일, 시즌 누적)를 계산한다.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from . import config as C


# 라리가·세리에 A·분데스리가는 2025-26 이전 시즌에 Opta xG 컬럼이 없다 — 2026-27 의 실제 HxG/AxG 로
# 맞춘 슈팅 기반 추정식(유효슈팅 0.22, 그 외 슈팅 0.07). 2026-27 은 실제 HxG/AxG 를 그대로 쓴다.
XG_SOT, XG_OTHER = 0.22, 0.07
STAT_COLS = ("hst", "ast", "hs", "as", "hc", "ac", "odds_h", "odds_d", "odds_a")


def _history_path(league: str | None) -> str:
    if not league or league == "eng.1":
        return C.HISTORY
    meta = C.LEAGUES.get(league)
    return os.path.join(C.DATA, meta["history"]) if meta else C.HISTORY


def load_history(path: str | None = None) -> pd.DataFrame:
    h = pd.read_csv(path or C.HISTORY)
    h["date"] = pd.to_datetime(h["date"])
    h["kickoff"] = pd.to_datetime(h["kickoff"], errors="coerce").fillna(h["date"])
    for c in ("fthg", "ftag", "xg_h", "xg_a", "elo_h", "elo_a") + STAT_COLS:
        if c in h.columns:
            h[c] = pd.to_numeric(h[c], errors="coerce")
    return h.sort_values(["kickoff", "home"]).reset_index(drop=True)


def proxy_xg(sot, shots) -> float:
    """슈팅·유효슈팅에서 추정한 기대득점(라리가·세리에 A·분데스리가 과거 시즌용)."""
    try:
        s = float(sot)
        sh = float(shots) if shots is not None and not pd.isna(shots) else s
    except (TypeError, ValueError):
        return np.nan
    if pd.isna(s):
        return np.nan
    other = max(sh - s, 0.0)
    return float(max(0.05, XG_SOT * s + XG_OTHER * other))


def fd_row(r, league: str) -> dict | None:
    """Football-Data 한 행 -> history 행(리그별)."""
    if pd.isna(r.get("FTHG")) or pd.isna(r.get("FTAG")):
        return None
    row = {
        "season": _season_of(r["date"]), "date": r["date"], "kickoff": r["kickoff"],
        "home": r["HomeTeam"], "away": r["AwayTeam"],
        "fthg": int(r["FTHG"]), "ftag": int(r["FTAG"]),
        "elo_h": np.nan, "elo_a": np.nan,
    }
    if league == "eng.1":
        return row
    xh = r.get("HxG")
    xa = r.get("AxG")
    row["xg_h"] = float(max(0.05, xh)) if pd.notna(xh) else proxy_xg(r.get("HST"), r.get("HS"))
    row["xg_a"] = float(max(0.05, xa)) if pd.notna(xa) else proxy_xg(r.get("AST"), r.get("AS"))
    for col, src in (("hst", "HST"), ("ast", "AST"), ("hs", "HS"), ("as", "AS"),
                     ("hc", "HC"), ("ac", "AC"), ("odds_h", "AvgH"), ("odds_d", "AvgD"),
                     ("odds_a", "AvgA")):
        row[col] = float(r[src]) if pd.notna(r.get(src)) else np.nan
    return row


def _season_of(day: pd.Timestamp) -> str:
    y = day.year if day.month >= 7 else day.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def backfill_history(league: str, frames: list[pd.DataFrame], calib: dict) -> pd.DataFrame:
    """여러 시즌 Football-Data CSV -> history DataFrame(라리가·세리에 A·분데스리가 최초 구축용)."""
    rows = []
    seen = set()
    for fd in frames:
        for _, r in fd.iterrows():
            key = (r["date"].strftime("%Y-%m-%d"), r["HomeTeam"], r["AwayTeam"])
            if key in seen:
                continue
            row = fd_row(r, league)
            if row is None:
                continue
            seen.add(key)
            rows.append(row)
    out = pd.DataFrame(rows)
    return out.sort_values(["kickoff", "home"]).reset_index(drop=True)


def update_history(hist: pd.DataFrame, fd: pd.DataFrame, calib: dict,
                   league: str = "eng.1") -> tuple[pd.DataFrame, list[dict]]:
    """Football-Data 결과 중 history 에 없는 경기를 추가한다.

    EPL 은 xG 를 Opta→Understat 스케일로 보정하고, 라리가·세리에 A·분데스리가는 실제 xG 가 있는
    2026-27 외에는 슈팅·유효슈팅 기반 추정 xG 를 쓴다.
    """
    known = set(zip(hist["date"].dt.strftime("%Y-%m-%d"), hist["home"], hist["away"]))
    sh, ih = calib["h"]["slope"], calib["h"]["intercept"]
    sa, ia = calib["a"]["slope"], calib["a"]["intercept"]
    new_rows: list[dict] = []
    for _, r in fd.iterrows():
        key = (r["date"].strftime("%Y-%m-%d"), r["HomeTeam"], r["AwayTeam"])
        if key in known:
            continue
        if league == "eng.1":
            if pd.isna(r["FTHG"]) or pd.isna(r["FTAG"]):
                continue
            xg_h = max(0.05, ih + sh * r["HxG"]) if pd.notna(r["HxG"]) else np.nan
            xg_a = max(0.05, ia + sa * r["AxG"]) if pd.notna(r["AxG"]) else np.nan
            new_rows.append({
                "season": _season_of(r["date"]), "date": r["date"], "kickoff": r["kickoff"],
                "home": r["HomeTeam"], "away": r["AwayTeam"],
                "fthg": int(r["FTHG"]), "ftag": int(r["FTAG"]),
                "xg_h": xg_h, "xg_a": xg_a, "elo_h": np.nan, "elo_a": np.nan,
            })
        else:
            row = fd_row(r, league)
            if row is not None:
                new_rows.append(row)
    if not new_rows:
        return hist, []
    add = pd.DataFrame(new_rows)
    out = pd.concat([hist, add], ignore_index=True)
    for c in list(add.columns):
        if c not in out.columns:
            out[c] = np.nan
    out = out.sort_values(["kickoff", "home"]).reset_index(drop=True)
    return out, new_rows


# ---------------------------------------------------------------- Elo
def attach_elo(hist: pd.DataFrame, elo: pd.DataFrame) -> pd.DataFrame:
    """경기 '직전' Elo. ClubElo 마지막 스냅샷(2026-09-01)까지는 그 값,
    그 이후는 같은 규칙(홈 +70, K=20, 골차 배수)으로 순차 업데이트한 잠정값."""
    h = hist.copy()
    if elo is None or not len(elo):
        return h
    el = elo.copy()
    el["date"] = pd.to_datetime(el["date"])
    last = el["date"].max()
    snap = el[el["date"] <= last]

    n = len(h)
    left = pd.DataFrame({
        "idx": np.concatenate([h.index.values, h.index.values]),
        "side": np.concatenate([np.zeros(n, dtype=int), np.ones(n, dtype=int)]),
        "date": np.concatenate([h["date"].values, h["date"].values]),
        "team": np.concatenate([h["home"].values, h["away"].values]),
    }).sort_values("date")
    right = snap.rename(columns={"club": "team"})[["date", "team", "elo"]].sort_values("date")
    m = pd.merge_asof(left, right, on="date", by="team", direction="backward")
    m = m.sort_values(["idx", "side"])
    h_elo = m[m.side == 0].set_index("idx")["elo"].reindex(h.index).to_numpy(dtype=float).copy()
    a_elo = m[m.side == 1].set_index("idx")["elo"].reindex(h.index).to_numpy(dtype=float).copy()

    # 스냅샷 이후 구간: 순차 업데이트
    later = h[h["date"] > last].index
    cur = {}
    for t in set(h["home"]) | set(h["away"]):
        s = snap[snap["club"] == t]
        cur[t] = float(s["elo"].iloc[-1]) if len(s) else np.nan
    gdm = {0: 1.0, 1: 1.0, 2: 1.5, 3: 1.75}
    for i in later:
        r = h.loc[i]
        setting = cur.get(r["home"]), cur.get(r["away"])
        if any(pd.isna(v) for v in setting):
            continue
        h_elo[i] = cur[r["home"]]
        a_elo[i] = cur[r["away"]]
        dr = cur[r["home"]] - cur[r["away"]] + C.HA_ELO
        we = 1.0 / (1.0 + 10 ** (-dr / 400.0))
        res = 1.0 if r["fthg"] > r["ftag"] else (0.5 if r["fthg"] == r["ftag"] else 0.0)
        gd = int(abs(r["fthg"] - r["ftag"]))
        delta = 20.0 * gdm.get(gd, 2.0) * (res - we)
        cur[r["home"]] += delta
        cur[r["away"]] -= delta
    h["elo_h"] = np.round(h_elo, 2)
    h["elo_a"] = np.round(a_elo, 2)
    h["elo_h"] = h["elo_h"].fillna(hist["elo_h"])
    h["elo_a"] = h["elo_a"].fillna(hist["elo_a"])
    # 경기 후 Elo(다음 경기 직전 값) — 현재 전력 표시·예측 피처에 쓴다
    dr = h["elo_h"] - h["elo_a"] + C.HA_ELO
    we = 1.0 / (1.0 + 10 ** (-dr / 400.0))
    res = np.where(h["fthg"] > h["ftag"], 1.0, np.where(h["fthg"] == h["ftag"], 0.5, 0.0))
    gd = (h["fthg"] - h["ftag"]).abs()
    mult = gd.map(lambda g: {0: 1.0, 1: 1.0, 2: 1.5, 3: 1.75}.get(int(g), 2.0) if pd.notna(g) else np.nan)
    delta = 20.0 * mult * (res - we)
    h["elo_h_post"] = (h["elo_h"] + delta).round(2)
    h["elo_a_post"] = (h["elo_a"] - delta).round(2)
    return h


def current_elo(hist: pd.DataFrame) -> dict[str, float]:
    """각 팀의 '지금' Elo(마지막 경기 후 값)."""
    cur: dict[str, float] = {}
    for r in hist.sort_values("kickoff").itertuples():
        if pd.notna(getattr(r, "elo_h_post", None)):
            cur[r.home] = float(r.elo_h_post)
        elif pd.notna(r.elo_h):
            cur[r.home] = float(r.elo_h)
        if pd.notna(getattr(r, "elo_a_post", None)):
            cur[r.away] = float(r.elo_a_post)
        elif pd.notna(r.elo_a):
            cur[r.away] = float(r.elo_a)
    return cur


# ---------------------------------------------------------------- 피처
FEATS = [
    "h_elo", "a_elo", "elo_diff", "elo_exp_home",
    "h_xgf_5", "h_xga_5", "a_xgf_5", "a_xga_5",
    "h_xgf_10", "h_xga_10", "a_xgf_10", "a_xga_10",
    "h_gf_5", "h_ga_5", "a_gf_5", "a_ga_5",
    "h_pts_5", "a_pts_5", "h_pts_10", "a_pts_10",
    "h_home_xgf_5", "h_home_xga_5", "a_away_xgf_5", "a_away_xga_5",
    "h_rest_days", "a_rest_days", "h_season_ppg", "a_season_ppg",
    "h_season_matches", "a_season_matches",
    "att_home", "att_away",
]
# 라리가·세리에 A·분데스리가는 슈팅(유효슈팅)·코너 최근 5경기 피처를 더한다.
FEATS_ESP = FEATS + ["h_sot_5", "a_sot_5", "h_cor_5", "a_cor_5"]


def feats_for(league: str | None) -> list[str]:
    return FEATS if (not league or league == "eng.1") else FEATS_ESP


def _team_long(df: pd.DataFrame) -> pd.DataFrame:
    common = ["date", "kickoff", "season", "mid"]
    hst = df["hst"] if "hst" in df else pd.Series(np.nan, index=df.index)
    ast = df["ast"] if "ast" in df else pd.Series(np.nan, index=df.index)
    hc = df["hc"] if "hc" in df else pd.Series(np.nan, index=df.index)
    ac = df["ac"] if "ac" in df else pd.Series(np.nan, index=df.index)
    home = pd.DataFrame({
        **{c: df[c] for c in common},
        "team": df["home"], "opp": df["away"], "is_home": 1,
        "gf": df["fthg"], "ga": df["ftag"], "xgf": df["xg_h"], "xga": df["xg_a"],
        "elo": df["elo_h"], "elo_opp": df["elo_a"],
        "sot": hst, "cor": hc,
    })
    away = pd.DataFrame({
        **{c: df[c] for c in common},
        "team": df["away"], "opp": df["home"], "is_home": 0,
        "gf": df["ftag"], "ga": df["fthg"], "xgf": df["xg_a"], "xga": df["xg_h"],
        "elo": df["elo_a"], "elo_opp": df["elo_h"],
        "sot": ast, "cor": ac,
    })
    lg = pd.concat([home, away], ignore_index=True)
    lg["pts"] = np.select([lg.gf > lg.ga, lg.gf == lg.ga], [3, 1], 0)
    lg = lg.sort_values(["team", "kickoff", "mid"]).reset_index(drop=True)
    return lg


def _rolling(lg: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=lg.index)

    def roll(col: str, w: int) -> pd.Series:
        s = lg[col].astype(float)
        return s.groupby(lg["team"], sort=False).transform(
            lambda x: x.shift(1).rolling(w, min_periods=1).mean())

    for w in (5, 10):
        for c in ("xgf", "xga", "gf", "ga", "pts"):
            out[f"{c}_{w}"] = roll(c, w)
    key = [lg["team"], lg["is_home"]]
    for c, w in (("xgf", 5), ("xga", 5)):
        out[f"venue_{c}_{w}"] = (lg[c].astype(float).groupby(key, sort=False)
                                 .transform(lambda x: x.shift(1).rolling(w, min_periods=1).mean()))
    # 슈팅(유효슈팅)·코너 최근 5경기 — 라리가·세리에 A·분데스리가 추가 피처
    for c in ("sot", "cor"):
        out[f"{c}_5"] = (lg[c].astype(float).groupby(lg["team"], sort=False).transform(
            lambda x: x.shift(1).rolling(5, min_periods=1).mean()))
    prev = lg.groupby("team", sort=False)["kickoff"].shift(1)
    out["rest_days"] = ((lg["kickoff"] - prev).dt.total_seconds() / 86400.0).clip(upper=60)

    acc: dict[tuple, list] = {}
    ppg, nm = [], []
    for season, t, pts in zip(lg["season"], lg["team"], lg["pts"]):
        k = (season, t)
        p, n = acc.get(k, [0.0, 0])
        ppg.append(p / n if n else np.nan)
        nm.append(n)
        acc[k] = [p + pts, n + 1]
    out["season_ppg"] = ppg
    out["season_matches"] = nm
    return out


def build_features(hist: pd.DataFrame, upcoming: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """끝난 경기 = 학습용 피처, 다가오는 경기 = 예측용 피처.

    upcoming 은 home/away/kickoff/date 컬럼을 가진 빈 결과 행(여러 개 가능).
    """
    h = hist.copy()
    h["mid"] = np.arange(len(h))
    h["_up"] = False
    u = upcoming.copy()
    if len(u):
        u["mid"] = len(h) + np.arange(len(u))
        u["season"] = u["date"].map(_season_of)
        u["fthg"] = np.nan
        u["ftag"] = np.nan
        u["xg_h"] = np.nan
        u["xg_a"] = np.nan
        if "elo_h" not in u:
            u["elo_h"] = np.nan
            u["elo_a"] = np.nan
        u["_up"] = True
    df = pd.concat([h, u], ignore_index=True).sort_values(["kickoff", "home"]).reset_index(drop=True)

    lg = _team_long(df)
    lg = pd.concat([lg, _rolling(lg)], axis=1)

    # 팀-경기 -> 경기 단위로 되돌리기
    home = lg[lg.is_home == 1].set_index("mid").sort_index()
    away = lg[lg.is_home == 0].set_index("mid").sort_index().reindex(home.index)
    m = pd.DataFrame(index=home.index)
    for c in ("date", "kickoff", "season", "team"):
        m[c] = home[c].values
    m["home"] = home["team"].values
    m["away"] = away["team"].values
    m["fthg"] = home["gf"].values
    m["ftag"] = away["gf"].values
    m["_up"] = df.set_index("mid")["_up"].reindex(m.index).fillna(False).astype(bool).values

    for c in ("xgf_5", "xga_5", "xgf_10", "xga_10", "gf_5", "ga_5", "pts_5", "pts_10",
              "venue_xgf_5", "venue_xga_5", "rest_days", "season_ppg", "season_matches",
              "sot_5", "cor_5"):
        m[f"h_{c}"] = home[c].values
        m[f"a_{c}"] = away[c].values
    m["h_home_xgf_5"] = m.pop("h_venue_xgf_5")
    m["h_home_xga_5"] = m.pop("h_venue_xga_5")
    m["a_away_xgf_5"] = m.pop("a_venue_xgf_5")
    m["a_away_xga_5"] = m.pop("a_venue_xga_5")
    m["h_elo"] = home["elo"].values
    m["a_elo"] = away["elo"].values
    m["elo_diff"] = m["h_elo"] - m["a_elo"]
    m["elo_exp_home"] = 1.0 / (1.0 + 10 ** (-(m["elo_diff"] + C.HA_ELO) / 400.0))
    m["att_home"] = m["h_xgf_10"] - m["a_xga_10"]
    m["att_away"] = m["a_xgf_10"] - m["h_xga_10"]

    m = m.reset_index(drop=True).sort_values("kickoff", kind="stable").reset_index(drop=True)
    tr = m[~m["_up"]].copy()
    tr["target"] = np.select([tr.fthg > tr.ftag, tr.fthg == tr.ftag], [0, 1], 2)
    up = m[m["_up"]].copy()
    return tr.reset_index(drop=True), up.reset_index(drop=True)
