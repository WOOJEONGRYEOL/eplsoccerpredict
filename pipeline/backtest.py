"""라리가·세리에 A·분데스리가 시간순 out-of-sample 백테스트.

매월 1일 그 전까지의 경기로만 Dixon-Coles·LightGBM 을 다시 학습해 그 달의 경기를
예측하고 채점한다(그 경기가 열리기 전에 예측해 두고, 결과를 본 뒤에는 다시 안 본다).
비교 기준은 Football-Data 마감 평균 배당(AvgH/D/A)에서 마진을 뺀 시장 확률이다.

    python3 -m pipeline.backtest esp.1
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config as C
from . import data as D
from . import model as M

OUTCOMES = ("h", "d", "a")


def _metrics(rows: list[dict], key: str, n_key: str | None = None) -> tuple[float, float, int]:
    """rows 의 확률 dict(key)와 실제 결과로 log-loss·적중률."""
    ll, hits, n = 0.0, 0, 0
    for r in rows:
        p = r.get(key)
        if not p:
            continue
        actual = r["actual"]
        q = max(float(p[actual]), 1e-6)
        ll += -math.log(q)
        pick = max(OUTCOMES, key=lambda k: p[k])
        hits += int(pick == actual)
        n += 1
    if not n:
        return float("nan"), float("nan"), 0
    return round(ll / n, 4), round(hits / n, 4), n


def market_prob(r) -> dict | None:
    """Football-Data 평균 배당(AvgH/D/A) -> 마진 제거 시장 확률."""
    try:
        oh, od, oa = float(r["odds_h"]), float(r["odds_d"]), float(r["odds_a"])
    except (TypeError, ValueError, KeyError):
        return None
    if not all(math.isfinite(x) and x > 1.0 for x in (oh, od, oa)):
        return None
    inv = [1.0 / oh, 1.0 / od, 1.0 / oa]
    s = sum(inv)
    return {"h": inv[0] / s, "d": inv[1] / s, "a": inv[2] / s}


def run_backtest(league: str, hist: pd.DataFrame | None = None, start_season: str = "2022-23",
                 log=print) -> dict:
    meta = C.LEAGUES[league]
    if hist is None:
        hist = D.load_history(os.path.join(C.DATA, meta["history"]))
    hist = hist.dropna(subset=["fthg", "ftag"]).sort_values("kickoff").reset_index(drop=True)
    feats = D.feats_for(league)
    up_empty = hist.iloc[:0][["date", "kickoff", "home", "away", "elo_h", "elo_a"]].copy()
    tr, _ = D.build_features(hist, up_empty)
    odds = hist[["kickoff", "home", "away", "odds_h", "odds_d", "odds_a"]].drop_duplicates(
        ["kickoff", "home", "away"], keep="last")
    tr = tr.merge(odds, on=["kickoff", "home", "away"], how="left")
    tr = tr.sort_values("kickoff").reset_index(drop=True)
    start = pd.Timestamp(f"{start_season[:4]}-08-01")
    test_rows = tr[tr.kickoff >= start].copy()
    months = sorted(test_rows.kickoff.dt.to_period("M").unique())
    log(f"[백테스트:{league}] 학습 {len(tr)}경기 · 테스트 {len(test_rows)}경기 · {len(months)}개월")

    rows: list[dict] = []
    for per in months:
        m_start = per.to_timestamp()
        m_end = (per + 1).to_timestamp()
        train = tr[tr.kickoff < m_start]
        test = tr[(tr.kickoff >= m_start) & (tr.kickoff < m_end)]
        if len(train) < 100 or not len(test):
            continue
        teams = sorted(set(train.home) | set(train.away) | set(test.home) | set(test.away))
        dc = M.DixonColes().fit(train, teams=teams)
        lgbm = M.train_lgbm(train, feats=feats)
        preds = M.predict(lgbm, dc, test, {}, feats=feats)
        for i, (_, r) in enumerate(test.iterrows()):
            pr = preds[i]
            actual = "h" if r["fthg"] > r["ftag"] else ("d" if r["fthg"] == r["ftag"] else "a")
            mkt = market_prob(r)
            rows.append({"actual": actual, "p": pr["p"], "p_dc": pr["p_dc"],
                         "p_lgbm": pr["p_lgbm"], "market": mkt})
        log(f"  {per}  테스트 {len(test)}경기")
    ens_ll, ens_acc, n = _metrics(rows, "p")
    dc_ll, dc_acc, _ = _metrics(rows, "p_dc")
    lg_ll, lg_acc, _ = _metrics(rows, "p_lgbm")
    mk_ll, mk_acc, mk_n = _metrics(rows, "market")
    out = {
        "league": league,
        "label": f"{n:,}경기 실전형 테스트(그 경기 전에 예측)",
        "seasons": f"{start_season} ~ {tr['season'].max()}",
        "n": n,
        "log_loss": ens_ll, "accuracy": ens_acc,
        "dc_log_loss": dc_ll, "dc_accuracy": dc_acc,
        "lgbm_log_loss": lg_ll, "lgbm_accuracy": lg_acc,
        "market_log_loss": mk_ll, "market_accuracy": mk_acc, "market_n": mk_n,
        "blend_w": C.BLEND_W,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
    }
    log(f"[백테스트:{league}] 앙상블 {ens_ll} ({ens_acc*100:.1f}%) · DC {dc_ll} · LGBM {lg_ll} · 시장 {mk_ll}")
    return out


def main(argv: list[str]) -> int:
    leagues = argv[1:] or ["esp.1", "ita.1", "ger.1"]
    for lg in leagues:
        res = run_backtest(lg)
        path = os.path.join(C.DATA, C.LEAGUES[lg]["backtest"])
        with open(path, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        print(f"[저장] {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
