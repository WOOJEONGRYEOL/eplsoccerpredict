"""모델: Dixon-Coles(시간감쇠) + LightGBM, 그리고 블렌드.

- Dixon-Coles: 팀 공격/수비 강도로 기대득점(λ)과 스코어 분포를 만든다. 부상·선발 보정은 λ 에 곱한다.
- LightGBM: Elo·xG 폼·휴식일·시즌 성적 등 32개 피처로 승/무/패 확률.
- 최종 확률 = 0.4 × LightGBM + 0.6 × Dixon-Coles
  (epl-model 6시즌 2,040경기 out-of-sample 에서 이 가중치가 log-loss 0.9836 으로 최소)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson

from . import config as C
from .data import FEATS


def score_matrix(lh: float, la: float, rho: float, max_goals: int = 8) -> np.ndarray:
    x = np.arange(max_goals + 1)
    m = np.outer(poisson.pmf(x, lh), poisson.pmf(x, la))
    m[0, 0] *= max(1e-9, 1.0 - lh * la * rho)
    m[0, 1] *= max(1e-9, 1.0 + lh * rho)
    m[1, 0] *= max(1e-9, 1.0 + la * rho)
    m[1, 1] *= max(1e-9, 1.0 - rho)
    return m / m.sum()


def probs_from_matrix(m: np.ndarray) -> np.ndarray:
    p = np.array([np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])
    p = np.clip(p, 1e-9, None)
    return p / p.sum()


def top_scores(m: np.ndarray, k: int = 6) -> list[dict]:
    idx = np.dstack(np.unravel_index(np.argsort(m.ravel())[::-1][:k], m.shape))[0]
    return [{"s": f"{int(i)}-{int(j)}", "p": float(m[i, j])} for i, j in idx]


def score_grid(mat: np.ndarray, size: int = 5, rho: float | None = None) -> dict:
    """득점 행렬의 앞 size×size(0~size-1골)를 승·무·패 영역 합계와 함께 돌려준다.

    cells[i][j] = (홈 i골, 원정 j골) 확률. i>j 홈 승, i==j 무승부, i<j 원정팀 승.
    5×5 격자 밖(5골 이상) 몫은 tail 로 따로 더해, sums + tail = 통계 모델 확률이 된다.
    """
    k = min(int(size), mat.shape[0])
    g = mat[:k, :k]
    sums = {
        "h": float(np.tril(g, -1).sum()),
        "d": float(np.trace(g)),
        "a": float(np.triu(g, 1).sum()),
    }
    full = probs_from_matrix(mat)
    total = {"h": float(full[0]), "d": float(full[1]), "a": float(full[2])}
    tail = {s: float(total[s] - sums[s]) for s in ("h", "d", "a")}
    return {
        "n": int(k),
        "cells": [[float(v) for v in row] for row in g],
        "sums": sums, "tail": tail, "total": total,
        "rho": None if rho is None else float(rho),
    }


def _softmax(v) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    e = np.exp(v - v.max())
    return e / e.sum()


def shap_breakdown(raw_row, feats: list[str], top_k: int = 7) -> dict:
    """LightGBM TreeSHAP(pred_contrib=True) 기여도 한 경기 분해.

    LightGBM 의 pred_contrib=True 는 클래스마다 [지표 기여도 n개, 기준값 1개] 를
    이어 붙여 돌려준다(다중분류 softmax: 기준값 + 기여도 합 = 클래스 점수).
    점수(logit) 공간 기여도를 확률 효과(%p)로 바꾸려면, 기준 확률에서 지표 하나만
    더했을 때의 softmax 확률 변화로 계산한다. softmax 가 비선형이라 개별 효과 합과
    최종 확률의 차이는 '상호작용' 몫으로 따로 돌려준다.
    """
    n = len(feats)
    blocks = np.asarray(raw_row, dtype=float).reshape(3, n + 1)
    base_margin = blocks[:, -1]
    contrib = blocks[:, :n].T                      # (n_features, 3)
    base_p = _softmax(base_margin)
    final_p = _softmax(base_margin + contrib.sum(axis=0))
    eff = np.array([_softmax(base_margin + contrib[i]) - base_p for i in range(n)])
    order = np.argsort(-np.abs(eff).max(axis=1), kind="stable")
    keep = [int(i) for i in order[:top_k]]
    rest_idx = [int(i) for i in order[top_k:]]
    rest = eff[rest_idx].sum(axis=0) if rest_idx else np.zeros(3)
    resid = final_p - base_p - eff.sum(axis=0)

    def trio(v) -> dict:
        return {"h": float(v[0]), "d": float(v[1]), "a": float(v[2])}

    return {
        "base": trio(base_p), "final": trio(final_p),
        "items": [{"k": feats[i], "e": trio(eff[i])} for i in keep],
        "rest": trio(rest), "rest_n": int(len(rest_idx)),
        # '나머지 N개 지표 합' 행을 누르면 보여 줄 지표 목록 — 기여도 큰 순서 그대로.
        "rest_features": [feats[i] for i in rest_idx],
        "interaction": trio(resid), "n_features": int(n),
    }


class DixonColes:
    def __init__(self, xi: float = C.XI, reg: float = 0.0, use_elo: bool = False,
                 window_days: int | None = None):
        self.xi = xi
        # UEFA 용 선택 인자 — 기본값(reg=0·use_elo=False·window 없음)은 기존 4대 리그 식과 똑같다.
        self.reg = float(reg)
        self.use_elo = bool(use_elo)
        self.window_days = window_days
        self.beta = 0.0
        self.team_elo: dict[str, float] = {}
        self.mean_a = 0.0
        self.mean_d = 0.0
        self.teams: list[str] = []
        self.idx: dict[str, int] = {}
        self.attack = None
        self.defence = None
        self.gamma = 0.25
        self.rho = -0.05

    def _fit_uefa(self, matches: pd.DataFrame, teams: list[str] | None, cutoff) -> "DixonColes":
        """UEFA 백테스트(src/models.py DixonColes)와 같은 정규화·Elo 공변량·1500일 창 버전."""
        d = matches.copy()
        datecol = "kickoff" if "kickoff" in d.columns else "date"
        dt = pd.to_datetime(d[datecol])
        ref = pd.Timestamp(cutoff) if cutoff is not None else dt.max()
        d = d[dt < ref]
        dt = pd.to_datetime(d[datecol])
        if self.window_days:
            keep = dt >= ref - pd.Timedelta(days=self.window_days)
            d = d[keep]
            dt = dt[keep]
        d = d[d.fthg.notna() & d.ftag.notna()]
        dt = dt.loc[d.index]
        if teams is not None:
            d = d[d.home.isin(teams) & d.away.isin(teams)]
            dt = dt.loc[d.index]
        self.teams = sorted(teams if teams is not None else set(d.home) | set(d.away))
        self.idx = {t: i for i, t in enumerate(self.teams)}
        n = len(self.teams)
        d = d[d.home.isin(self.idx) & d.away.isin(self.idx)]
        dt = dt.loc[d.index]
        hi = d.home.map(self.idx).to_numpy()
        ai = d.away.map(self.idx).to_numpy()
        x = d.fthg.to_numpy(float)
        y = d.ftag.to_numpy(float)
        days = (ref - dt).dt.total_seconds().to_numpy() / 86400.0
        w = np.exp(-self.xi * days)
        if self.use_elo:
            z = (d["elo_h"].fillna(0.0).to_numpy(float) - d["elo_a"].fillna(0.0).to_numpy(float)) / 400.0
        else:
            z = np.zeros(len(d))
        m00, m01 = (x == 0) & (y == 0), (x == 0) & (y == 1)
        m10, m11 = (x == 1) & (y == 0), (x == 1) & (y == 1)
        reg = self.reg
        use_elo = self.use_elo

        def unpack(p):
            a, dd, gamma, rho = p[:n], p[n:2 * n], p[2 * n], p[2 * n + 1]
            beta = p[2 * n + 2] if use_elo else 0.0
            return a, dd, gamma, rho, beta

        def nll_grad(p):
            a, dd, gamma, rho, beta = unpack(p)
            bz = beta * z if use_elo else 0.0
            lh = np.exp(a[hi] + dd[ai] + gamma + bz)
            la = np.exp(a[ai] + dd[hi] - bz)
            t00 = np.clip(1.0 - lh * la * rho, 1e-10, None)
            t01 = np.clip(1.0 + lh * rho, 1e-10, None)
            t10 = np.clip(1.0 + la * rho, 1e-10, None)
            t11 = np.full_like(lh, max(1e-10, 1.0 - rho))
            ll = x * np.log(lh) - lh + y * np.log(la) - la
            tau = np.ones_like(lh)
            tau[m00] = t00[m00]
            tau[m01] = t01[m01]
            tau[m10] = t10[m10]
            tau[m11] = t11[m11]
            reg_term = reg * (np.sum(a * a) + np.sum(dd * dd)) + (reg * beta * beta if use_elo else 0.0)
            nll = -np.sum(w * (ll + np.log(tau))) + reg_term
            dlh = x / lh - 1.0
            dla = y / la - 1.0
            dlh[m00] += (-la[m00] * rho) / t00[m00]
            dla[m00] += (-lh[m00] * rho) / t00[m00]
            dlh[m01] += rho / t01[m01]
            dla[m10] += rho / t10[m10]
            dlogrho = np.zeros_like(lh)
            dlogrho[m00] += (-lh[m00] * la[m00]) / t00[m00]
            dlogrho[m01] += lh[m01] / t01[m01]
            dlogrho[m10] += la[m10] / t10[m10]
            dlogrho[m11] += -1.0 / t11[m11]
            ga = np.zeros(n)
            gd = np.zeros(n)
            gh = -w * lh * dlh
            gaa = -w * la * dla
            np.add.at(ga, hi, gh)
            np.add.at(gd, ai, gh)
            np.add.at(ga, ai, gaa)
            np.add.at(gd, hi, gaa)
            gg = float(gh.sum())
            gr = float((-w * dlogrho).sum())
            if use_elo:
                gb = float(np.sum(-w * lh * dlh * z) + np.sum(w * la * dla * z))
                grad = np.concatenate([ga + 2 * reg * a, gd + 2 * reg * dd, [gg, gr, gb + 2 * reg * beta]])
            else:
                grad = np.concatenate([ga + 2 * reg * a, gd + 2 * reg * dd, [gg, gr]])
            return nll, grad

        p0 = np.concatenate([np.zeros(n), np.full(n, -0.1), [0.25, -0.05] + ([0.0] if use_elo else [])])
        bounds = [(-3, 3)] * (2 * n) + [(0.0, 1.0), (-0.3, 0.3)] + ([(-2.0, 2.0)] if use_elo else [])
        res = minimize(nll_grad, p0, jac=True, method="L-BFGS-B", bounds=bounds,
                       options={"maxiter": 600, "ftol": 1e-10})
        a, dd, gamma, rho, beta = unpack(res.x)
        self.attack = a
        self.defence = dd
        self.gamma = float(gamma)
        self.rho = float(rho)
        self.beta = float(beta)
        self.shift = 0.0
        self.mean_a = float(a.mean())
        self.mean_d = float(dd.mean())
        return self

    def fit(self, matches: pd.DataFrame, teams: list[str] | None = None, cutoff=None) -> "DixonColes":
        if self.reg > 0 or self.use_elo or self.window_days is not None:
            return self._fit_uefa(matches, teams, cutoff)
        d = matches
        if teams is not None:
            d = d[d.home.isin(teams) & d.away.isin(teams)]
        d = d[d.fthg.notna() & d.ftag.notna()]
        self.teams = sorted(teams if teams is not None else set(d.home) | set(d.away))
        self.idx = {t: i for i, t in enumerate(self.teams)}
        d = d[d.home.isin(self.idx) & d.away.isin(self.idx)]
        n = len(self.teams)
        hi = d.home.map(self.idx).to_numpy()
        ai = d.away.map(self.idx).to_numpy()
        x = d.fthg.to_numpy().astype(float)
        y = d.ftag.to_numpy().astype(float)
        days = (d.date.max() - d.date).dt.days.to_numpy().astype(float)
        w = np.exp(-self.xi * days)

        def unpack(p):
            return p[:n], p[n:2 * n], p[-2], p[-1]

        def nll(p):
            a, dd, gamma, rho = unpack(p)
            lh = np.exp(a[hi] + dd[ai] + gamma)
            la = np.exp(a[ai] + dd[hi])
            ll = x * np.log(lh) - lh + y * np.log(la) - la
            tau = np.ones_like(lh)
            m00, m01 = (x == 0) & (y == 0), (x == 0) & (y == 1)
            m10, m11 = (x == 1) & (y == 0), (x == 1) & (y == 1)
            tau[m00] = 1.0 - lh[m00] * la[m00] * rho
            tau[m01] = 1.0 + lh[m01] * rho
            tau[m10] = 1.0 + la[m10] * rho
            tau[m11] = 1.0 - rho
            return -(w * (ll + np.log(np.clip(tau, 1e-10, None)))).sum()

        def grad(p):
            a, dd, gamma, rho = unpack(p)
            lh = np.exp(a[hi] + dd[ai] + gamma)
            la = np.exp(a[ai] + dd[hi])
            m00, m01 = (x == 0) & (y == 0), (x == 0) & (y == 1)
            m10, m11 = (x == 1) & (y == 0), (x == 1) & (y == 1)
            dlh = x / lh - 1.0
            dla = y / la - 1.0
            dlh[m00] += -la[m00] * rho / np.clip(1 - lh[m00] * la[m00] * rho, 1e-10, None)
            dla[m00] += -lh[m00] * rho / np.clip(1 - lh[m00] * la[m00] * rho, 1e-10, None)
            dlh[m01] += rho / (1 + lh[m01] * rho)
            dla[m10] += rho / (1 + la[m10] * rho)
            drho = np.zeros_like(lh)
            drho[m00] += -lh[m00] * la[m00] / np.clip(1 - lh[m00] * la[m00] * rho, 1e-10, None)
            drho[m01] += lh[m01] / (1 + lh[m01] * rho)
            drho[m10] += la[m10] / (1 + la[m10] * rho)
            drho[m11] += -1.0 / (1 - rho)
            ga = np.zeros(n)
            gd = np.zeros(n)
            np.add.at(ga, hi, -w * dlh * lh)
            np.add.at(ga, ai, -w * dla * la)
            np.add.at(gd, ai, -w * dlh * lh)
            np.add.at(gd, hi, -w * dla * la)
            gg = (-w * dlh * lh).sum()
            gr = (-w * drho).sum()
            return np.concatenate([ga, gd, [gg, gr]])

        p0 = np.concatenate([np.zeros(n), np.full(n, -0.1), [0.25, -0.05]])
        bounds = [(-3, 3)] * (2 * n) + [(0.0, 1.0), (-0.3, 0.3)]
        res = minimize(nll, p0, jac=grad, method="L-BFGS-B", bounds=bounds,
                       options={"maxiter": 500, "ftol": 1e-10})
        a, dd, gamma, rho = unpack(res.x)
        # 식별 제약: attack 평균을 0으로 옮기되, λ 수준이 바뀌지 않도록 defence 에 같은 값을 더한다.
        m = float(a.mean())
        self.attack = a - m
        self.defence = dd + m
        self.gamma = float(gamma)
        self.rho = float(rho)
        self.shift = m          # 식별 제약으로 옮긴 attack 평균(λ 수준 보정에 쓰임)
        self.mean_a = float(self.attack.mean())
        self.mean_d = float(self.defence.mean())
        return self

    def goal_rates(self, home: str, away: str) -> tuple[float, float]:
        i, j = self.idx.get(home), self.idx.get(away)
        ah = self.attack[i] if i is not None else getattr(self, "mean_a", 0.0)
        dh = self.defence[i] if i is not None else getattr(self, "mean_d", 0.0)
        aa = self.attack[j] if j is not None else getattr(self, "mean_a", 0.0)
        da = self.defence[j] if j is not None else getattr(self, "mean_d", 0.0)
        bz = 0.0
        beta = float(getattr(self, "beta", 0.0) or 0.0)
        if beta:
            te = getattr(self, "team_elo", {}) or {}
            if home in te and away in te:
                bz = beta * (te[home] - te[away]) / 400.0
        return (float(np.exp(ah + da + self.gamma + bz)),
                float(np.exp(aa + dh - bz)))

    def team_rates(self) -> pd.DataFrame:
        """전체 팀의 경기당 득점·실점 기대값(중립 홈)."""
        rows = []
        for t in self.teams:
            i = self.idx[t]
            att = float(np.exp(self.attack[i]))
            dfn = float(np.exp(self.defence[i]))
            rows.append({"team": t, "attack": att, "defence": dfn})
        return pd.DataFrame(rows)


def train_lgbm(train: pd.DataFrame, feats: list[str] | None = None) -> "object":
    import lightgbm as lgb

    X = train[feats or FEATS]
    y = train["target"].astype(int)
    age = (train["date"].max() - train["date"]).dt.days.to_numpy().astype(float)
    w = np.exp(-age / 900.0)          # 최근 경기에 더 큰 가중치
    clf = lgb.LGBMClassifier(
        objective="multiclass", num_class=3, n_estimators=250, learning_rate=0.02,
        num_leaves=4, min_child_samples=80, subsample=0.9, subsample_freq=1,
        colsample_bytree=0.5, reg_lambda=5.0, random_state=0, n_jobs=2, verbose=-1,
    )
    clf.fit(X, y, sample_weight=w)
    return clf


def predict(lgbm, dc: DixonColes, up: pd.DataFrame, adj: dict[str, dict],
            feats: list[str] | None = None, shap_top: int = 7,
            weights: dict | None = None, p_elo=None) -> list[dict]:
    """다가오는 경기별 확률·기대득점·스코어 분포·스코어 격자·TreeSHAP 기여도.

    p_elo(하이브리드 Elo 로지스틱 확률)를 주면 UEFA 처럼 3모델 동일가중(weights) 앙상블을 쓴다.
    주지 않으면 기존 4대 리그식 0.4×LightGBM + 0.6×Dixon-Coles.
    """
    out = []
    fnames = list(feats or FEATS)
    X = up[fnames]
    P_lgbm = lgbm.predict_proba(X)
    raw_contrib = np.asarray(lgbm.predict_proba(X, pred_contrib=True))
    for k, (_, r) in enumerate(up.iterrows()):
        h, a = r["home"], r["away"]
        lh, la = dc.goal_rates(h, a)
        mh = adj.get(h, {}).get("mult", 1.0)
        ma = adj.get(a, {}).get("mult", 1.0)
        lh_adj, la_adj = lh * mh, la * ma
        mat = score_matrix(lh_adj, la_adj, dc.rho)
        p_dc = probs_from_matrix(mat)
        p_lg = np.clip(P_lgbm[k], 1e-9, None)
        p_lg = p_lg / p_lg.sum()
        row = {
            "p_dc": {"h": float(p_dc[0]), "d": float(p_dc[1]), "a": float(p_dc[2])},
            "p_lgbm": {"h": float(p_lg[0]), "d": float(p_lg[1]), "a": float(p_lg[2])},
        }
        if p_elo is not None:
            pe = np.clip(np.asarray(p_elo[k], dtype=float), 1e-9, None)
            pe = pe / pe.sum()
            w = weights or {"dc": 1 / 3, "elo": 1 / 3, "lgbm": 1 / 3}
            p = w.get("dc", 0.0) * p_dc + w.get("elo", 0.0) * pe + w.get("lgbm", 0.0) * p_lg
            row["p_elo"] = {"h": float(pe[0]), "d": float(pe[1]), "a": float(pe[2])}
        else:
            p = C.BLEND_W * p_lg + (1 - C.BLEND_W) * p_dc
        p = p / p.sum()
        row.update({
            "p": {"h": float(p[0]), "d": float(p[1]), "a": float(p[2])},
            "lambda": {"h": float(lh_adj), "a": float(la_adj)},
            "lambda_raw": {"h": float(lh), "a": float(la)},
            "scores": top_scores(mat, 6),
            "grid": score_grid(mat, 5, dc.rho),
            "shap": shap_breakdown(raw_contrib[k], fnames, top_k=shap_top),
            "adj": {"home": float(mh), "away": float(ma),
                    "basis": [adj.get(h, {}).get("why", ""), adj.get(a, {}).get("why", "")]},
        })
        out.append(row)
    return out


def american_to_prob(ml: float | None) -> float | None:
    if ml is None:
        return None
    ml = float(ml)
    if ml == 0:
        return None
    return 100.0 / (ml + 100.0) if ml > 0 else -ml / (-ml + 100.0)
