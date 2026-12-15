"""공통 설정: 경로, 팀명 표준화, 모델 상수.

팀명 표기는 Football-Data.co.uk 표기를 표준으로 삼는다(기존 epl-model 과 동일).
"""
from __future__ import annotations

import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
HISTORY = os.path.join(DATA, "history.csv")
ELO = os.path.join(DATA, "elo_eng.csv")
CALIB = os.path.join(DATA, "xg_calibration.json")
LATEST_JSON = os.path.join(DATA, "latest.json")
INDEX_HTML = os.path.join(BASE, "index.html")
# 외부 API 실패(403 등) 시 되돌아갈 마지막 성공 응답 캐시 — 저장소에는 올리지 않는다.
CACHE = os.path.join(DATA, "cache")
FPL_BOOT_CACHE = os.path.join(CACHE, "fpl_bootstrap.json")
FPL_FIX_CACHE = os.path.join(CACHE, "fpl_fixtures.json")

# FPL API 팀명 -> Football-Data 표기
FPL2FD = {
    "Man Utd": "Man United", "Spurs": "Tottenham", "Man City": "Man City",
    "Coventry City": "Coventry", "Hull City": "Hull", "Ipswich Town": "Ipswich",
    "Nott'm Forest": "Nott'm Forest", "Wolves": "Wolves", "Newcastle": "Newcastle",
    "West Ham": "West Ham", "Sheffield Utd": "Sheffield United",
    "Brighton": "Brighton", "Bournemouth": "Bournemouth",
}

# ESPN 표기 -> Football-Data 표기
ESPN2FD = {
    "Arsenal": "Arsenal", "Aston Villa": "Aston Villa", "AFC Bournemouth": "Bournemouth",
    "Brentford": "Brentford", "Brighton & Hove Albion": "Brighton", "Chelsea": "Chelsea",
    "Coventry City": "Coventry", "Crystal Palace": "Crystal Palace", "Everton": "Everton",
    "Fulham": "Fulham", "Hull City": "Hull", "Ipswich Town": "Ipswich",
    "Leeds United": "Leeds", "Liverpool": "Liverpool", "Manchester City": "Man City",
    "Manchester United": "Man United", "Newcastle United": "Newcastle",
    "Nottingham Forest": "Nott'm Forest", "Tottenham Hotspur": "Tottenham",
    "Sunderland": "Sunderland", "Wolverhampton Wanderers": "Wolves",
    "West Ham United": "West Ham", "Sheffield United": "Sheffield United",
}

# 한글 팀명 (대시보드 표시용)
KO_NAME = {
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
}

BADGE = "https://resources.premierleague.com/premierleague/badges/70/t{code}.png"

# ---- 모델 상수 -------------------------------------------------------------
# Dixon-Coles 시간 감쇠(일당) — epl-model 백테스트와 동일(반감기 약 385일)
XI = 0.0018
# 홈 어드밴티지 초기값(Elo 스케일)
HA_ELO = 70.0
# LightGBM + Dixon-Coles 블렌드 가중치(라이트GBM 비중).
# epl-model 6시즌 2,040경기 out-of-sample에서 w=0.4 가 log-loss 0.9836 으로 최소.
BLEND_W = 0.4
# 부상/선발 보정 강도
INJURY_POWER = 0.5
LINEUP_POWER = 0.6
ADJ_CLIP = (0.85, 1.15)

# 학습에 쓰는 시즌(워밍업 2시즌 제외)
TRAIN_SEASONS = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
