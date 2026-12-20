# 축구 승부예측 대시보드 (EPL · 라리가 · 세리에 A · 분데스리가 · UEFA 챔피언스리그 · 유로파리그)

**프리미어리그(EPL) · 스페인 라리가 · 이탈리아 세리에 A · 독일 분데스리가**와
**UEFA 챔피언스리그 · UEFA 유로파리그** 팀의 **다음 라운드 승/무/패 확률·기대득점·스코어 분포**를
해외 공개 지표로 계산해 자동 갱신하는 GitHub Pages 대시보드. 헤더 아래 탭으로 리그를 바꾼다.

- 대시보드: <https://woojeongryeol.github.io/eplsoccerpredict/>
- 기반 모델·백테스트(EPL): `/workspace/epl-model` (6시즌 2,040경기 워크포워드 검증)
- 라리가·세리에 A·분데스리가 백테스트: `python3 -m pipeline.backtest esp.1 ita.1 ger.1` → `data/backtest_*.json` (분데스리가 1,341경기: 앙상블 log-loss 0.9951·적중률 51.7% vs 시장 0.9726·53.5%)

## 무엇을 반영하나

| 소스 | 쓰는 값 | 비고 |
|---|---|---|
| Football-Data.co.uk `E0.csv` | 결과, 경기별 xG(Opta) | Understat 스케일로 선형 보정(`data/xg_calibration.json`, 중첩 2024-25 380경기) |
| FPL 공식 API | 선수 상태(`status`), `chance_of_playing_next_round`, `news`, 시즌 xGI | 부상·출전 불확실·징계 → 팀 결손 전력 비중 |
| FPL 공식 API | 다가오는 라운드 일정·킥오프 | KST 변환 표시 |
| ESPN 공개 API | 경기 1시간 전 선발 XI·포메이션, DraftKings 참고 배당 | 선발 공개 시 '선발 반영' 2차 업데이트 |
| ClubElo 미러 | 일자별 Elo(클럽) | api.clubelo.com 직접 접속 불가 → 미러 사용, 2026-09-01 이후는 동일 규칙으로 연장 |
| Football-Data `SP1.csv`·`I1.csv`·`D1.csv` | 라리가·세리에 A·분데스리가 결과·슈팅·코너·배당(2026-27 은 xG 포함) | 2021-22~2026-27 6시즌. 2025-26 이전 공개 xG 가 없어 `0.22×유효슈팅 + 0.07×그 외 슈팅` 추정 xG 사용(2026-27 실제 HxG/AxG 와 맞춤) |
| ESPN `esp.1`·`ita.1`·`ger.1` | 라리가·세리에 A·분데스리가 일정·선발 XI·포메이션·배당 | EPL 과 같은 방식, 경기 ID 는 ESPN event id |
| SportsGambler 부상·징계 | 라리가·세리에 A·분데스리가(`germany-bundesliga`) 결장 사유·복귀일·포지션·경기/골/도움 | 결장(부상·징계)=0% · 의심=50% 가중치 → 팀 결손 전력 비율 |

데이터 출처 링크: [Football-Data.co.uk](https://www.football-data.co.uk/englandm.php)(과거 경기 결과·xG·배당 이력) ·
[Fantasy Premier League](https://fantasy.premierleague.com/)(부상·출전가능률·xGI·일정) ·
[ESPN EPL](https://www.espn.com/soccer/league/_/name/eng.1)(선발 XI·실시간 배당·결과) ·
[ClubElo](http://clubelo.com/)(구단별 Elo 전력 점수). 대시보드 푸터에도 같은 링크와 역할을 적어 둔다.

### 소스 장애 대비

- **FPL** 이 `403 Forbidden` 등으로 막히면 ① `data/cache/fpl_*.json`(마지막 성공 응답) →
  ② `data/latest.json` 의 부상·일정 정보 순서로 대체해 `publish.sh` 가 중단되지 않는다.
  대체한 실행은 부제에 `일부 소스 대체` 로 표시되고, 선발 XI 비율 보정만 빠진다.
  (ESPN 선발·배당은 정상 수집)

## 모델

Dixon-Coles 와 LightGBM 은 **베팅 사이트가 아니라 이 저장소가 직접 학습·실행하는 두 가지 예측 모델**이다.
시장 배당(DraftKings)은 실제 베팅 업체가 매긴 값으로, 두 모델의 확률과 비교하는 참고값일 뿐이다.
대시보드 상단의 접이식 **⚙️ 모델 원리·공식 & 출처** 에 아래 공식을 그대로 적어 두었다.

1. **Dixon-Coles(득점 통계 모델)**(시간감쇠 xi=0.0018, 반감기 약 385일) — 팀 공격/수비 강도로
   기대득점(λ_home, λ_away)과 스코어 확률행렬을 만든다.
   `λ_홈 = exp(공격력_홈 + 수비력_원정 + 홈이점 γ)`, `λ_원정 = exp(공격력_원정 + 수비력_홈)`,
   `P(i,j) = τ(i,j; λ_홈, λ_원정, ρ)·Poisson(i;λ_홈)·Poisson(j;λ_원정)` — τ 는 0-0·1-0·0-1·1-1 네
   스코어의 저득점 보정(ρ). 학습 가중치는 `exp(-ξ·경과일)`. 최근 50경기 홀드아웃에서
   xi 0.0018 / 0.0035 / 0.0055 / 0.008 의 log-loss 가 1.0421 / 1.0470 / 1.0533 / 1.0580 로
   기존 백테스트 튜닝값이 가장 좋았다. 원 논문: Dixon & Coles (1997), JRSS-C,
   [doi:10.1111/1467-9876.00065](https://doi.org/10.1111/1467-9876.00065).
2. **LightGBM(AI 지표 모델)** — Elo(as-of), 최근 5·10경기 xG·득실·승점, 홈/원정 분리 폼, 휴식일,
   시즌 승점, xG 매치업 등 32개 피처. 최근 경기 가중(반감기 900일). GBDT 250그루(학습률 0.02)에
   `softmax` 를 적용해 승·무·패 확률을 낸다(`F(x)=Σ η·h_m(x)`). 시장 배당은 피처가 아니다.
   문서: <https://lightgbm.readthedocs.io/>.
3. **앙상블** = 0.6 × Dixon-Coles + 0.4 × LightGBM.
   6시즌 2,040경기 out-of-sample log-loss: 앙상블 **0.9836**, Dixon-Coles 0.9913,
   LightGBM(지표만) 0.9943, 시장 배당(마감) 0.9616.

### UEFA 챔피언스리그 · 유로파리그 (`uefa.champions` · `uefa.europa`)

- 백테스트(`/workspace/uefa-backtest`, 2021-22~2026-27 시즌 월별 walk-forward)와 같은 방식으로 계산한다.
  **90분 정규시간 승·무·패** 기준 — 연장·승부차기 골은 ESPN summary 의 keyEvents(period 1·2) 또는
  linescores(전·후반 합)로 따로 뽑아 제외한다.
- **하이브리드 Elo**: ClubElo 미러(클럽 필터)를 그대로 쓰고, ClubElo 가 다루지 않는 구단은
  UEFA 경기 결과로 계산한 자체 Elo(K=20, 홈 보정 60)를 웜업(2021년 이전) ClubElo 매칭쌍으로
  선형 보정(`a0 + b·int_elo`)한 값으로 대체한다.
- **모델**: Dixon-Coles+Elo(ξ=0.0008, L2=0.2, 1500일 창) · Elo 로지스틱(하이브리드) ·
  LightGBM(46 지표) **3모델 동일가중(1/3씩) 앙상블**. 학습은 UCL·UEL·UECL 과거 경기 전체(`data/uefa_history.csv`).
  백테스트: UCL log-loss **0.9146**·적중률 58.77% (시장 0.8883·60.98%, 861경기) /
  UEL **0.9805**·54.69% (시장 0.9372·58.39%, 907경기).
- 데이터: ESPN `uefa.champions`·`uefa.europa`(일정·90분 결과·선발 XI·배당), SportsGambler(`uefa-champions-league`·`uefa-europa-league`, 부상·징계), ClubElo.
- 휴식기(다가오는 경기 0건)에도 정상 완료하며, 탭에 다음 라운드(7R 1월 말 재개) 안내와
  백테스트 기준선·최근 채점 요약을 보여 준다. ESPN 에 일정이 잡히면 자동으로 예측·선발 라인업이 올라온다.
- 이력·아카이브: `data/uefa_history.csv`, `data/latest_ucl.json` · `data/latest_uel.json`,
  `predictions_archive.json` · `predictions_results.json` 의 `leagues.uefa.champions` · `leagues.uefa.europa`.
4. **부상·선발 보정** — 팀 결손 전력 비중 `Σ(1-출전가능률)×선수 기여도 / Σ기여도` 와
   선발 XI 전력비를 λ 에 반영(리그 평균 대비, 제곱근 감쇠, 최대 ±15%).

## 누적 적중도 (Live Track Record)

킥오프 전 예측을 **고정 기록**해 두고, 경기가 끝나면 실제 결과로 채점한다.
모델을 다시 학습시키거나 부상·선발 정보를 보정해도 지나간 경기의 예측은 바뀌지 않는다.

| 파일 | 내용 |
|---|---|
| `data/predictions_archive.json` | 경기(`fixture_id`)별 킥오프 전 예측. `injury`(부상만 반영)·`lineup`(선발 XI 공개 후) 두 단계를 `stages` 에 따로 보존하고, 킥오프 시각이 지나면 `locked=true` 로 굳는다. 이후 실행은 이 항목을 건드리지 않는다. |
| `data/predictions_results.json` | 끝난 경기의 실제 스코어와 채점 결과 — 승/무/패 적중, log-loss, Brier, 예상 스코어 일치, 시장(마감 배당) 대비 |

- 기록 대상: 파이프라인이 예측한 라운드부터(2026-27 16R). 킥오프 전에 한 번도 기록되지 않은 경기는 사후에 채우지 않는다.
- 채점 시점: FPL API 가 `finished` 로 표시하거나 킥오프 3시간이 지나 스코어가 확정된 뒤. 결과가 FPL 에 없으면 Football-Data 이력(킥오프 ±1일, 같은 홈/원정)으로 대조한다.
- 적중 = 세 가지 중 **가장 높은 확률로 고른 결과**가 실제 결과와 일치. log-loss·Brier 는 세 확률 전체로 계산한다.
- 대시보드에는 ① 실시간 누적(채점 경기·적중률·log-loss·Brier·시장 대비) ② 참고용 백테스트 기준선(2,040경기 OOS log-loss 0.9836 · 적중률 53.7%)을 **구분해서** 표시한다. 채점 경기가 0건이면 "16R 종료 후 자동 누적 시작" 안내와 현재 기록 중인 경기 수를 보여 준다.
- 단위 테스트: `python3 -m unittest tests.test_track -v` (아카이브 락킹·단계 보존·채점·시장 비교·0건 상태)

## 판단 근거 펼보기 · 용어 풀이

각 경기 카드의 **🔍 판단 근거 보기** 를 펼치면 그 경기 확률이 나온 이유를 네 단계로 보여 준다.
(기본은 접힌 상태 — 카드 목록은 그대로 깔끔하게)

1. **기대득점(λ) 분해** — `λ = 리그 평균 기준 × 공격 강도 × 상대 수비 강도 × 부상·선발 보정`.
   Dixon-Coles 의 λ 를 구성 항으로 정확히 나눈 값이라, 항을 다 곱하면 카드에 표시된 λ 와 같다
   (단위 테스트 `tests/test_explain.py` 가 검산).
2. **모델 내부 비교** — Dixon-Coles / LightGBM / 앙상블(0.4·LightGBM + 0.6·Dixon-Coles)의
   홈·무·원정 확률을 나란히 놓고, 가장 크게 갈린 항목과 %p 차이를 문장으로 적는다.
3. **시장 배당과의 차이** — DraftKings 마진 제거 확률과 모델 확률의 격차(%p)와, 그 방향을 만든
   실제 지표(Elo·최근 5경기 xG·승점·휴식일·결손·폼)를 함께 보여 준다.
4. **변수·리스크** — 주요 결장자(전력 기여도가 있는 선수만), 휴식일 부담, 선발 XI 미공개 시
   킥오프 70분 전 자동 갱신에서 다시 계산된다는 안내.

상단 요약 박스에는 두 모델이 **베팅 사이트가 아닌 자체 모델**임을 한 줄씩 적어 두었다.
상단 **📘 용어 풀이** 카드를 펼치면 Elo·xG/xGA·λ·Dixon-Coles·LightGBM·앙상블·log-loss/Brier·
시장 배당(마진 제거)·xGI·결손 전력·출전 가능 %를 한 줄씩 풀어 둔다. 카드 안의 Elo·xG·결손 전력에는
호버 툴팁도 붙어 있고, 결장자 목록의 `%`는 FPL이 매긴 다음 경기 **출전 가능 확률**이다
(`결장 확정` = 출전 불가).

## 폴더

```
pipeline/fetch.py     수집 (Football-Data · FPL · ClubElo · ESPN · SportsGambler) — FPL·SportsGambler 실패 시 캐시 대체
pipeline/backtest.py  라리가·세리에 A·분데스리가 월별 시간순 out-of-sample 백테스트(시장 배당 비교 포함)
pipeline/data.py      이력 갱신 · Elo(as-of) · 폼 피처
pipeline/injuries.py  FPL 부상 집계 · ESPN 선발 XI · λ 보정
pipeline/model.py     Dixon-Coles · LightGBM · 앙상블
pipeline/explain.py   경기별 판단 근거(λ 분해·모델 비교·시장 비교·리스크) 문장 생성
pipeline/track.py     예측 아카이브(킥오프 전 고정) · 종료 경기 채점 · 누적 적중도 요약
pipeline/build_site.py 정적 대시보드 렌더 (판단 근거·용어 풀이 포함)
pipeline/run.py       전체 실행 — FPL 이 죽으면 latest.json 으로 폴백
tests/test_track.py   아카이브·채점 단위 테스트
tests/test_explain.py 판단 근거(λ 분해·시장 비교·리스크 문장) 테스트
tests/test_fetch_cache.py  FPL 403 캐시 폴백 · latest.json 폴백 테스트
data/history.csv      EPL 끝난 경기 이력(2019-20~) — 결과/xG/Elo
data/history_esp.csv  라리가 이력(2021-22~) — 결과/추정 xG/슈팅/코너/배당/Elo
data/history_ita.csv  세리에 A 이력(2021-22~)
data/history_ger.csv  분데스리가 이력(2021-22~)
data/elo_eng.csv · elo_esp.csv · elo_ita.csv · elo_ger.csv   ClubElo 국가별 스냅샷
data/latest.json · latest_esp1.json · latest_ita1.json  리그별 대시보드 데이터
data/backtest_esp1.json · backtest_ita1.json   리그별 백테스트 성적표
data/cache/           FPL 마지막 성공 응답 캐시(저장소에는 올리지 않음)
data/predictions_archive.json  킥오프 전 예측 아카이브 — `leagues.{eng.1,esp.1,ita.1}` 로 리그별 분리(기존 EPL 기록 보존)
data/predictions_results.json  채점된 경기 결과·적중도 — 리그별 분리
index.html            대시보드(데이터 내장, 파일 하나로 열림)
```

## 실행

```bash
pip install -r requirements.txt
python -m pipeline.run
```

## 갱신 (한 명령)

```bash
sh publish.sh              # 수집 → 예측 → index.html 재생성 → main·gh-pages push
sh publish.sh --dry-run    # 파이프라인만 (push 없이 확인)
```

`publish.sh` 는 `python3 -m pipeline.run` 실행 후 변경분을 커밋하고
`main`(소스·이력)과 `gh-pages`(GitHub Pages legacy 빌드 소스)에 함께 push한다.
push 충돌 시 `git pull --rebase -X theirs` 로 최대 5회 재시도한다.
`gh-pages` 가 갱신되면 GitHub Pages 가 자동으로 다시 배포한다.

### 정기 갱신 (Pickle 예약 작업)

GitHub Actions 대신 **Pickle 예약 작업**이 위 명령을 돌린다.
Pickle의 GitHub 연결에 Workflows 쓰기 권한이 없어 `.github/workflows/` 파일은
올릴 수 없었고, 대신 저장소 쓰기 권한만으로 동작하는 이 방식을 쓴다.
(원한다면 저장소 설정에서 워크플로를 직접 추가해 GitHub Actions 로 되돌릴 수 있다.
정의는 git 이력 `c7d4ee8` 의 `deploy/update.yml` 에 있다.)

- 실행 시점: 30분 간격 검사(`check.sh`)로
  · 매일 06:00 KST 정기 갱신
  · 각 경기 **킥오프 70분 전 ~ 종료 후 90분** 구간(선발 XI 공개·결과 반영)
- 실행 내용: `sh /workspace/epl-forecast/publish.sh`

## 블로그 카드뉴스·본문 생성 (`pipeline/make_blog_cards.py`)

네이버 블로그에 라운드별로 올릴 **카드뉴스 PNG 7장 + 판단 근거 본문**을 `data/latest*.json` 에서
한 번에 만든다. 대시보드 발행(`publish.sh`)과 독립적이며 데이터를 읽기만 한다.

```bash
python3 -m pipeline.make_blog_cards                  # → <workspace>/downloads/blog_cards_sample/
python3 -m pipeline.make_blog_cards --out <폴더>      # 출력 위치 지정
python3 -m pipeline.make_blog_cards --cards-only      # PNG 만
python3 -m pipeline.make_blog_cards --posts-only      # post.txt · post.html 만
python3 -m pipeline.make_blog_cards --fixture eng.1:151   # 경기 직접 지정(여러 번 가능)
python3 -m unittest tests.test_blog_cards -v
```

- 카드: `1080×1350` PNG — `01_cover.png`(표지: 라운드·실전 채점·백테스트) → `02~06_match_*.png`
  (경기별 확률 바·기대득점 λ·최빈 스코어 Top 3·TreeSHAP 상위 3지표·결장자·시장 배당 대비) → `07_guide.png`
  (대시보드 주소·QR·모델·출처·면책). 색은 대시보드 토큰(`#2f6df6`·`#9aa4b8`·`#f4772e`)과 같다.
- 선정 규칙: 리그별 1경기 = 남은 경기 중 두 팀 Elo 합 최고('리그 빅매치') + 와일드카드 1경기 =
  리그 구분 없이 모델-시장 배당 격차(|%p|) 최대. 카드는 킥오프 시각 순.
- 본문: `post.txt`(스마트에디터에 바로 붙여넣는 텍스트) · `post.html`(브라우저에서 열어 전체 선택·복사해
  붙여넣으면 표까지 유지) · `manifest.json`(선정 경기·파일 목록).
- 렌더러: 이 환경에는 Chromium/Playwright 가 없어 **Pillow + Pretendard 가변 폰트**(`pipeline/fonts/PretendardVariable.ttf`,
  SIL OFL 1.1 — `pipeline/fonts/OFL.txt`)로 직접 그린다. QR 은 OpenCV(`cv2`)가 있으면 넣고 없으면 생략한다.
- 표시 반올림: 카드·본문의 승·무·패 정수 %는 합이 100이 되도록 최대잔여법으로 맞춘다(대시보드 실수값 기준).
