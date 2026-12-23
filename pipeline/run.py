"""파이프라인 실행: 수집 → 이력 갱신 → 피처 → 모델 → 대시보드.

    python -m pipeline.run

EPL(eng.1)은 기존 소스(FPL·ESPN·ClubElo)를 그대로 쓰고, 라리가(esp.1)·세리에 A(ita.1)·분데스리가(ger.1)는
Football-Data(SP1/I1/D1)·ESPN·ClubElo·SportsGambler 로 같은 구조를 계산한다.
네 리그의 페이로드를 각각 저장하고 index.html 하나에 탭으로 묶는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from . import build_site, config as C, data as D, explain as EX, fetch, injuries as INJ, model as M, track as TR, uefa as UEFA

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
def espn_index(kickoffs: list[datetime], league: str = "eng.1") -> dict[tuple, str]:
    """(홈팀FD, 원정팀FD, 날짜) -> ESPN event id"""
    mp = C.LEAGUES[league]["espn2fd"]
    idx: dict[tuple, str] = {}
    days = sorted({k.strftime("%Y%m%d") for k in kickoffs})
    for day in days:
        for ev in fetch.espn_scoreboard(day, league):
            try:
                comp = ev["competitions"][0]
                names = {}
                for c in comp["competitors"]:
                    nm = c["team"]["displayName"]
                    names[c["homeAway"]] = mp.get(nm, nm)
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
    payloads: dict[str, dict] = {}
    for league in C.LEAGUE_ORDER:
        try:
            if league == "eng.1":
                payload = run_epl(now)
            elif league in C.UEFA_LEAGUES:
                payload = UEFA.run(league, now)
            else:
                payload = run_other(league, now)
            payloads[league] = payload
        except Exception as e:  # noqa: BLE001
            log(f"[실패:{league}] {type(e).__name__}: {e}")
            prev = _load_prev(league)
            if prev is None:
                if league == "eng.1":
                    return 1
                continue
            payloads[league] = prev
    if "eng.1" not in payloads:
        return 1
    # 이전 페이로드로 대체된 리그도 경기가 0경기면 빈 일정 안내를 붙인다.
    for league, p in payloads.items():
        if not (p.get("matches") or []) and not p.get("empty_html"):
            p["empty_html"] = build_site.empty_state_html(
                league, p.get("season") or "", ((p.get("gameweek") or {}).get("name") or ""))
    html = build_site.render_multi(payloads)
    with open(C.INDEX_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    log(f"[출력] {C.INDEX_HTML} · 리그 {', '.join(payloads)}")
    return 0


# ---------------------------------------------------------------- EPL (기존 경로)
def run_epl(now: datetime) -> dict:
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

    # 3) FPL: 일정 + 부상  (403 등 실패 → 저장 캐시 → data/latest.json 순서로 대체)
    boot: dict | None = None
    fixtures: list[dict] = []
    try:
        boot = fetch.fpl_bootstrap()
        fixtures = fetch.fpl_fixtures()
        fstat = fetch.fpl_status()
        if fstat.get("source") == "cache":
            warnings.append(f"FPL API 실패({fstat.get('error')}) — {fstat.get('fetched_at')} 캐시로 계산")
            log("[경고]", warnings[-1])
        else:
            log("[FPL] bootstrap-static · fixtures 수신")
    except Exception as e:  # noqa: BLE001
        boot, fixtures = None, []
        warnings.append(f"FPL API 실패({e}) — data/latest.json 의 부상·일정으로 대체")
        log("[경고]", warnings[-1])

    prev: dict | None = None
    if boot is None:
        prev = _load_prev()
        if prev is None:
            log("[중단] FPL 응답도 저장된 latest.json 도 없어 예측할 수 없습니다.")
            return 1

    if boot is not None:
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

        rows = [{
            "fpl_id": f["id"],
            "kickoff": datetime.fromisoformat(f["kickoff_time"].replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None),
            "home": fd_of_fpl[f["team_h"]],
            "away": fd_of_fpl[f["team_a"]],
        } for f in upcoming_fx]
    else:
        ctx = _stored_context(prev, now)
        if ctx is None:
            log("[중단] 저장된 latest.json 에서 예정 경기를 찾지 못했습니다.")
            return 1
        rows, gw_id, gw_name = ctx["rows"], ctx["gw_id"], ctx["gw_name"]
        fpl_teams, players, players_by_fd, fixtures = {}, {}, {}, []
    log(f"[일정] {gw_name or '다음 라운드'} {len(rows)}경기")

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
        lineups.update(_fd_lineups(lu, C.ESPN2FD))
    log(f"[ESPN] 선발 XI 공개 {len(lineups)}팀 · 배당 {sum(1 for v in markets.values() if v)}경기")

    # 5) 부상·선발 -> λ 배수
    st = standings(hist, season)
    form = recent_form(hist)
    if boot is not None:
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
    else:
        adj = _stored_adj(prev)
        log(f"[보정] 저장된 부상 정보 {len(adj)}팀 재사용 (선발 보정 없음)")

    # 6) 피처 · 모델
    if not len(up):
        track = _track([], fixtures, hist, season, gw_id, now, warnings)
        payload = _payload(hist, season, gw_name, gw_id, [], adj, st, form, lineups, markets,
                           warnings, now, track)
        _write(payload)
        return payload

    train, upf = D.build_features(hist, up)
    log(f"[피처] 학습 {len(train)}경기 · 예측 {len(upf)}경기")
    lgbm = M.train_lgbm(train[train.season.isin(C.TRAIN_SEASONS)])
    dc = M.DixonColes().fit(train, teams=sorted(set(hist[hist.season == season].home)))
    preds = M.predict(lgbm, dc, upf, adj)
    log(f"[모델] DC 학습 완료 (rho={dc.rho:.3f}, 홈어드밴티지={dc.gamma:.3f})")

    # 7) 페이로드
    meta = {}
    for name in set(up["home"]) | set(up["away"]):
        meta[name] = {"ko": C.KO_NAME.get(name, name), "elo": cur_elo.get(name),
                      "form": form.get(name, []),
                      "pts": st.get(name, {}).get("pts"), "rank": st.get(name, {}).get("rank")}
    matches = []
    for i, r in upf.iterrows():
        pr = preds[i]
        fpl_id = int(up.iloc[i]["fpl_id"])
        mkt = markets.get(fpl_id)
        ko = up.iloc[i]["kickoff"] + timedelta(hours=9)
        h, a = r["home"], r["away"]
        state = _lineup_state(adj, h, a)
        matches.append({
            "id": fpl_id, "gw": (gw_name.replace("Gameweek ", "") + "R") if gw_name else "",
            "kickoff_utc": up.iloc[i]["kickoff"].strftime("%Y-%m-%dT%H:%MZ"),
            "kst": f"{ko.month}.{ko.day} ({WEEKDAY[ko.weekday()]}) {ko:%H:%M}",
            "home": h, "away": a,
            "p": pr["p"], "p_dc": pr["p_dc"], "p_lgbm": pr["p_lgbm"],
            "lambda": pr["lambda"], "scores": pr["scores"],
            "market": mkt if mkt else None,
            "state": state,
            "adj": pr["adj"],
            "explain": EX.match_explanation(h, a, r, pr, dc, adj, market=mkt, meta=meta,
                                            state=state, scores=pr["scores"]),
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
    return payload


# ---------------------------------------------------------------- 라리가 · 세리에 A
def _fd_lineups(lu: dict | None, espn2fd: dict) -> dict[str, dict]:
    """INJ.espn_lineup 결과를 Football-Data 팀명 키로 바꾼다.

    espn_lineup 은 선수 명단 조회에 espn2fd 를 쓰지만 반환 키는 ESPN displayName
    그대로다('FC Cologne'·'Bayer Leverkusen'·'Eintracht Frankfurt' …). adj 의 팀명은
    Football-Data 표기('FC Koln'·'Leverkusen'·'Ein Frankfurt')이므로 여기서 맞춘다.
    """
    out: dict[str, dict] = {}
    for side_name, side in (lu or {}).items():
        out[espn2fd.get(side_name, side_name)] = side
    return out


def _lineup_state(adj: dict[str, dict], home: str, away: str) -> str:
    """양 팀 선발 XI 가 모두 들어왔을 때만 'lineup', 아니면 'injury'."""
    ok = adj.get(home, {}).get("lineup") and adj.get(away, {}).get("lineup")
    return "lineup" if ok else "injury"


def _team_totals(hist: pd.DataFrame, season: str) -> tuple[dict[str, int], dict[str, int]]:
    """시즌 팀별 경기 수·득점(결손 전력 분모용)."""
    m: dict[str, int] = {}
    g: dict[str, int] = {}
    for r in hist[hist.season == season].itertuples():
        m[r.home] = m.get(r.home, 0) + 1
        m[r.away] = m.get(r.away, 0) + 1
        g[r.home] = g.get(r.home, 0) + int(r.fthg)
        g[r.away] = g.get(r.away, 0) + int(r.ftag)
    return m, g


def _round_no(st: dict[str, dict]) -> int:
    played = [v["p"] for v in st.values() if v["p"]]
    if not played:
        return 1
    return int(round(float(np.median(played)))) + 1


def run_other(league: str, now: datetime) -> dict:
    meta = C.LEAGUES[league]
    warnings: list[str] = []
    hist_path = os.path.join(C.DATA, meta["history"])
    elo_path = os.path.join(C.DATA, meta["elo"])
    calib = json.load(open(C.CALIB))

    # 1) 이력 갱신
    hist = D.load_history(hist_path)
    hist_before = len(hist)
    season = hist["season"].max()
    start_year = int(season[:4])
    try:
        fd = fetch.fd_results(fetch.season_code(start_year), meta["fd"])
        hist, added = D.update_history(hist, fd, calib, league=league)
        log(f"[결과:{league}] Football-Data {meta['fd']} {len(fd)}경기 · 신규 {len(added)}경기")
    except Exception as e:  # noqa: BLE001
        added = []
        warnings.append(f"Football-Data 수집 실패({e}) — 저장된 이력으로 계산")
        log("[경고]", warnings[-1])

    # 2) Elo (ClubElo 국가별)
    try:
        elo = fetch.clubelo(meta["country"])
        elo.to_csv(elo_path, index=False)
        log(f"[Elo:{league}] ClubElo {elo.date.min().date()}~{elo.date.max().date()} ({elo.club.nunique()}개 클럽)")
    except Exception as e:  # noqa: BLE001
        warnings.append(f"ClubElo 수집 실패({e}) — 저장된 스냅샷 사용")
        elo = pd.read_csv(elo_path, parse_dates=["date"])
        log("[경고]", warnings[-1])
    hist = D.attach_elo(hist, elo)
    cur_elo = D.current_elo(hist)
    if len(hist) != hist_before:
        hist.drop(columns=[c for c in ("elo_h_post", "elo_a_post") if c in hist], errors="ignore") \
            .to_csv(hist_path, index=False)
        log(f"[이력:{league}] {hist_before} → {len(hist)}경기 저장")

    # 3) ESPN 일정(다음 라운드) + 로고
    events = fetch.espn_upcoming_round(league, now, horizon_days=12, size=10)
    prev = _load_prev(league)
    logos: dict[str, str] = {}
    if events:
        rows = []
        for ev in events:
            try:
                ko = datetime.fromisoformat(ev["kickoff_utc"].replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
            except (TypeError, ValueError):
                continue
            rows.append({"fixture_id": ev["id"], "kickoff": ko, "home": ev["home"], "away": ev["away"]})
            if ev.get("home_logo"):
                logos[ev["home"]] = ev["home_logo"]
            if ev.get("away_logo"):
                logos[ev["away"]] = ev["away_logo"]
    else:
        rows = []
        warnings.append("ESPN 일정 응답이 비어 저장된 일정으로 대체")
        if prev:
            for m in prev.get("matches") or []:
                ko = _parse_utc(m.get("kickoff_utc"))
                if ko is None or ko <= now:
                    continue
                rows.append({"fixture_id": m.get("id"),
                             "kickoff": ko.astimezone(timezone.utc).replace(tzinfo=None),
                             "home": m.get("home"), "away": m.get("away")})
        # 로고는 이전 페이로드 teams 에서 복원
        for name, t in (prev or {}).get("teams", {}).items():
            if t.get("badge"):
                logos[name] = t["badge"]
    rows.sort(key=lambda r: r["kickoff"])
    st = standings(hist, season)
    rno = _round_no(st)
    gw_name = f"{rno}라운드"
    gw_id = rno
    log(f"[일정:{league}] {gw_name} {len(rows)}경기")

    # 4) 부상·징계(SportsGambler) + ESPN 선발 XI·배당
    try:
        sg = fetch.sportsgambler_injuries(league)
        # 'M. ter Stegen' 같은 줄임 표기를 풀네임으로(ESPN 명단·검색으로 확인된 것만).
        sg = fetch.expand_injury_names(sg, league)
        sstat = fetch.sg_status(league)
        if sstat.get("source") == "cache":
            warnings.append(f"SportsGambler 실패({sstat.get('error')}) — {sstat.get('fetched_at')} 캐시로 계산")
            log("[경고]", warnings[-1])
    except Exception as e:  # noqa: BLE001
        sg = {}
        warnings.append(f"SportsGambler 수집 실패({e}) — 부상 보정 없이 계산")
        log("[경고]", warnings[-1])

    lineups: dict[str, dict] = {}
    markets: dict[int, dict | None] = {}
    for r in rows:
        fid = int(r["fixture_id"]) if str(r["fixture_id"]).isdigit() else r["fixture_id"]
        summary = fetch.espn_summary(str(r["fixture_id"]), league)
        markets[fid] = market_prob(summary)
        lu = INJ.espn_lineup(summary, {}, meta["espn2fd"])
        lineups.update(_fd_lineups(lu, meta["espn2fd"]))
    log(f"[ESPN:{league}] 선발 XI 공개 {len(lineups)}팀 · 배당 {sum(1 for v in markets.values() if v)}경기")

    # 5) 부상·징계 -> λ 배수
    form = recent_form(hist)
    tm, tg = _team_totals(hist, season)
    season_teams = sorted(set(hist[hist.season == season].home) | set(hist[hist.season == season].away))
    av_all = {t: INJ.sg_team_availability(sg.get(t, []), tm.get(t, 0), tg.get(t, 0))
              for t in season_teams}
    base_missing = float(np.mean([v["missing_share"] for v in av_all.values()])) if av_all else 0.10
    adj: dict[str, dict] = {}
    for t in season_teams:
        av = av_all[t]
        mult, _why = INJ.attack_multiplier(av["missing_share"], None, base_missing, 0.965)
        adj[t] = {**av, "mult": mult, "why": "부상·징계",
                  "lineup": lineups.get(t), "lineup_ratio": None}
    flagged = sum(1 for v in av_all.values() if v["n_out"] or v["n_doubt"])
    log(f"[보정:{league}] 리그 평균 결손 {base_missing*100:.1f}% · 결장·의심 {flagged}팀")

    # 6) 피처 · 모델
    up = pd.DataFrame([{"fpl_id": r["fixture_id"], "kickoff": r["kickoff"],
                        "home": r["home"], "away": r["away"]} for r in rows])
    if not len(up):
        bt = _load_backtest(league)
        track = _track([], [], hist, season, gw_id, now, warnings, league=league, backtest=bt)
        payload = _other_payload(league, hist, season, gw_name, gw_id, [], adj, st, form, lineups,
                                 markets, warnings, now, track, logos)
        _write_league(league, payload)
        return payload
    up["date"] = up["kickoff"].dt.normalize()
    up["elo_h"] = up["home"].map(cur_elo)
    up["elo_a"] = up["away"].map(cur_elo)

    train, upf = D.build_features(hist, up)
    feats = D.feats_for(league)
    log(f"[피처:{league}] 학습 {len(train)}경기 · 예측 {len(upf)}경기 · 피처 {len(feats)}")
    lgbm = M.train_lgbm(train[train.season.isin(C.TRAIN_SEASONS)], feats=feats)
    dc = M.DixonColes().fit(train, teams=season_teams)
    preds = M.predict(lgbm, dc, upf, adj, feats=feats)
    log(f"[모델:{league}] DC 학습 완료 (rho={dc.rho:.3f}, 홈어드밴티지={dc.gamma:.3f})")

    # 7) 페이로드
    meta_team = {}
    for name in set(up["home"]) | set(up["away"]):
        meta_team[name] = {"ko": C.KO_NAME.get(name, name), "elo": cur_elo.get(name),
                           "form": form.get(name, []),
                           "pts": st.get(name, {}).get("pts"), "rank": st.get(name, {}).get("rank")}
    matches = []
    for i, r in upf.iterrows():
        pr = preds[i]
        fid = up.iloc[i]["fpl_id"]
        fid = int(fid) if str(fid).isdigit() else fid
        mkt = markets.get(fid)
        ko = up.iloc[i]["kickoff"] + timedelta(hours=9)
        h, a = r["home"], r["away"]
        state = _lineup_state(adj, h, a)
        matches.append({
            "id": fid, "gw": f"{gw_id}R",
            "kickoff_utc": up.iloc[i]["kickoff"].strftime("%Y-%m-%dT%H:%MZ"),
            "kst": f"{ko.month}.{ko.day} ({WEEKDAY[ko.weekday()]}) {ko:%H:%M}",
            "home": h, "away": a,
            "p": pr["p"], "p_dc": pr["p_dc"], "p_lgbm": pr["p_lgbm"],
            "lambda": pr["lambda"], "scores": pr["scores"],
            "market": mkt if mkt else None,
            "state": state,
            "adj": pr["adj"],
            "explain": EX.match_explanation(h, a, r, pr, dc, adj, market=mkt, meta=meta_team,
                                            state=state, scores=pr["scores"]),
        })
    matches.sort(key=lambda m: m["kickoff_utc"])

    # 8) 아카이브·채점 (+ ESPN 최근 결과)
    try:
        espn_fx = fetch.espn_results(league, now, days_back=3)
    except Exception:  # noqa: BLE001
        espn_fx = []
    bt = _load_backtest(league)
    track = _track(matches, espn_fx, hist, season, gw_id, now, warnings, league=league, backtest=bt)

    payload = _other_payload(league, hist, season, gw_name, gw_id, matches, adj, st, form, lineups,
                             markets, warnings, now, track, logos)
    _write_league(league, payload)
    for m in matches:
        p = m["p"]
        log(f"  {m['kst']}  {m['home']:>14s} vs {m['away']:<14s} "
            f"H {p['h']*100:.0f}% D {p['d']*100:.0f}% A {p['a']*100:.0f}%  "
            f"xG {m['lambda']['h']:.2f}-{m['lambda']['a']:.2f}  [{m['state']}]")
    return payload


def _load_backtest(league: str) -> dict | None:
    meta = C.LEAGUES.get(league) or {}
    fn = meta.get("backtest")
    if not fn:
        return None
    path = os.path.join(C.DATA, fn)
    try:
        with open(path, encoding="utf-8") as f:
            bt = json.load(f)
        return bt if isinstance(bt, dict) and bt.get("log_loss") else None
    except (OSError, ValueError):
        return None


def _other_payload(league, hist, season, gw_name, gw_id, matches, adj, st, form, lineups, markets,
                   warnings, now, track, logos) -> dict:
    meta = C.LEAGUES[league]
    cur_elo = D.current_elo(hist)
    season_teams = sorted(set(hist[hist.season == season].home) | set(hist[hist.season == season].away))
    teams = {}
    inj_note = ("출전 가능 확률은 SportsGambler 기준 — 결장(부상·징계) 0%, 의심 50% 가중치. "
                "% 표시는 의심 선수의 출전 가능 확률입니다.")
    for name in season_teams:
        a = adj.get(name, {})
        teams[name] = {
            "name": name, "ko": C.KO_NAME.get(name, name), "badge": logos.get(name, ""),
            "elo": cur_elo.get(name), "form": form.get(name, []),
            "xgf5": _last5(hist, name, "xgf"), "xga5": _last5(hist, name, "xga"),
            "pts": st.get(name, {}).get("pts"), "rank": st.get(name, {}).get("rank"),
            "inj": {"missing_share": a.get("missing_share", 0), "absences": a.get("absences", []),
                    "n_out": a.get("n_out", 0), "n_doubt": a.get("n_doubt", 0), "note": inj_note},
            "mult": a.get("mult", 1.0),
            "lineup": _lineup_payload(a.get("lineup")),
        }
    upd = now.astimezone(KST)
    n_hist = int(hist.season.isin(C.TRAIN_SEASONS).sum())
    flagged = sum(1 for t in teams.values() if t["inj"]["n_out"] or t["inj"]["n_doubt"])
    tags = [
        f"<b>{n_hist:,}</b>경기 학습",
        f"다음 라운드 <b>{len(matches)}</b>경기",
        f"SportsGambler 부상·징계 <b>{flagged}</b>팀 반영",
        f"ESPN 선발 <b>{len(lineups)}</b>팀",
        "ClubElo · 슈팅 기반 xG",
    ]
    if matches:
        subtitle = f"{season} · {gw_name} · {len(matches)}경기"
        if warnings:
            subtitle += " · 일부 소스 대체"
    else:
        subtitle = build_site.empty_subtitle(league, season, gw_name)
    payload = {
        "build": hashlib.sha1(build_site.TEMPLATE.encode("utf-8")).hexdigest()[:10],
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "updated_kst": upd.strftime("%Y-%m-%d %H:%M"),
        "mode": "auto" if (os.environ.get("GITHUB_ACTIONS") or os.environ.get("EPL_AUTO")) else "manual",
        "league": {"code": league, "key": meta["key"], "name": meta["name"], "ko": meta["ko"],
                   "full_ko": meta["full_ko"], "inj_source": meta["inj_source"]},
        "season": season, "gameweek": {"id": gw_id, "name": gw_name},
        "subtitle": subtitle, "tags": tags, "note": model_note(league, _load_backtest(league)),
        "footer": footer_html(league), "howto": howto_for(league),
        "gloss_source": ("부상·징계 목록은 SportsGambler 에서 가져오며, 결장(부상·징계)은 0% · "
                         "출전 의심은 50% 가중치로 결손 전력을 계산합니다. "
                         "라리가·세리에 A·분데스리가는 2025-26 이전 공개 xG 가 없어 슈팅 기반 추정 xG"
                         "(0.22×유효슈팅 + 0.07×그 외 슈팅)를 쓰고, 2026-27 은 제공되는 실제 xG 를 씁니다."),
        "counts": {"history": int(len(hist)), "train": n_hist, "round": len(matches)},
        "sources": {"warnings": warnings},
        "teams": teams, "matches": matches, "track": track,
    }
    if not matches:
        payload["empty_html"] = build_site.empty_state_html(league, season, gw_name)
    return payload


# ---------------------------------------------------------------- 이전 페이로드
def _load_prev(league: str = "eng.1") -> dict | None:
    """직전에 생성한 latest.json(리그별) — 소스가 죽었을 때의 대체 데이터 원본."""
    meta = C.LEAGUES.get(league) or {}
    path = C.LATEST_JSON if league == "eng.1" else os.path.join(C.DATA, meta.get("latest", ""))
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
    except (OSError, ValueError):
        return None
    return prev if isinstance(prev, dict) else None


def _parse_utc(value) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _badge_code(url) -> str:
    """배지 URL(.../badges/70/t43.png)에서 FPL 팀 코드를 되살린다."""
    s = str(url or "")
    if "/t" in s and s.endswith(".png"):
        return s.rsplit("/t", 1)[1][:-4]
    return ""


def _stored_context(prev: dict, now: datetime) -> dict | None:
    """저장된 latest.json 으로 '아직 안 끝난 경기' 목록과 라운드 정보를 복원한다."""
    rows: list[dict] = []
    gw_label = ""
    for m in prev.get("matches") or []:
        ko = _parse_utc(m.get("kickoff_utc"))
        if ko is None or ko <= now:
            continue
        for k in ("id", "home", "away"):
            if not m.get(k):
                break
        else:
            rows.append({"fpl_id": m["id"],
                         "kickoff": ko.astimezone(timezone.utc).replace(tzinfo=None),
                         "home": m["home"], "away": m["away"]})
            gw_label = gw_label or (m.get("gw") or "")
    if not rows:
        return None
    rows.sort(key=lambda r: r["kickoff"])
    gameweek = prev.get("gameweek") or {}
    gw_name = gameweek.get("name") or ""
    if not gw_name and gw_label:
        gw_name = f"Gameweek {gw_label.rstrip('R')}"
    return {"rows": rows, "gw_id": gameweek.get("id"), "gw_name": gw_name}


def _stored_adj(prev: dict) -> dict[str, dict]:
    """저장된 팀별 부상·결손·λ 배수를 그대로 옮긴다(선발 보정은 없음)."""
    adj: dict[str, dict] = {}
    for name, t in (prev.get("teams") or {}).items():
        inj = t.get("inj") or {}
        adj[name] = {
            "missing_share": float(inj.get("missing_share") or 0.0),
            "absences": inj.get("absences") or [],
            "n_out": inj.get("n_out") or 0,
            "n_doubt": inj.get("n_doubt") or 0,
            "mult": float(t.get("mult") or 1.0),
            "why": "부상(저장값)",
            "lineup": None, "lineup_ratio": None,
            "fpl_name": t.get("name") or name,
            "code": _badge_code(t.get("badge")),
        }
    return adj


def _track(matches, fixtures, hist, season, gw_id, now, warnings, league: str = "eng.1",
           backtest: dict | None = None) -> dict | None:
    """아카이브·채점이 실패해도 대시보드 생성은 계속한다."""
    try:
        return TR.run(matches, fixtures, hist, season, gw_id, now, log=log, league=league,
                      backtest=backtest)
    except Exception as e:  # noqa: BLE001
        warnings.append(f"예측 아카이브·채점 실패({e}) — 이전 누적 기록 유지")
        log("[경고]", warnings[-1])
        return None


def _lineup_payload(side: dict | None) -> dict | None:
    """선발 XI 를 대시보드 페이로드 모양으로 — 그라운드 배치에 쓰는 등번호·자리·짧은 이름까지 옮긴다."""
    if not side:
        return None
    xi = []
    for p in side.get("xi") or []:
        xi.append({
            "name": p.get("name", ""),
            "pos": p.get("pos", ""),
            "jersey": p.get("jersey") or "",
            "place": p.get("place"),
            "short": p.get("short") or "",
            "xgi90": p.get("xgi90"),
        })
    return {"formation": side.get("formation", ""), "xi": xi}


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
            "lineup": _lineup_payload(a.get("lineup")),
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
    note = model_note()
    footer = footer_html()
    if matches:
        subtitle = f"{season} · {gw_name or '다음 라운드'} · {len(matches)}경기"
        if warnings:
            subtitle += " · 일부 소스 대체"
    else:
        subtitle = build_site.empty_subtitle("eng.1", season, gw_name)
    payload = {
        "build": hashlib.sha1(build_site.TEMPLATE.encode("utf-8")).hexdigest()[:10],
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "updated_kst": upd.strftime("%Y-%m-%d %H:%M"),
        "mode": "auto" if (os.environ.get("GITHUB_ACTIONS") or os.environ.get("EPL_AUTO")) else "manual",
        "league": {"code": "eng.1", "key": "epl", "name": "EPL", "ko": "EPL",
                   "full_ko": "프리미어리그", "inj_source": "FPL"},
        "season": season, "gameweek": {"id": gw_id, "name": gw_name},
        "subtitle": subtitle, "tags": tags, "note": note, "footer": footer,
        "howto": howto_for("eng.1"),
        "gloss_source": "'출전 가능 %'는 FPL이 매긴 다음 경기 출전 가능 확률입니다(낮을수록 결장 가능성이 큼). '결장'은 출전이 불가능한 선수입니다.",
        "counts": {"history": int(len(hist)), "train": n_hist, "round": len(matches)},
        "sources": {"warnings": warnings},
        "teams": teams, "matches": matches, "track": track,
    }
    if not matches:
        payload["empty_html"] = build_site.empty_state_html("eng.1", season, gw_name)
    return payload


def footer_html(league: str = "eng.1") -> str:
    """하단 데이터 출처 — 어느 사이트에서 무엇을 가져왔는지 링크와 역할까지 적는다."""
    if league in C.UEFA_LEAGUES:
        return UEFA.footer_html(league)
    if league == "eng.1":
        rows = [
            ("Football-Data.co.uk", "https://www.football-data.co.uk/englandm.php",
             "과거 경기 결과 · xG · 배당 이력"),
            ("Fantasy Premier League", "https://fantasy.premierleague.com/",
             "부상 · 출전가능률 · xGI · 일정 (공식 API)"),
            ("ESPN EPL", "https://www.espn.com/soccer/league/_/name/eng.1",
             "선발 XI · 실시간 배당(DraftKings) · 경기 결과"),
            ("ClubElo", "http://clubelo.com/",
             "구단별 Elo 전력 점수"),
        ]
    else:
        meta = C.LEAGUES[league]
        rows = [
            ("Football-Data.co.uk", meta["fd_url"],
             f"경기 결과 · 슈팅 · 코너 · 배당 이력 ({meta['fd']}.csv)"),
            ("ESPN " + meta["ko"], meta["espn_url"],
             "일정 · 선발 XI · 실시간 배당(DraftKings) · 경기 결과"),
            ("SportsGambler", meta["sg_url"],
             "부상 · 징계 목록 (포지션 · 경기/골/도움 · 복귀 예정일)"),
            ("ClubElo", "http://clubelo.com/",
             "구단별 Elo 전력 점수"),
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


def howto_for(league: str) -> dict:
    """상단 '모델 원리·공식 & 출처' 안에서 리그마다 달라지는 두 문단(앙상블 성적·데이터 출처)."""
    if league in C.UEFA_LEAGUES:
        return UEFA.howto_for(league)
    if league == "eng.1":
        return {
            "ens": ("과거 <b>2,040경기</b>를, 결과를 보기 전에 미리 예측해 채점한 실전형 테스트에서 "
                    "이 가중치의 오차(Log-loss)가 <b>0.9836</b>으로 가장 작았습니다 — <b>낮을수록 정확</b>하고, "
                    "세 확률을 1/3씩 찍으면 1.099입니다. 표와 눈금은 위 <b>적용</b> 문단 아래에 있습니다."),
            "src": ('<a href="https://www.football-data.co.uk/englandm.php" target="_blank" rel="noopener">Football-Data</a> · '
                    '<a href="https://fantasy.premierleague.com/" target="_blank" rel="noopener">Fantasy Premier League</a> · '
                    '<a href="https://www.espn.com/soccer/league/_/name/eng.1" target="_blank" rel="noopener">ESPN EPL</a> · '
                    '<a href="http://clubelo.com/" target="_blank" rel="noopener">ClubElo</a> '
                    '<span class="ht-ring">(이 사이트들은 예측값을 주는 곳이 아니라 경기 결과·xG·부상 같은 원본 데이터 출처입니다)</span>'),
            "text": "결과·xG 이력은 Football-Data, 일정·부상·선수 xGI는 FPL, 선발 XI와 배당은 ESPN, 팀 전력(Elo)은 ClubElo에서 가져옵니다.",
        }
    meta = C.LEAGUES[league]
    bt = _load_backtest(league) or {}
    ll = bt.get("log_loss")
    ll_txt = f"{ll:.4f}" if isinstance(ll, (int, float)) else "—"
    n = bt.get("n")
    n_txt = f"{n:,}경기" if isinstance(n, int) else "과거 경기"
    return {
        "ens": (f"과거 <b>{n_txt}</b>를, 결과를 보기 전에 미리 예측해 채점한 실전형 테스트에서 이 가중치의 "
                f"오차(Log-loss)가 <b>{ll_txt}</b>이었습니다 — <b>낮을수록 정확</b>하고, 세 확률을 1/3씩 찍으면 "
                f"1.099입니다. 표와 눈금은 위 <b>적용</b> 문단 아래에 있습니다."),
        "src": (f'<a href="{meta["fd_url"]}" target="_blank" rel="noopener">Football-Data</a> · '
                f'<a href="{meta["espn_url"]}" target="_blank" rel="noopener">ESPN {_esc_attr(meta["ko"])}</a> · '
                f'<a href="{meta["sg_url"]}" target="_blank" rel="noopener">SportsGambler</a> · '
                f'<a href="http://clubelo.com/" target="_blank" rel="noopener">ClubElo</a> '
                f'<span class="ht-ring">(이 사이트들은 예측값을 주는 곳이 아니라 경기 결과·슈팅·부상 같은 원본 데이터 출처입니다)</span>'),
        "text": (f"결과·슈팅·코너·배당 이력은 Football-Data({meta['fd']}.csv), 일정·선발 XI·배당은 ESPN, "
                 f"부상·징계는 SportsGambler, 팀 전력(Elo)은 ClubElo에서 가져옵니다. "
                 f"과거 시즌 공개 xG 가 없어 슈팅 기반 추정 xG(0.22×유효슈팅 + 0.07×그 외 슈팅)를 쓰고, "
                 f"LightGBM 지표에 유효슈팅·코너 최근 5경기 4개를 더했습니다."),
    }


def _esc_attr(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")


def model_note(league: str = "eng.1", bt: dict | None = None) -> str:
    """상단 모델 요약 박스의 본문 — 두 모델의 앙상블·보정·백테스트 표.

    모델 이름 옆 설명은 카드·판단 근거의 표기와 같은 말을 쓴다(베팅 사이트 오해 방지).
    표는 3열(모델 · 오차 · 적중률)로, 숫자를 모르는 사람도 기준선(동전 던지기 1.099)과
    비교해 읽을 수 있게 쓴다. EPL 수치는 /workspace/epl-model/backtest_report.md(2,040경기) 그대로.
    """
    if league in C.UEFA_LEAGUES:
        return UEFA.model_note(league, bt or _load_backtest(league) or {})
    if league != "eng.1":
        return _model_note_league(league, bt or _load_backtest(league) or {})
    return (
        "<b>적용</b> — 두 모델의 확률을 위 공식대로 합치고, FPL 부상(출전가능률×xGI)과 ESPN 선발 XI를 "
        "Dixon-Coles의 기대득점(λ)에 최대 ±15% 반영합니다."
        " 카드의 <b>판단 근거 보기</b>를 펼치면 경기별 계산 과정과 두 모델의 비중, "
        "베팅 업체 배당과의 차이를 볼 수 있고,"
        " 어려운 지표는 페이지 아래 <b>용어 풀이</b>에 한 줄씩 정리해 두었습니다."
        "<div class=\"bt-lead\">아래 표는 <b>과거 2,040경기를 사후에 몰래 보지 않고</b>"
        "(그 경기가 열리기 전에 예측해 두고) 채점한 결과입니다. "
        "<b>오차 점수(<button type='button' class='term-tip' aria-expanded='false' data-term='Log-loss' data-tip='예측 확률이 실제 결과에 얼마나 가까웠는지 재는 오차 점수입니다. 낮을수록 정확하고, 동전 던지기처럼 33%씩 찍으면 1.10입니다.'>Log-loss<span class='ti' aria-hidden='true'>?</span></button>)는 0에 가까울수록 정확</b>하고, 승·무·패를 "
        "<b>아무렇게나 동전 던지기(33%씩)로 찍으면 1.099점</b>이 나옵니다. "
        "두 모델을 섞은 앙상블(0.9836)이 각 모델 단독(0.9913·0.9943)보다 오차가 작고, "
        "베팅 시장 배당(0.9616)보다는 아직 오차가 큽니다.</div>"
        "<table class=\"bt\">"
        "<tr><th>모델 / 비교 대상</th><th>예측 오차 ↓<br>(낮을수록 정확)</th><th>실제 적중률 ↑</th></tr>"
        "<tr><td>Dixon-Coles(득점 통계) 단독</td><td>0.9913</td><td>52.3%</td></tr>"
        "<tr><td>LightGBM(AI 지표) 단독</td><td>0.9943</td><td>53.2%</td></tr>"
        "<tr class=\"ours\"><td>우리 최종 앙상블 (2,040경기 실전형 테스트)</td><td>0.9836</td><td>53.7%</td></tr>"
        "<tr><td>시장 배당(마감, 베팅 업체) — 비교 기준</td><td>0.9616</td><td>55.3%</td></tr>"
        "<tr class=\"ref\"><td>참고 · 동전 던지기처럼 33%씩 찍기</td><td>1.0986</td><td>—</td></tr>"
        "</table>"
        "<div class=\"scale\">"
        "<div class=\"sc-h\">Log-loss 눈금 — 이 숫자가 어느 정도인지</div>"
        "<ul>"
        "<li class=\"worst\"><span class=\"v\">1.10</span>아무렇게나 찍기(승·무·패 33%씩) — <em>꼴찌 기준</em></li>"
        "<li class=\"ours\"><span class=\"v\">0.98</span><b>우리 앙상블</b>(0.9836 · 적중률 53.7%) — <em>단독 모델보다 개선</em></li>"
        "<li class=\"best\"><span class=\"v\">0.96</span><b>베팅 시장 마감 배당</b>(0.9616 · 적중률 55.3%) — <em>현실 축구에서 사실상 최고치</em></li>"
        "<li class=\"perfect\"><span class=\"v\">0.00</span>100% 전부 맞힘 — <em>이론상 완벽, 실제로는 불가능</em></li>"
        "</ul>"
        "<div class=\"sc-note\">1.10이 꼴찌 기준이고 0.96이 현실 최고치입니다. 우리 앙상블은 <b>0.98</b>이라 "
        "현실 최고치에 꽤 가까운 편입니다.</div>"
        "</div>"
    )


def _model_note_league(league: str, bt: dict) -> str:
    meta = C.LEAGUES[league]
    n = bt.get("n")
    n_txt = f"{n:,}" if isinstance(n, int) else "—"
    ens_ll = bt.get("log_loss")
    ens_acc = bt.get("accuracy")
    dc_ll = bt.get("dc_log_loss")
    dc_acc = bt.get("dc_accuracy")
    lg_ll = bt.get("lgbm_log_loss")
    lg_acc = bt.get("lgbm_accuracy")
    mk_ll = bt.get("market_log_loss")
    mk_acc = bt.get("market_accuracy")

    def f4(v):
        return f"{v:.4f}" if isinstance(v, (int, float)) else "—"

    def p1(v):
        return f"{v * 100:.1f}%" if isinstance(v, (int, float)) else "—"

    # 소수 둘째 자리로 반올림하다 1.00 으로 보이는 값(0.9951 등)은 셋째 자리까지 적는다.
    def scale_v(v):
        if not isinstance(v, (int, float)):
            return "—"
        return f"{v:.2f}" if round(v, 2) < 1.0 else f"{v:.3f}"

    ours_v = scale_v(ens_ll)
    mkt_v = scale_v(mk_ll)
    return (
        f"<b>적용</b> — 두 모델의 확률을 위 공식대로 합치고, SportsGambler 부상·징계(결장 0% · 의심 50%)를 "
        "Dixon-Coles의 기대득점(λ)에 최대 ±15% 반영합니다."
        " 카드의 <b>판단 근거 보기</b>를 펼치면 경기별 계산 과정과 두 모델의 비중, "
        "베팅 업체 배당과의 차이를 볼 수 있고,"
        " 어려운 지표는 페이지 아래 <b>용어 풀이</b>에 한 줄씩 정리해 두었습니다."
        f"<div class=\"bt-lead\">아래 표는 <b>과거 {n_txt}경기를 사후에 몰래 보지 않고</b>"
        f"(그 경기가 열리기 전에 예측해 두고) 채점한 {meta['ko']} 결과입니다. "
        "<b>오차 점수(<button type='button' class='term-tip' aria-expanded='false' data-term='Log-loss' data-tip='예측 확률이 실제 결과에 얼마나 가까웠는지 재는 오차 점수입니다. 낮을수록 정확하고, 동전 던지기처럼 33%씩 찍으면 1.10입니다.'>Log-loss<span class='ti' aria-hidden='true'>?</span></button>)는 0에 가까울수록 정확</b>하고, 승·무·패를 "
        "<b>아무렇게나 동전 던지기(33%씩)로 찍으면 1.099점</b>이 나옵니다. "
        f"두 모델을 섞은 앙상블({f4(ens_ll)})이 각 모델 단독({f4(dc_ll)}·{f4(lg_ll)})보다 오차가 작고, "
        f"베팅 시장 배당({f4(mk_ll)})보다는 아직 오차가 큽니다.</div>"
        "<table class=\"bt\">"
        "<tr><th>모델 / 비교 대상</th><th>예측 오차 ↓<br>(낮을수록 정확)</th><th>실제 적중률 ↑</th></tr>"
        f"<tr><td>Dixon-Coles(득점 통계) 단독</td><td>{f4(dc_ll)}</td><td>{p1(dc_acc)}</td></tr>"
        f"<tr><td>LightGBM(AI 지표) 단독</td><td>{f4(lg_ll)}</td><td>{p1(lg_acc)}</td></tr>"
        f"<tr class=\"ours\"><td>우리 최종 앙상블 ({n_txt}경기 실전형 테스트)</td><td>{f4(ens_ll)}</td><td>{p1(ens_acc)}</td></tr>"
        f"<tr><td>시장 배당(마감, 베팅 업체) — 비교 기준</td><td>{f4(mk_ll)}</td><td>{p1(mk_acc)}</td></tr>"
        "<tr class=\"ref\"><td>참고 · 동전 던지기처럼 33%씩 찍기</td><td>1.0986</td><td>—</td></tr>"
        "</table>"
        "<div class=\"scale\">"
        "<div class=\"sc-h\">Log-loss 눈금 — 이 숫자가 어느 정도인지</div>"
        "<ul>"
        "<li class=\"worst\"><span class=\"v\">1.10</span>아무렇게나 찍기(승·무·패 33%씩) — <em>꼴찌 기준</em></li>"
        f"<li class=\"ours\"><span class=\"v\">{ours_v}</span><b>우리 앙상블</b>({f4(ens_ll)} · 적중률 {p1(ens_acc)}) — <em>단독 모델보다 개선</em></li>"
        f"<li class=\"best\"><span class=\"v\">{mkt_v}</span><b>베팅 시장 마감 배당</b>({f4(mk_ll)} · 적중률 {p1(mk_acc)}) — <em>현실 축구에서 사실상 최고치</em></li>"
        "<li class=\"perfect\"><span class=\"v\">0.00</span>100% 전부 맞힘 — <em>이론상 완벽, 실제로는 불가능</em></li>"
        "</ul>"
        f"<div class=\"sc-note\">1.10이 꼴찌 기준이고 {mkt_v}가 현실 최고치입니다. 우리 앙상블은 <b>{ours_v}</b>입니다. "
        f"{meta['name']}는 2025-26 이전 공개 xG 가 없어 2026-27 실제 xG 로 맞춘 슈팅 기반 추정식"
        "(0.22×유효슈팅 + 0.07×그 외 슈팅)을 쓰며, LightGBM 에 유효슈팅·코너 최근 5경기 4개 지표를 더했습니다.</div>"
        "</div>"
    )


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
    """EPL 페이로드 저장(latest.json + index.html)."""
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
    log(f"[출력] {C.LATEST_JSON}")


def _write_league(league: str, payload: dict) -> None:
    """라리가·세리에 A 페이로드 저장(latest_esp1.json 등). index.html 은 main() 에서 한 번에."""
    meta = C.LEAGUES[league]
    path = os.path.join(C.DATA, meta["latest"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        try:
            prev = _load_prev(league)
            if prev is not None and _comparable(prev) == _comparable(payload):
                log(f"[출력:{league}] 내용 변화 없음 — 기존 페이로드 유지")
                return
        except (OSError, ValueError):
            pass
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    log(f"[출력:{league}] {path}")


if __name__ == "__main__":
    sys.exit(main())
