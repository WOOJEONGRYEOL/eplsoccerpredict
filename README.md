# EPL 승부예측 대시보드

프리미어리그 20개 팀의 **다음 라운드 승/무/패 확률·기대득점·스코어 분포**를
해외 공개 지표로 계산해 매 30분~1일 간격으로 자동 갱신하는 GitHub Pages 대시보드.

- 대시보드: <https://woojeongryeol.github.io/eplsoccerpredict/>
- 기반 모델·백테스트: `/workspace/epl-model` (6시즌 2,040경기 워크포워드 검증)

## 무엇을 반영하나

| 소스 | 쓰는 값 | 비고 |
|---|---|---|
| Football-Data.co.uk `E0.csv` | 결과, 경기별 xG(Opta) | Understat 스케일로 선형 보정(`data/xg_calibration.json`, 중첩 2024-25 380경기) |
| FPL 공식 API | 선수 상태(`status`), `chance_of_playing_next_round`, `news`, 시즌 xGI | 부상·의심·징계 → 팀 결손 전력 비중 |
| FPL 공식 API | 다가오는 라운드 일정·킥오프 | KST 변환 표시 |
| ESPN 공개 API | 경기 1시간 전 선발 XI·포메이션, DraftKings 참고 배당 | 선발 공개 시 '선발 반영' 2차 업데이트 |
| ClubElo 미러 | 일자별 Elo(클럽) | api.clubelo.com 직접 접속 불가 → 미러 사용, 2026-09-01 이후는 동일 규칙으로 연장 |

## 모델

1. **Dixon-Coles**(시간감쇠 xi=0.0018, 반감기 약 385일) — 팀 공격/수비 강도로
   기대득점(λ_home, λ_away)과 스코어 확률행렬을 만든다. 최근 50경기 홀드아웃에서
   xi 0.0018 / 0.0035 / 0.0055 / 0.008 의 log-loss 가 1.0421 / 1.0470 / 1.0533 / 1.0580 로
   기존 백테스트 튜닝값이 가장 좋았다.
2. **LightGBM** — Elo(as-of), 최근 5·10경기 xG·득실·승점, 홈/원정 분리 폼, 휴식일,
   시즌 승점, xG 매치업 등 32개 피처. 최근 경기 가중(반감기 900일).
3. **앙상블** = 0.4 × LightGBM + 0.6 × Dixon-Coles.
   6시즌 2,040경기 out-of-sample log-loss: 앙상블 **0.9836**, Dixon-Coles 0.9913,
   LightGBM(지표만) 0.9943, 시장 배당(마감) 0.9616.
4. **부상·선발 보정** — 팀 결손 전력 비중 `Σ(1-출전가능률)×선수 기여도 / Σ기여도` 와
   선발 XI 전력비를 λ 에 반영(리그 평균 대비, 제곱근 감쇠, 최대 ±15%).

## 폴더

```
pipeline/fetch.py     수집 (Football-Data · FPL · ClubElo · ESPN)
pipeline/data.py      이력 갱신 · Elo(as-of) · 폼 피처
pipeline/injuries.py  FPL 부상 집계 · ESPN 선발 XI · λ 보정
pipeline/model.py     Dixon-Coles · LightGBM · 앙상블
pipeline/build_site.py 정적 대시보드 렌더
pipeline/run.py       전체 실행
data/history.csv      끝난 경기 이력(2019-20~) — 결과/xG/Elo
data/elo_eng.csv      ClubElo ENG 스냅샷
data/latest.json      대시보드 데이터
index.html            대시보드(데이터 내장, 파일 하나로 열림)
```

## 실행

```bash
pip install -r requirements.txt
python -m pipeline.run
```

## 자동 갱신 (워크플로 정의는 `deploy/update.yml`)

> 현재 저장소에는 `.github/workflows/` 파일이 아직 올라가 있지 않다.
> Pickle의 GitHub 연결에 **Workflows 쓰기 권한이 없어** push가 거부되기 때문이다
> (`refusing to allow a GitHub App to create or update workflow ... without workflows` permission`).
> `deploy/update.yml` 을 `.github/workflows/update.yml` 로 옮겨 커밋하면 그대로 동작한다.
> (현재 페이지는 `gh-pages` 브랜치 기준 legacy Pages 빌드로 서비스 중이며, 갱신은 수동/파이프라인 실행으로 반영된다.)

`.github/workflows/update.yml` (= `deploy/update.yml`)

- 매일 06:00 KST
- 토·일 19:00~08:30 KST, 일·월 09:00~12:30 KST, 수·목 20:00~07:30 KST **30분 간격**
- `concurrency` 로 실행 직렬화, `git pull --rebase -X theirs` 5회 재시도로 `fetch first` 충돌 방지
- 커밋 후 같은 실행에서 GitHub Pages 배포(`actions/deploy-pages`)
