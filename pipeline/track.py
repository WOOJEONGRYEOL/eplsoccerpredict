"""예측 아카이브(킥오프 전 스냅샷 고정) + 종료 경기 채점 → 누적 적중도.

두 파일을 쓴다.

- `data/predictions_archive.json` — 경기(`fixture_id`)별 **킥오프 전 예측**.
  실행할 때마다 최신 예측으로 갱신되지만, 킥오프 시각이 지나면 그 시점의 스냅샷이
  `locked` 로 굳어 이후 재학습·보정에도 바뀌지 않는다. `injury`(부상만 반영) 단계와
  `lineup`(선발 XI 공개 후) 단계의 확률을 따로 남겨 두 단계 모두 사후에 보존된다.
- `data/predictions_results.json` — 끝난 경기의 실제 스코어와 채점 결과
  (승/무/패 적중, log-loss, Brier, 예상 스코어 일치, 시장 배당 대비).

대시보드의 `누적 적중도` 섹션은 이 두 파일에서 계산한 요약(`summarize`)을 그대로 쓴다.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timedelta, timezone

from . import config as C

ARCHIVE = os.path.join(C.DATA, "predictions_archive.json")
RESULTS = os.path.join(C.DATA, "predictions_results.json")

KST = timezone(timedelta(hours=9))
OUTCOMES = ("h", "d", "a")
OUTCOME_KO = {"h": "홈승", "d": "무", "a": "원정승"}

# 킥오프 후 이만큼 지나야 채점한다(전·후반 진행 중인 스코어로 채점하지 않기 위해).
GRACE = timedelta(hours=3)
# 확률 비교 허용 오차 — 이 안의 차이는 '같은 예측'으로 보고 파일을 다시 쓰지 않는다.
TOL = 5e-5

# 과거 out-of-sample 백테스트 참고치(실시간 누적과 섞지 않고 기준선으로만 표시).
BACKTEST = {
    "label": "2,040경기 실전형 테스트(그 경기 전에 예측)",
    "n": 2040,
    "log_loss": 0.9836,
    "accuracy": 0.537,
    "market_log_loss": 0.9616,
}

VERSION = 1


# ---------------------------------------------------------------- 공통
def _kst(now: datetime) -> str:
    return now.astimezone(KST).strftime("%Y-%m-%d %H:%M")


def _parse_utc(value) -> datetime | None:
    if not value:
        return None
    try:
        s = str(value).replace("Z", "+00:00")
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _prob(d) -> dict | None:
    if not d:
        return None
    try:
        return {k: round(float(d[k]), 4) for k in OUTCOMES}
    except (KeyError, TypeError, ValueError):
        return None


def _same_prob(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    try:
        return all(abs(float(a[k]) - float(b[k])) <= TOL for k in OUTCOMES)
    except (KeyError, TypeError, ValueError):
        return False


def _dirty_log(msg: str, log=None) -> None:
    if log:
        log(msg)


# ---------------------------------------------------------------- 파일
def _read_raw(path: str) -> dict | None:
    """파일 원본(리그별 묶음 포함)을 그대로 읽는다. 없거나 깨지면 None."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def load_archive(league: str = "eng.1") -> dict:
    """리그 하나의 아카이브를 읽는다. 깨져 있으면 `.bak` 으로 옮겨 두고 새로 시작한다.

    파일은 `{"version": 2, "leagues": {"eng.1": {"fixtures": {...}}, ...}}` 모양이다.
    예전(v1) 파일은 EPL(`eng.1`) 기록으로 그대로 옮겨 읽는다.
    """
    data = _load(ARCHIVE, {"version": VERSION, "fixtures": {}}, "fixtures")
    if isinstance(data.get("leagues"), dict):
        sub = data["leagues"].get(league)
        if not isinstance(sub, dict) or not isinstance(sub.get("fixtures"), dict):
            sub = {"fixtures": {}}
            data["leagues"][league] = sub
        return sub
    if league == "eng.1":
        return data
    return {"version": VERSION, "fixtures": {}}


def load_results(league: str = "eng.1") -> list[dict]:
    data = _load(RESULTS, {"version": VERSION, "results": []}, "results")
    if isinstance(data.get("leagues"), dict):
        sub = data["leagues"].get(league) or {}
        rows = sub.get("results") if isinstance(sub, dict) else None
    elif league == "eng.1":
        rows = data.get("results")
    else:
        rows = None
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _load(path: str, empty: dict, key: str) -> dict:
    if not os.path.exists(path):
        return empty
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("unexpected schema")
        # v2 는 리그별 묶음({"leagues": {...}})을 쓴다 — 예전 키(key)가 없어도 정상이다.
        if not isinstance(data.get(key), (dict, list)) and not isinstance(data.get("leagues"), dict):
            raise ValueError("unexpected schema")
        return data
    except (OSError, ValueError) as e:
        try:
            os.replace(path, path + ".bak")
        except OSError:
            pass
        print(f"[경고] {os.path.basename(path)} 읽기 실패({e}) — 새로 시작", flush=True)
        return empty


def save_archive(archive: dict, now: datetime | None = None, league: str = "eng.1") -> None:
    """리그 하나의 아카이브를 리그별 묶음(v2)에 저장한다. 다른 리그 기록은 보존한다."""
    archive["version"] = VERSION
    archive["updated_kst"] = _kst(now or datetime.now(timezone.utc))
    raw = _read_raw(ARCHIVE) or {}
    leagues = raw.get("leagues") if isinstance(raw.get("leagues"), dict) else None
    if leagues is None:
        # v1(EPL 단일) -> v2: 기존 EPL 기록을 eng.1 아래로 그대로 옮긴다.
        leagues = {"eng.1": {"fixtures": raw.get("fixtures") if isinstance(raw.get("fixtures"), dict) else {}}}
    leagues[league] = {"fixtures": archive.get("fixtures") or {}}
    _dump(ARCHIVE, {"version": 2, "updated_kst": _kst(now or datetime.now(timezone.utc)),
                    "leagues": leagues})


def save_results(results: list[dict], now: datetime | None = None, league: str = "eng.1") -> None:
    raw = _read_raw(RESULTS) or {}
    leagues = raw.get("leagues") if isinstance(raw.get("leagues"), dict) else None
    if leagues is None:
        leagues = {"eng.1": {"results": raw.get("results") if isinstance(raw.get("results"), list) else []}}
    leagues[league] = {"results": results}
    _dump(RESULTS, {"version": 2, "updated_kst": _kst(now or datetime.now(timezone.utc)),
                    "leagues": leagues})


def _dump(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ---------------------------------------------------------------- 스냅샷
def _snapshot(match: dict, now: datetime) -> dict:
    sc = match.get("scores") or []
    lam = match.get("lambda") or {}
    return {
        "state": match.get("state") or "injury",
        "at_kst": _kst(now),
        "p_ensemble": _prob(match.get("p")),
        "p_dc": _prob(match.get("p_dc")),
        "p_lgbm": _prob(match.get("p_lgbm")),
        "p_market": _prob(match.get("market")),
        "lambda_home": round(float(lam["h"]), 3) if lam.get("h") is not None else None,
        "lambda_away": round(float(lam["a"]), 3) if lam.get("a") is not None else None,
        "predicted_score": sc[0]["s"] if sc and sc[0].get("s") else None,
    }


_FIELDS = ("state", "p_ensemble", "p_dc", "p_lgbm", "p_market",
           "lambda_home", "lambda_away", "predicted_score")


def _same_snapshot(old: dict, new: dict) -> bool:
    if not old:
        return False
    if old.get("predicted_score") != new.get("predicted_score"):
        return False
    if old.get("state") != new.get("state"):
        return False
    for f in ("lambda_home", "lambda_away"):
        a, b = old.get(f), new.get(f)
        if (a is None) != (b is None):
            return False
        if a is not None and abs(float(a) - float(b)) > 1e-3:
            return False
    for f in ("p_ensemble", "p_dc", "p_lgbm", "p_market"):
        if not _same_prob(old.get(f), new.get(f)):
            return False
    return True


# ---------------------------------------------------------------- 아카이브 갱신
def update_archive(archive: dict, matches: list[dict], season: str, gw_id,
                   now: datetime, log=None) -> bool:
    """킥오프 전 경기의 예측을 아카이브에 기록하고, 킥오프가 지난 항목을 잠근다.

    반환값은 '내용이 바뀌었는지'(파일을 다시 쓸지) 여부.
    """
    fixtures: dict = archive.setdefault("fixtures", {})
    dirty = False
    skipped: list[int] = []

    for m in matches:
        fid = str(m.get("id"))
        ko = _parse_utc(m.get("kickoff_utc"))
        snap = _snapshot(m, now)
        if snap["p_ensemble"] is None:
            continue

        if ko is not None and now >= ko:
            # 이미 시작된 경기의 예측은 새로 만들지 않는다(사후 예측은 기록 가치가 없다).
            if fid not in fixtures:
                skipped.append(m.get("id"))
            continue

        e = fixtures.get(fid)
        if e is None:
            e = {
                "fixture_id": m.get("id"),
                "season": season,
                "gameweek": gw_id,
                "gw_label": m.get("gw") or "",
                "kickoff_utc": m.get("kickoff_utc"),
                "kickoff_kst": m.get("kst") or "",
                "home_team": m.get("home"),
                "away_team": m.get("away"),
                "first_seen_kst": _kst(now),
                "updated_kst": _kst(now),
                "locked": False,
                "locked_at_kst": None,
                "stages": {},
                **{f: snap[f] for f in _FIELDS},
            }
            e["stages"][snap["state"]] = dict(snap)
            fixtures[fid] = e
            dirty = True
            continue

        if e.get("locked"):
            continue
        # 선발 XI 단계가 한 번이라도 기록되면 부상 단계로 되돌리지 않는다
        # (ESPN 응답이 일시적으로 비었을 때 최종 예측을 잃지 않도록).
        if e.get("state") == "lineup" and snap["state"] == "injury":
            continue
        if _same_snapshot({f: e.get(f) for f in _FIELDS}, snap):
            continue
        e.update({f: snap[f] for f in _FIELDS})
        e["updated_kst"] = _kst(now)
        e["stages"][snap["state"]] = dict(snap)
        dirty = True

    # 예정 목록에서 빠졌지만 아직 잠기지 않은 항목(경기가 시작됨)을 잠근다.
    for fid, e in fixtures.items():
        if e.get("locked"):
            continue
        ko = _parse_utc(e.get("kickoff_utc"))
        if ko is not None and now >= ko:
            e["locked"] = True
            e["locked_at_kst"] = e.get("updated_kst") or _kst(now)
            dirty = True

    if skipped:
        _dirty_log(f"[아카이브] 이미 시작된 경기 {len(skipped)}건은 기록하지 않음", log)
    if dirty:
        n_locked = sum(1 for e in fixtures.values() if e.get("locked"))
        _dirty_log(f"[아카이브] {len(fixtures)}경기 기록 · 잠금 {n_locked}경기", log)
    return dirty


# ---------------------------------------------------------------- 실제 결과
def fpl_results(fpl_fixtures: list[dict], now: datetime) -> dict[int, tuple[int, int]]:
    """FPL 일정에서 채점 가능한 (홈골, 원정골). 종료 표시가 늦어도 킥오프 3시간 뒤부터 인정."""
    out: dict[int, tuple[int, int]] = {}
    for f in fpl_fixtures or []:
        try:
            fid = int(f["id"])
        except (KeyError, TypeError, ValueError):
            continue
        hg, ag = f.get("team_h_score"), f.get("team_a_score")
        if hg is None or ag is None:
            continue
        ko = _parse_utc(f.get("kickoff_time"))
        if ko is None:
            continue
        if not (f.get("finished") or now - ko >= GRACE):
            continue
        out[fid] = (int(hg), int(ag))
    return out


def _hist_result(hist, e: dict) -> tuple[int, int] | None:
    """FPL 에 결과가 없을 때 Football-Data 이력으로 대체 매칭(킥오프 ±1일, 같은 홈/원정)."""
    if hist is None or not hasattr(hist, "columns") or not len(hist):
        return None
    try:
        sub = hist[(hist["home"] == e.get("home_team")) & (hist["away"] == e.get("away_team"))]
        if not len(sub):
            return None
        ko = _parse_utc(e.get("kickoff_utc"))
        if ko is not None:
            delta = (sub["kickoff"] - ko.replace(tzinfo=None)).abs()
            idx = delta.idxmin()
            if delta.loc[idx] > timedelta(days=1):
                return None
        else:
            idx = sub.index[-1]
        r = sub.loc[idx]
        if r["fthg"] != r["fthg"] or r["ftag"] != r["ftag"]:   # NaN
            return None
        return int(r["fthg"]), int(r["ftag"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _score(e: dict, goals: tuple[int, int]) -> dict | None:
    p = e.get("p_ensemble")
    if not p:
        return None
    hg, ag = goals
    actual = "h" if hg > ag else ("d" if hg == ag else "a")
    pick = max(OUTCOMES, key=lambda k: p[k])
    log_loss = -math.log(max(float(p[actual]), 1e-6))
    brier = sum((float(p[k]) - (1.0 if k == actual else 0.0)) ** 2 for k in OUTCOMES)
    row = {
        "fixture_id": e.get("fixture_id"),
        "season": e.get("season"),
        "gameweek": e.get("gameweek"),
        "gw_label": e.get("gw_label") or "",
        "kickoff_utc": e.get("kickoff_utc"),
        "kickoff_kst": e.get("kickoff_kst") or "",
        "home_team": e.get("home_team"),
        "away_team": e.get("away_team"),
        "state": e.get("state"),
        "locked_at_kst": e.get("locked_at_kst"),
        "p": {k: round(float(p[k]), 4) for k in OUTCOMES},
        "predicted_score": e.get("predicted_score"),
        "home_goals": hg, "away_goals": ag,
        "actual": actual, "actual_ko": OUTCOME_KO[actual],
        "pick": pick, "pick_ko": OUTCOME_KO[pick],
        "hit": pick == actual,
        "log_loss": round(log_loss, 4),
        "brier": round(brier, 4),
        "score_exact": e.get("predicted_score") == f"{hg}-{ag}",
    }
    mkt = e.get("p_market")
    if mkt:
        m_pick = max(OUTCOMES, key=lambda k: mkt[k])
        row.update({
            "market": {k: round(float(mkt[k]), 4) for k in OUTCOMES},
            "market_pick": m_pick,
            "market_hit": m_pick == actual,
            "market_log_loss": round(-math.log(max(float(mkt[actual]), 1e-6)), 4),
        })
    return row


def grade(archive: dict, results: list[dict], fpl_fixtures: list[dict], hist,
          now: datetime) -> tuple[list[dict], bool]:
    """잠긴 예측에 실제 결과를 붙여 채점한다. 반환값은 (결과 목록, 바뀌었는지)."""
    actual = fpl_results(fpl_fixtures, now)
    by_id = {str(r.get("fixture_id")): r for r in results}
    changed = False
    for fid, e in (archive.get("fixtures") or {}).items():
        if not e.get("locked"):
            continue
        ko = _parse_utc(e.get("kickoff_utc"))
        if ko is None or now < ko:
            continue
        goals = actual.get(int(fid)) if str(fid).isdigit() else None
        if goals is None:
            # FPL 에서 아직 종료로 확인되지 않았으면 유예 시간 뒤 이력으로 대조한다.
            if now - ko < GRACE:
                continue
            goals = _hist_result(hist, e)
        if goals is None:
            continue
        row = _score(e, goals)
        if row is None:
            continue
        if by_id.get(fid) != row:
            by_id[fid] = row
            changed = True
    rows = sorted(by_id.values(), key=lambda r: str(r.get("kickoff_utc") or ""), reverse=True)
    return rows, changed


# ---------------------------------------------------------------- 요약(페이로드)
def summarize(archive: dict, results: list[dict], now: datetime | None = None,
              backtest: dict | None = None) -> dict:
    """대시보드 '누적 적중도' 섹션용 요약. 채점 0건이어도 깨지지 않는다."""
    rows = [r for r in (results or []) if isinstance(r, dict)]
    n = len(rows)

    live = {"evaluated": n, "hits": None, "accuracy": None,
            "log_loss": None, "brier": None, "score_exact": None}
    if n:
        hits = sum(1 for r in rows if r.get("hit"))
        live.update({
            "hits": hits,
            "accuracy": round(hits / n, 4),
            "log_loss": round(sum(float(r.get("log_loss") or 0) for r in rows) / n, 4),
            "brier": round(sum(float(r.get("brier") or 0) for r in rows) / n, 4),
            "score_exact": sum(1 for r in rows if r.get("score_exact")),
        })

    by_outcome = {}
    for k in OUTCOMES:
        picks = [r for r in rows if r.get("pick") == k]
        hits = sum(1 for r in picks if r.get("hit"))
        by_outcome[k] = {"label": OUTCOME_KO[k], "picks": len(picks), "hits": hits,
                         "accuracy": round(hits / len(picks), 4) if picks else None}

    mrows = [r for r in rows if r.get("market_pick")]
    market = {"evaluated": len(mrows), "hits": None, "accuracy": None, "log_loss": None,
              "model_log_loss": None}
    if mrows:
        mh = sum(1 for r in mrows if r.get("market_hit"))
        market.update({
            "hits": mh,
            "accuracy": round(mh / len(mrows), 4),
            "log_loss": round(sum(float(r.get("market_log_loss") or 0) for r in mrows) / len(mrows), 4),
            "model_log_loss": round(sum(float(r.get("log_loss") or 0) for r in mrows) / len(mrows), 4),
        })

    fixtures = (archive or {}).get("fixtures") or {}
    rounds: dict[int, dict] = {}
    locked_pending = 0
    for e in fixtures.values():
        if e.get("locked"):
            locked_pending += 1
            continue
        gw = e.get("gameweek")
        slot = rounds.setdefault(int(gw) if isinstance(gw, int) else 0,
                                 {"label": e.get("gw_label") or "다음 라운드", "count": 0})
        slot["count"] += 1
    pending_rounds = [rounds[k] for k in sorted(rounds)]

    parts = []
    for r in pending_rounds:
        parts.append(f"{r['label']} {r['count']}경기 예측 기록 중")
    if locked_pending:
        parts.append(f"{locked_pending}경기 결과 반영 대기")
    pending_label = " · ".join(parts)

    hint = ""
    if n == 0:
        hint = ("라운드가 끝나면 자동으로 채점이 시작됩니다. "
                "지금은 킥오프 전 예측을 기록만 하고 있습니다." if pending_rounds
                else "아직 기록된 예측이 없습니다. 다음 라운드 일정이 잡히면 자동으로 쌓입니다.")

    return {
        "live": live,
        "by_outcome": by_outcome,
        "market": market,
        "pending": {
            "unlocked": sum(r["count"] for r in pending_rounds),
            "locked_pending": locked_pending,
            "rounds": pending_rounds,
            "label": pending_label,
        },
        "hint": hint,
        "backtest": backtest or BACKTEST,
        "counts": {"archived": len(fixtures)},
        "results": rows,
    }


# ---------------------------------------------------------------- 한 번에
def run(matches: list[dict], fpl_fixtures: list[dict], hist, season: str, gw_id,
        now: datetime, log=None, league: str = "eng.1", backtest: dict | None = None) -> dict:
    """아카이브 갱신 → 채점 → 파일 저장 → 대시보드용 요약(리그별)."""
    archive = load_archive(league)
    dirty_a = update_archive(archive, matches, season, gw_id, now, log=log)
    results = load_results(league)
    results, dirty_r = grade(archive, results, fpl_fixtures, hist, now)
    if dirty_a:
        save_archive(archive, now, league=league)
    if dirty_r:
        save_results(results, now, league=league)
        n = len(results)
        hits = sum(1 for r in results if r.get("hit"))
        _dirty_log(f"[누적:{league}] 채점 {n}경기 · 적중 {hits} ({hits / n * 100:.1f}%)"
                   if n else f"[누적:{league}] 채점 0경기", log)
    return summarize(archive, results, now, backtest=backtest)
