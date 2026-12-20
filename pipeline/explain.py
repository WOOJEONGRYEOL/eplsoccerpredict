"""경기별 '판단 근거' 생성 — 카드의 펼보기(아코디언)에 들어갈 한국어 설명.

계산한 값을 그대로 쓰되, 숫자만 나열하지 않고 '왜 그렇게 나왔는지'를 문장으로 만든다.

1. 기대득점(λ) 분해 — Dixon-Coles 의 λ 는 아래 네 항의 곱과 정확히 같다(반올림 오차 제외).
       λ_홈 = exp(d̄+γ) × exp(a_홈) × exp(d_원정−d̄) = 리그평균기준 × 공격강도 × 상대수비
       λ_원정 = exp(d̄)   × exp(a_원정) × exp(d_홈−d̄)
   여기에 부상·선발 배수(adj.mult)를 곱하면 최종 λ 가 된다.
2. 모델 내부 비교 — Dixon-Coles / LightGBM / 앙상블(0.4·LightGBM + 0.6·Dixon-Coles).
3. 시장 배당 차이 — ESPN(DraftKings) 마진 제거 확률과의 격차와 그 근거 지표.
4. 변수·리스크 — 결장자, 휴식일, 선발 미공개 시 재계산 안내.

문장에 쓰는 수치는 모두 이 경기의 실제 피처·모델 값에서만 가져온다(추정 문구 없음).
"""
from __future__ import annotations

import math

OUTCOME_KO = {"h": "홈승", "d": "무승부", "a": "원정승"}
SIDES = ("h", "d", "a")

# LightGBM(TreeSHAP) 지표 키 -> 화면에 적는 한국어 이름
FEATURE_KO = {
    "h_elo": "홈 Elo", "a_elo": "원정 Elo", "elo_diff": "Elo 격차",
    "elo_exp_home": "Elo 홈 승률",
    "h_xgf_5": "홈 최근 5경기 xG", "h_xga_5": "홈 최근 5경기 xGA",
    "a_xgf_5": "원정 최근 5경기 xG", "a_xga_5": "원정 최근 5경기 xGA",
    "h_xgf_10": "홈 최근 10경기 xG", "h_xga_10": "홈 최근 10경기 xGA",
    "a_xgf_10": "원정 최근 10경기 xG", "a_xga_10": "원정 최근 10경기 xGA",
    "h_gf_5": "홈 최근 5경기 득점", "h_ga_5": "홈 최근 5경기 실점",
    "a_gf_5": "원정 최근 5경기 득점", "a_ga_5": "원정 최근 5경기 실점",
    "h_pts_5": "홈 최근 5경기 승점", "a_pts_5": "원정 최근 5경기 승점",
    "h_pts_10": "홈 최근 10경기 승점", "a_pts_10": "원정 최근 10경기 승점",
    "h_home_xgf_5": "홈 홈경기 xG", "h_home_xga_5": "홈 홈경기 xGA",
    "a_away_xgf_5": "원정 원정경기 xG", "a_away_xga_5": "원정 원정경기 xGA",
    "h_rest_days": "홈 휴식일", "a_rest_days": "원정 휴식일",
    "h_season_ppg": "홈 시즌 승점", "a_season_ppg": "원정 시즌 승점",
    "h_season_matches": "홈 시즌 경기 수", "a_season_matches": "원정 시즌 경기 수",
    "att_home": "홈 xG 매치업", "att_away": "원정 xG 매치업",
    "h_sot_5": "홈 최근 5경기 유효슈팅", "a_sot_5": "원정 최근 5경기 유효슈팅",
    "h_cor_5": "홈 최근 5경기 코너킥", "a_cor_5": "원정 최근 5경기 코너킥",
}
# UEFA 3모델 앙상블의 LightGBM 지표(46개) 한국어 이름 — 기존 4대 리그 FEATURE_KO 는 그대로 두고 여기서 합친다.
FEATURE_KO_UEFA = {
    "elo_h": "홈 하이브리드 Elo", "elo_a": "원정 하이브리드 Elo", "elo_diff": "Elo 격차",
    "elo_sum": "Elo 합(평균)", "elo_exp_home": "Elo 홈 승률", "elo_hyb_is_estimated": "Elo 자체 추정 여부",
    "h_rest_days": "홈 휴식일", "a_rest_days": "원정 휴식일", "rest_diff": "휴식일 차",
    "h_cong14": "홈 최근 14일 경기 수", "a_cong14": "원정 최근 14일 경기 수",
    "h_pts5": "홈 최근 5경기 승점", "a_pts5": "원정 최근 5경기 승점",
    "h_pts10": "홈 최근 10경기 승점", "a_pts10": "원정 최근 10경기 승점",
    "h_gd5": "홈 최근 5경기 득실차", "a_gd5": "원정 최근 5경기 득실차",
    "h_gd10": "홈 최근 10경기 득실차", "a_gd10": "원정 최근 10경기 득실차",
    "h_gf5": "홈 최근 5경기 득점", "a_gf5": "원정 최근 5경기 득점",
    "h_ga5": "홈 최근 5경기 실점", "a_ga5": "원정 최근 5경기 실점",
    "h_team_home_pts5": "홈 홈경기 최근 5경기 승점", "a_team_away_pts5": "원정 원정경기 최근 5경기 승점",
    "h_team_away_pts5": "홈 원정경기 최근 5경기 승점", "a_team_home_pts5": "원정 홈경기 최근 5경기 승점",
    "h_opp_elo5": "홈 최근 5경기 상대 평균 Elo", "a_opp_elo5": "원정 최근 5경기 상대 평균 Elo",
    "h_season_n": "홈 시즌 경기 수", "a_season_n": "원정 시즌 경기 수",
    "h_season_ppg": "홈 시즌 승점", "a_season_ppg": "원정 시즌 승점",
    "h_ko_exp": "홈 토너먼트 경험", "a_ko_exp": "원정 토너먼트 경험",
    "h_n_prev": "홈 UEFA 경기 경험", "a_n_prev": "원정 UEFA 경기 경험",
    "is_knockout": "토너먼트 여부", "is_league": "리그 페이즈 여부", "leg2": "2차전 여부",
    "is_final": "결승(중립) 여부", "tie_agg_diff": "1차전 합산 리드",
    "tie_first_total": "1차전 합계 득점", "is_UCL": "챔피언스리그 여부", "is_UEL": "유로파리그 여부",
    "is_UECL": "컨퍼런스리그 여부",
}
# 요약/이유 문장에 반대 신호를 넣는 기준(정규화된 격차)
COUNTER_AT = 0.35
# 시장과 '사실상 같음'으로 보는 오차
SAME_AT = 0.025


# ---------------------------------------------------------------- 작은 도우미
def _n(v, default=None):
    """숫자로 바꾸고 NaN/None 은 default 로."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return default if (math.isnan(f) or math.isinf(f)) else f


def _pct(x) -> str:
    return f"{x * 100:.0f}%"


def _ko(meta: dict, team: str) -> str:
    return ((meta or {}).get(team) or {}).get("ko") or team


def _rank_txt(rank) -> str:
    r = _n(rank)
    return f"({r:.0f}위)" if r is not None else ""


def _has_batchim(word: str) -> bool:
    """한글 받침 유무 — 조사(이/가, 은/는) 선택에 쓴다."""
    if not word:
        return False
    ch = word[-1]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0


def _i_ga(word: str) -> str:
    return f"{word}{'이' if _has_batchim(word) else '가'}"


def _form_txt(form) -> str:
    """['W','D','L',...] -> '2승1무2패'"""
    if not form:
        return ""
    w = sum(1 for x in form if x == "W")
    d = sum(1 for x in form if x == "D")
    l = sum(1 for x in form if x == "L")
    return f"{w}승{d}무{l}패" if len(form) >= 3 else f"{w}승{d}무{l}패"


def _form_score(form) -> float:
    """최근 폼 점수(경기당 0~3)."""
    if not form:
        return 0.0
    pts = sum(3 if x == "W" else (1 if x == "D" else 0) for x in form)
    return pts / len(form)


# ---------------------------------------------------------------- 1) λ 분해
def lambda_split(dc, home: str, away: str, pred: dict, adj: dict | None = None) -> dict:
    """λ 를 '리그 평균 기준 × 공격 강도 × 상대 수비 × 부상·선발'로 정확히 분해한다."""
    i, j = dc.idx[home], dc.idx[away]
    defence = [float(x) for x in dc.defence]
    dbar = sum(defence) / len(defence) if defence else 0.0
    gamma = float(dc.gamma)
    base = {"h": math.exp(dbar + gamma), "a": math.exp(dbar)}
    att = {"h": math.exp(float(dc.attack[i])), "a": math.exp(float(dc.attack[j]))}
    # 홈 λ 에 곱해지는 것은 '원정의 수비력', 원정 λ 에 곱해지는 것은 '홈의 수비력'
    dfn = {"h": math.exp(defence[j] - dbar), "a": math.exp(defence[i] - dbar)}
    mult = {"h": _n((pred.get("adj") or {}).get("home"), 1.0),
            "a": _n((pred.get("adj") or {}).get("away"), 1.0)}
    # UEFA Dixon-Coles+Elo: log λ 에 하이브리드 Elo 격차 공변량 β·z 를 더한다.
    beta = _n(getattr(dc, "beta", 0.0), 0.0) or 0.0
    elo = None
    if beta:
        te = getattr(dc, "team_elo", {}) or {}
        if home in te and away in te:
            z = (float(te[home]) - float(te[away])) / 400.0
            elo = {"h": math.exp(beta * z), "a": math.exp(-beta * z)}
        else:
            elo = {"h": 1.0, "a": 1.0}
    ef = elo or {"h": 1.0, "a": 1.0}
    raw = {"h": base["h"] * att["h"] * dfn["h"] * ef["h"],
           "a": base["a"] * att["a"] * dfn["a"] * ef["a"]}
    final = {"h": raw["h"] * mult["h"], "a": raw["a"] * mult["a"]}
    out = {
        "base": base, "att": att, "dfn": dfn, "adj": mult, "raw": raw, "final": final,
        "params": {"gamma": gamma, "rho": float(dc.rho), "dbar": dbar,
                   "teams": len(getattr(dc, "teams", []) or []), "beta": beta},
    }
    if elo is not None:
        out["elo"] = elo
    return out


# ---------------------------------------------------------------- 2) 비교 지표
def _drivers(home: str, away: str, feat, meta: dict, adj: dict) -> list[dict]:
    """홈/원정을 가르는 지표들. v > 0 이면 '홈에 유리'한 크기(정규화 스케일)."""
    ko_h, ko_a = _ko(meta, home), _ko(meta, away)
    out: list[dict] = []

    def add(key, v, short, text, low_h, low_a):
        if abs(v) < 1e-9:
            return
        out.append({"k": key, "v": v, "short": short, "text": text,
                    "low": {"h": low_h, "a": low_a}})

    # Elo
    eh, ea = _n(feat.get("h_elo")), _n(feat.get("a_elo"))
    if eh is not None and ea is not None and abs(eh - ea) >= 5:
        gap = eh - ea
        add("elo", gap / 60.0, f"Elo {gap:+.0f}", f"Elo {eh:,.0f} 대 {ea:,.0f}",
            f"Elo {eh:,.0f}로 상대({ea:,.0f})보다 {abs(gap):.0f} 낮음",
            f"Elo {ea:,.0f}로 상대({eh:,.0f})보다 {abs(gap):.0f} 낮음")

    # 최근 5경기 xG 폼 (공격 − 상대 수비 기대실점)
    hxf, hxa = _n(feat.get("h_xgf_5")), _n(feat.get("h_xga_5"))
    axf, axa = _n(feat.get("a_xgf_5")), _n(feat.get("a_xga_5"))
    if None not in (hxf, hxa, axf, axa):
        net_h, net_a = hxf - axa, axf - hxa
        add("xg", (net_h - net_a) / 2.0,
            f"최근 5경기 xG {hxf:.2f} 대 {axf:.2f}",
            f"최근 5경기 xG·xGA {hxf:.2f}·{hxa:.2f} 대 {axf:.2f}·{axa:.2f}",
            f"최근 5경기 xG {hxf:.2f}·xGA {hxa:.2f}(상대 {axf:.2f}·{axa:.2f})",
            f"최근 5경기 xG {axf:.2f}·xGA {axa:.2f}(상대 {hxf:.2f}·{hxa:.2f})")

    # 시즌 승점
    ph, pa = _n(feat.get("h_season_ppg")), _n(feat.get("a_season_ppg"))
    if ph is not None and pa is not None and abs(ph - pa) >= 0.05:
        rh = _rank_txt((meta.get(home) or {}).get("rank"))
        ra = _rank_txt((meta.get(away) or {}).get("rank"))
        add("ppg", ph - pa, f"승점 {ph:.2f} 대 {pa:.2f}/경기",
            f"시즌 승점 {ph:.2f}{rh} 대 {pa:.2f}{ra}/경기",
            f"시즌 승점 {ph:.2f}/경기{rh}(상대 {pa:.2f}{ra})",
            f"시즌 승점 {pa:.2f}/경기{ra}(상대 {ph:.2f}{rh})")

    # 휴식일
    hr, ar = _n(feat.get("h_rest_days")), _n(feat.get("a_rest_days"))
    if hr is not None and ar is not None and abs(hr - ar) >= 1:
        add("rest", (hr - ar) / 3.0, f"휴식 {hr:.0f}일 대 {ar:.0f}일",
            f"휴식 {hr:.0f}일 대 {ar:.0f}일",
            f"휴식 {hr:.0f}일로 상대({ar:.0f}일)보다 {abs(hr - ar):.0f}일 적음",
            f"휴식 {ar:.0f}일로 상대({hr:.0f}일)보다 {abs(hr - ar):.0f}일 적음")

    # 결손(부상·선발)
    mh = _n((adj.get(home) or {}).get("missing_share"), 0.0)
    ma = _n((adj.get(away) or {}).get("missing_share"), 0.0)
    if abs(mh - ma) >= 0.005:
        add("inj", (ma - mh) / 0.05, f"결손 {mh * 100:.0f}% 대 {ma * 100:.0f}%",
            f"결손 전력 {mh * 100:.0f}% 대 {ma * 100:.0f}%",
            f"결손 {mh * 100:.0f}%(상대 {ma * 100:.0f}%)",
            f"결손 {ma * 100:.0f}%(상대 {mh * 100:.0f}%)")

    # 최근 5경기 승패
    fh = (meta.get(home) or {}).get("form") or []
    fa = (meta.get(away) or {}).get("form") or []
    if fh and fa:
        sh, sa = _form_score(fh), _form_score(fa)
        add("form", (sh - sa) / 2.0, f"최근 {_form_txt(fh)} 대 {_form_txt(fa)}",
            f"최근 5경기 {_form_txt(fh)} 대 {_form_txt(fa)}",
            f"최근 5경기 {_form_txt(fh)}(상대 {_form_txt(fa)})",
            f"최근 5경기 {_form_txt(fa)}(상대 {_form_txt(fh)})")
    return out


def _supporting(drv: list[dict], side: str) -> list[dict]:
    return sorted([d for d in drv if (d["v"] > 0) == (side == "h")], key=lambda d: -abs(d["v"]))


def _against(drv: list[dict], side: str) -> list[dict]:
    return sorted([d for d in drv if (d["v"] > 0) != (side == "h")], key=lambda d: -abs(d["v"]))


# ---------------------------------------------------------------- 3) 최빈 스코어 vs 승무패
OUTCOME_TAG = {"h": "홈", "d": "무", "a": "원정"}


def _score_outcome(s) -> str | None:
    """'2-1' -> 'h', '1-1' -> 'd'"""
    try:
        hg, ag = [int(x) for x in str(s).split("-")[:2]]
    except (TypeError, ValueError):
        return None
    return "h" if hg > ag else ("d" if hg == ag else "a")


def score_explanation(p: dict, pick: str, scores: list[dict] | None, pred: dict,
                      lam: dict, home: str, away: str, meta: dict) -> dict:
    """최빈 스코어(Dixon-Coles 단일)와 승무패 확률(앙상블)이 어긋나는 이유.

    스코어 분포는 Dixon-Coles 득점행렬에서, 승무패는 0.4·LightGBM + 0.6·Dixon-Coles
    앙상블에서 나오므로 두 값이 다른 방향을 가리킬 수 있다.
    """
    scores = scores or []
    if not scores:
        return {"modal": None, "note": None, "lines": [], "short": None, "pick_score": None}
    top = scores[0]
    modal = {"s": top.get("s"), "p": _n(top.get("p"), 0.0), "o": _score_outcome(top.get("s"))}
    pick_score = next((s.get("s") for s in scores if _score_outcome(s.get("s")) == pick), None)
    if modal["o"] is None or modal["o"] == pick:
        return {"modal": modal, "note": None, "lines": [], "short": None, "pick_score": pick_score}

    o = modal["o"]
    lh, la = lam["final"]["h"], lam["final"]["a"]
    blend_txt = ("앙상블(Dixon-Coles+Elo·Elo·LightGBM 동일가중)" if pred.get("p_elo")
                 else "앙상블(0.6×Dixon-Coles + 0.4×LightGBM)")
    lines = [
        f"최빈 스코어는 Dixon-Coles 득점 분포에서, 승무패 확률은 {blend_txt}에서 계산합니다.",
        f"{modal['s']}({_pct(modal['p'])})는 {OUTCOME_KO[o]} 스코어 하나의 확률일 뿐이고, "
        f"{OUTCOME_KO[o]} 시나리오를 모두 합치면 {_pct(p[o])}로 "
        f"{OUTCOME_KO[pick]} {_pct(p[pick])}보다 낮습니다.",
    ]
    diff = abs(lh - la)
    near = [s for s in scores[1:5] if modal["p"] - _n(s.get("p"), 0.0) < 0.02]
    if diff >= 0.35:
        lead = _ko(meta, home) if lh > la else _ko(meta, away)
        tie = " · ".join(f"{s['s']} {_pct(s['p'])}" for s in [top] + near[:2])
        if near:
            lines.append(
                f"기대득점(λ)은 {lh:.2f} : {la:.2f}로 {_i_ga(lead)} 앞서지만, 골은 한 개 단위로 끊어져 "
                f"{tie}처럼 확률이 붙어 있어 단일 최빈값만 보면 {OUTCOME_KO[o]} 스코어가 1위가 됩니다."
            )
        else:
            lines.append(
                f"기대득점(λ)은 {lh:.2f} : {la:.2f}로 {_i_ga(lead)} 앞서지만, 골은 한 개 단위로 끊어져 "
                f"{tie}가 단일 최고일 뿐이고 {OUTCOME_KO[o]} 시나리오 전체로는 확률이 낮습니다."
            )
    if pick_score:
        lines.append(f"{OUTCOME_KO[pick]} 쪽에서 가장 높은 스코어는 {pick_score}입니다.")
    best_dc = max(SIDES, key=lambda s: pred["p_dc"][s])
    best_lg = max(SIDES, key=lambda s: pred["p_lgbm"][s])
    if pred.get("p_elo"):
        best_elo = max(SIDES, key=lambda s: pred["p_elo"][s])
        if len({best_dc, best_lg, best_elo}) > 1:
            lines.append(
                f"모델도 갈렸습니다 — Dixon-Coles는 {OUTCOME_KO[best_dc]} {_pct(pred['p_dc'][best_dc])}, "
                f"Elo 모델은 {OUTCOME_KO[best_elo]} {_pct(pred['p_elo'][best_elo])}, "
                f"LightGBM은 {OUTCOME_KO[best_lg]} {_pct(pred['p_lgbm'][best_lg])}로 봐서 "
                f"앙상블이 {OUTCOME_KO[pick]} {_pct(p[pick])}로 정해졌습니다."
            )
    elif best_dc != best_lg:
        lines.append(
            f"모델도 갈렸습니다 — Dixon-Coles는 {OUTCOME_KO[best_dc]} {_pct(pred['p_dc'][best_dc])}, "
            f"LightGBM은 {OUTCOME_KO[best_lg]} {_pct(pred['p_lgbm'][best_lg])}로 봐서 "
            f"앙상블이 {OUTCOME_KO[pick]} {_pct(p[pick])}로 정해졌습니다."
        )
    short = (f"최빈 스코어 {modal['s']}은 단일 스코어 기준입니다 — "
             f"{OUTCOME_KO[o]} 전체 {_pct(p[o])} vs {OUTCOME_KO[pick]} {_pct(p[pick])}.")
    return {"modal": modal, "note": " ".join(lines), "lines": lines, "short": short,
            "pick_score": pick_score}


# ---------------------------------------------------------------- 4) 요약
def _summary(p: dict, pick: str, drv: list[dict], home: str, away: str, meta: dict) -> str:
    if pick == "d":
        close = sorted(drv, key=lambda d: abs(d["v"]))[:2]
        why = " · ".join(d["text"] for d in close)
        if why:
            return (f"무승부 {_pct(p['d'])}로 셋 중 가장 높습니다 — {why}처럼 우열이 뚜렷하지 "
                    f"않아 무승부 쪽으로 확률이 몰렸습니다.")
        return f"무승부 {_pct(p['d'])}로 셋 중 가장 높습니다 — 양 팀 지표가 비슷해 접전으로 봤습니다."
    team = _ko(meta, home if pick == "h" else away)
    sup = _supporting(drv, pick)
    why = ", ".join(d["short"] for d in sup[:2])
    s = f"{OUTCOME_KO[pick]} {_pct(p[pick])}로 가장 높습니다"
    s += f" — {team} 우위 지표({why})가 반영됐습니다." if why else "."
    ag = _against(drv, pick)
    if ag and abs(ag[0]["v"]) >= COUNTER_AT:
        s += f" 다만 {ag[0]['low'][pick]}."
    return s


# ---------------------------------------------------------------- 4) 모델 비교
def _models(pred: dict, home: str, away: str, meta: dict) -> dict:
    dc, lg, bl = pred["p_dc"], pred["p_lgbm"], pred["p"]
    elo = pred.get("p_elo")

    def best(q):
        return max(SIDES, key=lambda s: q[s])

    if elo:
        note = (f"Dixon-Coles+Elo(득점 통계 모델)는 {OUTCOME_KO[best(dc)]} {_pct(dc[best(dc)])}, "
                f"Elo 로지스틱(하이브리드 Elo 모델)은 {OUTCOME_KO[best(elo)]} {_pct(elo[best(elo)])}, "
                f"LightGBM(AI 지표 모델)은 {OUTCOME_KO[best(lg)]} {_pct(lg[best(lg)])}로 봤습니다.")
        gap_side = max(SIDES, key=lambda s: max(abs(dc[s] - lg[s]), abs(dc[s] - elo[s])))
        note += (f" 가장 크게 갈린 항목은 {OUTCOME_KO[gap_side]}입니다 — Dixon-Coles+Elo {_pct(dc[gap_side])} "
                 f"vs Elo {_pct(elo[gap_side])} vs LightGBM {_pct(lg[gap_side])}.")
        note += (f" 세 모델 동일가중(1/3씩) 앙상블은 {OUTCOME_KO[best(bl)]} {_pct(bl[best(bl)])}입니다.")
        return {"dc": dc, "lgbm": lg, "elo": elo, "blend": bl, "note": note}

    gap_side = max(SIDES, key=lambda s: abs(dc[s] - lg[s]))
    gap = dc[gap_side] - lg[gap_side]
    note = (f"Dixon-Coles(득점 통계 모델)는 {OUTCOME_KO[best(dc)]} {_pct(dc[best(dc)])}, "
            f"LightGBM(AI 지표 모델)은 {OUTCOME_KO[best(lg)]} {_pct(lg[best(lg)])}로 봤습니다.")
    if abs(gap) < 0.03:
        note += f" 가장 크게 갈린 값도 {abs(gap) * 100:.0f}%p 차이라 두 모델이 사실상 같은 판단입니다."
    else:
        note += (f" 가장 크게 갈린 항목은 {OUTCOME_KO[gap_side]}입니다 — Dixon-Coles(득점 통계) "
                 f"{_pct(dc[gap_side])} vs LightGBM(AI 지표) {_pct(lg[gap_side])}, "
                 f"차이 {abs(gap) * 100:.0f}%p.")
    note += (f" 앙상블(0.6×Dixon-Coles + 0.4×LightGBM)은 {OUTCOME_KO[best(bl)]} "
             f"{_pct(bl[best(bl)])}입니다.")
    return {"dc": dc, "lgbm": lg, "blend": bl, "note": note}


# ---------------------------------------------------------------- 5) 시장 비교
def _market_reason(side: str, up: bool, drv: list[dict], home: str, away: str, meta: dict) -> str:
    if side == "d":
        close = sorted(drv, key=lambda d: abs(d["v"]))[:2]
        why = ", ".join(d["short"] for d in close)
        return (f"무승부는 양 팀 격차({why})가 작을수록 확률이 올라갑니다."
                if why else "무승부는 양 팀 격차가 작을수록 확률이 올라갑니다.")
    ko = _ko(meta, home if side == "h" else away)
    if up:
        why = ", ".join(d["short"] for d in _supporting(drv, side)[:2])
        return (f"{ko} 우위 지표({why})를 시장보다 크게 반영했습니다." if why
                else f"{ko} 쪽 지표를 시장보다 크게 반영했습니다.")
    why = ", ".join(d["low"][side] for d in _against(drv, side)[:2])
    return (f"{ko}에 불리한 지표({why})를 시장보다 무겁게 봤습니다." if why
            else f"{ko} 쪽 지표를 시장보다 무겁게 봤습니다.")


def _market(p: dict, market: dict | None, drv: list[dict], home: str, away: str, meta: dict) -> dict:
    m = {k: _n((market or {}).get(k)) for k in SIDES}
    if any(m[k] is None for k in SIDES):
        return {"available": False,
                "note": "ESPN 배당이 아직 없어 시장 비교는 생략했습니다."}
    edge = {k: p[k] - m[k] for k in SIDES}
    side = max(SIDES, key=lambda k: abs(edge[k]))
    if abs(edge[side]) < SAME_AT:
        note = (f"시장과 차이가 {abs(edge[side]) * 100:.1f}%p로 사실상 같은 확률입니다"
                f"(시장 {OUTCOME_KO[side]} {m[side] * 100:.1f}% · 모델 {p[side] * 100:.1f}%).")
    else:
        up = edge[side] > 0
        note = (f"시장(마진 제거)은 {OUTCOME_KO[side]} {_pct(m[side])}, 모델은 {_pct(p[side])} — "
                f"모델이 {abs(edge[side]) * 100:.0f}%p {'높게' if up else '낮게'} 봅니다. "
                + _market_reason(side, up, drv, home, away, meta))
    return {"available": True, "model": {k: float(p[k]) for k in SIDES},
            "market": {k: float(m[k]) for k in SIDES}, "edge": edge,
            "book": (market or {}).get("book") or "", "note": note}


# ---------------------------------------------------------------- 6) 모델별 계산 과정
def _dc_grid(pred: dict, dc) -> dict | None:
    """Dixon-Coles 스코어 격자(0~4골 5×5) — 영역 합계가 통계 모델 확률이 되는 과정."""
    g = pred.get("grid")
    if not g or not g.get("cells"):
        return None
    lam = pred.get("lambda") or {}
    return {
        "n": int(g.get("n", 5)),
        "cells": g["cells"],
        "sums": g["sums"], "tail": g["tail"], "total": g["total"],
        "rho": float(g.get("rho") if g.get("rho") is not None else getattr(dc, "rho", 0.0)),
        "lambda": {"h": float(lam.get("h", 0.0)), "a": float(lam.get("a", 0.0))},
        "tau_cells": [[0, 0], [0, 1], [1, 0], [1, 1]],
    }


def _feature_ko(key: str) -> str:
    return FEATURE_KO.get(key) or FEATURE_KO_UEFA.get(key) or key


def _lgbm_shap(pred: dict) -> dict | None:
    """LightGBM TreeSHAP 기여도 — 홈 승·무승부·원정팀 승 쪽으로 민 %p."""
    s = pred.get("shap")
    if not s or not s.get("base"):
        return None
    items = []
    for it in s.get("items") or []:
        k = it.get("k", "")
        items.append({"k": k, "label": _feature_ko(k), "e": it.get("e") or {}})
    # '나머지 N개 지표 합' 행을 누르면 보여 줄 한국어 지표 이름 목록(개별 수치는 뺀다).
    rest_features = [_feature_ko(k) for k in (s.get("rest_features") or [])]
    return {
        "base": s["base"], "final": s["final"],
        "items": items, "rest": s.get("rest") or {}, "rest_n": int(s.get("rest_n", 0)),
        "rest_features": rest_features,
        "interaction": s.get("interaction") or {},
        "n_features": int(s.get("n_features", 0)),
    }


# ---------------------------------------------------------------- 7) 리스크
def _risks(home: str, away: str, adj: dict, feat, meta: dict, state: str) -> list[str]:
    out: list[str] = []
    for team in (home, away):
        a = adj.get(team) or {}
        ko = _ko(meta, team)
        share = _n(a.get("missing_share"), 0.0)
        names = []
        for x in (a.get("absences") or []):
            if _n(x.get("weight"), 0.0) < 0.005:      # 전력 기여가 없는 선수는 빼고 본다
                continue
            ch = _n(x.get("chance"), 0)
            # FPL chance_of_playing_next_round = '출전 가능 확률'. '의심' 같은 모호한 말 대신 그대로 적는다.
            lbl = f"출전 가능 {ch:.0f}%" if ch > 0 else "결장"
            pos = f"{x['pos']}·" if x.get("pos") else ""
            names.append(f"{x.get('name')}({pos}{lbl})")
            if len(names) >= 3:
                break
        if names:
            out.append(f"{ko} 결손 {share * 100:.0f}% — {', '.join(names)}")
        elif share > 0.02:
            out.append(f"{ko} 결손 {share * 100:.0f}%")
    hr, ar = _n(feat.get("h_rest_days")), _n(feat.get("a_rest_days"))
    if hr is not None and ar is not None and abs(hr - ar) >= 2 and min(hr, ar) <= 4:
        tight = _ko(meta, home) if hr < ar else _ko(meta, away)
        out.append(f"일정 — {tight}는 휴식 {min(hr, ar):.0f}일(상대 {max(hr, ar):.0f}일)로 회복이 짧습니다.")
    if state == "lineup":
        out.append("선발 XI 공개분이 반영된 상태입니다. 킥오프까지 라인업이 바뀌면 다시 계산합니다.")
    else:
        out.append("선발 XI 미공개 — 킥오프 70분 전 자동 갱신에서 ESPN 선발 XI(공개 시)와 부상 정보를 다시 반영합니다.")
    return out


# ---------------------------------------------------------------- 공개 API
def match_explanation(home: str, away: str, feat, pred: dict, dc, adj: dict | None = None,
                      market: dict | None = None, meta: dict | None = None,
                      state: str = "injury", scores: list[dict] | None = None) -> dict:
    """경기 하나의 판단 근거(요약·최빈 스코어 해설·λ 분해·모델 비교·시장 비교·리스크)."""
    meta = meta or {}
    adj = adj or {}
    p = pred["p"]
    pick = max(SIDES, key=lambda k: p[k])
    drv = _drivers(home, away, feat, meta, adj)
    lam = lambda_split(dc, home, away, pred, adj)
    return {
        "pick": pick,
        "summary": _summary(p, pick, drv, home, away, meta),
        "score": score_explanation(p, pick, scores, pred, lam, home, away, meta),
        "lam": lam,
        "models": _models(pred, home, away, meta),
        "market": _market(p, market, drv, home, away, meta),
        "dc_grid": _dc_grid(pred, dc),
        "shap": _lgbm_shap(pred),
        "risks": _risks(home, away, adj, feat, meta, state),
        "state": state,
    }
