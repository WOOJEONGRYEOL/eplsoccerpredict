"""파이프라인 실행: 수집 → 이력 갱신 → 피처 → 모델 → 대시보드.

    python -m pipeline.run
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from . import build_site, config as C, data as D, fetch, injuries as INJ, model as M, track as TR

KST = timezone(timedelta(hours=9))
WEEKDAY = ["월", "화", "수", "목", "금", "토", "일"]


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- 팀 상태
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
    last = hist.sort_values("kickoff").tail(120)
    f: dict[str, list[str]] = {}
    for r in last.itertuples():
        res_h = "W" if r.fthg > r.ftag else ("D" if r.fthg == r.ftag else "L")
        res_a = {"W": "L", "D": "D", "L": "W"}[res_h]
        f.setdefault(r.home, []).append(res_h)
        f.setdefault(r.away, []).append(res_a)
    return {t: v[-n:] for t, v in f.items()}


# ---------------------------------------------------------------- ESPN
def espn_index(kickoffs: list[datetime]) -> dict[tuple, str]:
    """(홈팀FD, 원정팀FD, 날짜) -> ESPN event id"""
    idx: dict[tuple, str] = {}
    days = sorted({k.strftime("%Y%m%d") for k in kickoffs})
    for day in days:
        for ev in fetch.espn_scoreboard(day):
            try:
                comp = ev["competitions"][0]
                names = {}
                for c in comp["competitors"]:
                    nm = c["team"]["displayName"]
                    names[c["homeAway"]] = C.ESPN2FD.get(nm, nm)
                if "home" in names and "away" in names:
                    idx[(names["home"], names["away"], day)] = ev["id"]
            except Exception:  # noqa: BLE001
                continue
    return idx


def market_prob(summary: dict) -> dict | None:
    odds = summary.get("odds") or []
    if not odds:
        return None
    o = odds[0]
    try:
        h = M.american_to_prob((o.get("homeTeamOdds") or {}).get("moneyLine"))
        a = M.american_to_prob((o.get("awayTeamOdds") or {}).get("moneyLine"))
        d = M.american_to_prob((o.get("drawOdds") or {}).get("moneyLine"))
    except Exception:  # noqa: BLE001
        return None
    if None in (h, a, d):
        return None
    s = h + d + a
    return {"h": h / s, "d": d / s, "a": a / s, "book": (o.get("provider") or {}).get("name", "")}


# ---------------------------------------------------------------- 메인
def main() -> int:
    now = datetime.now(timezone.utc)
    warnings: list[str] = []

    # 1) 이력
    hist = D.load_history()
    hist_before = len(hist)
    season = hist["season"].max()
    start_year = int(season[:4])
    try:
        fd = fetch.fd_results(fetch.season_code(start_year))
        hist, added = D.update_history(hist, fd, json.load(open(C.CALIB)))
        log(f"[결과] Football-Data {len(fd)}경기 확인 · 신규 {len(added)}경기")
    except Exception as e:  # noqa: BLE001
        added = []
        warnings.append(f"Football-Data 수집 실패({e}) — 저장된 이력으로 계산")
        log("[경고]", warnings[-1])

    # 2) Elo
    elo = None
    try:
        elo = fetch.clubelo()
        elo.to_csv(C.ELO, index=False)
        log(f"[Elo] ClubElo {elo.date.min().date()}~{elo.date.max().date()} ({elo.club.nunique()}개 클럽)")
    except Exception as e:  # noqa: BLE001
        warnings.append(f"ClubElo 수집 실패({e}) — 저장된 스냅샷 사용")
        elo = pd.read_csv(C.ELO, parse_dates=["date"])
        log("[경고]", warnings[-1])
    hist = D.attach_elo(hist, elo)
    cur_elo = D.current_elo(hist)
    if len(hist) != hist_before:
        hist.drop(columns=[c for c in ("elo_h_post", "elo_a_post") if c in hist], errors="ignore") \
            .to_csv(C.HISTORY, index=False)
        log(f"[이력] {hist_before} → {len(hist)}경기 저장")

    # 3) FPL: 일정 + 부상
    boot = fetch.fpl_bootstrap()
    fixtures = fetch.fpl_fixtures()
    fpl_teams = {t["id"]: t for t in boot["teams"]}
    players, _ = INJ.players_by_team(boot)
    fd_of_fpl = {tid: C.FPL2FD.get(t["name"], t["name"]) for tid, t in fpl_teams.items()}
    players_by_fd = {fd_of_fpl[tid]: plist for tid, plist in players.items()}

    upcoming_fx = [f for f in fixtures if f.get("event") and not f.get("started") and f.get("kickoff_time")]
    if not upcoming_fx:
        log("[중단] 예정된 경기가 없습니다.")
        upcoming_fx = []
        gw_id = None
    else:
        gw_id = min(f["event"] for f in upcoming_fx)
        upcoming_fx = [f for f in upcoming_fx if f["event"] == gw_id]
    gw_name = ""
    for e in boot["events"]:
        if e["id"] == gw_id:
            gw_name = e["name"]
    log(f"[일정] {gw_name or '다음 라운드'} {len(upcoming_fx)}경기")

    rows = [{
        "fpl_id": f["id"],
        "kickoff": datetime.fromisoformat(f["kickoff_time"].replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None),
        "home": fd_of_fpl[f["team_h"]],
        "away": fd_of_fpl[f["team_a"]],
    } for f in upcoming_fx]
    up = pd.DataFrame(rows)
    if len(up):
        up["date"] = up["kickoff"].dt.normalize()
        up["elo_h"] = up["home"].map(cur_elo)
        up["elo_a"] = up["away"].map(cur_elo)

    # 4) ESPN: 선발 XI + 참고 배당
    espn = espn_index(list(up["kickoff"])) if len(up) else {}
    lineups: dict[str, dict] = {}
    markets: dict[int, dict | None] = {}
    for r in rows:
        key = (r["home"], r["away"], r["kickoff"].strftime("%Y%m%d"))
        eid = espn.get(key)
        if not eid:
            markets[r["fpl_id"]] = None
            continue
        summary = fetch.espn_summary(eid)
        markets[r["fpl_id"]] = market_prob(summary)
        lu = INJ.espn_lineup(summary, players_by_fd)
        if lu:
            for side_name, side in lu.items():
                fd_name = C.ESPN2FD.get(side_name, side_name)
                lineups[fd_name] = side
    log(f"[ESPN] 선발 XI 공개 {len(lineups)}팀 · 배당 {sum(1 for v in markets.values() if v)}경기")

    # 5) 부상·선발 -> λ 배수
    st = standings(hist, season)
    form = recent_form(hist)
    av_all = {fd_of_fpl[tid]: INJ.team_availability(players[tid]) for tid in fpl_teams}
    ratios = {fd_of_fpl[tid]: INJ.lineup_ratio(lineups[fd_of_fpl[tid]], players[tid])
              for tid in fpl_teams if fd_of_fpl[tid] in lineups}
    base_missing = float(np.mean([v["missing_share"] for v in av_all.values()]))
    base_ratio = float(np.mean(list(ratios.values()))) if ratios else 0.965
    adj: dict[str, dict] = {}
    for tid, t in fpl_teams.items():
        fdname = fd_of_fpl[tid]
        av = av_all[fdname]
        lu = lineups.get(fdname)
        ratio = ratios.get(fdname)
        mult, why = INJ.attack_multiplier(av["missing_share"], ratio, base_missing, base_ratio)
        adj[fdname] = {**av, "mult": mult, "why": why,
                       "lineup": lu, "lineup_ratio": ratio,
                       "fpl_name": t["name"], "code": t["code"]}
    log(f"[보정] 리그 평균 결손 {base_missing*100:.1f}% · 선발 비율 {base_ratio:.3f}")

    # 6) 피처 · 모델
    if not len(up):
        track = _track([], fixtures, hist, season, gw_id, now, warnings)
        payload = _payload(hist, season, gw_name, gw_id, [], adj, st, form, lineups, markets,
                           warnings, now, track)
        _write(payload)
        return 0

    train, upf = D.build_features(hist, up)
    log(f"[피처] 학습 {len(train)}경기 · 예측 {len(upf)}경기")
    lgbm = M.train_lgbm(train[train.season.isin(C.TRAIN_SEASONS)])
    dc = M.DixonColes().fit(train, teams=sorted(set(hist[hist.season == season].home)))
    preds = M.predict(lgbm, dc, upf, adj)
    log(f"[모델] DC 학습 완료 (rho={dc.rho:.3f}, 홈어드밴티지={dc.gamma:.3f})")

    # 7) 페이로드
    matches = []
    for i, r in upf.iterrows():
        pr = preds[i]
        fpl_id = int(up.iloc[i]["fpl_id"])
        mkt = markets.get(fpl_id)
        ko = up.iloc[i]["kickoff"] + timedelta(hours=9)
        h, a = r["home"], r["away"]
        lineup_ok = adj.get(h, {}).get("lineup") and adj.get(a, {}).get("lineup")
        matches.append({
            "id": fpl_id, "gw": (gw_name.replace("Gameweek ", "") + "R") if gw_name else "",
            "kickoff_utc": up.iloc[i]["kickoff"].strftime("%Y-%m-%dT%H:%MZ"),
            "kst": f"{ko.month}.{ko.day} ({WEEKDAY[ko.weekday()]}) {ko:%H:%M}",
            "home": h, "away": a,
            "p": pr["p"], "p_dc": pr["p_dc"], "p_lgbm": pr["p_lgbm"],
            "lambda": pr["lambda"], "scores": pr["scores"],
            "market": mkt if mkt else None,
            "state": "lineup" if lineup_ok else "injury",
            "adj": pr["adj"],
        })
    matches.sort(key=lambda m: m["kickoff_utc"])

    # 8) 킥오프 전 예측 아카이브 + 끝난 경기 채점(누적 적중도)
    track = _track(matches, fixtures, hist, season, gw_id, now, warnings)

    payload = _payload(hist, season, gw_name, gw_id, matches, adj, st, form, lineups, markets,
                       warnings, now, track)
    _write(payload)

    for m in matches:
        p = m["p"]
        log(f"  {m['kst']}  {m['home']:>14s} vs {m['away']:<14s} "
            f"H {p['h']*100:.0f}% D {p['d']*100:.0f}% A {p['a']*100:.0f}%  "
            f"xG {m['lambda']['h']:.2f}-{m['lambda']['a']:.2f}  [{m['state']}]")
    return 0


def _track(matches, fixtures, hist, season, gw_id, now, warnings) -> dict | None:
    """아카이브·채점이 실패해도 대시보드 생성은 계속한다."""
    try:
        return TR.run(matches, fixtures, hist, season, gw_id, now, log=log)
    except Exception as e:  # noqa: BLE001
        warnings.append(f"예측 아카이브·채점 실패({e}) — 이전 누적 기록 유지")
        log("[경고]", warnings[-1])
        return None


def _payload(hist, season, gw_name, gw_id, matches, adj, st, form, lineups, markets, warnings, now,
             track=None) -> dict:
    cur_elo = D.current_elo(hist)
    teams = {}
    for name in set(hist[hist.season == season].home):
        a = adj.get(name, {})
        teams[name] = {
            "name": name, "ko": C.KO_NAME.get(name, name), "badge": C.BADGE.format(code=a.get("code", "")) if a.get("code") else "",
            "elo": cur_elo.get(name),
            "form": form.get(name, []),
            "xgf5": _last5(hist, name, "xgf"), "xga5": _last5(hist, name, "xga"),
            "pts": st.get(name, {}).get("pts"), "rank": st.get(name, {}).get("rank"),
            "inj": {"missing_share": a.get("missing_share", 0), "absences": a.get("absences", []),
                    "n_out": a.get("n_out", 0), "n_doubt": a.get("n_doubt", 0)},
            "mult": a.get("mult", 1.0),
            "lineup": ({"formation": a["lineup"].get("formation", ""), "xi": a["lineup"].get("xi", [])}
                       if a.get("lineup") else None),
        }
    upd = now.astimezone(KST)
    n_hist = int(hist.season.isin(C.TRAIN_SEASONS).sum())
    tags = [
        f"<b>{n_hist:,}</b>경기 학습",
        f"다음 라운드 <b>{len(matches)}</b>경기",
        f"FPL 부상 <b>{sum(1 for t in teams.values() if t['inj']['n_out'] or t['inj']['n_doubt'])}</b>팀 반영",
        f"ESPN 선발 <b>{len(lineups)}</b>팀",
        "ClubElo · xG 폼",
    ]
    note = (
        "<b>모델</b> = 0.4 × LightGBM + 0.6 × Dixon-Coles. Elo·최근 xG 폼·휴식일·시즌 성적에 "
        "FPL 부상(출전가능률×xGI)과 ESPN 선발 XI를 기대득점(λ)에 최대 ±15% 반영합니다."
        "<table>"
        "<tr><td>시장 배당(마감) log-loss</td><td>0.9616</td></tr>"
        "<tr><td>이 앙상블(2,040경기 워크포워드)</td><td>0.9836</td></tr>"
        "<tr><td>Dixon-Coles 단독</td><td>0.9913</td></tr>"
        "<tr><td>LightGBM 단독(지표만)</td><td>0.9943</td></tr>"
        "</table>"
    )
    license_note = ("데이터: FPL 공식 API · ESPN · Football-Data.co.uk · ClubElo(미러) · "
                    "참고용 예측이며 결과를 보장하지 않습니다.")
    footer = (f'{license_note}<br>'
              f'<a href="https://github.com/WOOJEONGRYEOL/eplsoccerpredict">WOOJEONGRYEOL/eplsoccerpredict</a>'
              f' · 모델·데이터 설명은 저장소 README')
    subtitle = f"{season} · {gw_name or '다음 라운드'} · {len(matches)}경기"
    if warnings:
        subtitle += " · 일부 소스 대체"
    return {
        "build": hashlib.sha1(build_site.TEMPLATE.encode("utf-8")).hexdigest()[:10],
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "updated_kst": upd.strftime("%Y-%m-%d %H:%M"),
        "mode": "auto" if (os.environ.get("GITHUB_ACTIONS") or os.environ.get("EPL_AUTO")) else "manual",
        "season": season, "gameweek": {"id": gw_id, "name": gw_name},
        "subtitle": subtitle, "tags": tags, "note": note, "footer": footer,
        "counts": {"history": int(len(hist)), "train": n_hist, "round": len(matches)},
        "sources": {"warnings": warnings},
        "teams": teams, "matches": matches, "track": track,
    }


def _last5(hist: pd.DataFrame, team: str, col: str):
    sub = hist[(hist.home == team) | (hist.away == team)].sort_values("kickoff").tail(5)
    if not len(sub):
        return None
    vals = [(r["xg_h"] if r["home"] == team else r["xg_a"]) if col == "xgf"
            else (r["xg_a"] if r["home"] == team else r["xg_h"]) for _, r in sub.iterrows()]
    vals = [v for v in vals if pd.notna(v)]
    return float(np.mean(vals)) if vals else None


def _comparable(payload: dict) -> dict:
    """시각 필드만 다른 경우는 '변경 없음'으로 본다(불필요한 커밋·배포 방지)."""
    d = {k: v for k, v in payload.items() if k not in ("generated_at", "updated_kst")}
    return d


def _write(payload: dict) -> None:
    os.makedirs(os.path.dirname(C.LATEST_JSON), exist_ok=True)
    if os.path.exists(C.LATEST_JSON) and os.path.exists(C.INDEX_HTML):
        try:
            with open(C.LATEST_JSON, encoding="utf-8") as f:
                prev = json.load(f)
            if _comparable(prev) == _comparable(payload):
                log("[출력] 내용 변화 없음 — 기존 페이지 유지")
                return
        except (OSError, ValueError):
            pass
    with open(C.LATEST_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    with open(C.INDEX_HTML, "w", encoding="utf-8") as f:
        f.write(build_site.render(payload))
    log(f"[출력] {C.INDEX_HTML} · {C.LATEST_JSON}")


if __name__ == "__main__":
    sys.exit(main())
