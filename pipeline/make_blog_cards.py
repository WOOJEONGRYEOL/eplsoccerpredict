"""네이버 블로그용 '유럽 4대 축구 리그 승부예측' 카드뉴스(PNG) + 본문 생성기.

`data/latest*.json`(리그별 대시보드 데이터)을 읽어
  1) 1080×1350 세로형 카드뉴스 PNG 세트
       표지 1 + 이번 라운드 남은 전 경기(기본) + 안내 1
  2) 네이버 블로그 스마트에디터에 붙여넣을 본문(post.txt · post.html)
를 한 번에 만든다. 대시보드 발행(publish.sh)과는 독립적으로 동작하며 데이터를 읽기만 한다.

    python3 -m pipeline.make_blog_cards                       # 기본 출력: <workspace>/downloads/blog_cards_sample
    python3 -m pipeline.make_blog_cards --out /path/to/out
    python3 -m pipeline.make_blog_cards --cards-only           # PNG 만
    python3 -m pipeline.make_blog_cards --posts-only           # 본문만
    python3 -m pipeline.make_blog_cards --limit 5              # 핵심 경기 5개만 (기본은 전 경기)
    python3 -m pipeline.make_blog_cards --fixture eng.1:151    # 경기 직접 지정

카드 선정 규칙(자동):
  · 기본은 `latest*.json`(EPL·라리가·세리에 A·분데스리가 + 경기가 있는 UEFA 파일)의
    남은 모든 경기를 리그 순서(EPL → 라리가 → 세리에 A → 분데스리가 → UCL → UEL)대로 묶어
    한 경기 1장씩 만든다. 각 리그 안에서는 킥오프 시간순.
  · 리그마다 고유한 컬러 테마(상단 포인트 바 · 바탕 틴트 · 리그 배지)를 쓰고,
    헤더에 `[EPL 1/5]` 처럼 리그 내 순서 말머리를 붙인다.
  · `--limit N` 이면 핵심 경기만 N개 고른다 — 리그별 빅매치(두 팀 Elo 합 최고)를 먼저,
    그다음 남은 경기 중 모델-시장 배당 격차(|%p|)가 큰 순서.
  · 표지의 미리보기(기본 6경기)도 같은 규칙(리그 빅매치 + 최대 격차)으로 뽑고,
    블로그 본문(post.txt · post.html)도 리그별 섹션(`## 1. EPL (16라운드 · 5경기)`)으로 묶는다.

경기 카드(1080×1350)의 판단 근거 5단계(대시보드 '판단 근거 보기'와 같은 데이터):
  ① 모델별 확률 비교 — Dixon-Coles(통계 60%) vs LightGBM(AI 40%), UEFA는 Elo 포함 3모델 1/3씩
  ② 기대득점(λ) 분해(기준 × 공격 × 상대 수비 × 홈 이점·결손 보정) + Elo · 최근 5경기 폼
  ③ LightGBM TreeSHAP 상위 5개 지표(기여 방향 · %p · 막대)
  ④ 결장자 요약(팀별 결손 % · 주요 결장/의심 선수)
  ⑤ 시장 배당 대비(마진 제거 시장 확률 · 모델−시장 차이 %p · 비교 막대 · 한 줄 해석)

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

BRAND = "유럽 4대 축구 리그 승부예측"
BRAND_UEFA = "유럽 4대 리그 · UEFA 승부예측"

# 리그별 최신 데이터 파일 (LEAGUE_ORDER 와 같은 순서). 경기가 없는 파일(UEFA 휴식기 등)은 건너뛴다.
LEAGUE_FILES = [
    ("eng.1", "latest.json"),
    ("esp.1", "latest_esp1.json"),
    ("ita.1", "latest_ita1.json"),
    ("ger.1", "latest_ger1.json"),
    ("uefa.champions", "latest_ucl.json"),
    ("uefa.europa", "latest_uel.json"),
]
# 카드·본문 정렬 순서: 이 순서대로 리그를 묶고, 리그 안에서만 킥오프 시간순.
LEAGUE_ORDER = [code for code, _ in LEAGUE_FILES]
# 카드 말머리([EPL 1/5] · [라리가 1/6] …)에 쓰는 짧은 리그 이름
LEAGUE_SHORT = {
    "eng.1": "EPL", "esp.1": "라리가", "ita.1": "세리에A", "ger.1": "분데스리가",
    "uefa.champions": "UCL", "uefa.europa": "UEL",
}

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
# 최근 5경기 폼 뱃지 (대시보드 .f-W / .f-D / .f-L)
FORM_COL = {"W": (18, 160, 90), "D": (148, 163, 184), "L": (224, 90, 90)}
# 어두운 배경 위에서 쓰는 밝은 변형
HOME_ON = (126, 166, 255)
DRAW_ON = (198, 206, 221)
AWAY_ON = (255, 160, 108)
HERO_TOP = (13, 21, 37)
HERO_BOT = (23, 35, 60)

# ------------------------------------------------------------------ 리그별 컬러 테마
# 매 경기 카드 = 상단 포인트 바 · 바탕 틴트 · 리그 배지/말머리 색.
# 틴트는 흰 카드 박스(#fff)와 글자 대비를 해치지 않을 만큼 아주 연하게(#f5f3ff 수준) 유지한다.
DEFAULT_THEME = {
    "accent": ACCENT, "tint": BG, "edge": LINE, "chip": CHIP, "on_dark": HOME_ON,
}
LEAGUE_THEMES = {
    # EPL — 인디고/보라
    "eng.1": {"accent": (79, 70, 229), "tint": (245, 243, 255), "edge": (224, 216, 252),
              "chip": (234, 231, 253), "on_dark": (165, 180, 252)},
    # 라리가 — 웜 코랄/레드
    "esp.1": {"accent": (214, 48, 80), "tint": (255, 245, 245), "edge": (252, 216, 222),
              "chip": (254, 232, 235), "on_dark": (253, 164, 175)},
    # 세리에 A — 아주르/스카이 블루
    "ita.1": {"accent": (10, 120, 184), "tint": (240, 249, 255), "edge": (204, 232, 248),
              "chip": (222, 241, 253), "on_dark": (125, 211, 252)},
    # 분데스리가 — 다크 레드/앰버
    "ger.1": {"accent": (180, 83, 9), "tint": (254, 247, 240), "edge": (247, 222, 198),
              "chip": (251, 235, 221), "on_dark": (252, 211, 77)},
    # UEFA 챔피언스리그 — 네이비
    "uefa.champions": {"accent": (30, 58, 138), "tint": (243, 245, 251), "edge": (212, 220, 238),
                       "chip": (228, 234, 246), "on_dark": (147, 197, 253)},
    # UEFA 유로파리그 — 오렌지
    "uefa.europa": {"accent": (217, 72, 15), "tint": (255, 247, 237), "edge": (250, 219, 188),
                    "chip": (253, 233, 212), "on_dark": (253, 186, 116)},
}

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


def hex_color(c):
    return "#%02x%02x%02x" % tuple(int(v) for v in c[:3])


def league_theme(league_or_code):
    """리그 코드(또는 league dict)에 맞는 컬러 테마. 모르는 리그는 기본 테마."""
    code = league_or_code.get("_code") if isinstance(league_or_code, dict) else league_or_code
    return LEAGUE_THEMES.get(str(code or ""), DEFAULT_THEME)


def league_short(league):
    """카드 말머리용 짧은 리그 이름 — EPL · 라리가 · 세리에A · 분데스리가 · UCL · UEL."""
    code = str(league.get("_code") or "")
    if code in LEAGUE_SHORT:
        return LEAGUE_SHORT[code]
    return (league.get("league") or {}).get("ko") or code


def league_march(league, pos, count):
    """리그 내 순서 말머리 — '[EPL 1/5]', '[라리가 1/6]'."""
    return f"[{league_short(league)} {int(pos)}/{int(count)}]"


def league_rank(code):
    """정렬용 리그 순번 (EPL → 라리가 → 세리에 A → 분데스리가 → UCL → UEL)."""
    try:
        return LEAGUE_ORDER.index(str(code or ""))
    except ValueError:
        return len(LEAGUE_ORDER)


def pick_order_key(p):
    """리그 순서대로 묶고, 각 리그 안에서만 킥오프 시간순."""
    return (league_rank(p["league"].get("_code")), p["match"].get("kickoff_utc") or "")


def group_picks_by_league(picks):
    """picks 를 리그 순서대로 묶어 [(league, [pick, ...]), ...] 로 돌려준다.

    각 리그 안은 킥오프 시간순이고, 경기가 없는 리그는 자동으로 빠진다.
    """
    buckets = {}
    for p in picks:
        code = p["league"].get("_code")
        buckets.setdefault(code, []).append(p)
    out = []
    for code in sorted(buckets, key=league_rank):
        items = sorted(buckets[code], key=lambda p: p["match"].get("kickoff_utc") or "")
        out.append((items[0]["league"], items))
    return out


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
    줄바꿈 금지 공백(NBSP, '\\u00a0')을 쓴다.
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


def draw_header(img, d, right_text, on_dark=False, brand=None, chip=None, divider=None):
    """상단 헤더. chip=(문자열, 배경색, 글자색) 이면 우측 문구 왼쪽에 색 배지를 붙인다."""
    ink = (255, 255, 255) if on_dark else INK
    sub = (150, 166, 196) if on_dark else INK3
    brand_mark(img, d, M, 42, 34, on_dark=on_dark)
    put(d, M + 46, 47, brand or BRAND, 24, "SemiBold", ink)
    put(d, W - M, 50, right_text, 22, "SemiBold", sub, anchor="ra")
    if chip:
        chip_text, chip_bg, chip_fg = chip
        f_ch = font(22, "Bold")
        tw = f_ch.getlength(chip_text) + 28
        rw = font(22, "SemiBold").getlength(right_text)
        cx1 = W - M - rw - 14
        cx0 = cx1 - tw
        d.rounded_rectangle([cx0, 41, cx1, 79], radius=19, fill=chip_bg)
        put(d, (cx0 + cx1) / 2, 60, chip_text, 22, "Bold", chip_fg, anchor="mm")
    if not on_dark:
        d.line([(M, 100), (W - M, 100)], fill=divider or LINE, width=2)


def draw_footer(d, page, total, left_parts, line_fill=None):
    d.line([(M, FOOTER_Y), (W - M, FOOTER_Y)], fill=line_fill or LINE, width=2)
    x = M
    for s, wt, col in left_parts:
        x += put_w(d, x, 1278, s, 20, wt, col)
    put(d, W - M, 1276, f"{page:02d} / {total:02d}", 22, "Bold", INK2, anchor="ra")


def draw_form_chips(d, x, cy, form, size=20, gap=3, fs=13):
    """최근 5경기 W/D/L 뱃지. 그린 전체 폭을 반환한다."""
    cx = x
    for res in form[:5]:
        r = str(res).upper()
        col = FORM_COL.get(r, DRAW)
        d.rounded_rectangle([cx, cy - size / 2, cx + size, cy + size / 2], radius=4, fill=col)
        put(d, cx + size / 2, cy + 0.5, r, fs, "Bold", (255, 255, 255), anchor="mm")
        cx += size + gap
    return cx - x - gap if form else 0


# ------------------------------------------------------------------ 데이터 도우미
def load_leagues(data_dir=DATA_DIR):
    """리그별 latest*.json 을 읽는다. 남은 경기가 없는 파일(UEFA 휴식기 등)은 건너뛴다."""
    out = []
    for code, fname in LEAGUE_FILES:
        p = os.path.join(data_dir, fname)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fp:
            d = json.load(fp)
        if not (d.get("matches") or []):
            continue
        d.setdefault("_code", code)
        out.append(d)
    return out


def has_uefa(leagues):
    return any(str(d.get("_code") or "").startswith("uefa") for d in leagues)


def brand_text(leagues):
    return BRAND_UEFA if has_uefa(leagues) else BRAND


def brand_for_league(league):
    return BRAND_UEFA if str(league.get("_code") or "").startswith("uefa") else BRAND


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


def match_key(league, m):
    return f"{league['_code']}:{m['id']}"


def select_highlights(leagues, n=6):
    """표지 미리보기·`--limit` 용 핵심 경기.

    ① 리그별 빅매치(남은 경기 중 두 팀 Elo 합 최고)를 Elo 합이 큰 리그부터
    ② 남은 자리는 나머지 경기 중 모델-시장 배당 격차(|%p|)가 가장 큰 경기로 채운다.
    결과는 리그 순서(EPL → 라리가 → 세리에 A → 분데스리가 → UCL → UEL)로 묶고,
    리그 안에서만 킥오프 오름차순.
    """
    if not n or n <= 0:
        return []
    bigs = []
    for d in leagues:
        ms = d.get("matches") or []
        if not ms:
            continue
        best = max(ms, key=lambda m: (elo_sum(d, m), max(m["p"].values())))
        bigs.append({"league": d, "match": best, "tag": "리그 빅매치",
                     "why": f"남은 경기 중 두 팀 Elo 합 최고({elo_sum(d, best):.0f})"})
    bigs.sort(key=lambda p: (elo_sum(p["league"], p["match"]), max(p["match"]["p"].values())), reverse=True)
    picks = bigs[:n]
    chosen = {id(p["match"]) for p in picks}
    if len(picks) < n:
        rest = [(d, m) for d in leagues for m in (d.get("matches") or []) if id(m) not in chosen]
        rest.sort(key=lambda dm: (max_edge(dm[1]), elo_sum(dm[0], dm[1])), reverse=True)
        for d, m in rest:
            if len(picks) >= n:
                break
            edge = max_edge(m) * 100
            picks.append({"league": d, "match": m, "tag": f"최대 격차 {edge:.1f}%p",
                          "why": f"모델-시장 배당 격차 최대({edge:.1f}%p)"})
    picks.sort(key=pick_order_key)
    return picks


def build_picks(leagues, limit=None, fixtures=None):
    """생성할 경기 목록.

    · 기본(limit=None): 이번 라운드 남은 모든 경기(리그 파일에 있는 matches 전부)를
      리그 순서(EPL → 라리가 → 세리에 A → 분데스리가 → UCL → UEL)대로 묶고 리그 안에서 킥오프 순으로.
      표지 미리보기·`--limit` 기준 핵심 경기(6개)에는 안내 태그를 붙인다.
    · limit=N: 핵심 경기만 N개(`select_highlights`).
    · fixtures=[code:id]: 지정한 경기만.
    """
    if fixtures:
        want = {x.strip() for x in fixtures}
        picks = []
        for d in leagues:
            for m in d.get("matches") or []:
                if match_key(d, m) in want:
                    picks.append({"league": d, "match": m, "tag": "직접 지정", "why": ""})
        picks.sort(key=pick_order_key)
        return picks
    highlights = select_highlights(leagues, n=6)
    if limit is not None:
        return select_highlights(leagues, n=limit)
    tags = {match_key(p["league"], p["match"]): (p["tag"], p.get("why", "")) for p in highlights}
    picks = []
    for d in sorted(leagues, key=lambda x: league_rank(x.get("_code"))):
        for m in sorted(d.get("matches") or [], key=lambda m: m.get("kickoff_utc") or ""):
            tg, why = tags.get(match_key(d, m), ("", ""))
            picks.append({"league": d, "match": m, "tag": tg, "why": why})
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


def shap_top(m, k=5):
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


def market_first_sentence(note):
    """시장 배당 해설에서 첫 문장만 꺼낸다(카드 한 줄 해석용)."""
    s = (note or "").strip()
    if not s:
        return ""
    first = s.split(". ")[0].strip()
    if first and not first.endswith(".") and note.startswith(first) and len(note) > len(first):
        first += "."
    return first


def fmt_elo(v):
    try:
        return f"{round(float(v))}"
    except (TypeError, ValueError):
        return "—"


def form_text(form):
    return "-".join(str(x) for x in (form or [])) if form else "—"


def match_grounds(league, m):
    """경기 카드·본문이 함께 쓰는 판단 근거 묶음(모델별 확률 · λ 분해 · Elo·폼 · SHAP5 · 결장자 · 시장)."""
    e = m.get("explain") or {}
    lam = e.get("lam") or {}
    pi = pct_int(m["p"])
    uefa = bool(m.get("p_elo"))

    # ① 모델별 확률 (UEFA 는 Dixon-Coles+Elo · Elo 로지스틱 · LightGBM 3모델 동일가중 1/3)
    models = []
    if m.get("p_dc"):
        models.append({"key": "dc", "name": "Dixon-Coles+Elo" if uefa else "Dixon-Coles",
                       "sub": "1/3" if uefa else "통계 60%", "p": pct_int(m["p_dc"])})
    if m.get("p_elo"):
        models.append({"key": "elo", "name": "Elo 로지스틱", "sub": "1/3", "p": pct_int(m["p_elo"])})
    if m.get("p_lgbm"):
        models.append({"key": "lgbm", "name": "LightGBM", "sub": "1/3" if uefa else "AI 40%",
                       "p": pct_int(m["p_lgbm"])})

    # ② 기대득점(λ) 분해: 기준 × 공격 × 상대 수비 [× Elo] × 보정 = 최종 λ
    def side_lam(side):
        def g(key, default):
            v = (lam.get(key) or {}).get(side)
            return float(v) if v is not None else default
        final = (lam.get("final") or {}).get(side)
        if final is None:
            final = (m.get("lambda") or {}).get(side) or 0.0
        elo = None
        if lam.get("elo") and lam["elo"].get(side) is not None:
            elo = float(lam["elo"][side])
        return {"base": g("base", 0.0), "att": g("att", 1.0), "dfn": g("dfn", 1.0),
                "elo": elo, "adj": g("adj", 1.0), "final": float(final)}

    params = lam.get("params") or {}
    td = league.get("teams") or {}
    ht, at = td.get(m["home"]) or {}, td.get(m["away"]) or {}
    teams = {
        "h": {"ko": team_ko(league, m["home"]), "elo": ht.get("elo"), "form": list(ht.get("form") or [])},
        "a": {"ko": team_ko(league, m["away"]), "elo": at.get("elo"), "form": list(at.get("form") or [])},
    }

    # ⑤ 시장 배당 대비
    mk = e.get("market") or {}
    avail = bool(mk.get("available"))
    market = {
        "available": avail,
        "model": pi,
        "market": pct_int(mk["market"]) if avail else None,
        "edge": {k: float((mk.get("edge") or {}).get(k) or 0.0) for k in SIDES} if avail else None,
        "book": mk.get("book") or "DraftKings",
        "note": (mk.get("note") or "").strip() if avail else "",
        "line": market_first_sentence(mk.get("note") or "") if avail else "",
    }

    return {
        "uefa": uefa,
        "pi": pi,
        "models": models,
        "lam": {"h": side_lam("h"), "a": side_lam("a"),
                "gamma": float(params.get("gamma") or 0.0), "rho": float(params.get("rho") or 0.0)},
        "teams": teams,
        "shap": shap_top(m, 5),
        "market": market,
    }


def fmt_updated(leagues):
    vals = [str(d.get("updated_kst") or "") for d in leagues if d.get("updated_kst")]
    return max(vals) if vals else ""


def fmt_date_kr(now=None):
    now = now or datetime.now(KST)
    wd = "월화수목금토일"[now.weekday()]
    return f"{now.year}.{now.month:02d}.{now.day:02d} ({wd})"


# ------------------------------------------------------------------ 표지 카드
def cover_title_lines(leagues):
    if has_uefa(leagues):
        return ["유럽 4대 리그 & UEFA", "승부 예측 & 데이터 분석"]
    return ["유럽 4대 축구 리그", "승부 예측 & 데이터 분석"]


def cover_detail_line():
    return "모델별 확률 · 기대득점(λ) 분해 · TreeSHAP 상위 5 · 결장자 · 시장 배당 비교"


def cover_issue_line(covered):
    return f"이번 호 전체 {int(covered)}경기 상세 분석 수록"


def preview_note(highlights):
    n_big = sum(1 for p in highlights if p.get("tag") == "리그 빅매치")
    n_edge = len(highlights) - n_big
    bits = []
    if n_big:
        bits.append(f"리그 빅매치 {n_big}")
    if n_edge > 0:
        bits.append(f"모델-시장 최대 격차 {n_edge}")
    tail = (" — " + " · ".join(bits)) if bits else ""
    return f"핵심 미리보기 {len(highlights)}경기{tail}"


def render_cover(leagues, highlights, live, backtest, now=None, total=7, covered=None, brand=None):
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
    draw_header(img, d, hdr_right, on_dark=True, brand=brand or brand_text(leagues))

    x = M
    y = 138
    for i, col in enumerate((HOME, DRAW, AWAY)):
        d.rounded_rectangle([x + i * 22, y + 4, x + i * 22 + 14, y + 18], radius=4, fill=col)
    put(d, x + 76, y, "ROUND PREVIEW · 라운드 프리뷰", 25, "Bold", HOME_ON)

    # 제목 (두 줄, 폭에 맞춰 자동 크기)
    lines = cover_title_lines(leagues)
    hsize = fit_size(lines, CW, "Black", 88, 56)
    hy = 184
    for i, ln in enumerate(lines):
        put(d, M, hy + i * int(hsize * 1.14), ln, hsize, "Black", (255, 255, 255))

    sub1 = " · ".join([d_["league"]["ko"] for d_ in leagues])
    total_matches = int(covered) if covered is not None else sum(len(d_.get("matches") or []) for d_ in leagues)
    sy = hy + int(hsize * 1.14) * 2 + 18
    put(d, M, sy, f"{sub1} — 이번 라운드 {total_matches}경기", 25, "Medium", (201, 212, 233))
    put(d, M, sy + 36, cover_issue_line(total_matches), 27, "Bold", (240, 244, 252))
    put(d, M, sy + 74, cover_detail_line(), 21, "Medium", (170, 184, 211))

    # 이번 호 핵심 미리보기 (리그 순서대로 묶고 리그 안에서 킥오프 순)
    picks = sorted(list(highlights or []), key=pick_order_key)
    ly = sy + 112
    put(d, M, ly, preview_note(picks), 21, "Bold", (143, 160, 192))
    put(d, W - M, ly, "승 / 무 / 패 확률(%)", 21, "SemiBold", (143, 160, 192), anchor="ra")
    ly += 38
    if picks:
        row_h = min(46, (hero_h - 42 - ly) / max(1, len(picks)))
        f_time = font(19, "SemiBold")
        f_lg = font(19, "Bold")
        f_name = font(24, "SemiBold")
        f_pct = font(23, "Bold")
        time_w = max(f_time.getlength(p["match"].get("kst") or "") for p in picks) + 14
        lg_w = max(f_lg.getlength(p["league"]["league"]["ko"]) for p in picks) + 4 + 18 + 12
        pct_w = f_pct.getlength("100% · 100% · 100%") + 8
        lx = M + time_w
        nx = lx + lg_w
        name_max = (W - M) - pct_w - 18 - nx
        for i, p in enumerate(picks):
            m = p["match"]
            lg = p["league"]
            lg_theme = league_theme(lg)
            pi = pct_int(m["p"])
            yb = ly + i * row_h
            if i:
                d.line([(M, yb - 6), (W - M, yb - 6)], fill=(255, 255, 255, 34), width=1)
            put(d, M, yb + 8, m.get("kst") or "", 19, "SemiBold", (143, 160, 192))
            # 리그 컬러 점 + 리그명 (어두운 히어로 위에 밝게 뜨는 변형색)
            dot(d, lx + 4, yb + 19, 5, lg_theme["on_dark"])
            put(d, lx + 18, yb + 7, lg["league"]["ko"], 19, "Bold", lg_theme["on_dark"])
            name = ellipsize(f"{team_ko(lg, m['home'])} vs {team_ko(lg, m['away'])}", f_name, name_max)
            put(d, nx, yb + 4, name, 24, "SemiBold", (255, 255, 255))
            xs = W - M
            for key, col, suffix in (("a", AWAY_ON, ""), ("d", DRAW_ON, " · "), ("h", HOME_ON, " · ")):
                xs -= put_w(d, xs, yb + 6, f"{pi[key]}%{suffix}", 23, "Bold", col, anchor="ra")

    # ---------- 아래 밝은 영역 ----------
    y = 886
    # 리그별 라운드·경기 수 타일 (리그가 5개 이상이면 한 줄에 촘촘히) — 리그 테마 색 적용
    gap = 12
    n_lg = max(1, len(leagues))
    tw_ = (CW - gap * (n_lg - 1)) // n_lg
    for i, dd in enumerate(leagues):
        tx = M + i * (tw_ + gap)
        th = league_theme(dd)
        panel(d, tx, y, tx + tw_, y + 112, radius=20, fill=th["tint"], outline=th["edge"])
        d.rounded_rectangle([tx + 18, y + 10, tx + 18 + 34, y + 15], radius=2, fill=th["accent"])
        lg = dd["league"]
        ko = lg["ko"]
        if n_lg <= 4:
            ksz = 28
        else:
            ksz = fit_size([ko], tw_ - 28, "Bold", 22, 15)
        put(d, tx + 16, y + 20, ko, ksz, "Bold", th["accent"])
        put(d, tx + 16, y + 58, round_ko(dd), 21 if n_lg <= 4 else 18, "SemiBold", INK2)
        put(d, tx + 16, y + 84, f"남은 경기 {len(dd.get('matches') or [])}", 21 if n_lg <= 4 else 17, "Medium", INK3)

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
    put(d, M, fy + 62, "자체 앙상블 = 0.6 × Dixon-Coles + 0.4 × LightGBM · 부상·선발 보정 반영"
                       + (" · UEFA는 Elo 포함 3모델 1/3" if has_uefa(leagues) else ""),
        19, "Medium", INK3)
    put(d, W - M, fy + 60, f"01 / {total:02d}", 22, "Bold", INK2, anchor="ra")
    return img


# ------------------------------------------------------------------ 경기 카드
def render_match_card(league, m, idx, n_matches, page, total, tag=None,
                      league_pos=1, league_count=None):
    """경기 카드 1장. 리그 테마(바탕 틴트 · 상단 포인트 바 · 배지/말머리 색)를 적용한다.

    league_pos/league_count 는 그 리그 안에서의 순번·전체 경기 수 — 헤더에 [EPL 1/5] 로 표시.
    """
    theme = league_theme(league)
    accent = theme["accent"]
    if not league_count:
        league_count = max(1, len(league.get("matches") or []))
    img = Image.new("RGB", (W, H), theme["tint"])
    d = ImageDraw.Draw(img)
    pi = pct_int(m["p"])
    G = match_grounds(league, m)
    side_col = {"h": HOME, "d": DRAW_TXT, "a": AWAY}
    # 상단 포인트 바 = 리그 컬러
    d.rectangle([0, 0, W, 12], fill=accent)
    march = league_march(league, league_pos, league_count)
    draw_header(img, d, f"MATCH {idx} / {n_matches}", brand=brand_for_league(league),
                chip=(march, accent, (255, 255, 255)), divider=theme["edge"])

    def pnl(x0, y0, x1, y1, radius=20):
        panel(d, x0, y0, x1, y1, radius=radius, fill=CARD, outline=theme["edge"])

    # ---- 1) 리그·라운드 · 태그 · 킥오프
    y = 112
    lg_ko = league["league"]["ko"]
    label = f"{lg_ko} · {round_ko(league)}"
    f22 = font(22, "SemiBold")
    pw = f22.getlength(label) + 34
    d.rounded_rectangle([M, y, M + pw, y + 40], radius=20, fill=accent)
    put(d, M + pw / 2, y + 20, label, 22, "SemiBold", (255, 255, 255), anchor="mm")
    if tag:
        f21 = font(21, "SemiBold")
        tw_ = f21.getlength(tag) + 30
        tx = M + pw + 10
        d.rounded_rectangle([tx, y, tx + tw_, y + 40], radius=20, fill=CARD, outline=ACCENT, width=2)
        put(d, tx + tw_ / 2, y + 20, tag, 21, "SemiBold", ACCENT, anchor="mm")
    put(d, W - M, y + 20, f"{m.get('kst') or ''} KST", 26, "Bold", INK, anchor="rm")

    # ---- 2) 매치업
    home_ko, away_ko = G["teams"]["h"]["ko"], G["teams"]["a"]["ko"]
    nm_size = fit_size([home_ko, away_ko], 384, "ExtraBold", 50, 30)
    put(d, M, 160, "홈", 19, "Bold", HOME)
    put(d, W - M, 160, "원정", 19, "Bold", AWAY, anchor="ra")
    cy = 212
    put(d, M, cy, home_ko, nm_size, "ExtraBold", INK, anchor="lm")
    put(d, W - M, cy, away_ko, nm_size, "ExtraBold", INK, anchor="rm")
    dot(d, 540, cy, 28, INK)
    put(d, 540, cy, "VS", 22, "Bold", (255, 255, 255), anchor="mm")
    put(d, M, 240, m["home"], 18, "Medium", INK3)
    put(d, W - M, 240, m["away"], 18, "Medium", INK3, anchor="ra")

    # ---- 3) 승·무·패 확률 (앙상블 최종)
    ylab = 272
    dot(d, M + 5, ylab + 11, 5, HOME)
    put(d, M + 17, ylab, "홈승", 22, "SemiBold", INK2)
    f_lbl = font(22, "SemiBold")
    wd_lbl = f_lbl.getlength("무승부")
    dot(d, 540 - wd_lbl / 2 - 12, ylab + 11, 5, DRAW)
    put(d, 540, ylab, "무승부", 22, "SemiBold", INK2, anchor="ma")
    wa_lbl = f_lbl.getlength("원정승")
    dot(d, W - M - wa_lbl - 12, ylab + 11, 5, AWAY)
    put(d, W - M, ylab, "원정승", 22, "SemiBold", INK2, anchor="ra")

    ynum = 297
    put(d, M, ynum, f"{pi['h']}%", 56, "Black", HOME)
    put(d, 540, ynum, f"{pi['d']}%", 56, "Black", DRAW_TXT, anchor="ma")
    put(d, W - M, ynum, f"{pi['a']}%", 56, "Black", AWAY, anchor="ra")
    stacked_bar(d, M, 372, CW, 36, [(pi["h"], HOME), (pi["d"], DRAW), (pi["a"], AWAY)], gap=6, radius=10)

    # ---- 4) 기대득점(λ) · 최빈 스코어
    sy, sh = 420, 108
    pnl(M, sy, W - M, sy + sh, radius=22)
    lam = m.get("lambda") or {}
    put(d, M + 22, sy + 10, "기대득점 λ (홈 – 원정 · Dixon-Coles)", 19, "Medium", INK3)
    ly = sy + 64
    dot(d, M + 30, ly, 7, HOME)
    lh = float(lam.get("h") or 0)
    la = float(lam.get("a") or 0)
    x1 = M + 46
    w1 = put_w(d, x1, ly, f"{lh:.2f}", 36, "ExtraBold", HOME, anchor="lm")
    x2 = x1 + w1 + 12
    w2 = put_w(d, x2, ly, "–", 28, "Bold", INK3, anchor="lm")
    x3 = x2 + w2 + 12
    dot(d, x3 + 7, ly, 7, AWAY)
    put(d, x3 + 21, ly, f"{la:.2f}", 36, "ExtraBold", AWAY, anchor="lm")

    d.line([(536, sy + 16), (536, sy + sh - 16)], fill=LINE, width=2)
    put(d, 558, sy + 10, "최빈 스코어 Top 3 · Dixon-Coles", 19, "Medium", INK3)
    scores = (m.get("scores") or [])[:3]
    cx = 558
    chip_y = sy + 44
    chip_h = 44
    for s_ in scores:
        sc, sp = s_.get("s", ""), float(s_.get("p") or 0) * 100
        f_sc, f_sp = font(24, "ExtraBold"), font(18, "SemiBold")
        cwid = int(f_sc.getlength(sc) + 10 + f_sp.getlength(f"{sp:.1f}%") + 26)
        if cx + cwid > W - M - 18:
            break
        d.rounded_rectangle([cx, chip_y, cx + cwid, chip_y + chip_h], radius=12, fill=theme["chip"])
        put(d, cx + 13, chip_y + chip_h / 2, sc, 24, "ExtraBold", INK, anchor="lm")
        put(d, cx + 13 + f_sc.getlength(sc) + 10, chip_y + chip_h / 2 + 1, f"{sp:.1f}%", 18, "SemiBold", INK2, anchor="lm")
        cx += cwid + 8

    # ---- 5) 판단 근거 헤더
    hy = 540
    d.rounded_rectangle([M, hy + 5, M + 6, hy + 33], radius=3, fill=accent)
    put(d, M + 18, hy, "판단 근거", 30, "Black", INK)
    put(d, W - M, hy + 8, "왜 이 확률이 나왔나 — 모델 내부 계산", 19, "Medium", INK3, anchor="ra")

    y = 582
    GAP = 8

    # ---- ① 모델별 확률 비교 (좌) + ② Elo · 최근 5경기 폼 (우) — 2열 그리드
    models = G["models"]
    n_mod = max(1, len(models))
    hb1 = 72 + (n_mod - 1) * 28
    lx0, lx1 = M, M + 500
    pnl(lx0, y, lx1, y + hb1, radius=20)
    put(d, lx0 + 14, y + 10, "① 모델별 확률 비교", 19, "SemiBold", INK2)
    cols = (lx0 + 318, lx0 + 396, lx0 + 486)
    for cx_, lbl in zip(cols, ("홈승", "무승부", "원정승")):
        put(d, cx_, y + 12, lbl, 15, "SemiBold", INK3, anchor="ra")
    for i, md in enumerate(models):
        ry = y + 50 + i * 28
        nw = put_w(d, lx0 + 14, ry, md["name"], 20, "Bold", INK, anchor="lm")
        if md.get("sub"):
            put(d, lx0 + 14 + nw + 6, ry + 1, md["sub"], 15, "SemiBold", INK3, anchor="lm")
        best = max(SIDES, key=lambda k: md["p"][k])
        for k, cx_ in zip(SIDES, cols):
            put(d, cx_, ry, f"{md['p'][k]}%", 20, "ExtraBold" if k == best else "SemiBold",
                side_col[k], anchor="rm")

    rx0, rx1 = M + 512, W - M
    pnl(rx0, y, rx1, y + hb1, radius=20)
    put(d, rx0 + 14, y + 10, "② Elo · 최근 5경기 폼", 19, "SemiBold", INK2)
    chip_sz, chip_gap = 20, 3
    chips_w = 5 * chip_sz + 4 * chip_gap
    chips_x = rx1 - 14 - chips_w
    elo_right = chips_x - 10
    name_max = max(60, elo_right - 78 - (rx0 + 14))
    for i, key in enumerate(("h", "a")):
        ry = y + 50 + i * 28
        t = G["teams"][key]
        put(d, rx0 + 14, ry, ellipsize(t["ko"], font(19, "Bold"), name_max), 19, "Bold", INK, anchor="lm")
        put(d, elo_right, ry, f"Elo {fmt_elo(t.get('elo'))}", 19, "SemiBold", INK2, anchor="rm")
        if t.get("form"):
            draw_form_chips(d, chips_x, ry, t["form"], size=chip_sz, gap=chip_gap)
        else:
            put(d, chips_x, ry, "폼 정보 없음", 14, "Medium", INK3, anchor="lm")

    # ---- ② 기대득점(λ) 분해
    y += hb1 + GAP
    hb2 = 92
    pnl(M, y, W - M, y + hb2, radius=20)
    put(d, M + 14, y + 10, "② 기대득점(λ) 분해 — 기준 × 공격 × 상대 수비 × 보정", 19, "SemiBold", INK2)
    pg = G["lam"]
    rho_txt = f"{pg['rho']:.3f}".replace("-", "−")
    put(d, W - M - 14, y + 12,
        f"기준=리그 평균(홈은 홈 이점 γ +{pg['gamma']:.2f} 포함) · ρ {rho_txt}",
        15, "Medium", INK3, anchor="ra")
    for i, (key, side_lbl, col) in enumerate((("h", "홈", HOME), ("a", "원정", AWAY))):
        ry = y + 48 + i * 27
        t = G["teams"][key]
        L = pg[key]
        put(d, M + 14, ry, side_lbl, 17, "Bold", col, anchor="lm")
        put(d, M + 50, ry, ellipsize(t["ko"], font(20, "Bold"), 166), 20, "Bold", INK, anchor="lm")
        cx_ = M + 226
        cx_ += put_w(d, cx_, ry, "기준 ", 15, "SemiBold", INK3, anchor="lm")
        cx_ += put_w(d, cx_, ry, f"{L['base']:.2f}", 20, "Bold", INK, anchor="lm")
        for val, cap in ((L["att"], "공격"), (L["dfn"], "상대 수비")):
            cx_ += put_w(d, cx_, ry, " ×", 15, "SemiBold", INK3, anchor="lm")
            cx_ += put_w(d, cx_, ry, f"{val:.2f}", 20, "Bold", INK, anchor="lm")
            cx_ += put_w(d, cx_, ry, f" {cap}", 15, "Medium", INK3, anchor="lm")
        if L.get("elo") is not None:
            cx_ += put_w(d, cx_, ry, " ×", 15, "SemiBold", INK3, anchor="lm")
            cx_ += put_w(d, cx_, ry, f"{L['elo']:.2f}", 20, "Bold", INK, anchor="lm")
            cx_ += put_w(d, cx_, ry, " Elo", 15, "Medium", INK3, anchor="lm")
        cx_ += put_w(d, cx_, ry, " ×", 15, "SemiBold", INK3, anchor="lm")
        cx_ += put_w(d, cx_, ry, f"{L['adj']:.2f}", 20, "Bold", INK, anchor="lm")
        cx_ += put_w(d, cx_, ry, " 보정", 15, "Medium", INK3, anchor="lm")
        cx_ += put_w(d, cx_, ry, " = ", 15, "SemiBold", INK3, anchor="lm")
        put(d, cx_, ry, f"{L['final']:.2f}", 22, "Black", col, anchor="lm")

    # ---- ③ LightGBM TreeSHAP 상위 5개 지표
    y += hb2 + GAP
    top = G["shap"]
    rows_shap = max(1, len(top))
    hb3 = 67 + (rows_shap - 1) * 27
    pnl(M, y, W - M, y + hb3, radius=20)
    put(d, M + 14, y + 10, f"③ LightGBM TreeSHAP 상위 {len(top)}개 지표 — 기준 확률에서 밀어 올린 폭",
        19, "SemiBold", INK2)
    max_v = max([abs(t["val"]) for t in top] + [1e-9])
    bx0, bx1 = 566, 820
    for i, it in enumerate(top):
        ry = y + 46 + i * 27
        put(d, M + 14, ry, ellipsize(it["label"], font(20, "SemiBold"), 470), 20, "SemiBold", INK, anchor="lm")
        d.rounded_rectangle([bx0, ry - 4, bx1, ry + 4], radius=4, fill=LINE)
        bw = max(8, int((bx1 - bx0) * abs(it["val"]) / max_v))
        col = side_col[it["side"]]
        d.rounded_rectangle([bx0, ry - 4, bx0 + bw, ry + 4], radius=4, fill=col)
        txt = f"{OUTCOME_KO[it['side']]} {'+' if it['val'] >= 0 else '−'}{abs(it['val']) * 100:.1f}%p"
        put(d, W - M - 14, ry, txt, 20, "Bold", col, anchor="rm")

    # ---- ④ 결장자 요약
    y += hb3 + GAP
    team_lines = []

    def _absence_lines(max_names):
        out = []
        for team in (m["home"], m["away"]):
            ko, share, names = absence_line(league, team, max_names=max_names, nbsp=True)
            parts = [(f"{ko} 결손 {share * 100:.0f}%", 20, "Bold", INK if share < 0.10 else WARN),
                     (" — " + names, 19, "Regular", INK2)]
            out.append(rich_layout(parts, CW - 48))
        return out

    team_lines = _absence_lines(2)
    if sum(len(x) for x in team_lines) > 4:   # 자리가 모자라면 대표 1명씩만
        team_lines = _absence_lines(1)
    b_line_h = 27
    total_lines = sum(len(x) for x in team_lines)
    hb4 = 38 + b_line_h * total_lines + 8
    pnl(M, y, W - M, y + hb4, radius=20)
    put(d, M + 14, y + 10, "④ 결장자 요약 — 부상·징계로 빠지는 전력 (출전 가능 % 포함)", 19, "SemiBold", INK2)
    yy = y + 38
    for lines in team_lines:
        draw_rich_lines(d, M + 24, yy, lines, b_line_h)
        yy += b_line_h * len(lines)

    # ---- ⑤ 시장 배당 대비
    y += hb4 + GAP
    mk = G["market"]
    avail = mk["available"]
    head_txt = f"⑤ 시장 배당 대비 — {mk['book']} 마진 제거 (참고 기준)"
    if avail and mk["line"]:
        note_lines = wrap_text(mk["line"], font(19, "Regular"), CW - 48)
    else:
        note_lines = wrap_text("시장 배당 비교 자료가 없습니다.", font(19, "Regular"), CW - 48)
    note_lh = 26
    head_w = font(19, "SemiBold").getlength(head_txt)

    parts_d, wsum, delta_inline = None, 0.0, False
    if avail:
        ed = mk["edge"]
        parts_d = [("차이 ", 18, "SemiBold", INK2)]
        short = {"h": "홈", "d": "무", "a": "원정"}
        for k in SIDES:
            v = float(ed.get(k) or 0) * 100
            parts_d.append((f"{short[k]} {'+' if v >= 0 else '−'}{abs(v):.1f}%p", 18, "Bold", side_col[k]))
            if k != SIDES[-1]:
                parts_d.append((" · ", 18, "Bold", INK3))
        wsum = sum(font(sz, wt).getlength(t) for t, sz, wt, _ in parts_d)
        delta_inline = (head_w + 24 + wsum <= CW - 28)
    delta_extra = 26 if (avail and not delta_inline) else 0
    bars_h = 38 if avail else 0
    hb5 = 38 + delta_extra + bars_h + note_lh * len(note_lines) + 6
    pnl(M, y, W - M, y + hb5, radius=20)
    put(d, M + 14, y + 10, head_txt, 19, "SemiBold", INK2)
    if avail:
        if delta_inline:
            draw_rich_lines(d, W - M - 14 - wsum, y + 11, [parts_d], 26)
        else:
            draw_rich_lines(d, M + 14, y + 36, [parts_d], 26)
        by2 = y + 38 + delta_extra
        mi = mk["market"]
        put(d, M + 14, by2 + 5, "모델", 17, "SemiBold", INK2, anchor="lm")
        stacked_bar(d, M + 62, by2, CW - 76, 9, [(pi["h"], HOME), (pi["d"], DRAW), (pi["a"], AWAY)],
                    gap=4, radius=4)
        put(d, M + 14, by2 + 24, "시장", 17, "SemiBold", INK3, anchor="lm")
        stacked_bar(d, M + 62, by2 + 19, CW - 76, 9,
                    [(mi["h"], lighten(HOME, 0.45)), (mi["d"], lighten(DRAW, 0.5)), (mi["a"], lighten(AWAY, 0.45))],
                    gap=4, radius=4)
        ny = by2 + 38
    else:
        ny = y + 38
    for i, ln in enumerate(note_lines):
        put(d, M + 14, ny + i * note_lh, ln, 19, "Regular", INK2)
    end_y = y + hb5

    draw_footer(d, page, total, [
        (brand_for_league(league) + " · ", "Regular", INK3),
        (DASHBOARD_HOST, "SemiBold", ACCENT),
    ], line_fill=theme["edge"])
    return img, end_y


# ------------------------------------------------------------------ 안내 카드
def render_guide(leagues, live, backtest, total=7, qr_matrix=None, covered=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    ribbon(img, d, [(1, HOME), (1, DRAW), (1, AWAY)], h=12)
    draw_header(img, d, "READ ME", brand=brand_text(leagues))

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
    tabs_txt = "4대 리그 + UEFA 탭" if has_uefa(leagues) else "4대 리그 탭"
    put(d, M + 32, uy + 54 + usize + 26, f"{tabs_txt} · 경기별 '판단 근거 보기' · 용어 풀이", 22, "SemiBold", (201, 212, 233))
    n_cov = int(covered) if covered is not None else sum(len(dd.get("matches") or []) for dd in leagues)
    put(d, M + 32, uy + 54 + usize + 60, f"이번 호 전체 {n_cov}경기 상세 분석 · 선발 XI 반영 때마다 자동 갱신",
        21, "Medium", (150, 166, 196))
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
         "Elo·최근 xG·휴식일·승점 등 25~32개 지표를 학습한 트리 모델. TreeSHAP으로 상위 5개 기여도를 풉니다."),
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
    inj_desc = "라리가·세리에 A·분데스리가·UEFA 부상 · 징계" if has_uefa(leagues) else "라리가·세리에 A·분데스리가 부상 · 징계"
    srcs = [
        ("Football-Data.co.uk", "과거 경기 결과 · xG · 배당 이력", HOME),
        ("Fantasy Premier League", "부상 · 출전 가능률 · 일정 (공식 API)", DRAW_TXT),
        ("ESPN", "선발 XI · 경기별 배당(DraftKings) · 결과", AWAY),
        ("ClubElo", "구단별 Elo 전력 점수", HOME),
        ("SportsGambler", inj_desc, DRAW_TXT),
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
def _match_post_lines(league, m, tag=None, why=""):
    """경기 하나의 본문용 핵심 수치 묶음(텍스트·HTML 공용)."""
    e = m.get("explain") or {}
    G = match_grounds(league, m)
    pi = G["pi"]
    lam = G["lam"]
    mk = G["market"]
    lg_ko = league["league"]["ko"]
    rnd = round_ko(league)
    hk, ak = G["teams"]["h"]["ko"], G["teams"]["a"]["ko"]
    scores = m.get("scores") or []
    modal = ", ".join(f"{s['s']} ({float(s['p']) * 100:.1f}%)" for s in scores[:3])
    abs_rows = []
    for team in (m["home"], m["away"]):
        ko, share, names = absence_line(league, team, max_names=3)
        abs_rows.append(f"{ko} 결손 {share * 100:.0f}% — {names}")

    def lam_break(side, ko):
        L = lam[side]
        bits = [f"기준 {L['base']:.2f}", f"×{L['att']:.2f}(공격)", f"×{L['dfn']:.2f}(상대 수비)"]
        if L.get("elo") is not None:
            bits.append(f"×{L['elo']:.2f}(Elo)")
        bits += [f"×{L['adj']:.2f}(보정)", f"= {L['final']:.2f}"]
        return f"{ko} " + " ".join(bits)

    def team_form(key):
        t = G["teams"][key]
        return f"{t['ko']} Elo {fmt_elo(t.get('elo'))} · 최근 5경기 {form_text(t.get('form'))}"

    return {
        "league": lg_ko, "round": rnd, "kst": m.get("kst") or "",
        "home": hk, "away": ak, "home_en": m["home"], "away_en": m["away"],
        "pi": pi, "lam_h": float((m.get("lambda") or {}).get("h") or 0),
        "lam_a": float((m.get("lambda") or {}).get("a") or 0),
        "modal": modal, "tag": tag or "", "why": why or "",
        "models": G["models"], "uefa": G["uefa"],
        "lam_break_h": lam_break("h", hk), "lam_break_a": lam_break("a", ak),
        "lam_gamma": lam["gamma"], "lam_rho": lam["rho"],
        "lam_rho_txt": f"{lam['rho']:.3f}".replace("-", "−"),
        "form_h": team_form("h"), "form_a": team_form("a"),
        "shap": G["shap"], "absences": abs_rows,
        "summary": (e.get("summary") or "").strip(),
        "market_available": mk["available"],
        "market": mk["market"],
        "book": mk["book"],
        "edge": mk["edge"],
        "market_note": mk["note"],
        "market_line": mk["line"],
        "risks": e.get("risks") or [],
        "state": m.get("state") or e.get("state") or "",
    }


def _signed_pp(v):
    x = float(v) * 100
    return f"{'+' if x >= 0 else '−'}{abs(x):.1f}%p"


def build_post(leagues, picks, live, backtest, now=None, total_cards=7):
    now = now or datetime.now(KST)
    updated = fmt_updated(leagues)
    date_kr = fmt_date_kr(now)
    total_matches = sum(len(d.get("matches") or []) for d in leagues)

    # 리그 순서(EPL → 라리가 → 세리에 A → 분데스리가 → UCL → UEL)로 묶고 리그 안에서 킥오프 순
    entries = []
    for i in sorted(range(len(picks)), key=lambda k: pick_order_key(picks[k])):
        pk = picks[i]
        entries.append((pk, _match_post_lines(pk["league"], pk["match"], pk.get("tag"), pk.get("why", ""))))
    info = [it for _, it in entries]
    all_covered = len(info) == total_matches
    groups = []
    for pk, it in entries:
        if not groups or groups[-1][0].get("_code") != pk["league"].get("_code"):
            groups.append((pk["league"], []))
        groups[-1][1].append((pk, it))

    # 제목 후보 — 가장 무거운 경기(두 팀 Elo 합 최고)를 앞세운다
    head = None
    if entries:
        head = max(entries, key=lambda e: elo_sum(e[0]["league"], e[0]["match"]))[1]
    scope_txt = f"전체 {len(info)}경기" if all_covered else f"핵심 {len(info)}경기"
    if head:
        title = (f"유럽 4대 축구 리그 승부예측 — {head['home']} vs {head['away']} 등 "
                 f"{now.month}월 {now.day}일 라운드 {scope_txt} 확률·근거 분석")
    else:
        title = "유럽 4대 축구 리그 승부예측 — 이번 라운드 확률·근거 분석"

    # 태그(검색 노출용) — 네이버 스마트에디터 한도 30개
    base_tags = ["유럽축구", "축구승부예측", "축구데이터분석", "승부예측", "축구통계",
                 "EPL", "프리미어리그", "라리가", "세리에A", "분데스리가"]
    tail_tags = ["xG", "Elo", "주말축구", "유럽축구일정"]
    uniq_tags, seen = [], set()

    def add_tag(t):
        if t and t not in seen and len(uniq_tags) < 30:
            seen.add(t)
            uniq_tags.append(t)

    for t in base_tags:
        add_tag(t)
    for d in leagues:
        add_tag(d["league"]["ko"].replace(" ", ""))
    for t in tail_tags:
        add_tag(t)
    for it in info:
        for t in (it["home"], it["away"]):
            add_tag(t.replace(" ", ""))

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
             f"이 글에서는 {scope_txt} 모두의 <b>판단 근거</b>(모델별 확률 비교 · 기대득점(λ) 분해 · "
             f"Elo·최근 5경기 폼 · TreeSHAP 상위 5개 지표 · 결장자 · 시장 배당 비교)를 풀고, 마지막에 리그별 전체 일정·확률 표를 붙입니다.</p>")
    if live:
        h.append(f"<p class='note'>기준 시각: {esc(date_kr)} · 데이터 갱신 {esc(updated or '—')} KST · "
                 f"실전 누적 채점 {live['evaluated']}경기 {live['hits']}적중(적중률 {live['accuracy'] * 100:.1f}%, "
                 f"Log-loss {live['log_loss']:.4f}) — 표본이 적어 참고용입니다. "
                 f"백테스트 기준선: {backtest['n']:,}경기 Log-loss {backtest['log_loss']:.4f} · 적중률 {backtest['accuracy'] * 100:.1f}%.</p>" if backtest else
                 f"<p class='note'>기준 시각: {esc(date_kr)} · 데이터 갱신 {esc(updated or '—')} KST</p>")

    h.append(f"<p>📰 <b>카드뉴스 {total_cards}장</b>으로도 같은 내용을 정리했습니다 — 표지 1장 + 경기 {len(info)}장 + 대시보드 안내 1장.</p>")

    # 경기별 확률과 판단 근거 — 리그별 섹션으로 묶는다
    h.append(f"<h2>이번 라운드 {scope_txt} — 확률과 판단 근거</h2>")
    for gi, (lgd, items) in enumerate(groups, 1):
        lg_border = hex_color(league_theme(lgd)["accent"])
        h.append(f"<h2 style='border-left-color:{lg_border}'>{gi}. {esc(lgd['league']['ko'])} "
                 f"({esc(round_ko(lgd))} · {len(items)}경기)</h2>")
        for j, (pk, it) in enumerate(items, 1):
            march = league_march(pk["league"], j, len(items))
            h.append(f"<h3>{esc(march)} {esc(it['home'])} vs {esc(it['away'])} "
                     f"<span class='note'>· {esc(it['kst'])} KST</span></h3>")
            if it["tag"]:
                h.append(f"<p class='note'>선정 이유: {esc(it['tag'])}" + (f" — {esc(it['why'])}" if it["why"] else "") + "</p>")
            h.append("<table><tr><th></th><th>홈승</th><th>무승부</th><th>원정승</th></tr>")
            h.append(f"<tr><td class='l'><b>앙상블(최종)</b></td><td class='h'>{it['pi']['h']}%</td>"
                     f"<td class='d'>{it['pi']['d']}%</td><td class='a'>{it['pi']['a']}%</td></tr>")
            for md in it["models"]:
                sub = f" ({md['sub']})" if md.get("sub") else ""
                h.append(f"<tr><td class='l'>{esc(md['name'])}{esc(sub)}</td><td>{md['p']['h']}%</td>"
                         f"<td>{md['p']['d']}%</td><td>{md['p']['a']}%</td></tr>")
            if it["market_available"] and it["market"]:
                h.append(f"<tr><td class='l'>시장 배당 비교 ({esc(it['book'])}, 마진 제거)</td><td>{it['market']['h']}%</td>"
                         f"<td>{it['market']['d']}%</td><td>{it['market']['a']}%</td></tr>")
                ed = it["edge"]
                h.append("<tr><td class='l'>모델 − 시장 차이</td>" + "".join(
                    f"<td>{_signed_pp(ed[k])}</td>" for k in SIDES) + "</tr>")
            h.append("</table>")
            h.append(f"<p>⚽ <b>기대득점(λ)</b> {esc(it['home'])} {it['lam_h']:.2f} – {esc(it['away'])} {it['lam_a']:.2f} · "
                     f"<b>최빈 스코어</b> {esc(it['modal'])}</p>")
            h.append(f"<p class='note'><b>λ 분해</b> — 홈 {esc(it['lam_break_h'])} / 원정 {esc(it['lam_break_a'])} "
                     f"(Dixon-Coles 홈 이점 γ +{it['lam_gamma']:.2f} · 저득점 보정 ρ {it['lam_rho_txt']})</p>")
            h.append(f"<p class='note'><b>Elo · 최근 5경기</b> — 홈 {esc(it['form_h'])} / 원정 {esc(it['form_a'])}</p>")
            if it["summary"]:
                h.append(f"<blockquote>{esc(it['summary'])}</blockquote>")
            h.append("<p><b>판단 근거</b></p><ul>")
            if it["shap"]:
                sh = " / ".join(f"{esc(x['label'])} → {OUTCOME_KO[x['side']]} {_signed_pp(x['val'])}" for x in it["shap"])
                h.append(f"<li><b>LightGBM TreeSHAP 상위 {len(it['shap'])}개 지표</b>: {sh}</li>")
            for a in it["absences"]:
                h.append(f"<li><b>결장자</b>: {esc(a)}</li>")
            if it["edge"]:
                ed = it["edge"]
                h.append("<li><b>시장 배당 대비 차이</b>: " + " · ".join(
                    f"{OUTCOME_KO[k]} {_signed_pp(ed[k])}" for k in SIDES) + f" — {esc(it['market_note'])}</li>")
            if it["risks"]:
                h.append(f"<li><b>변수·리스크</b>: {esc(' / '.join(it['risks']))}</li>")
            h.append("</ul>")

    # 전체 일정 표
    h.append("<h2>4대 리그 전체 예정 경기 — 승·무·패 확률 요약</h2>")
    for d_ in sorted(leagues, key=lambda x: league_rank(x.get("_code"))):
        ms = sorted(d_.get("matches") or [], key=lambda m: m.get("kickoff_utc") or "")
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
             f"{total_matches}경기의 승·무·패 확률과 최빈 스코어를 계산했습니다. 이 글에서는 {scope_txt} 모두의 "
             "판단 근거(모델별 확률 비교 · 기대득점(λ) 분해 · Elo·최근 5경기 폼 · TreeSHAP 상위 5개 지표 · 결장자 · "
             "시장 배당 비교)를 풀고, 마지막에 리그별 전체 일정·확률 표를 붙입니다.")
    if live:
        line = (f"기준 시각: {date_kr} · 데이터 갱신 {updated or '—'} KST · 실전 누적 채점 {live['evaluated']}경기 "
                f"{live['hits']}적중(적중률 {live['accuracy'] * 100:.1f}%, Log-loss {live['log_loss']:.4f}) — 표본이 적어 참고용입니다.")
        if backtest:
            line += f" 백테스트 기준선: {backtest['n']:,}경기 Log-loss {backtest['log_loss']:.4f} · 적중률 {backtest['accuracy'] * 100:.1f}%."
        t.append(line)
    t.append("")
    t.append(f"※ 카드뉴스 {total_cards}장(표지 1 + 경기 {len(info)} + 대시보드 안내 1)을 함께 올렸습니다.")
    t.append("")
    t.append(f"■ 이번 라운드 {scope_txt} — 확률과 판단 근거")
    t.append("")
    for gi, (lgd, items) in enumerate(groups, 1):
        t.append(f"## {gi}. {lgd['league']['ko']} ({round_ko(lgd)} · {len(items)}경기)")
        t.append("")
        for j, (pk, it) in enumerate(items, 1):
            march = league_march(pk["league"], j, len(items))
            t.append(f"{march} {it['home']} vs {it['away']} · {it['kst']} KST")
            if it["tag"]:
                t.append(f"    · 선정 이유: {it['tag']}" + (f" — {it['why']}" if it["why"] else ""))
            t.append(f"    · 앙상블 확률(모델 최종): 홈승 {it['pi']['h']}% · 무승부 {it['pi']['d']}% · 원정승 {it['pi']['a']}%")
            for md in it["models"]:
                sub = f" {md['sub']}" if md.get("sub") else ""
                t.append(f"    · {md['name']}{sub}: 홈 {md['p']['h']}% · 무 {md['p']['d']}% · 원정 {md['p']['a']}%")
            if it["market_available"] and it["market"]:
                t.append(f"    · 시장 배당 비교({it['book']}, 마진 제거): 홈 {it['market']['h']}% · 무 {it['market']['d']}% · 원정 {it['market']['a']}%")
                t.append("    · 모델 − 시장 차이: " + " · ".join(f"{OUTCOME_KO[k]} {_signed_pp(it['edge'][k])}" for k in SIDES))
            t.append(f"    · 기대득점(λ): {it['home']} {it['lam_h']:.2f} – {it['away']} {it['lam_a']:.2f}")
            t.append(f"    · λ 분해: 홈 {it['lam_break_h']} / 원정 {it['lam_break_a']} (홈 이점 γ +{it['lam_gamma']:.2f} · ρ {it['lam_rho_txt']})")
            t.append(f"    · Elo·최근 5경기: 홈 {it['form_h']} / 원정 {it['form_a']}")
            t.append(f"    · 최빈 스코어 Top 3: {it['modal']}")
            if it["summary"]:
                t.append(f"    · 요약: {it['summary']}")
            t.append("    · 판단 근거")
            if it["shap"]:
                t.append(f"        - LightGBM TreeSHAP 상위 {len(it['shap'])}개 지표: " +
                         " / ".join(f"{x['label']} → {OUTCOME_KO[x['side']]} {_signed_pp(x['val'])}" for x in it["shap"]))
            for a in it["absences"]:
                t.append(f"        - 결장자: {a}")
            if it["edge"]:
                t.append("        - 시장 대비 차이: " + " · ".join(f"{OUTCOME_KO[k]} {_signed_pp(it['edge'][k])}" for k in SIDES) +
                         f" — {it['market_note']}")
            if it["risks"]:
                t.append(f"        - 변수·리스크: {' / '.join(it['risks'])}")
            t.append("")
    t.append("■ 4대 리그 전체 예정 경기 — 승·무·패 확률 요약")
    for d_ in sorted(leagues, key=lambda x: league_rank(x.get("_code"))):
        ms = sorted(d_.get("matches") or [], key=lambda m: m.get("kickoff_utc") or "")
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
             fixtures=None, now=None, limit=None):
    leagues = load_leagues(data_dir)
    if not leagues:
        raise SystemExit(f"latest*.json 을 찾지 못했습니다: {data_dir}")
    now = now or datetime.now(KST)
    picks = build_picks(leagues, limit=limit, fixtures=fixtures)
    if fixtures or limit is not None:
        highlights = picks[:6]
    else:
        highlights = select_highlights(leagues, n=6)
    live = aggregate_live(leagues)
    backtest = aggregate_backtest(leagues)
    total_cards = 1 + len(picks) + 1
    brand = brand_text(leagues)
    os.makedirs(out_dir, exist_ok=True)
    files = []
    card_files = {}
    # 리그 내 순서 말머리([EPL 1/5] …) — 리그별로 묶고 그 안에서 킥오프 순
    groups = group_picks_by_league(picks)
    pos_in_league = {}
    for _lg, items in groups:
        for j, pk in enumerate(items, 1):
            pos_in_league[match_key(pk["league"], pk["match"])] = (j, len(items))
    highlights = sorted(list(highlights), key=pick_order_key)

    if do_cards:
        img = render_cover(leagues, highlights, live, backtest, now=now, total=total_cards,
                           covered=len(picks), brand=brand)
        p = os.path.join(out_dir, "01_cover.png")
        img.save(p)
        files.append(p)
        for i, pk in enumerate(picks, 1):
            lpos, lcnt = pos_in_league.get(match_key(pk["league"], pk["match"]), (1, 1))
            img, end_y = render_match_card(pk["league"], pk["match"], i, len(picks), page=i + 1,
                                           total=total_cards, tag=pk["tag"],
                                           league_pos=lpos, league_count=lcnt)
            if end_y > CONTENT_LIMIT:
                raise RuntimeError(f"카드 내용이 너무 길어 하단을 넘칩니다: {pk['match']['home']} end_y={end_y}")
            name = f"{i + 1:02d}_match_{pk['league']['_code']}_{pk['match']['id']}.png"
            card_files[match_key(pk["league"], pk["match"])] = name
            p = os.path.join(out_dir, name)
            img.save(p)
            files.append(p)
        qr = make_qr(DASHBOARD_URL)
        img, end_y = render_guide(leagues, live, backtest, total=total_cards, qr_matrix=qr, covered=len(picks))
        if end_y > CONTENT_LIMIT:
            raise RuntimeError(f"안내 카드 내용이 너무 길어 하단을 넘칩니다: end_y={end_y}")
        p = os.path.join(out_dir, f"{total_cards:02d}_guide.png")
        img.save(p)
        files.append(p)
        # 재생성 때 이전 순서로 남은 카드 PNG(이름이 바뀐 파일)를 정리한다
        keep = {os.path.basename(f) for f in files}
        for fn in sorted(os.listdir(out_dir)):
            if re.match(r"^\d{2}_(cover|match_.+|guide)\.png$", fn) and fn not in keep:
                os.remove(os.path.join(out_dir, fn))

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

    def _pick_entry(pk):
        m = pk["match"]
        g = match_grounds(pk["league"], m)
        entry = {
            "league": pk["league"]["league"]["ko"],
            "code": pk["league"]["_code"],
            "fixture_id": m["id"],
            "kickoff_kst": m.get("kst"),
            "home": m["home"], "away": m["away"],
            "home_ko": g["teams"]["h"]["ko"], "away_ko": g["teams"]["a"]["ko"],
            "p": g["pi"],
            "p_dc": g["models"][0]["p"] if g["models"] else None,
            "p_lgbm": next((x["p"] for x in g["models"] if x["key"] == "lgbm"), None),
            "p_elo": next((x["p"] for x in g["models"] if x["key"] == "elo"), None),
            "models": [{"key": x["key"], "name": x["name"], "weight": x["sub"], "p": x["p"]} for x in g["models"]],
            "lambda": {"h": round(float((m.get("lambda") or {}).get("h") or 0), 2),
                       "a": round(float((m.get("lambda") or {}).get("a") or 0), 2)},
            "shap": [{"label": x["label"], "side": x["side"], "pp": round(x["val"] * 100, 1)} for x in g["shap"]],
            "market_available": g["market"]["available"],
            "edge": ({k: round(v * 100, 1) for k, v in g["market"]["edge"].items()} if g["market"]["available"] else None),
            "tag": pk["tag"], "why": pk.get("why", ""),
        }
        lpos, lcnt = pos_in_league.get(match_key(pk["league"], m), (1, 1))
        entry["league_pos"] = lpos
        entry["league_count"] = lcnt
        entry["march"] = league_march(pk["league"], lpos, lcnt)
        fname = card_files.get(match_key(pk["league"], m))
        if fname:
            entry["file"] = fname
        return entry

    manifest = {
        "generated_at_kst": now.strftime("%Y-%m-%d %H:%M:%S"),
        "data_updated_kst": fmt_updated(leagues),
        "cards": total_cards,
        "matches": len(picks),
        "league_order": [lg["league"]["ko"] for lg, _items in groups],
        "picks": [_pick_entry(pk) for pk in picks],
        "highlights": [
            {"league": pk["league"]["league"]["ko"], "code": pk["league"]["_code"],
             "fixture_id": pk["match"]["id"], "kickoff_kst": pk["match"].get("kst"),
             "home": pk["match"]["home"], "away": pk["match"]["away"],
             "tag": pk["tag"], "why": pk.get("why", "")}
            for pk in highlights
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
    return {"files": files, "picks": picks, "highlights": highlights, "post": post, "manifest": manifest}


def main(argv=None):
    ap = argparse.ArgumentParser(description="네이버 블로그용 축구 승부예측 카드뉴스 PNG + 본문 생성")
    ap.add_argument("--out", default=DEFAULT_OUT, help="출력 폴더 (기본: downloads/blog_cards_sample)")
    ap.add_argument("--data", default=DATA_DIR, help="latest*.json 이 있는 폴더")
    ap.add_argument("--cards-only", action="store_true", help="PNG 카드만 생성")
    ap.add_argument("--posts-only", action="store_true", help="본문(txt/html)만 생성")
    ap.add_argument("--limit", type=int, default=None,
                    help="핵심 경기(빅매치·최대 격차) N개만 생성. 기본은 이번 라운드 남은 전 경기")
    ap.add_argument("--fixture", action="append", default=None,
                    help="경기 직접 지정: 예) eng.1:151 (여러 번 지정 가능)")
    args = ap.parse_args(argv)
    do_cards = not args.posts_only
    do_posts = not args.cards_only
    res = generate(args.out, args.data, do_cards=do_cards, do_posts=do_posts,
                   fixtures=args.fixture, limit=args.limit)
    for f in res["files"]:
        print("saved", f)
    for i, pk in enumerate(res["picks"], 1):
        m = pk["match"]
        march = res["manifest"]["picks"][i - 1].get("march", "")
        print(f"pick {i}: {march} [{pk['league']['league']['ko']}] {m['home']} vs {m['away']} "
              f"({m.get('kst')}) — {pk['tag'] or '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
