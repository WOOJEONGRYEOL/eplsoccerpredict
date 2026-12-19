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

# 라리가(esp.1)·세리에 A(ita.1) ESPN 표기 -> Football-Data 표기
ESPN2FD_ESP = {
    "Barcelona": "Barcelona", "Celta Vigo": "Celta", "Real Madrid": "Real Madrid",
    "Racing Santander": "Santander", "Espanyol": "Espanol", "Real Sociedad": "Sociedad",
    "Deportivo": "La Coruna", "Athletic Club": "Ath Bilbao", "Valencia": "Valencia",
    "Alavés": "Alaves", "Osasuna": "Osasuna", "Málaga": "Malaga",
    "Rayo Vallecano": "Vallecano", "Villarreal": "Villarreal", "Sevilla": "Sevilla",
    "Real Betis": "Betis", "Atlético Madrid": "Ath Madrid", "Levante": "Levante",
    "Getafe": "Getafe", "Elche": "Elche",
}
ESPN2FD_ITA = {
    "AC Milan": "Milan", "AS Roma": "Roma", "Atalanta": "Atalanta", "Bologna": "Bologna",
    "Fiorentina": "Fiorentina", "Internazionale": "Inter", "Juventus": "Juventus",
    "Lazio": "Lazio", "Lecce": "Lecce", "Napoli": "Napoli", "Parma": "Parma",
    "Udinese": "Udinese", "Torino": "Torino", "Como": "Como", "Cagliari": "Cagliari",
    "Genoa": "Genoa", "Sassuolo": "Sassuolo", "Monza": "Monza",
    "Frosinone": "Frosinone", "Venezia": "Venezia",
}
# SportsGambler 팀 표기 -> Football-Data 표기
SG2FD_ESP = {
    "Alavés": "Alaves", "Athletic Club": "Ath Bilbao", "Atlético Madrid": "Ath Madrid",
    "Barcelona": "Barcelona", "Celta Vigo": "Celta", "Deportivo": "La Coruna",
    "Elche": "Elche", "Espanyol": "Espanol", "Getafe": "Getafe", "Levante": "Levante",
    "Málaga": "Malaga", "Osasuna": "Osasuna", "Racing Club": "Santander",
    "Rayo Vallecano": "Vallecano", "Real Betis": "Betis", "Real Madrid": "Real Madrid",
    "Real Sociedad": "Sociedad", "Sevilla": "Sevilla", "Valencia": "Valencia",
    "Villarreal": "Villarreal",
}
SG2FD_ITA = {
    "AC Milan": "Milan", "Atalanta": "Atalanta", "Bologna": "Bologna", "Cagliari": "Cagliari",
    "Como": "Como", "Fiorentina": "Fiorentina", "Frosinone": "Frosinone", "Genoa": "Genoa",
    "Inter Milan": "Inter", "Juventus": "Juventus", "Lazio": "Lazio", "Lecce": "Lecce",
    "Monza": "Monza", "Napoli": "Napoli", "Parma": "Parma", "Roma": "Roma",
    "Sassuolo": "Sassuolo", "Torino": "Torino", "Udinese": "Udinese", "Venezia": "Venezia",
}

# 독일 분데스리가(ger.1) ESPN 표기 -> Football-Data D1.csv 표기
# 2026-27 18개 팀에 더해 2021-22 ~ 2025-26 시즌에 나왔던 승격·강등 팀까지 넣는다
# (ESPN ger.1 scoreboard 의 team.displayName 실측값 기준).
ESPN2FD_GER = {
    "1. FC Heidenheim 1846": "Heidenheim", "1. FC Union Berlin": "Union Berlin",
    "Arminia Bielefeld": "Bielefeld", "Bayer Leverkusen": "Leverkusen",
    "Bayern Munich": "Bayern Munich", "Borussia Dortmund": "Dortmund",
    "Borussia Mönchengladbach": "M'gladbach", "Eintracht Frankfurt": "Ein Frankfurt",
    "FC Augsburg": "Augsburg", "FC Cologne": "FC Koln", "Hamburg SV": "Hamburg",
    "Hertha Berlin": "Hertha", "Holstein Kiel": "Holstein Kiel", "Mainz": "Mainz",
    "RB Leipzig": "RB Leipzig", "SC Freiburg": "Freiburg", "SC Paderborn 07": "Paderborn",
    "SV Darmstadt 98": "Darmstadt", "SV Elversberg": "Elversberg", "Schalke 04": "Schalke 04",
    "SpVgg Greuther Fürth": "Greuther Furth", "St. Pauli": "St Pauli",
    "TSG Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart", "VfL Bochum": "Bochum",
    "VfL Wolfsburg": "Wolfsburg", "Werder Bremen": "Werder Bremen",
}
# SportsGambler(https://www.sportsgambler.com/injuries/football/germany-bundesliga/)
# 팀 표기 -> Football-Data 표기 (2026-27 18개 팀 — 페이지에 실제로 올라오는 이름 그대로).
SG2FD_GER = {
    "Augsburg": "Augsburg", "B. M'gladbach": "M'gladbach", "Bayern Munich": "Bayern Munich",
    "Dortmund": "Dortmund", "Elversberg": "Elversberg", "FC Koln": "FC Koln",
    "Frankfurt": "Ein Frankfurt", "Freiburg": "Freiburg", "Hamburger SV": "Hamburg",
    "Hoffenheim": "Hoffenheim", "Leverkusen": "Leverkusen", "Mainz 05": "Mainz",
    "Paderborn": "Paderborn", "RB Leipzig": "RB Leipzig", "Schalke 04": "Schalke 04",
    "Stuttgart": "Stuttgart", "Union Berlin": "Union Berlin", "Werder Bremen": "Werder Bremen",
}

# 리그 메타데이터 — EPL(eng.1)은 기존 파이프라인 그대로, 나머지는 같은 구조에 소스만 교체
LEAGUES = {
    "eng.1": {
        "code": "eng.1", "key": "epl", "name": "EPL", "ko": "EPL", "full_ko": "프리미어리그",
        "fd": "E0", "country": "ENG", "history": "history.csv", "elo": "elo_eng.csv",
        "latest": "latest.json", "backtest": None, "inj_source": "FPL",
        "espn2fd": ESPN2FD, "fd_url": "https://www.football-data.co.uk/englandm.php",
        "espn_url": "https://www.espn.com/soccer/league/_/name/eng.1",
    },
    "esp.1": {
        "code": "esp.1", "key": "laliga", "name": "라리가", "ko": "라리가", "full_ko": "스페인 라리가",
        "fd": "SP1", "country": "ESP", "history": "history_esp.csv", "elo": "elo_esp.csv",
        "latest": "latest_esp1.json", "backtest": "backtest_esp1.json", "inj_source": "SportsGambler",
        "espn2fd": ESPN2FD_ESP, "fd_url": "https://www.football-data.co.uk/spainm.php",
        "espn_url": "https://www.espn.com/soccer/league/_/name/esp.1",
        "sg_url": "https://www.sportsgambler.com/injuries/football/spain-la-liga/",
        "sg_slug": "spain-la-liga", "sg2fd": SG2FD_ESP,
    },
    "ita.1": {
        "code": "ita.1", "key": "seriea", "name": "세리에 A", "ko": "세리에 A", "full_ko": "이탈리아 세리에 A",
        "fd": "I1", "country": "ITA", "history": "history_ita.csv", "elo": "elo_ita.csv",
        "latest": "latest_ita1.json", "backtest": "backtest_ita1.json", "inj_source": "SportsGambler",
        "espn2fd": ESPN2FD_ITA, "fd_url": "https://www.football-data.co.uk/italym.php",
        "espn_url": "https://www.espn.com/soccer/league/_/name/ita.1",
        "sg_url": "https://www.sportsgambler.com/injuries/football/italy-serie-a/",
        "sg_slug": "italy-serie-a", "sg2fd": SG2FD_ITA,
    },
    "ger.1": {
        "code": "ger.1", "key": "bundesliga", "name": "분데스리가", "ko": "분데스리가", "full_ko": "독일 분데스리가",
        "fd": "D1", "country": "GER", "history": "history_ger.csv", "elo": "elo_ger.csv",
        "latest": "latest_ger1.json", "backtest": "backtest_ger1.json", "inj_source": "SportsGambler",
        "espn2fd": ESPN2FD_GER, "fd_url": "https://www.football-data.co.uk/germanym.php",
        "espn_url": "https://www.espn.com/soccer/league/_/name/ger.1",
        "sg_url": "https://www.sportsgambler.com/injuries/football/germany-bundesliga/",
        "sg_slug": "germany-bundesliga", "sg2fd": SG2FD_GER,
    },
}
LEAGUE_ORDER = ["eng.1", "esp.1", "ita.1", "ger.1"]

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
    # 스페인 라리가
    "Alaves": "알라베스", "Ath Bilbao": "아틀레틱 빌바오", "Ath Madrid": "아틀레티코 마드리드",
    "Barcelona": "바르셀로나", "Betis": "레알 베티스", "Celta": "셀타 비고",
    "Elche": "엘체", "Espanol": "에스파뇰", "Getafe": "헤타페",
    "La Coruna": "데포르티보 라코루냐", "Levante": "레반테", "Malaga": "말라가",
    "Osasuna": "오사수나", "Real Madrid": "레알 마드리드", "Santander": "라싱 산탄데르",
    "Sevilla": "세비야", "Sociedad": "레알 소시에다드", "Valencia": "발렌시아",
    "Vallecano": "라요 바예카노", "Villarreal": "비야레알",
    # 이탈리아 세리에 A
    "Atalanta": "아탈란타", "Bologna": "볼로냐", "Cagliari": "칼리아리", "Como": "코모",
    "Fiorentina": "피오렌티나", "Frosinone": "프로시노네", "Genoa": "제노아",
    "Inter": "인터 밀란", "Juventus": "유벤투스", "Lazio": "라치오", "Lecce": "레체",
    "Milan": "AC 밀란", "Monza": "몬차", "Napoli": "나폴리", "Parma": "파르마",
    "Roma": "AS 로마", "Sassuolo": "사수올로", "Torino": "토리노", "Udinese": "우디네세",
    "Venezia": "베네치아",
    # 독일 분데스리가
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
