"""네이버 블로그용 '유럽 4대 축구 리그 승부예측' 카드뉴스(PNG) + 본문 생성기.

`data/latest*.json`(리그별 대시보드 데이터)을 읽어
  1) 1080×1350 세로형 카드뉴스 PNG 세트 (표지 + 핵심 경기 + 안내)
  2) 네이버 블로그 스마트에디터에 붙여넣을 본문(post.txt · post.html)
를 한 번에 만든다. 대시보드 발행(publish.sh)과는 독립적으로 동작하며 데이터를 쓰기만 한다.

    python3 -m pipeline.make_blog_cards                       # 기본 출력: <workspace>/downloads/blog_cards_sample
    python3 -m pipeline.make_blog_cards --out /path/to/out
    python3 -m pipeline.make_blog_cards --cards-only           # PNG 만
    python3 -m pipeline.make_blog_cards --posts-only           # 본문만

카드 선정 규칙(자동):
  · 리그별 1경기 — 남은 경기 중 두 팀 Elo 합이 가장 높은 경기('리그 빅매치')
  · 와일드카드 1경기 — 위 4경기를 빼고 모델-시장 배당 격차(|%p|)가 가장 큰 경기
  · 카드는 킥오프 시각 순으로 싣는다. 필요하면 --fixture 로 직접 지정할 수 있다.

렌더링: 이 환경에는 Chromium/Playwright 가 없어 Pillow + Pretendard 가변 폰트(pipeline/fonts)로
직접 HTML 템플릿 없이 그린다. 색 토큰은 대시보드(--home #2f6df6 · --draw #9aa4b8 · --away #f4772e)과
같은 값을 쓴다.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

# ------------------------------------------------------------------ 경로
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
DATA_DIR = os.path.join(BASE, "data")
FONT_PATH = os.path.join(HERE, "fonts", "PretendardVariable.ttf")
FONT_FALLBACK = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
DEFAULT_OUT = os.path.join(os.path.dirname(BASE), "downloads", "blog_cards_sample")

DASHBOARD_URL = "https://woojeongryeol.github.io/eplsoccerpredict/"
DASHBOARD_HOST = "woojeongryeol.github.io/eplsoccerpredict"
REPO_URL = "https://github.com/WOOJEONGRYEOL/eplsoccerpredict"
KST = timezone(timedelta(hours=9))

# 리그별 최신 데이터 파일 (LEAGUE_ORDER 와 같은 순서)
LEAGUE_FILES = [
    ("eng.1", "latest.json"),
    ("esp.1", "latest_esp1.json"),
    ("ita.1", "latest_ita1.json"),
    ("ger.1", "latest_ger1.json"),
]

# 한글 팀명 (pipeline/config.py 와 같은 표 — 순환 import 를 피하려고 여기에도 둔다)
TEAM_KO = {
    "Arsenal": "아스널", "Aston Villa": "아스톤 빌라", "Bournemouth": "본머스",
    "Brentford": "브렌트퍼드", "Brighton": "브라이턴", "Chelsea": "첼시",
    "Coventry": "코번트리", "Crystal Palace": "크리스털 팰리스", "Everton": "에버턴",
    "Fulham": "풀럼", "Hull": "헐 시티", "Ipswich": "입스위치", "Leeds": "리즈",
    "Liverpool": "리버풀", "Man City": "맨체스터 시티", "Man United": "맨체스터 유나이티드",
    "Newcastle": "뉴캐슬", "Nott'm Forest": "노팅엄 포리스트", "Tottenham": "토트넘",
    "Sunderland": "선덜랜드", "Wolves": "울버햄턴", "West Ham": "웨스트햄",
    "Burnley": "번리", "Leicester": "레스터", "Southampton": "사우샘프턴",
    "Sheffield United": "셰필드 유나이티드", "Norwich": "노리치", "Watford": "왓퍼드",
    "Luton": "루턴", "West Brom": "웨스트 브롬",
    "Alaves": "알라베스", "Ath Bilbao": "아틀레틱 빌바오", "Ath Madrid": "아틀레티코 마드리드",
    "Barcelona": "바르셀로나", "Betis": "레알 베티스", "Celta": "셀타 비고",
    "Elche": "엘체", "Espanol": "에스파뇰", "Getafe": "헤타페",
    "La Coruna": "데포르티보 라코루냐", "Levante": "레반테", "Malaga": "말라가",
    "Osasuna": "오사수나", "Real Madrid": "레알 마드리드", "Santander": "라싱 산탄데르",
    "Sevilla": "세비야", "Sociedad": "레알 소시에다드", "Valencia": "발렌시아",
    "Vallecano": "라요 바예카노", "Villarreal": "비야레알",
    "Atalanta": "아탈란타", "Bologna": "볼로냐", "Cagliari": "칼리아리", "Como": "코모",
    "Fiorentina": "피오렌티나", "Frosinone": "프로시노네", "Genoa": "제노아",
    "Inter": "인터 밀란", "Juventus": "유벤투스", "Lazio": "라치오", "Lecce": "레체",
    "Milan": "AC 밀란", "Monza": "몬차", "Napoli": "나폴리", "Parma": "파르마",
    "Roma": "AS 로마", "Sassuolo": "사수올로", "Torino": "토리노", "Udinese": "우디네세",
    "Venezia": "베네치아",
    "Augsburg": "아우크스부르크", "Bayern Munich": "바이에른 뮌헨", "Bielefeld": "아르미니아 빌레펠트",
    "Bochum": "보훔", "Darmstadt": "다름슈타트", "Dortmund": "도르트문트",
    "Ein Frankfurt": "아인트라흐트 프랑크푸르트", "Elversberg": "엘베르스베르크", "FC Koln": "FC 쾰른",
    "Freiburg": "프라이부르크", "Greuther Furth": "그로이터 퓌르트", "Hamburg": "함부르크",
    "Heidenheim": "하이덴하임", "Hertha": "헤르타 베를린", "Hoffenheim": "호펜하임",
    "Holstein Kiel": "홀슈타인 킬", "Leverkusen": "레버쿠젠", "M'gladbach": "묀헨글라트바흐",
    "Mainz": "마인츠", "Paderborn": "파더보른", "RB Leipzig": "RB 라이프치히",
    "Schalke 04": "샬케 04", "St Pauli": "장크트 파울리", "Stuttgart": "슈투트가르트",
    "Union Berlin": "우니온 베를린", "Werder Bremen": "베르더 브레멘", "Wolfsburg": "볼프스부르크",
}

OUTCOME_KO = {"h": "홈승", "d": "무승부", "a": "원정승"}
SIDES = ("h", "d", "a")

# ------------------------------------------------------------------ 색 (대시보드 토큰과 동일)
BG = (244, 246, 251)      # --bg  #f4f6fb
CARD = (255, 255, 255)
INK = (17, 24, 39)        # --ink #111827
INK2 = (75, 85, 99)       # --ink2 #4b5563
INK3 = (139, 147, 165)    # --ink3 #8b93a5
LINE = (229, 232, 240)    # --line #e5e8f0
CHIP = (238, 242, 255)    # --chip #eef2ff
HOME = (47, 109, 246)     # --home #2f6df6
DRAW = (154, 164, 184)    # --draw #9aa4b8
AWAY = (244, 119, 46)     # --away #f4772e
DRAW_TXT = (107, 117, 137)  # 무승부 수치용(회색 계열, 본문 가독성)
ACCENT = (31, 111, 235)   # --accent #1f6feb
OK = (18, 160, 90)        # --ok  #12a05a
WARN = (217, 119, 6)      # --warn #d97706
# 어두운 배경 위에서 쓰는 밝은 변형
HOME_ON = (126, 166, 255)
DRAW_ON = (198, 206, 221)
AWAY_ON = (255, 160, 108)
HERO_TOP = (13, 21, 37)
HERO_BOT = (23, 35, 60)

W, H = 1080, 1350
M = 64                 # 좌우 여백
CW = W - 2 * M         # 952
FOOTER_Y = 1262        # 푸터 구분선
CONTENT_LIMIT = 1252   # 본문이 넘지 않아야 하는 마지막 y


def lighten(c, f):
    """색을 흰색 쪽으로 섞는다. f=1 원래 색, f=0 흰색."""
    return tuple(int(round(255 - (255 - v) * f)) for v in c[:3])


def mix(a, b, f):
    """a 에서 b 로 f(0..1) 만큼 섞는다."""
    return tuple(int(round(a[i] + (b[i] - a[i]) * f)) for i in range(3))


# ------------------------------------------------------------------ 글꼴·텍스트 도우미
@lru_cache(maxsize=None)
def font(size: int, weight: str = "Regular") -> ImageFont.FreeTypeFont:
    if os.path.exists(FONT_PATH):
        f = ImageFont.truetype(FONT_PATH, int(size))
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
        return f
    return ImageFont.truetype(FONT_FALLBACK, int(size))


def put(d, x, y, s, size=24, weight="Regular", fill=INK, anchor="la"):
    d.text((x, y), s, font=font(size, weight), fill=fill, anchor=anchor)


def put_w(d, x, y, s, size=24, weight="Regular", fill=INK, anchor="la"):
    f = font(size, weight)
    d.text((x, y), s, font=f, fill=fill, anchor=anchor)
    return f.getlength(s)


def fit_size(texts, max_w, weight="Bold", max_size=60, min_size=24):
    """texts 를 모두 max_w 안에 넣는 가장 큰 공통 글자 크기."""
    for s in range(max_size, min_size - 1, -1):
        f = font(s, weight)
        if all(f.getlength(t) <= max_w for t in texts):
            return s
    return min_size


def wrap_text(s, f, max_w):
    """공백 단위 줄바꿈(낱말이 너무 길면 글자 단위로 자른다)."""
    lines, cur = [], ""
    for tok in s.split(" "):
        cand = tok if not cur else cur + " " + tok
        if f.getlength(cand) <= max_w:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        if f.getlength(tok) <= max_w:
            cur = tok
        else:
            part = ""
            for ch in tok:
                if f.getlength(part + ch) <= max_w:
                    part += ch
                else:
                    lines.append(part)
                    part = ch
            cur = part
    if cur:
        lines.append(cur)
    return lines or [""]


def ellipsize(s, f, max_w):
    if f.getlength(s) <= max_w:
        return s
    t = s
    while t and f.getlength(t + "…") > max_w:
        t = t[:-1]
    return (t.rstrip() + "…") if t else ""


def rich_layout(parts, max_w):
    """[ (text, size, weight, color), ... ] 를 max_w 폭으로 흐르게 배치한 줄 목록.

    줄바꿈은 공백(ASCII space)에서만 일어난다. 낱말 안의 공백을 줄바꿈 없이 묶고 싶으면
    줄바꿈 금지 공백(NBSP, '\u00a0')을 쓴다.
    """
    lines, cur, cur_w = [], [], 0.0
    for text, size, weight, color in parts:
        f = font(size, weight)
        for mt in re.finditer(r"( *)([^ ]+)", text):
            sp, word = mt.group(1), mt.group(2)
            w = f.getlength(word)
            sp_w = f.getlength(sp)
            if cur and cur_w + sp_w + w > max_w:
                lines.append(cur)
                cur, cur_w = [], 0.0
                sp, sp_w = "", 0.0
            if w > max_w:  # 낱말 하나가 한 줄보다 길면 글자 단위로 자른다
                chunk = ""
                for ch in word:
                    if f.getlength(chunk + ch) <= max_w:
                        chunk += ch
                    else:
                        cur.append((chunk, size, weight, color))
                        lines.append(cur)
                        cur, cur_w, chunk = [], 0.0, ch
                word = chunk
                w = f.getlength(word)
            tok = sp + word
            if cur and cur[-1][1] == size and cur[-1][2] == weight and cur[-1][3] == color:
                cur[-1] = (cur[-1][0] + tok, size, weight, color)
            else:
                cur.append((tok, size, weight, color))
            cur_w += sp_w + w
    if cur:
        lines.append(cur)
    return lines


def draw_rich_lines(d, x, y, lines, line_h, anchor_x=None):
    """rich_layout 결과를 그린다. anchor_x 가 있으면 각 줄을 그 x 기준 오른쪽 정렬."""
    for i, line in enumerate(lines):
        yy = y + i * line_h
        # 줄 끝 세그먼트의 꼬리 공백만 다듬고, 세그먼트 사이 공백은 그대로 그린다
        texts = [t if j < len(line) - 1 else t.rstrip() for j, (t, _, _, _) in enumerate(line)]
        widths = [font(sz, wt).getlength(t) for (_, sz, wt, _), t in zip(line, texts)]
        if anchor_x is None:
            cx = x
            for (_, sz, wt, col), t, w in zip(line, texts, widths):
                put(d, cx, yy, t, sz, wt, col)
                cx += w
        else:
            cx = anchor_x - sum(widths)
            for (_, sz, wt, col), t, w in zip(line, texts, widths):
                put(d, cx, yy, t, sz, wt, col)
                cx += w
    return y + len(lines) * line_h


# ------------------------------------------------------------------ 그리기 도우미
def dot(d, cx, cy, r, color):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)


def panel(d, x0, y0, x1, y1, radius=24, fill=CARD, outline=LINE, width=2):
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=outline, width=width)


def stacked_bar(d, x, y, w, h, parts, gap=6, radius=12):
    """승·무·패 비율 누적 막대. parts=[(값, 색), ...]"""
    total = sum(v for v, _ in parts) or 1
    avail = w - gap * (len(parts) - 1)
    widths = [max(2, int(round(avail * v / total))) for v, _ in parts]
    diff = avail - sum(widths)
    if diff:
        k = widths.index(max(widths))
        widths[k] += diff
    cx = x
    for (v, col), sw in zip(parts, widths):
        r = max(1, min(radius, h // 2, sw // 2))
        d.rounded_rectangle([cx, y, cx + sw, y + h], radius=r, fill=col)
        cx += sw + gap
    return widths


def ribbon(img, d, parts, h=12):
    """카드 맨 위 얇은 3색 띠(승·무·패 비율)."""
    stacked_bar(d, 0, 0, W, h, parts, gap=0, radius=0)


def brand_mark(img, d, x, y, size=34, on_dark=False):
    bg = (255, 255, 255) if on_dark else INK
    d.rounded_rectangle([x, y, x + size, y + size], radius=int(size * 0.3), fill=bg)
    bw = size * 0.15
    gap = size * 0.09
    base = y + size * 0.78
    hs = (size * 0.26, size * 0.42, size * 0.33)
    cols = (HOME, DRAW, AWAY)
    bx = x + size * 0.2
    for hgt, col in zip(hs, cols):
        d.rounded_rectangle([bx, base - hgt, bx + bw, base], radius=bw / 2, fill=col)
        bx += bw + gap


def draw_header(img, d, right_text, on_dark=False):
    ink = (255, 255, 255) if on_dark else INK
    sub = (150, 166, 196) if on_dark else INK3
    brand_mark(img, d, M, 42, 34, on_dark=on_dark)
    put(d, M + 46, 47, "유럽 4대 축구 리그 승부예측", 24, "SemiBold", ink)
    put(d, W - M, 50, right_text, 22, "SemiBold", sub, anchor="ra")
    if not on_dark:
        d.line([(M, 100), (W - M, 100)], fill=LINE, width=2)


def draw_footer(d, page, total, left_parts):
    d.line([(M, FOOTER_Y), (W - M, FOOTER_Y)], fill=LINE, width=2)
    x = M
    for s, wt, col in left_parts:
        x += put_w(d, x, 1278, s, 20, wt, col)
    put(d, W - M, 1276, f"{page:02d} / {total:02d}", 22, "Bold", INK2, anchor="ra")


# ------------------------------------------------------------------ 데이터 도우미
def load_leagues(data_dir=DATA_DIR):
    out = []
    for code, fname in LEAGUE_FILES:
        p = os.path.join(data_dir, fname)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fp:
            d = json.load(fp)
        d.setdefault("_code", code)
        out.append(d)
    return out


def team_ko(league, name):
    t = (league.get("teams") or {}).get(name) or {}
    return t.get("ko") or TEAM_KO.get(name) or name


def round_ko(d):
    gw = d.get("gameweek") or {}
    name = (gw.get("name") or "").strip()
    m = re.match(r"Gameweek\s+(\d+)", name, re.I)
    if m:
        return f"{m.group(1)}라운드"
    if name:
        return name
    return f"{gw.get('id')}라운드" if gw.get("id") is not None else ""


def pct_int(p):
    """확률 dict(h/d/a) → 합이 정확히 100인 정수 % (최대잔여법)."""
    raw = [float(p.get(k) or 0) * 100 for k in SIDES]
    fl = [math.floor(v) for v in raw]
    rem = 100 - sum(fl)
    order = sorted(range(3), key=lambda i: raw[i] - fl[i], reverse=True)
    for i in order[:rem]:
        fl[i] += 1
    return dict(zip(SIDES, fl))


def max_edge(m):
    e = ((m.get("explain") or {}).get("market") or {})
    if not e.get("available"):
        return 0.0
    ed = e.get("edge") or {}
    return max([abs(float(v)) for v in ed.values()] or [0.0])


def elo_sum(league, m):
    t = league.get("teams") or {}
    return float((t.get(m["home"]) or {}).get("elo") or 0) + float((t.get(m["away"]) or {}).get("elo") or 0)


def build_picks(leagues, n=5, fixtures=None):
    """핵심 경기 선정: 리그별 빅매치(Elo 합 최고) + 와일드카드(모델-시장 최대 격차)."""
    if fixtures:
        want = {x.strip() for x in fixtures}
        picks = []
        for d in leagues:
            for m in d.get("matches") or []:
                key = f"{d['_code']}:{m['id']}"
                if key in want:
                    picks.append({"league": d, "match": m, "tag": "직접 지정"})
        return picks
    picks = []
    for d in leagues:
        ms = d.get("matches") or []
        if not ms:
            continue
        best = max(ms, key=lambda m: (elo_sum(d, m), max(m["p"].values())))
        picks.append({"league": d, "match": best, "tag": "리그 빅매치",
                      "why": f"남은 경기 중 두 팀 Elo 합 최고({elo_sum(d, best):.0f})"})
    if len(picks) < n:
        chosen = {id(p["match"]) for p in picks}
        rest = [(d, m) for d in leagues for m in (d.get("matches") or []) if id(m) not in chosen]
        if rest:
            d, m = max(rest, key=lambda dm: (max_edge(dm[1]), elo_sum(dm[0], dm[1])))
            picks.append({"league": d, "match": m, "tag": "시장-모델 최대 격차",
                          "why": f"모델-시장 배당 격차 최대({max_edge(m) * 100:.1f}%p)"})
    picks.sort(key=lambda p: p["match"].get("kickoff_utc") or "")
    return picks


def aggregate_live(leagues):
    ev = hits = 0
    ll = mll = 0.0
    for d in leagues:
        tr = d.get("track") or {}
        live = tr.get("live") or {}
        mk = tr.get("market") or {}
        e = int(live.get("evaluated") or 0)
        ev += e
        hits += int(live.get("hits") or 0)
        ll += float(live.get("log_loss") or 0) * e
        mll += float(mk.get("log_loss") or 0) * e
    if not ev:
        return None
    return {"evaluated": ev, "hits": hits, "accuracy": hits / ev, "log_loss": ll / ev, "market_log_loss": mll / ev}


def aggregate_backtest(leagues):
    n = 0
    ll = acc = mll = 0.0
    for d in leagues:
        bt = (d.get("track") or {}).get("backtest") or {}
        k = int(bt.get("n") or 0)
        if not k:
            continue
        n += k
        ll += float(bt.get("log_loss") or 0) * k
        acc += float(bt.get("accuracy") or 0) * k
        mll += float(bt.get("market_log_loss") or 0) * k
    if not n:
        return None
    return {"n": n, "log_loss": ll / n, "accuracy": acc / n, "market_log_loss": mll / n}


def shap_top(m, k=3):
    """LightGBM TreeSHAP 상위 지표 → [{label, side, val}] (side: 가장 크게 밀어 올린 결과)."""
    sh = ((m.get("explain") or {}).get("shap") or {})
    out = []
    for it in (sh.get("items") or [])[:k]:
        ef = it.get("e") or {}
        side = max(SIDES, key=lambda s: float(ef.get(s) or 0.0))
        val = float(ef.get(side) or 0.0)
        if val <= 0:
            side = max(SIDES, key=lambda s: abs(float(ef.get(s) or 0.0)))
            val = float(ef.get(side) or 0.0)
        out.append({"label": it.get("label") or it.get("k") or "", "side": side, "val": val})
    return out


def absences(league, team):
    """(결손 비중, 주요 결장·의심 선수 목록) — 대시보드 판단 근거와 같은 기준(weight>=0.005)."""
    t = (league.get("teams") or {}).get(team) or {}
    inj = t.get("inj") or {}
    share = float(inj.get("missing_share") or 0.0)
    items = [x for x in (inj.get("absences") or []) if float(x.get("weight") or 0.0) >= 0.005]
    items.sort(key=lambda x: -float(x.get("weight") or 0.0))
    return share, items


def absence_label(x):
    ch = float(x.get("chance") or 0)
    stat = "결장" if ch <= 0 else f"{ch:.0f}%"
    pos = x.get("pos") or ""
    return f"{x.get('name')}({pos}·{stat})" if pos else f"{x.get('name')}({stat})"


def absence_line(league, team, max_names=2, nbsp=False):
    """'아스널 결손 9% — Bukayo Saka(MF·결장) 외 1명' 형태."""
    ko = team_ko(league, team)
    share, items = absences(league, team)
    if not items:
        return ko, share, "주요 결장자 없음"
    lab = (lambda x: absence_label(x).replace(" ", "\u00a0")) if nbsp else absence_label
    names = ", ".join(lab(x) for x in items[:max_names])
    if len(items) > max_names:
        names += f" 외 {len(items) - max_names}명"
    return ko, share, names


def fmt_updated(leagues):
    vals = [str(d.get("updated_kst") or "") for d in leagues if d.get("updated_kst")]
    return max(vals) if vals else ""


def fmt_date_kr(now=None):
    now = now or datetime.now(KST)
    wd = "월화수목금토일"[now.weekday()]
    return f"{now.year}.{now.month:02d}.{now.day:02d} ({wd})"


# ------------------------------------------------------------------ 표지 카드
def render_cover(leagues, picks, live, backtest, now=None, total=7):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    ribbon(img, d, [(1, HOME), (1, DRAW), (1, AWAY)], h=12)

    # 어두운 히어로 영역 (아래 모서리만 둥글게)
    hero_h = 856
    grad = Image.new("RGB", (W, hero_h + 60))
    gp = grad.load()
    for yy in range(hero_h + 60):
        t = min(1.0, max(0.0, yy / hero_h))
        col = mix(HERO_TOP, HERO_BOT, t)
        for xx in range(W):
            gp[xx, yy] = col
    mask = Image.new("L", (W, hero_h + 60), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, -60, W, hero_h], radius=52, fill=255)
    img.paste(grad, (0, 0), mask)

    # 미묘한 센터서클 모티프 (축구장)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    cx, cy = 892, 610
    od.ellipse([cx - 330, cy - 330, cx + 330, cy + 330], outline=(255, 255, 255, 16), width=3)
    od.ellipse([cx - 64, cy - 64, cx + 64, cy + 64], outline=(255, 255, 255, 16), width=3)
    od.line([(cx, 0), (cx, hero_h)], fill=(255, 255, 255, 12), width=3)
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(img)

    # 헤더
    upd = fmt_updated(leagues)
    hdr_right = f"{fmt_date_kr(now)} · {upd[11:16]} KST 갱신" if len(upd) >= 16 else f"{fmt_date_kr(now)} · KST"
    draw_header(img, d, hdr_right, on_dark=True)

    x = M
    y = 138
    for i, col in enumerate((HOME, DRAW, AWAY)):
        d.rounded_rectangle([x + i * 22, y + 4, x + i * 22 + 14, y + 18], radius=4, fill=col)
    put(d, x + 76, y, "ROUND PREVIEW · 라운드 프리뷰", 25, "Bold", HOME_ON)

    # 제목 (두 줄, 폭에 맞춰 자동 크기)
    lines = ["유럽 4대 축구 리그", "승부 예측 & 데이터 분석"]
    hsize = fit_size(lines, CW, "Black", 88, 56)
    hy = 184
    for i, ln in enumerate(lines):
        put(d, M, hy + i * int(hsize * 1.14), ln, hsize, "Black", (255, 255, 255))

    sy = hy + int(hsize * 1.14) * 2 + 22
    sub1 = " · ".join([f"{d_['league']['ko']}" for d_ in leagues])
    total_matches = sum(len(d_.get("matches") or []) for d_ in leagues)
    put(d, M, sy, f"{sub1} — 이번 라운드 {total_matches}경기", 27, "Medium", (201, 212, 233))
    put(d, M, sy + 40, "자체 앙상블 모델(Dixon-Coles + LightGBM)의 승·무·패 확률과 판단 근거", 27, "Medium", (201, 212, 233))

    # 이번 호 핵심 경기
    ly = sy + 112
    put(d, M, ly, f"이번 호 핵심 {len(picks)}경기", 22, "Bold", (143, 160, 192))
    put(d, W - M, ly, "승 / 무 / 패 확률(%)", 22, "SemiBold", (143, 160, 192), anchor="ra")
    ly += 40
    row_h = (hero_h - 46 - ly) / max(1, len(picks))
    row_h = min(row_h, 52)
    f_time = font(21, "SemiBold")
    f_lg = font(21, "Bold")
    f_name = font(27, "SemiBold")
    f_pct = font(25, "Bold")
    time_w = max(f_time.getlength(p["match"].get("kst") or "") for p in picks) + 16
    lg_w = max(f_lg.getlength(p["league"]["league"]["ko"]) for p in picks) + 16
    pct_w = f_pct.getlength("100% · 100% · 100%") + 8
    lx = M + time_w
    nx = lx + lg_w
    name_max = (W - M) - pct_w - 20 - nx
    for i, p in enumerate(picks):
        m = p["match"]
        lg = p["league"]
        pi = pct_int(m["p"])
        yb = ly + i * row_h
        if i:
            d.line([(M, yb - 8), (W - M, yb - 8)], fill=(255, 255, 255, 20), width=1)
        put(d, M, yb + 6, m.get("kst") or "", 21, "SemiBold", (143, 160, 192))
        put(d, lx, yb + 4, lg["league"]["ko"], 21, "Bold", (143, 160, 192))
        name = ellipsize(f"{team_ko(lg, m['home'])} vs {team_ko(lg, m['away'])}", f_name, name_max)
        put(d, nx, yb + 1, name, 27, "SemiBold", (255, 255, 255))
        xs = W - M
        for key, col, suffix in (("a", AWAY_ON, ""), ("d", DRAW_ON, " · "), ("h", HOME_ON, " · ")):
            xs -= put_w(d, xs, yb + 3, f"{pi[key]}%{suffix}", 25, "Bold", col, anchor="ra")

    # ---------- 아래 밝은 영역 ----------
    y = 886
    # 4개 리그 타일
    gap = 14
    tw_ = (CW - gap * 3) // 4
    for i, dd in enumerate(leagues[:4]):
        tx = M + i * (tw_ + gap)
        panel(d, tx, y, tx + tw_, y + 112, radius=20)
        lg = dd["league"]
        put(d, tx + 18, y + 16, lg["ko"], 28, "Bold", INK)
        put(d, tx + 18, y + 56, round_ko(dd), 21, "SemiBold", INK2)
        put(d, tx + 18, y + 82, f"남은 경기 {len(dd.get('matches') or [])}", 21, "Medium", INK3)

    y = 1014
    sh = 178
    panel(d, M, y, W - M, y + sh, radius=24)
    # 1) 실전 채점
    put(d, M + 26, y + 18, "실전 누적 채점 (2026-27)", 22, "Bold", INK2)
    if live:
        put(d, M + 24, y + 46, f"{live['accuracy'] * 100:.1f}%", 66, "Black", INK)
        put(d, M + 26, y + 136, f"{live['evaluated']}경기 {live['hits']}적중 · 적중률", 20, "Medium", INK3)
    d.line([(392, y + 20), (392, y + sh - 20)], fill=LINE, width=2)
    # 2) Log-loss
    if live:
        put(d, 418, y + 18, "Log-loss (낮을수록 정확)", 22, "Bold", INK2)
        put(d, 416, y + 52, f"{live['log_loss']:.4f}", 48, "ExtraBold", INK)
        put(d, 418, y + 136, "승·무·패 33%씩 찍으면 1.0986", 20, "Medium", INK3)
    d.line([(716, y + 20), (716, y + sh - 20)], fill=LINE, width=2)
    # 3) 시장 비교
    if live:
        put(d, 742, y + 18, "시장 배당 비교", 22, "Bold", INK2)
        put(d, 740, y + 58, f"{live['market_log_loss']:.4f}", 40, "Bold", INK3)
        put(d, 742, y + 136, "마감 배당 · 참고 기준", 20, "Medium", INK3)

    fy = y + sh + 16
    if backtest:
        put(d, M, fy, f"백테스트 기준선 — 4대 리그 {backtest['n']:,}경기(결과를 보기 전 예측): "
                      f"Log-loss {backtest['log_loss']:.4f} · 적중률 {backtest['accuracy'] * 100:.1f}%",
            21, "SemiBold", INK2)
    put(d, M, fy + 34, "실전 채점은 표본이 아직 적어 참고용입니다. 시장 배당은 비교 기준이며 모델의 학습 입력이 아닙니다.",
        19, "Regular", INK3)
    put(d, M, fy + 62, "자체 앙상블 = 0.6 × Dixon-Coles + 0.4 × LightGBM · 부상·선발 보정 반영",
        19, "Medium", INK3)
    put(d, W - M, fy + 60, f"01 / {total:02d}", 22, "Bold", INK2, anchor="ra")
    return img


# ------------------------------------------------------------------ 경기 카드
def render_match_card(league, m, idx, n_matches, page, total, tag=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    p = m["p"]
    e = m.get("explain") or {}
    pi = pct_int(p)
    ribbon(img, d, [(pi["h"], HOME), (pi["d"], DRAW), (pi["a"], AWAY)], h=12)
    draw_header(img, d, f"MATCH {idx} / {n_matches}")

    # ---- 1) 리그·라운드 · 태그 · 킥오프
    y = 122
    lg_ko = league["league"]["ko"]
    label = f"{lg_ko} · {round_ko(league)}"
    f24 = font(24, "SemiBold")
    pw = f24.getlength(label) + 38
    d.rounded_rectangle([M, y, M + pw, y + 44], radius=22, fill=INK)
    put(d, M + pw / 2, y + 22, label, 24, "SemiBold", (255, 255, 255), anchor="mm")
    if tag:
        f23 = font(23, "SemiBold")
        tw_ = f23.getlength(tag) + 34
        tx = M + pw + 10
        d.rounded_rectangle([tx, y, tx + tw_, y + 44], radius=22, fill=CARD, outline=ACCENT, width=2)
        put(d, tx + tw_ / 2, y + 22, tag, 23, "SemiBold", ACCENT, anchor="mm")
    put(d, W - M, y + 22, f"{m.get('kst') or ''} KST", 28, "Bold", INK, anchor="rm")

    # ---- 2) 매치업
    home_ko, away_ko = team_ko(league, m["home"]), team_ko(league, m["away"])
    col_w = 386
    nm_size = fit_size([home_ko, away_ko], col_w, "ExtraBold", 60, 32)
    put(d, M, 186, "홈", 22, "Bold", HOME)
    put(d, W - M, 186, "원정", 22, "Bold", AWAY, anchor="ra")
    cy = 246
    put(d, M, cy, home_ko, nm_size, "ExtraBold", INK, anchor="lm")
    put(d, W - M, cy, away_ko, nm_size, "ExtraBold", INK, anchor="rm")
    vr = 31
    dot(d, 540, cy, vr, INK)
    put(d, 540, cy, "VS", 24, "Bold", (255, 255, 255), anchor="mm")
    put(d, M, 292, m["home"], 21, "Medium", INK3)
    put(d, W - M, 292, m["away"], 21, "Medium", INK3, anchor="ra")

    # ---- 3) 승·무·패 확률
    ylab = 330
    dot(d, M + 6, ylab + 13, 6, HOME)
    put(d, M + 20, ylab, "홈승", 24, "SemiBold", INK2)
    f_lbl = font(24, "SemiBold")
    wd_lbl = f_lbl.getlength("무승부")
    dot(d, 540 - wd_lbl / 2 - 14, ylab + 13, 6, DRAW)
    put(d, 540, ylab, "무승부", 24, "SemiBold", INK2, anchor="ma")
    wa_lbl = f_lbl.getlength("원정승")
    dot(d, W - M - wa_lbl - 14, ylab + 13, 6, AWAY)
    put(d, W - M, ylab, "원정승", 24, "SemiBold", INK2, anchor="ra")

    ynum = 358
    put(d, M, ynum, f"{pi['h']}%", 64, "Black", HOME)
    put(d, 540, ynum, f"{pi['d']}%", 64, "Black", DRAW_TXT, anchor="ma")
    put(d, W - M, ynum, f"{pi['a']}%", 64, "Black", AWAY, anchor="ra")
    stacked_bar(d, M, 450, CW, 44, [(pi["h"], HOME), (pi["d"], DRAW), (pi["a"], AWAY)], gap=6, radius=12)

    # ---- 4) 기대득점(λ) · 최빈 스코어
    sy = 512
    sh = 120
    panel(d, M, sy, W - M, sy + sh, radius=24)
    lam = m.get("lambda") or {}
    put(d, M + 24, sy + 14, "기대득점 λ (홈 – 원정 · Dixon-Coles)", 21, "Medium", INK3)
    ly = sy + 74
    dot(d, M + 34, ly, 8, HOME)
    lh = float(lam.get("h") or 0)
    la = float(lam.get("a") or 0)
    x1 = M + 50
    w1 = put_w(d, x1, ly, f"{lh:.2f}", 40, "ExtraBold", HOME, anchor="lm")
    x2 = x1 + w1 + 16
    w2 = put_w(d, x2, ly, "–", 30, "Bold", INK3, anchor="lm")
    x3 = x2 + w2 + 16
    dot(d, x3 + 8, ly, 8, AWAY)
    put(d, x3 + 24, ly, f"{la:.2f}", 40, "ExtraBold", AWAY, anchor="lm")

    d.line([(538, sy + 18), (538, sy + sh - 18)], fill=LINE, width=2)
    put(d, 562, sy + 14, "최빈 스코어 Top 3 · Dixon-Coles", 21, "Medium", INK3)
    scores = (m.get("scores") or [])[:3]
    cx = 562
    chip_y = sy + 50
    chip_h = 50
    for s_ in scores:
        sc, sp = s_.get("s", ""), float(s_.get("p") or 0) * 100
        f_sc, f_sp = font(26, "ExtraBold"), font(20, "SemiBold")
        wtxt = f"{sc}  {sp:.1f}%"
        cwid = int(f_sc.getlength(sc) + 12 + f_sp.getlength(f"{sp:.1f}%") + 30)
        if cx + cwid > W - M - 22:
            break
        d.rounded_rectangle([cx, chip_y, cx + cwid, chip_y + chip_h], radius=14, fill=CHIP)
        put(d, cx + 15, chip_y + chip_h / 2, sc, 26, "ExtraBold", INK, anchor="lm")
        put(d, cx + 15 + f_sc.getlength(sc) + 12, chip_y + chip_h / 2 + 1, f"{sp:.1f}%", 20, "SemiBold", INK2, anchor="lm")
        cx += cwid + 8

    # ---- 5) 판단 근거 헤더
    hy = 648
    d.rounded_rectangle([M, hy + 5, M + 6, hy + 35], radius=3, fill=ACCENT)
    put(d, M + 18, hy, "판단 근거", 32, "Black", INK)
    put(d, W - M, hy + 9, "왜 이 확률이 나왔나 — 모델 내부 계산", 21, "Medium", INK3, anchor="ra")

    # ---- 5-A) LightGBM TreeSHAP 상위 3
    ay = hy + 46
    top = shap_top(m, 3)
    rows_h = 42
    ah = 48 + rows_h * max(1, len(top)) + 10
    panel(d, M, ay, W - M, ay + ah, radius=24)
    put(d, M + 24, ay + 13, "LightGBM 핵심 기여 지표 3 — TreeSHAP (기준 확률에서 밀어 올린 폭)", 21, "SemiBold", INK2)
    side_col = {"h": HOME, "d": DRAW_TXT, "a": AWAY}
    max_v = max([abs(t["val"]) for t in top] + [1e-9])
    for i, it in enumerate(top):
        ry = ay + 50 + i * rows_h
        mid = ry + rows_h / 2 - 2
        put(d, M + 24, mid, it["label"], 24, "SemiBold", INK, anchor="lm")
        # 막대
        bx0, bx1 = 548, 770
        d.rounded_rectangle([bx0, mid - 5, bx1, mid + 5], radius=5, fill=LINE)
        bw = max(8, int((bx1 - bx0) * abs(it["val"]) / max_v))
        col = side_col[it["side"]]
        d.rounded_rectangle([bx0, mid - 5, bx0 + bw, mid + 5], radius=5, fill=col)
        txt = f"{OUTCOME_KO[it['side']]} {'+' if it['val'] >= 0 else ''}{it['val'] * 100:.1f}%p"
        put(d, W - M - 24, mid, txt, 24, "Bold", col, anchor="rm")

    # ---- 5-B) 결장자 요약
    by = ay + ah + 12
    team_lines = []
    for team in (m["home"], m["away"]):
        ko, share, names = absence_line(league, team, max_names=2, nbsp=True)
        prefix = f"{ko} 결손 {share * 100:.0f}%"
        parts = [(prefix, 23, "Bold", INK if share < 0.10 else WARN),
                 (" — " + names, 22, "Regular", INK2)]
        lines = rich_layout(parts, CW - 48)
        team_lines.append(lines)
    b_line_h = 31
    total_lines = sum(len(x) for x in team_lines)
    bh = 44 + b_line_h * total_lines + 10
    panel(d, M, by, W - M, by + bh, radius=24)
    put(d, M + 24, by + 12, "결장자 요약 — 부상·징계로 빠지는 전력 (출전 가능 % 포함)", 21, "SemiBold", INK2)
    yy = by + 44
    for lines in team_lines:
        draw_rich_lines(d, M + 24, yy, lines, b_line_h)
        yy += b_line_h * len(lines)

    # ---- 5-C) 시장 배당 대비
    cy2 = by + bh + 12
    mk = e.get("market") or {}
    note = (mk.get("note") or "").strip() if mk.get("available") else "시장 배당 비교 자료가 없습니다."
    f_note = font(22, "Regular")
    note_lines = wrap_text(note, f_note, CW - 48)
    note_lh = 30
    head_txt = f"시장 배당 대비 — {mk.get('book') or 'DraftKings'} 마진 제거 (참고 기준)"
    head_w = font(21, "SemiBold").getlength(head_txt)

    parts_d, wsum, avail = None, 0.0, bool(mk.get("available"))
    if avail:
        ed = mk.get("edge") or {}
        parts_d = [("차이 ", 20, "SemiBold", INK2)]
        short = {"h": "홈", "d": "무", "a": "원정"}
        for k in SIDES:
            v = float(ed.get(k) or 0) * 100
            parts_d.append((f"{short[k]} {'+' if v >= 0 else '−'}{abs(v):.1f}%p", 20, "Bold", side_col[k]))
            if k != SIDES[-1]:
                parts_d.append((" · ", 20, "Bold", INK3))
        wsum = sum(font(sz, wt).getlength(t) for t, sz, wt, _ in parts_d)
    delta_inline = avail and (head_w + 24 + wsum <= CW - 48)
    delta_extra = 30 if (avail and not delta_inline) else 0
    bars_h = 46 if avail else 8
    ch_ = 12 + 28 + delta_extra + bars_h + note_lh * len(note_lines) + 10
    panel(d, M, cy2, W - M, cy2 + ch_, radius=24)
    put(d, M + 24, cy2 + 12, head_txt, 21, "SemiBold", INK2)
    if avail:
        if delta_inline:
            draw_rich_lines(d, W - M - 24 - wsum, cy2 + 13, [parts_d], 30)
        else:
            draw_rich_lines(d, M + 24, cy2 + 40, [parts_d], 30)
        # 모델 vs 시장 얇은 비교 막대
        mi = pct_int(mk["market"])
        by2 = cy2 + 12 + 28 + delta_extra + 6
        put(d, M + 24, by2 + 5, "모델", 18, "SemiBold", INK2, anchor="lm")
        stacked_bar(d, M + 76, by2, CW - 100, 10, [(pi["h"], HOME), (pi["d"], DRAW), (pi["a"], AWAY)], gap=4, radius=5)
        put(d, M + 24, by2 + 25, "시장", 18, "SemiBold", INK3, anchor="lm")
        stacked_bar(d, M + 76, by2 + 20, CW - 100, 10,
                    [(mi["h"], lighten(HOME, 0.45)), (mi["d"], lighten(DRAW, 0.5)), (mi["a"], lighten(AWAY, 0.45))],
                    gap=4, radius=5)
        ny = by2 + 40
    else:
        ny = cy2 + 12 + 28 + 8
    for i, ln in enumerate(note_lines):
        put(d, M + 24, ny + i * note_lh, ln, 22, "Regular", INK2)
    end_y = cy2 + ch_

    draw_footer(d, page, total, [
        ("유럽 4대 축구 리그 승부예측 · ", "Regular", INK3),
        (DASHBOARD_HOST, "SemiBold", ACCENT),
    ])
    return img, end_y


# ------------------------------------------------------------------ 안내 카드
def render_guide(leagues, live, backtest, total=7, qr_matrix=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    ribbon(img, d, [(1, HOME), (1, DRAW), (1, AWAY)], h=12)
    draw_header(img, d, "READ ME")

    # 제목
    put(d, M, 128, "실시간 확률은", 62, "Black", INK)
    put(d, M, 204, "대시보드에서", 62, "Black", INK)
    put(d, M, 296, "선발 라인이 공개되면(킥오프 약 70분 전) 확률이 자동으로 다시 계산됩니다.", 24, "Regular", INK2)

    # 대시보드 주소 패널 (어두운 카드)
    uy, uh = 348, 214
    d.rounded_rectangle([M, uy, W - M, uy + uh], radius=28, fill=INK)
    put(d, M + 32, uy + 24, "대시보드 주소", 21, "SemiBold", (150, 166, 196))
    url_max_w = CW - 64 - (190 if qr_matrix is not None else 0)
    usize = fit_size([DASHBOARD_HOST], url_max_w, "ExtraBold", 40, 22)
    put(d, M + 32, uy + 54, DASHBOARD_HOST, usize, "ExtraBold", (255, 255, 255))
    put(d, M + 32, uy + 54 + usize + 26, "4대 리그 탭 · 경기별 '판단 근거 보기' · 용어 풀이", 22, "SemiBold", (201, 212, 233))
    put(d, M + 32, uy + 54 + usize + 60, "선발 XI 반영 때마다 확률·최빈 스코어 자동 갱신", 22, "Medium", (150, 166, 196))
    if qr_matrix is not None:
        qs = 150
        qx, qy = W - M - 24 - qs, uy + (uh - qs) // 2
        d.rounded_rectangle([qx - 10, qy - 10, qx + qs + 10, qy + qs + 10], radius=14, fill=(255, 255, 255))
        n = qr_matrix.shape[0]
        cell = qs / n
        for r_ in range(n):
            for c_ in range(n):
                if qr_matrix[r_, c_]:
                    x0 = qx + c_ * cell
                    y0 = qy + r_ * cell
                    d.rectangle([x0, y0, x0 + cell + 0.5, y0 + cell + 0.5], fill=INK)

    # 모델 설명
    my = 590
    d.rounded_rectangle([M, my + 5, M + 6, my + 35], radius=3, fill=ACCENT)
    put(d, M + 18, my, "예측은 이렇게 만듭니다", 32, "Black", INK)
    ym = my + 54
    cards = [
        ("Dixon-Coles", "60% · 득점 통계 모델",
         "팀 공격·수비력과 홈 이점으로 기대득점(λ)을 구하고, 0~4골 스코어 확률표에서 최빈 스코어를 뽑습니다."),
        ("LightGBM", "40% · AI 지표 모델",
         "Elo·최근 xG·휴식일·승점 등 25~32개 지표를 학습한 트리 모델. TreeSHAP으로 지표별 기여도를 풉니다."),
        ("앙상블 + 보정", "부상·선발 반영",
         "두 모델 확률을 0.6·0.4로 합치고, 결장자·출전 가능률·선발 XI 전력 비를 λ에 최대 ±15% 반영합니다."),
    ]
    gap = 14
    cw = (CW - gap * 2) // 3
    chh = 188
    for i, (title, sub, body) in enumerate(cards):
        cx = M + i * (cw + gap)
        panel(d, cx, ym, cx + cw, ym + chh, radius=20)
        put(d, cx + 18, ym + 16, title, 23, "Bold", INK)
        put(d, cx + 18, ym + 48, sub, 19, "SemiBold", ACCENT)
        lines = wrap_text(body, font(19, "Regular"), cw - 36)
        for j, ln in enumerate(lines[:5]):
            put(d, cx + 18, ym + 78 + j * 22, ln, 19, "Regular", INK2)

    # 데이터 출처
    dy = ym + chh + 30
    d.rounded_rectangle([M, dy + 5, M + 6, dy + 31], radius=3, fill=ACCENT)
    put(d, M + 18, dy, "데이터 출처", 30, "Black", INK)
    srcs = [
        ("Football-Data.co.uk", "과거 경기 결과 · xG · 배당 이력", HOME),
        ("Fantasy Premier League", "부상 · 출전 가능률 · 일정 (공식 API)", DRAW_TXT),
        ("ESPN", "선발 XI · 경기별 배당(DraftKings) · 결과", AWAY),
        ("ClubElo", "구단별 Elo 전력 점수", HOME),
        ("SportsGambler", "라리가·세리에 A·분데스리가 부상 · 징계", DRAW_TXT),
    ]
    sy = dy + 46
    for i, (name, desc, col) in enumerate(srcs):
        yy = sy + i * 34
        dot(d, M + 7, yy + 13, 5, col)
        xw = put_w(d, M + 22, yy, name, 22, "Bold", INK)
        put(d, M + 22 + xw + 10, yy, desc, 22, "Regular", INK2)

    # 안내·면책
    ny = sy + len(srcs) * 34 + 18
    nh = 96
    d.rounded_rectangle([M, ny, W - M, ny + nh], radius=20, fill=(235, 239, 247))
    note = ("참고용 스포츠 데이터 분석 자료입니다. 결과를 보장하지 않으며, 불법·사설 베팅 사이트를 포함한 "
            "어떤 형태의 도박도 권유하지 않습니다. 수치는 자동 계산값이므로 선발 발표·부상 변동에 따라 달라질 수 있습니다.")
    lines = wrap_text(note, font(20, "Regular"), CW - 48)
    for i, ln in enumerate(lines[:3]):
        put(d, M + 24, ny + 18 + i * 24, ln, 20, "Regular", INK2)

    draw_footer(d, total, total, [("참고용 데이터 분석 · 결과를 보장하지 않습니다", "Regular", INK3)])
    return img, ny + nh


# ------------------------------------------------------------------ QR (선택: OpenCV 가 있으면)
def make_qr(url):
    try:
        import cv2  # noqa: WPS433 (선택 의존)
        enc = cv2.QRCodeEncoder_create()
        qr = enc.encode(url)
        return qr
    except Exception:
        return None


# ------------------------------------------------------------------ 블로그 본문
def _match_post_lines(league, m, tag=None):
    """경기 하나의 본문용 핵심 수치 묶음(텍스트·HTML 공용)."""
    p = m["p"]
    pi = pct_int(p)
    e = m.get("explain") or {}
    lam = m.get("lambda") or {}
    mk = e.get("market") or {}
    lg_ko = league["league"]["ko"]
    rnd = round_ko(league)
    hk, ak = team_ko(league, m["home"]), team_ko(league, m["away"])
    scores = m.get("scores") or []
    modal = ", ".join(f"{s['s']} ({float(s['p']) * 100:.1f}%)" for s in scores[:3])
    dc, lg = m.get("p_dc") or {}, m.get("p_lgbm") or {}
    dcp = pct_int(dc) if dc else None
    lgp = pct_int(lg) if lg else None
    shap = shap_top(m, 3)
    abs_rows = []
    for team in (m["home"], m["away"]):
        ko, share, names = absence_line(league, team, max_names=3)
        abs_rows.append(f"{ko} 결손 {share * 100:.0f}% — {names}")
    out = {
        "league": lg_ko, "round": rnd, "kst": m.get("kst") or "",
        "home": hk, "away": ak, "home_en": m["home"], "away_en": m["away"],
        "pi": pi, "lam_h": float(lam.get("h") or 0), "lam_a": float(lam.get("a") or 0),
        "modal": modal, "tag": tag or "",
        "dc": dcp, "lgbm": lgp,
        "shap": shap, "absences": abs_rows,
        "summary": (e.get("summary") or "").strip(),
        "market_available": bool(mk.get("available")),
        "market": pct_int(mk["market"]) if mk.get("available") else None,
        "book": mk.get("book") or "DraftKings",
        "edge": {k: float((mk.get("edge") or {}).get(k) or 0) for k in SIDES} if mk.get("available") else None,
        "market_note": (mk.get("note") or "").strip() if mk.get("available") else "",
        "risks": e.get("risks") or [],
        "state": m.get("state") or e.get("state") or "",
    }
    return out


def _signed_pp(v):
    x = v * 100
    return f"{'+' if x >= 0 else '−'}{abs(x):.1f}%p"


def build_post(leagues, picks, live, backtest, now=None, total_cards=7):
    now = now or datetime.now(KST)
    updated = fmt_updated(leagues)
    date_kr = fmt_date_kr(now)
    total_matches = sum(len(d.get("matches") or []) for d in leagues)

    info = [_match_post_lines(p["league"], p["match"], p.get("tag")) for p in picks]

    # 제목 후보 — 가장 무거운 경기(두 팀 Elo 합 최고)를 앞세운다
    head = None
    if info:
        best_i = max(range(len(info)), key=lambda i: elo_sum(picks[i]["league"], picks[i]["match"]))
        head = info[best_i]
    if head:
        title = (f"유럽 4대 축구 리그 승부예측 — {head['home']} vs {head['away']} 등 "
                 f"{now.month}월 {now.day}일 라운드 핵심 {len(info)}경기 확률·근거 분석")
    else:
        title = "유럽 4대 축구 리그 승부예측 — 이번 라운드 확률·근거 분석"

    # 태그(검색 노출용)
    tags = ["유럽축구", "축구승부예측", "축구데이터분석", "승부예측", "축구통계",
            "EPL", "프리미어리그", "라리가", "세리에A", "분데스리가"]
    for d in leagues:
        tags.append(d["league"]["ko"].replace(" ", ""))
    for it in info:
        for t in (it["home"], it["away"]):
            t2 = t.replace(" ", "")
            if t2 not in tags:
                tags.append(t2)
    tags += ["xG", "Elo", "주말축구", "유럽축구일정"]
    seen, uniq_tags = set(), []
    for t in tags:
        if t and t not in seen:
            seen.add(t)
            uniq_tags.append(t)

    # ---------------- HTML
    esc = html.escape
    h = []
    h.append("<!doctype html>")
    h.append('<html lang="ko"><head><meta charset="utf-8">')
    h.append(f"<title>{esc(title)}</title>")
    h.append("<style>"
             "body{font-family:'Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif;"
             "max-width:760px;margin:24px auto;padding:0 16px;color:#111827;line-height:1.7;font-size:16px}"
             "h1{font-size:24px;line-height:1.35;margin:8px 0 20px}"
             "h2{font-size:20px;margin:34px 0 12px;padding-left:10px;border-left:5px solid #2f6df6}"
             "h3{font-size:17px;margin:22px 0 8px}"
             "table{border-collapse:collapse;width:100%;margin:10px 0 18px;font-size:14px}"
             "th,td{border:1px solid #dfe4ec;padding:6px 8px;text-align:center}"
             "th{background:#eef2ff;font-weight:700}"
             "td.l{text-align:left}"
             ".h{color:#2f6df6;font-weight:700}.d{color:#6b7589;font-weight:700}.a{color:#f4772e;font-weight:700}"
             ".note{color:#4b5563;font-size:14px}"
             ".tagbox{background:#f4f6fb;border:1px solid #e5e8f0;border-radius:10px;padding:10px 14px;font-size:14px;color:#1f6feb}"
             "blockquote{margin:10px 0;padding:10px 14px;background:#f4f6fb;border-left:4px solid #9aa4b8;border-radius:4px}"
             "</style></head><body>")

    h.append(f"<h1>{esc(title)}</h1>")
    h.append("<p><b>한 줄 요약</b> — 공개 데이터로 직접 학습·계산한 두 모델(Dixon-Coles + LightGBM)이 "
             f"유럽 4대 리그 이번 라운드 {total_matches}경기의 승·무·패 확률과 최빈 스코어를 계산했습니다. "
             f"이 글에서는 그중 핵심 {len(info)}경기의 <b>판단 근거</b>까지 자세히 풀고, 마지막에 4개 리그 전체 일정·확률 표를 붙입니다.</p>")
    if live:
        h.append(f"<p class='note'>기준 시각: {esc(date_kr)} · 데이터 갱신 {esc(updated or '—')} KST · "
                 f"실전 누적 채점 {live['evaluated']}경기 {live['hits']}적중(적중률 {live['accuracy'] * 100:.1f}%, "
                 f"Log-loss {live['log_loss']:.4f}) — 표본이 적어 참고용입니다. "
                 f"백테스트 기준선: {backtest['n']:,}경기 Log-loss {backtest['log_loss']:.4f} · 적중률 {backtest['accuracy'] * 100:.1f}%.</p>" if backtest else
                 f"<p class='note'>기준 시각: {esc(date_kr)} · 데이터 갱신 {esc(updated or '—')} KST</p>")

    h.append(f"<p>📰 <b>카드뉴스 {total_cards}장</b>으로도 같은 내용을 정리했습니다 — 표지 1장 + 핵심 경기 {len(info)}장 + 대시보드 안내 1장.</p>")

    # 핵심 경기
    h.append(f"<h2>이번 라운드 핵심 {len(info)}경기 — 확률과 판단 근거</h2>")
    for i, it in enumerate(info, 1):
        h.append(f"<h3>{i}. [{esc(it['league'])} · {esc(it['round'])}] {esc(it['home'])} vs {esc(it['away'])} "
                 f"<span class='note'>· {esc(it['kst'])} KST</span></h3>")
        if it["tag"]:
            h.append(f"<p class='note'>선정 이유: {esc(it['tag'])}</p>")
        h.append("<table><tr><th></th><th>홈승</th><th>무승부</th><th>원정승</th></tr>")
        h.append(f"<tr><td class='l'><b>앙상블(최종)</b></td><td class='h'>{it['pi']['h']}%</td>"
                 f"<td class='d'>{it['pi']['d']}%</td><td class='a'>{it['pi']['a']}%</td></tr>")
        if it["dc"]:
            h.append(f"<tr><td class='l'>Dixon-Coles (0.6)</td><td>{it['dc']['h']}%</td><td>{it['dc']['d']}%</td><td>{it['dc']['a']}%</td></tr>")
        if it["lgbm"]:
            h.append(f"<tr><td class='l'>LightGBM (0.4)</td><td>{it['lgbm']['h']}%</td><td>{it['lgbm']['d']}%</td><td>{it['lgbm']['a']}%</td></tr>")
        if it["market_available"] and it["market"]:
            h.append(f"<tr><td class='l'>시장 배당 비교 ({esc(it['book'])}, 마진 제거)</td><td>{it['market']['h']}%</td>"
                     f"<td>{it['market']['d']}%</td><td>{it['market']['a']}%</td></tr>")
        h.append("</table>")
        h.append(f"<p>⚽ <b>기대득점(λ)</b> {esc(it['home'])} {it['lam_h']:.2f} – {esc(it['away'])} {it['lam_a']:.2f} · "
                 f"<b>최빈 스코어</b> {esc(it['modal'])}</p>")
        if it["summary"]:
            h.append(f"<blockquote>{esc(it['summary'])}</blockquote>")
        h.append("<p><b>판단 근거</b></p><ul>")
        if it["shap"]:
            sh = " / ".join(f"{esc(x['label'])} → {OUTCOME_KO[x['side']]} {_signed_pp(x['val'])}" for x in it["shap"])
            h.append(f"<li><b>LightGBM TreeSHAP 상위 지표</b>: {sh}</li>")
        for a in it["absences"]:
            h.append(f"<li><b>결장자</b>: {esc(a)}</li>")
        if it["edge"]:
            ed = it["edge"]
            h.append("<li><b>시장 배당 대비 차이</b>: " + " · ".join(
                f"{OUTCOME_KO[k]} {_signed_pp(ed[k])}" for k in SIDES) + f" — {esc(it['market_note'])}</li>")
        h.append("</ul>")

    # 전체 일정 표
    h.append("<h2>4대 리그 전체 예정 경기 — 승·무·패 확률 요약</h2>")
    for d_ in leagues:
        ms = d_.get("matches") or []
        if not ms:
            continue
        h.append(f"<h3>{esc(d_['league']['ko'])} · {esc(round_ko(d_))} · {len(ms)}경기</h3>")
        h.append("<table><tr><th>킥오프 (KST)</th><th>경기</th><th>홈</th><th>무</th><th>원정</th>"
                 "<th>최빈 스코어</th><th>모델−시장 최대</th></tr>")
        for m in ms:
            pi = pct_int(m["p"])
            sc = (m.get("scores") or [{}])[0]
            mod = f"{sc.get('s', '—')} {float(sc.get('p') or 0) * 100:.1f}%"
            e = m.get("explain") or {}
            mk = e.get("market") or {}
            if mk.get("available") and mk.get("edge"):
                ed = {k: float(mk["edge"].get(k) or 0) for k in SIDES}
                k = max(SIDES, key=lambda x: abs(ed[x]))
                delta = f"{OUTCOME_KO[k]} {_signed_pp(ed[k])}"
            else:
                delta = "—"
            h.append(f"<tr><td>{esc(m.get('kst') or '')}</td><td class='l'>{esc(team_ko(d_, m['home']))} vs "
                     f"{esc(team_ko(d_, m['away']))}</td><td class='h'>{pi['h']}%</td><td class='d'>{pi['d']}%</td>"
                     f"<td class='a'>{pi['a']}%</td><td>{esc(mod)}</td><td>{esc(delta)}</td></tr>")
        h.append("</table>")

    # 대시보드·모델·출처
    h.append("<h2>실시간 확률은 대시보드에서</h2>")
    h.append(f"<p>🔗 <b><a href='{DASHBOARD_URL}'>{DASHBOARD_URL}</a></b></p>")
    h.append("<ul><li>4대 리그 탭(EPL · 라리가 · 세리에 A · 분데스리가)을 눌러 리그별로 볼 수 있습니다.</li>"
             "<li>선발 XI가 공개되면(킥오프 약 70분 전) 확률과 최빈 스코어가 자동으로 다시 계산됩니다.</li>"
             "<li>각 경기 카드의 <b>판단 근거 보기</b>를 펼치면 기대득점(λ) 분해, 스코어 확률 격자, TreeSHAP 기여도, "
             "시장 배당과의 차이를 볼 수 있습니다.</li>"
             "<li>어려운 용어는 대시보드의 <b>용어 풀이</b>에 한 줄씩 정리해 두었습니다.</li></ul>")
    h.append("<h2>모델과 데이터 출처</h2>")
    h.append("<ul><li><b>Dixon-Coles(득점 통계 모델, 60%)</b> — 팀 공격·수비력과 홈 이점으로 기대득점(λ)과 스코어 확률표를 계산합니다.</li>"
             "<li><b>LightGBM(AI 지표 모델, 40%)</b> — Elo·최근 xG·휴식일·승점 등 지표를 학습한 트리 모델이며, TreeSHAP으로 지표별 기여도를 봅니다.</li>"
             "<li><b>부상·선발 보정</b> — 결장자·출전 가능률·선발 XI 전력 비를 λ에 최대 ±15% 반영합니다.</li>"
             "<li><b>데이터 출처</b> — Football-Data.co.uk(결과·xG·배당 이력), Fantasy Premier League(부상·출전 가능률), "
             "ESPN(선발 XI·경기별 배당·결과), ClubElo(구단 Elo), SportsGambler(라리가·세리에 A·분데스리가 부상·징계).</li>"
             f"<li><b>코드·설명</b> — <a href='{REPO_URL}'>{REPO_URL}</a></li></ul>")
    h.append("<p class='note'>※ 본 글은 공개 데이터를 바탕으로 한 스포츠 통계 분석 참고 자료입니다. 결과를 보장하지 않으며, "
             "불법·사설 베팅 사이트를 포함한 어떤 형태의 도박도 권유하지 않습니다. 시장 배당은 모델의 학습 입력이 아닌 비교 기준입니다.</p>")
    h.append("<h2>키워드 태그</h2>")
    h.append("<p class='tagbox'>" + " ".join(f"#{esc(t)}" for t in uniq_tags) + "</p>")
    h.append("</body></html>")
    post_html = "\n".join(h)

    # ---------------- TXT (스마트에디터에 바로 붙여넣는 텍스트판, 마크다운 문법 최소)
    t = []
    t.append(title)
    t.append("")
    t.append("한 줄 요약 — 공개 데이터로 직접 학습·계산한 두 모델(Dixon-Coles + LightGBM)이 유럽 4대 리그 이번 라운드 "
             f"{total_matches}경기의 승·무·패 확률과 최빈 스코어를 계산했습니다. 이 글에서는 그중 핵심 {len(info)}경기의 "
             "판단 근거까지 자세히 풀고, 마지막에 4개 리그 전체 일정·확률 표를 붙입니다.")
    if live:
        line = (f"기준 시각: {date_kr} · 데이터 갱신 {updated or '—'} KST · 실전 누적 채점 {live['evaluated']}경기 "
                f"{live['hits']}적중(적중률 {live['accuracy'] * 100:.1f}%, Log-loss {live['log_loss']:.4f}) — 표본이 적어 참고용입니다.")
        if backtest:
            line += f" 백테스트 기준선: {backtest['n']:,}경기 Log-loss {backtest['log_loss']:.4f} · 적중률 {backtest['accuracy'] * 100:.1f}%."
        t.append(line)
    t.append("")
    t.append(f"※ 카드뉴스 {total_cards}장(표지 1 + 핵심 경기 {len(info)} + 대시보드 안내 1)을 함께 올렸습니다.")
    t.append("")
    t.append(f"■ 이번 라운드 핵심 {len(info)}경기 — 확률과 판단 근거")
    t.append("")
    for i, it in enumerate(info, 1):
        t.append(f"[{i}] {it['league']} · {it['round']} — {it['home']} vs {it['away']} · {it['kst']} KST")
        if it["tag"]:
            t.append(f"    · 선정 이유: {it['tag']}")
        t.append(f"    · 앙상블 확률(모델 최종): 홈승 {it['pi']['h']}% · 무승부 {it['pi']['d']}% · 원정승 {it['pi']['a']}%")
        if it["dc"] and it["lgbm"]:
            t.append(f"    · 모델별(홈/무/원정): Dixon-Coles {it['dc']['h']}/{it['dc']['d']}/{it['dc']['a']} · "
                     f"LightGBM {it['lgbm']['h']}/{it['lgbm']['d']}/{it['lgbm']['a']} (앙상블 = 0.6·DC + 0.4·LGBM)")
        if it["market_available"] and it["market"]:
            t.append(f"    · 시장 배당 비교({it['book']}, 마진 제거): {it['market']['h']}/{it['market']['d']}/{it['market']['a']}")
        t.append(f"    · 기대득점(λ): {it['home']} {it['lam_h']:.2f} – {it['away']} {it['lam_a']:.2f}")
        t.append(f"    · 최빈 스코어 Top 3: {it['modal']}")
        if it["summary"]:
            t.append(f"    · 요약: {it['summary']}")
        t.append("    · 판단 근거")
        if it["shap"]:
            t.append("        - LightGBM TreeSHAP 상위 지표: " +
                     " / ".join(f"{x['label']} → {OUTCOME_KO[x['side']]} {_signed_pp(x['val'])}" for x in it["shap"]))
        for a in it["absences"]:
            t.append(f"        - 결장자: {a}")
        if it["edge"]:
            t.append("        - 시장 대비 차이: " + " · ".join(f"{OUTCOME_KO[k]} {_signed_pp(it['edge'][k])}" for k in SIDES) +
                     f" — {it['market_note']}")
        t.append("")
    t.append("■ 4대 리그 전체 예정 경기 — 승·무·패 확률 요약")
    for d_ in leagues:
        ms = d_.get("matches") or []
        if not ms:
            continue
        t.append("")
        t.append(f"▶ {d_['league']['ko']} · {round_ko(d_)} · {len(ms)}경기")
        for m in ms:
            pi = pct_int(m["p"])
            sc = (m.get("scores") or [{}])[0]
            e = m.get("explain") or {}
            mk = e.get("market") or {}
            delta = ""
            if mk.get("available") and mk.get("edge"):
                ed = {k: float(mk["edge"].get(k) or 0) for k in SIDES}
                k = max(SIDES, key=lambda x: abs(ed[x]))
                delta = f" · 모델−시장 {OUTCOME_KO[k]} {_signed_pp(ed[k])}"
            t.append(f"  {m.get('kst') or ''} | {team_ko(d_, m['home'])} vs {team_ko(d_, m['away'])} | "
                     f"홈 {pi['h']}% · 무 {pi['d']}% · 원정 {pi['a']}% | 최빈 {sc.get('s', '—')} {float(sc.get('p') or 0) * 100:.1f}%"
                     f"{delta}")
    t.append("")
    t.append("■ 실시간 확률은 대시보드에서")
    t.append(DASHBOARD_URL)
    t.append("  · 4대 리그 탭(EPL · 라리가 · 세리에 A · 분데스리가)별로 볼 수 있습니다.")
    t.append("  · 선발 XI가 공개되면(킥오프 약 70분 전) 확률과 최빈 스코어가 자동으로 다시 계산됩니다.")
    t.append("  · 각 경기 카드의 '판단 근거 보기'를 펼치면 기대득점(λ) 분해, 스코어 확률 격자, TreeSHAP 기여도, 시장 배당과의 차이를 볼 수 있습니다.")
    t.append("  · 어려운 용어는 대시보드의 '용어 풀이'에 정리해 두었습니다.")
    t.append("")
    t.append("■ 모델과 데이터 출처")
    t.append("  · Dixon-Coles(득점 통계 모델, 60%): 팀 공격·수비력과 홈 이점으로 기대득점(λ)과 스코어 확률표를 계산합니다.")
    t.append("  · LightGBM(AI 지표 모델, 40%): Elo·최근 xG·휴식일·승점 등 지표를 학습한 트리 모델이며 TreeSHAP으로 지표별 기여도를 봅니다.")
    t.append("  · 부상·선발 보정: 결장자·출전 가능률·선발 XI 전력 비를 λ에 최대 ±15% 반영합니다.")
    t.append("  · 데이터 출처: Football-Data.co.uk(결과·xG·배당 이력), Fantasy Premier League(부상·출전 가능률), ESPN(선발 XI·경기별 배당·결과), ClubElo(구단 Elo), SportsGambler(라리가·세리에 A·분데스리가 부상·징계)")
    t.append(f"  · 코드·설명: {REPO_URL}")
    t.append("")
    t.append("※ 본 글은 공개 데이터를 바탕으로 한 스포츠 통계 분석 참고 자료입니다. 결과를 보장하지 않으며, 불법·사설 베팅 사이트를 포함한 어떤 형태의 도박도 권유하지 않습니다.")
    t.append("")
    t.append("■ 키워드 태그")
    t.append(" ".join(f"#{x}" for x in uniq_tags))
    t.append("")
    post_txt = "\n".join(t)

    return {
        "title": title,
        "tags": uniq_tags,
        "html": post_html,
        "txt": post_txt,
        "matches": info,
    }


# ------------------------------------------------------------------ 실행
def generate(out_dir=DEFAULT_OUT, data_dir=DATA_DIR, do_cards=True, do_posts=True,
             fixtures=None, now=None):
    leagues = load_leagues(data_dir)
    if not leagues:
        raise SystemExit(f"latest*.json 을 찾지 못했습니다: {data_dir}")
    now = now or datetime.now(KST)
    picks = build_picks(leagues, n=5, fixtures=fixtures)
    live = aggregate_live(leagues)
    backtest = aggregate_backtest(leagues)
    total_cards = 1 + len(picks) + 1
    os.makedirs(out_dir, exist_ok=True)
    files = []

    if do_cards:
        img = render_cover(leagues, picks, live, backtest, now=now, total=total_cards)
        p = os.path.join(out_dir, "01_cover.png")
        img.save(p)
        files.append(p)
        for i, pk in enumerate(picks, 1):
            img, end_y = render_match_card(pk["league"], pk["match"], i, len(picks), page=i + 1,
                                           total=total_cards, tag=pk["tag"])
            if end_y > CONTENT_LIMIT:
                raise RuntimeError(f"카드 내용이 너무 길어 하단을 넘칩니다: {pk['match']['home']} end_y={end_y}")
            name = f"{i + 1:02d}_match_{pk['league']['_code']}_{pk['match']['id']}.png"
            p = os.path.join(out_dir, name)
            img.save(p)
            files.append(p)
        qr = make_qr(DASHBOARD_URL)
        img, end_y = render_guide(leagues, live, backtest, total=total_cards, qr_matrix=qr)
        if end_y > CONTENT_LIMIT:
            raise RuntimeError(f"안내 카드 내용이 너무 길어 하단을 넘칩니다: end_y={end_y}")
        p = os.path.join(out_dir, f"{total_cards:02d}_guide.png")
        img.save(p)
        files.append(p)

    post = build_post(leagues, picks, live, backtest, now=now, total_cards=total_cards)
    if do_posts:
        p = os.path.join(out_dir, "post.txt")
        with open(p, "w", encoding="utf-8") as fp:
            fp.write(post["txt"])
        files.append(p)
        p = os.path.join(out_dir, "post.html")
        with open(p, "w", encoding="utf-8") as fp:
            fp.write(post["html"])
        files.append(p)

    manifest = {
        "generated_at_kst": now.strftime("%Y-%m-%d %H:%M:%S"),
        "data_updated_kst": fmt_updated(leagues),
        "cards": total_cards,
        "picks": [
            {
                "league": pk["league"]["league"]["ko"],
                "code": pk["league"]["_code"],
                "fixture_id": pk["match"]["id"],
                "kickoff_kst": pk["match"].get("kst"),
                "home": pk["match"]["home"], "away": pk["match"]["away"],
                "p": pct_int(pk["match"]["p"]),
                "tag": pk["tag"], "why": pk.get("why", ""),
            } for pk in picks
        ],
        "live": live, "backtest": backtest,
        "files": [os.path.basename(f) for f in files],
    }
    if do_posts:
        manifest["post_title"] = post["title"]
        manifest["tags"] = post["tags"]
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, ensure_ascii=False, indent=1)
    files.append(os.path.join(out_dir, "manifest.json"))
    return {"files": files, "picks": picks, "post": post, "manifest": manifest}


def main(argv=None):
    ap = argparse.ArgumentParser(description="네이버 블로그용 축구 승부예측 카드뉴스 PNG + 본문 생성")
    ap.add_argument("--out", default=DEFAULT_OUT, help="출력 폴더 (기본: downloads/blog_cards_sample)")
    ap.add_argument("--data", default=DATA_DIR, help="latest*.json 이 있는 폴더")
    ap.add_argument("--cards-only", action="store_true", help="PNG 카드만 생성")
    ap.add_argument("--posts-only", action="store_true", help="본문(txt/html)만 생성")
    ap.add_argument("--fixture", action="append", default=None,
                    help="경기 직접 지정: 예) eng.1:151 (여러 번 지정 가능)")
    args = ap.parse_args(argv)
    do_cards = not args.posts_only
    do_posts = not args.cards_only
    res = generate(args.out, args.data, do_cards=do_cards, do_posts=do_posts, fixtures=args.fixture)
    for f in res["files"]:
        print("saved", f)
    for i, pk in enumerate(res["picks"], 1):
        m = pk["match"]
        print(f"pick {i}: [{pk['league']['league']['ko']}] {m['home']} vs {m['away']} "
              f"({m.get('kst')}) — {pk['tag']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
