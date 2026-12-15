"""정적 대시보드(index.html) 생성 — 데이터를 그대로 박아 넣어 파일 하나로 열린다."""
from __future__ import annotations

import json

TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>EPL 승부예측 · __TITLE_ROUND__</title>
<meta name="theme-color" content="#0b1220">
<style>
:root{
  --bg:#f4f6fb; --card:#ffffff; --ink:#111827; --ink2:#4b5563; --ink3:#8b93a5;
  --line:#e5e8f0; --home:#2f6df6; --draw:#9aa4b8; --away:#f4772e;
  --accent:#1f6feb; --chip:#eef2ff; --ok:#12a05a; --warn:#d97706; --bad:#dc2626;
  --shadow:0 1px 2px rgba(16,24,40,.06),0 8px 24px rgba(16,24,40,.06);
}
@media (prefers-color-scheme: dark){
  :root{ --bg:#0b1220; --card:#131c2e; --ink:#eef2ff; --ink2:#aab4c8; --ink3:#7d879b;
    --line:#243049; --chip:#1b2740; --shadow:0 1px 2px rgba(0,0,0,.4),0 10px 30px rgba(0,0,0,.35); }
}
html[data-theme="light"]{ --bg:#f4f6fb; --card:#ffffff; --ink:#111827; --ink2:#4b5563; --ink3:#8b93a5;
  --line:#e5e8f0; --chip:#eef2ff; --shadow:0 1px 2px rgba(16,24,40,.06),0 8px 24px rgba(16,24,40,.06); }
html[data-theme="dark"]{ --bg:#0b1220; --card:#131c2e; --ink:#eef2ff; --ink2:#aab4c8; --ink3:#7d879b;
  --line:#243049; --chip:#1b2740; --shadow:0 1px 2px rgba(0,0,0,.4),0 10px 30px rgba(0,0,0,.35); }
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",Roboto,sans-serif;
  -webkit-text-size-adjust:100%;line-height:1.45}
.wrap{max-width:860px;margin:0 auto;padding:20px 14px 56px}
header.top{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:14px}
h1{font-size:21px;margin:0;letter-spacing:-.02em}
h1 .ball{margin-right:6px}
.sub{color:var(--ink2);font-size:13px;margin-top:4px}
.updated{color:var(--ink3);font-size:11.5px;margin-top:2px}
.toggle{border:1px solid var(--line);background:var(--card);color:var(--ink2);border-radius:999px;
  padding:7px 11px;font-size:13px;cursor:pointer;white-space:nowrap}
.strip{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 16px}
.tag{font-size:11.5px;color:var(--ink2);background:var(--card);border:1px solid var(--line);
  border-radius:999px;padding:4px 9px}
.tag b{color:var(--ink);font-weight:600}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px 14px 12px;
  box-shadow:var(--shadow);margin-bottom:12px}
.card-top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px}
.when{font-size:13px;font-weight:600;letter-spacing:-.01em}
.when .gw{color:var(--ink3);font-weight:500;margin-right:6px}
.state{font-size:11px;padding:3px 8px;border-radius:999px;border:1px solid var(--line);color:var(--ink2)}
.state.lineup{color:#0b7a45;border-color:#a7e3c4;background:#e8f8ef}
.state.injury{color:#95530a;border-color:#f3d3a8;background:#fdf3e6}
html[data-theme="dark"] .state.lineup{color:#6ee7b7;border-color:#1f5f45;background:#0f2a20}
html[data-theme="dark"] .state.injury{color:#fbbf72;border-color:#5d431f;background:#2a2011}
@media (prefers-color-scheme: dark){
  .state.lineup{color:#6ee7b7;border-color:#1f5f45;background:#0f2a20}
  .state.injury{color:#fbbf72;border-color:#5d431f;background:#2a2011}
}
.teams{display:grid;grid-template-columns:1fr 44px 1fr;align-items:center;gap:4px}
.team{display:flex;align-items:center;gap:8px;min-width:0}
.team.away{flex-direction:row-reverse;text-align:right}
.team img{width:28px;height:28px;object-fit:contain;flex:0 0 auto}
.team .nm{font-size:15px;font-weight:650;letter-spacing:-.02em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.team .en{display:block;font-size:10.5px;color:var(--ink3);font-weight:500}
.vs{text-align:center;color:var(--ink3);font-size:11px;font-weight:600}
.bar{display:flex;height:10px;border-radius:6px;overflow:hidden;margin:12px 0 6px;background:var(--chip)}
.bar span{display:block;height:100%}
.bar .h{background:linear-gradient(90deg,#2f6df6,#5b8dff)}
.bar .d{background:var(--draw)}
.bar .a{background:linear-gradient(90deg,#ffa166,#f4772e)}
.pnums{display:flex;justify-content:space-between;font-size:12px;color:var(--ink2);font-variant-numeric:tabular-nums}
.pnums b{color:var(--ink);font-size:13px}
.line{display:flex;flex-wrap:wrap;gap:6px 12px;margin-top:10px;font-size:12px;color:var(--ink2)}
.line b{color:var(--ink)}
.chips{display:flex;flex-wrap:wrap;gap:5px;margin-top:9px}
.chip{font-size:11.5px;background:var(--chip);color:var(--ink2);border-radius:7px;padding:3px 7px;font-variant-numeric:tabular-nums}
.chip b{color:var(--ink)}
.market{margin-top:9px;font-size:12px;color:var(--ink2);border-top:1px dashed var(--line);padding-top:8px}
.market b{color:var(--ink)}
details.more{margin-top:10px;border-top:1px solid var(--line);padding-top:8px}
details.more>summary{list-style:none;cursor:pointer;font-size:12px;color:var(--ink3);display:flex;justify-content:space-between}
details.more>summary::-webkit-details-marker{display:none}
details.more[open]>summary{color:var(--ink2);margin-bottom:8px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:10px}
@media (max-width:560px){ .cols{grid-template-columns:1fr} }
.panel{background:var(--chip);border-radius:12px;padding:9px 10px}
.panel h4{margin:0 0 6px;font-size:12.5px;display:flex;align-items:center;gap:6px}
.panel h4 img{width:18px;height:18px}
.kv{display:flex;justify-content:space-between;font-size:11.5px;color:var(--ink2);padding:1.5px 0}
.kv b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums}
.form{display:inline-flex;gap:3px;margin-left:4px}
.form i{width:15px;height:15px;border-radius:4px;font-size:9.5px;font-style:normal;display:grid;place-items:center;
  color:#fff;font-weight:700}
.f-W{background:#12a05a}.f-D{background:#94a3b8}.f-L{background:#e05a5a}
.abs{margin-top:7px;font-size:11.5px;color:var(--ink2)}
.abs div{padding:1px 0}
.abs .who{color:var(--ink)}
.abs .absh{margin-top:4px;color:var(--ink3);font-size:10.5px;line-height:1.45;border-top:1px dashed var(--line);padding-top:4px}
.abs .absh b{color:var(--ink2)}
.dot{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:5px}
.dot.out{background:var(--bad)}.dot.doubt{background:var(--warn)}
.xi{font-size:11.5px;color:var(--ink2);margin-top:6px;line-height:1.5}
.xi .f{color:var(--ink);font-weight:600}
footer{margin-top:22px;color:var(--ink3);font-size:11.5px;text-align:center;line-height:1.7}
footer a{color:var(--accent);text-decoration:none}
/* 하단 데이터 출처 */
footer .srch{font-size:11.5px;font-weight:700;color:var(--ink2);margin-bottom:6px}
footer .src{display:grid;grid-template-columns:1fr 1fr;gap:6px 9px;text-align:left;max-width:620px;margin:0 auto 10px}
@media (max-width:560px){ footer .src{grid-template-columns:1fr} }
footer .src>div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:6px 9px;line-height:1.45}
footer .src a{display:block;font-size:11.5px;font-weight:650}
footer .src span{display:block;font-size:10.5px;color:var(--ink3);margin-top:1px}
footer .lic{font-size:11px}
footer .repo{font-size:10.5px;margin-top:4px}
.note{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin-bottom:14px;font-size:12.5px;color:var(--ink2)}
.note b{color:var(--ink)}
.note table{width:100%;border-collapse:collapse;margin-top:8px;font-size:11.5px}
.note td{padding:2px 0;border-bottom:1px solid var(--line)}
.note td:last-child{text-align:right;font-variant-numeric:tabular-nums;color:var(--ink)}
/* 상단 모델 요약 — 우리가 돌리는 두 모델 vs 베팅 업체 배당 */
.note .mh{font-size:12.5px;color:var(--ink);font-weight:600;line-height:1.5}
.note .mrow{font-size:11.5px;color:var(--ink2);line-height:1.6;padding:6px 0 0;margin-top:6px;border-top:1px solid var(--line)}
.note .mrow .mtag{display:inline-block;font-weight:700;color:var(--ink);margin-right:6px;white-space:nowrap}
.note .mrow .mkind{display:inline-block;font-size:10px;color:var(--ink3);border:1px solid var(--line);border-radius:5px;
  padding:0 5px;margin-right:5px;vertical-align:1px;white-space:nowrap}
.note .mrow .mkind.self{border-color:#c7d7ff;color:#2f5bd0;background:#f2f6ff}
html[data-theme="dark"] .note .mrow .mkind.self{border-color:#2b4a86;color:#9db8ff;background:#16233b}
@media (prefers-color-scheme: dark){
  .note .mrow .mkind.self{border-color:#2b4a86;color:#9db8ff;background:#16233b}
}
.note .notebody{margin-top:7px}.note .notebody table{margin-top:6px}
/* 모델 원리·공식 & 출처 */
details.howto{margin-top:9px;border-top:1px solid var(--line);padding-top:8px}
details.howto>summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;gap:8px;
  font-size:12px;color:var(--ink2);font-weight:600}
details.howto>summary::-webkit-details-marker{display:none}
details.howto[open]>summary{color:var(--ink);margin-bottom:6px}
.ht-sec{padding:7px 0;border-top:1px dashed var(--line)}
.ht-sec:first-of-type{border-top:0;padding-top:2px}
.ht-h{font-size:11.5px;font-weight:700;color:var(--ink)}
.ht-h .ht-k{font-size:10px;font-weight:500;color:var(--ink3);border:1px solid var(--line);border-radius:5px;
  padding:0 5px;margin-left:4px;vertical-align:1px}
.ht-f{font-size:11px;color:var(--ink);background:var(--chip);border-radius:7px;padding:4px 7px;margin-top:4px;
  line-height:1.7;font-variant-numeric:tabular-nums;overflow-x:auto}
.ht-t{font-size:11px;color:var(--ink2);line-height:1.6;margin-top:4px}
.ht-t b{color:var(--ink)}
.ht-src{font-size:10.5px;color:var(--ink3);line-height:1.6;margin-top:3px}
.ht-src a{color:var(--accent);text-decoration:none}
.ht-note{font-size:10.5px;color:var(--ink3);margin-top:7px;border-top:1px solid var(--line);padding-top:6px}
.empty{background:var(--card);border:1px dashed var(--line);border-radius:14px;padding:24px;text-align:center;color:var(--ink2);font-size:13px}
/* 누적 적중도 */
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
@media (max-width:560px){ .metrics{grid-template-columns:repeat(2,1fr)} }
.metric{background:var(--chip);border-radius:12px;padding:9px 10px}
.metric .k{font-size:11px;color:var(--ink3)}
.metric .v{font-size:18px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums;margin-top:2px}
.metric .s{font-size:10.5px;color:var(--ink2);margin-top:2px;line-height:1.35}
.hintline{font-size:11.5px;color:var(--ink2);margin-top:10px;background:var(--chip);border-radius:10px;padding:8px 10px;line-height:1.55}
.hintline b{color:var(--ink)}
.base{font-size:11px;color:var(--ink3);margin-top:8px;line-height:1.6}
.base b{color:var(--ink2)}
.mkt{margin-top:9px;font-size:12px;color:var(--ink2);border-top:1px dashed var(--line);padding-top:8px;line-height:1.6}
.mkt b{color:var(--ink);font-variant-numeric:tabular-nums}
.break{font-size:11.5px;color:var(--ink2);margin-top:7px;font-variant-numeric:tabular-nums}
.break b{color:var(--ink)}
.res{display:flex;justify-content:space-between;gap:8px;align-items:flex-start;padding:8px 0;border-bottom:1px solid var(--line);font-size:12px}
.res:last-child{border-bottom:0}
.res .l{min-width:0}
.res .t{font-size:10.5px;color:var(--ink3)}
.res .m{font-variant-numeric:tabular-nums;margin-top:1px}
.res .m b{font-weight:650}
.res .sub2{font-size:10.5px;color:var(--ink3);margin-top:2px;font-variant-numeric:tabular-nums;line-height:1.45}
.res .r{white-space:nowrap;flex:0 0 auto}
.hit{font-size:10.5px;font-weight:700;padding:2px 8px;border-radius:999px;white-space:nowrap}
.hit.y{color:#0b7a45;background:#e8f8ef;border:1px solid #a7e3c4}
.hit.n{color:#8a1c1c;background:#fdeaea;border:1px solid #f4bcbc}
html[data-theme="dark"] .hit.y{color:#6ee7b7;background:#0f2a20;border-color:#1f5f45}
html[data-theme="dark"] .hit.n{color:#fca5a5;background:#2a1414;border-color:#5f2323}
@media (prefers-color-scheme: dark){
  .hit.y{color:#6ee7b7;background:#0f2a20;border-color:#1f5f45}
  .hit.n{color:#fca5a5;background:#2a1414;border-color:#5f2323}
}
.small{font-size:11.5px;color:var(--ink3);padding:9px 0 2px;margin-top:8px;border-top:1px dashed var(--line);line-height:1.6}
/* 용어 풀이 */
details.gloss{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 13px;margin:18px 0 14px;font-size:12px;color:var(--ink2)}
details.gloss>summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;gap:8px;color:var(--ink2);font-size:12.5px;font-weight:600}
details.gloss>summary::-webkit-details-marker{display:none}
details.gloss[open]>summary{margin-bottom:7px;color:var(--ink)}
.gloss dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:5px 10px;font-size:11.5px;line-height:1.55}
.gloss dt{font-weight:700;color:var(--ink);white-space:nowrap}
.gloss dd{margin:0}
.gloss b{color:var(--ink)}
@media (max-width:560px){
  .gloss dl{grid-template-columns:1fr;gap:0}
  .gloss dt{margin-top:7px}
  .gloss dt:first-child{margin-top:0}
}
/* 판단 근거 펼보기 */
details.why{border-top:1px dashed var(--line);padding-top:9px;margin-top:10px}
details.why>summary{list-style:none;cursor:pointer;font-size:12px;color:var(--ink3);display:flex;justify-content:space-between}
details.why>summary::-webkit-details-marker{display:none}
details.why[open]>summary{color:var(--ink2);margin-bottom:8px}
.why-lead{background:var(--chip);border-radius:10px;padding:8px 10px;font-size:12px;color:var(--ink);line-height:1.55}
.why-h{font-size:11px;font-weight:700;color:var(--ink3);margin:12px 0 4px;letter-spacing:.02em}
.why-t{width:100%;border-collapse:collapse;font-size:11.5px;font-variant-numeric:tabular-nums}
.why-t th{font-weight:600;color:var(--ink3);text-align:right;padding:0 0 3px}
.why-t th:first-child{text-align:left}
.why-t td{padding:3px 0;border-top:1px solid var(--line);text-align:right;color:var(--ink2)}
.why-t td:first-child{text-align:left;color:var(--ink2)}
.why-t td b{color:var(--ink);font-weight:700}
.why-t tr.tot td{border-top:1px solid var(--ink3);font-weight:700;color:var(--ink)}
.why-t .pc{color:var(--ink3);font-size:10px;margin-left:2px}
.why-note{font-size:11.5px;color:var(--ink2);line-height:1.55;margin-top:5px}
.why-note b{color:var(--ink)}
.why-mismatch{border:1px solid #f3d3a8;background:#fdf3e6;color:#7c4a06;border-radius:10px;padding:8px 10px;font-size:11.5px;line-height:1.55;margin:8px 0 2px}
.why-mismatch .wm-h{font-weight:700;margin-bottom:3px}
.why-mismatch div+div{margin-top:3px}
html[data-theme="dark"] .why-mismatch{background:#2a2011;border-color:#5d431f;color:#fbbf72}
@media (prefers-color-scheme: dark){
  .why-mismatch{background:#2a2011;border-color:#5d431f;color:#fbbf72}
}
.scorehint{font-size:11px;color:var(--ink2);background:var(--chip);border-radius:8px;padding:5px 8px;line-height:1.5;margin-top:8px}
.mo{display:inline-block;font-size:10px;color:var(--ink3);border:1px solid var(--line);border-radius:5px;padding:0 4px;margin-left:4px;vertical-align:1px}
.mt{font-size:10.5px;color:var(--ink3);margin-left:3px;white-space:nowrap}
.mo2{font-size:10px;color:var(--ink3);font-weight:400;margin-left:4px}
.why-up{color:var(--ok)!important;font-weight:700}
.why-down{color:var(--bad)!important;font-weight:700}
ul.why-risk{margin:2px 0 0;padding-left:15px;font-size:11.5px;color:var(--ink2);line-height:1.6}
ul.why-risk li{margin:2px 0}
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <div>
      <h1><span class="ball">⚽</span>EPL 승부예측</h1>
      <div class="sub" id="sub"></div>
      <div class="updated" id="upd"></div>
    </div>
    <button class="toggle" id="theme" aria-label="테마 전환">◐</button>
  </header>
  <div class="strip" id="strip"></div>
  <div class="note" id="models">
    <div class="mh">이 페이지의 예측은 <b>우리가 직접 돌리는 두 가지 예측 모델</b>로 만듭니다 — <b>베팅 사이트가 아닙니다</b>.</div>
    <div class="mrow"><span class="mtag">Dixon-Coles</span><span class="mkind self">우리 모델 · 득점 통계</span>양 팀의 공격·수비 강도(λ)로 0-0, 1-0 같은 <b>스코어별 확률</b>을 계산하는 축구 통계 모델입니다. 앙상블 비중 60%.</div>
    <div class="mrow"><span class="mtag">LightGBM</span><span class="mkind self">우리 모델 · AI</span>Elo·최근 xG·휴식일·시즌 승점 등 32개 경기 지표를 과거 2,000여 경기에서 학습해 <b>승·무·패 확률</b>을 내는 AI(머신러닝) 모델입니다. 앙상블 비중 40%.</div>
    <div class="mrow"><span class="mtag">시장 배당</span><span class="mkind">베팅 업체</span>DraftKings 같은 <b>실제 북메이커(베팅 업체)</b>가 매긴 배당으로, 우리 모델과 나란히 놓고 비교하는 참고값입니다.</div>
    <details class="howto" id="howto">
      <summary><span>⚙️ 모델 원리·공식 &amp; 출처</span><span>▾</span></summary>
      <div class="ht-sec">
        <div class="ht-h">Dixon-Coles <span class="ht-k">득점 통계 모델</span></div>
        <div class="ht-f">λ<sub>홈</sub> = exp(홈 공격력 + 원정 수비력 + 홈 이점 γ) · λ<sub>원정</sub> = exp(원정 공격력 + 홈 수비력)</div>
        <div class="ht-f">P(X=i, Y=j) = τ(i, j; λ<sub>홈</sub>, λ<sub>원정</sub>, ρ) · Poisson(i; λ<sub>홈</sub>) · Poisson(j; λ<sub>원정</sub>)</div>
        <div class="ht-t">τ는 0-0·1-0·0-1·1-1 네 스코어에만 붙는 저득점 보정 계수(ρ)입니다. 학습할 때는 최근 경기에 큰 가중치 <b>exp(−ξ·경과일)</b>를 주고(<b>ξ = 0.0018</b>, 반감기 약 385일), 여기에 부상·선발 보정(최대 ±15%)을 곱해 최종 λ를 냅니다.</div>
        <div class="ht-src">참고 — Dixon &amp; Coles (1997), <i>Modelling Association Football Scores and Inefficiencies in the Football Betting Market</i>, JRSS-C · <a href="https://doi.org/10.1111/1467-9876.00065" target="_blank" rel="noopener">doi:10.1111/1467-9876.00065</a></div>
      </div>
      <div class="ht-sec">
        <div class="ht-h">LightGBM <span class="ht-k">AI 지표 모델</span></div>
        <div class="ht-f">F(x) = Σ<sub>m</sub> η · h<sub>m</sub>(x) &nbsp;→&nbsp; softmax &nbsp;→&nbsp; 승 · 무 · 패 확률</div>
        <div class="ht-t">그래디언트 부스팅 결정 트리(GBDT) 250그루(학습률 0.02)를 <b>32개 지표</b>로 학습합니다 — Elo(경기 전)와 Elo 차이, 최근 5·10경기 xG·xGA·득실·승점, 홈/원정 분리 폼, 휴식일, 시즌 승점, xG 매치업. 최근 경기에 큰 가중치(반감기 900일)를 주고, 마지막 softmax로 세 확률을 뽑습니다. 시장 배당은 <b>학습에 넣지 않고</b> 아래 3번처럼 비교 기준으로만 씁니다.</div>
        <div class="ht-src">참고 — LightGBM 공식 문서 · <a href="https://lightgbm.readthedocs.io/" target="_blank" rel="noopener">lightgbm.readthedocs.io</a></div>
      </div>
      <div class="ht-sec">
        <div class="ht-h">최종 앙상블</div>
        <div class="ht-f">P<sub>최종</sub> = 0.6 × P<sub>Dixon-Coles</sub> + 0.4 × P<sub>LightGBM</sub></div>
        <div class="ht-t">6시즌 2,040경기 워크포워드 검증에서 이 가중치가 log-loss <b>0.9836</b> 으로 가장 좋았습니다(낮을수록 정확).</div>
      </div>
      <div class="ht-sec">
        <div class="ht-h">데이터 출처</div>
        <div class="ht-t">결과·xG 이력은 Football-Data, 일정·부상·선수 xGI는 FPL, 선발 XI와 배당은 ESPN, 팀 전력(Elo)은 ClubElo에서 가져옵니다.</div>
        <div class="ht-src"><a href="https://www.football-data.co.uk/englandm.php" target="_blank" rel="noopener">Football-Data</a> · <a href="https://fantasy.premierleague.com/" target="_blank" rel="noopener">Fantasy Premier League</a> · <a href="https://www.espn.com/soccer/league/_/name/eng.1" target="_blank" rel="noopener">ESPN EPL</a> · <a href="http://clubelo.com/" target="_blank" rel="noopener">ClubElo</a></div>
      </div>
      <div class="ht-note">공식으로 계산한 값은 모두 카드의 <b>판단 근거 보기</b>에서 항별로 확인할 수 있습니다(λ 분해·모델 비교·시장 차이).</div>
    </details>
    <div id="note" class="notebody"></div>
  </div>
  <main id="list"></main>
  <details class="gloss" id="gloss">
    <summary><span>📘 용어 풀이 — Elo · xG · λ · 우리 모델(Dixon-Coles·LightGBM·앙상블) · 출전 가능 % · 오차 점수</span><span>▾</span></summary>
    <dl>
      <dt>Elo</dt>
      <dd>팀의 상대 전력을 나타내는 점수. 높을수록 강팀이고, 홈 경기에는 홈 이점(약 +70점)을 더해 비교합니다.</dd>
      <dt>xG / xGA</dt>
      <dd>기대득점 / 기대실점. 슈팅 위치·상황으로 계산한 '들어갈 만한 골' 수치라서, 실제 골보다 팀의 공격·수비 실력을 잘 보여 줍니다.</dd>
      <dt>λ (기대득점)</dt>
      <dd>이 경기에서 각 팀이 넣을 것으로 예상되는 평균 골 수. Dixon-Coles가 산출하고 부상·선발 보정을 곱해 최종값을 냅니다.</dd>
      <dt>최빈 스코어</dt>
      <dd>Dixon-Coles가 만든 스코어 확률표에서 확률이 가장 높은 <b>한 가지 스코어</b>(예: 1-1). 승무패 확률(앙상블)과는 따로 계산해서 방향이 다를 수 있습니다.</dd>
      <dt>Dixon-Coles</dt>
      <dd><b>베팅 사이트가 아니라 우리가 직접 돌리는 자체 예측 모델</b>입니다. <b>득점 통계 모델</b>로, 팀별 공격·수비 강도에서 기대득점을 구합니다 — <b>λ<sub>홈</sub> = exp(공격력<sub>홈</sub> + 수비력<sub>원정</sub> + 홈 이점 γ)</b>, <b>λ<sub>원정</sub> = exp(공격력<sub>원정</sub> + 수비력<sub>홈</sub>)</b>. 이 λ로 포아송 분포에 저득점 보정(ρ)을 더한 스코어 확률표를 만들어 0-0·1-0 같은 <b>스코어별 확률</b>을 내고, 이를 합쳐 승무패 확률도 구합니다. 앙상블에서 60% 비중입니다.</dd>
      <dt>LightGBM</dt>
      <dd><b>역시 베팅 사이트가 아닌 자체 AI 예측 모델</b>입니다. Elo·최근 xG·휴식일·시즌 승점 등 32개 경기 지표를 과거 2,000여 경기에서 학습한 <b>그래디언트 부스팅 결정 트리(GBDT) 250그루</b>에 소프트맥스를 적용해 승·무·패 확률을 내는 <b>머신러닝(AI) 모델</b>. 앙상블에서 40% 비중입니다.</dd>
      <dt>앙상블</dt>
      <dd>두 모델 확률의 가중 평균 — <b>P<sub>최종</sub> = 0.6 × Dixon-Coles + 0.4 × LightGBM</b>. 서로 다른 방식(득점 통계·AI)의 오차가 겹치지 않게 섞어 단독 모델보다 오차 점수(log-loss)가 낮습니다.</dd>
      <dt>Log-loss / Brier</dt>
      <dd>예측 확률이 실제 결과에 얼마나 가까웠는지 재는 오차 점수. <b>낮을수록</b> 정확합니다.</dd>
      <dt>시장 배당(마진 제거)</dt>
      <dd>DraftKings 같은 <b>실제 북메이커(베팅 업체)</b>가 매긴 배당에서 수수료(마진)를 빼고 환산한 시장의 예상 확률. 우리 모델 예측이 아니라, 위 두 모델과 나란히 놓고 어느 쪽을 더 높게 보는지 확인하는 비교용 값입니다.</dd>
      <dt>xGI</dt>
      <dd>선수의 공격 기여도(골+도움 기대값). FPL 데이터에서는 <b>출전가능률 × xGI</b>로 부상 결장 시 전력 손실을 계산합니다.</dd>
      <dt>결손 전력</dt>
      <dd>부상·출전 불가 선수의 기여도를 합산한 비율. 이 값으로 기대득점(λ)을 최대 ±15% 보정합니다.</dd>
      <dt>출전 가능 %</dt>
      <dd>FPL이 매긴 <b>다음 경기 출전 가능 확률</b>(chance_of_playing_next_round). <b>출전 가능 75%</b>는 4번 중 3번 정도 뛸 수 있다는 뜻이고, <b>결장</b>은 출전이 불가능한 선수입니다. 결손 전력에는 (1−출전가능률)×선수 기여도로 들어갑니다.</dd>
    </dl>
  </details>
  <section id="track"></section>
  <footer id="foot"></footer>
</div>
<script id="payload" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('payload').textContent);
const W = 0.4;  /* LightGBM 비중 */
const pct = x => (x*100).toFixed(0);
const esc = s => String(s==null?'':s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const badge = t => t.badge ? `<img src="${t.badge}" alt="" loading="lazy" onerror="this.style.visibility='hidden'">` : '';
const formPills = f => `<span class="form">${(f||[]).map(x=>`<i class="f-${x}">${x}</i>`).join('')}</span>`;

function teamPanel(t){
  const inj = t.inj || {absences:[], missing_share:0};
  const anyDoubt = (inj.absences||[]).some(a => a.chance > 0);
  const abs = (inj.absences||[]).map(a => {
    const doubt = a.chance > 0;
    const label = doubt ? `출전 가능 ${a.chance}%` : '결장 확정';
    return `<div><span class="dot ${doubt?'doubt':'out'}"></span><span class="who">${esc(a.name)}</span> · ${a.pos?`${a.pos} · `:''}${label}</div>`;
  }).join('');
  const lineup = t.lineup ? `<div class="xi"><span class="f">${esc(t.lineup.formation||'')}</span> ${esc((t.lineup.xi||[]).map(x=>x.name.split(' ').slice(-1)[0]).join(', '))}</div>` : '';
  return `<div class="panel">
    <h4>${badge(t)}${esc(t.ko)} <span style="color:var(--ink3);font-weight:500">${esc(t.name)}</span>${formPills(t.form)}</h4>
    <div class="kv"><span title="상대 전력 점수 — 높을수록 강팀, 홈은 +70점 가산">Elo</span><b>${t.elo!=null?Math.round(t.elo):'-'}</b></div>
    <div class="kv"><span title="기대득점 / 기대실점 — 슈팅 상황으로 계산한 '들어갈 만한 골'">최근 5경기 xG</span><b>${t.xgf5!=null?t.xgf5.toFixed(2):'-'} / ${t.xga5!=null?t.xga5.toFixed(2):'-'}</b></div>
    <div class="kv"><span>시즌 승점</span><b>${t.pts!=null?t.pts:'-'} <span style="color:var(--ink3)">(${t.rank?t.rank+'위':'-'})</span></b></div>
    <div class="kv"><span title="부상·출전 불가 선수의 기여도 비율(λ 최대 ±15% 보정)">결손 전력</span><b>${(inj.missing_share*100).toFixed(0)}%${t.mult&&t.mult!==1?` · λ ×${t.mult.toFixed(2)}`:''}</b></div>
    ${abs?`<div class="abs">${abs}${anyDoubt?'<div class="absh">%는 FPL이 매긴 다음 경기 <b>출전 가능 확률</b> — 낮을수록 결장 가능성이 큽니다.</div>':''}</div>`:'<div class="abs" style="color:var(--ink3)">결장·출전 불확실 선수 없음</div>'}
    ${lineup}
  </div>`;
}

/* ------------------------------------------------ 판단 근거 펼보기 */
const K3 = ['h','d','a'];
const bestKey = q => K3.reduce((a,k)=> q[k]>q[a] ? k : a, 'h');

function whyBlock(m){
  const e = m.explain;
  if(!e) return '';
  const pcv = v => (v*100).toFixed(0)+'%';
  const fac = v => {
    const d = (v-1)*100;
    const tag = Math.abs(d) < 0.5 ? '±0%' : `${d>0?'+':''}${d.toFixed(0)}%`;
    return `×${v.toFixed(2)}<span class="pc">${tag}</span>`;
  };
  const L = e.lam, M = e.models, MK = e.market;
  const probRow = (label, q) => {
    const b = bestKey(q);
    return `<tr><td>${label}</td>${K3.map(k=>`<td>${k===b?`<b>${pcv(q[k])}</b>`:pcv(q[k])}</td>`).join('')}</tr>`;
  };
  const mktTable = MK.available ? `<table class="why-t">
      <tr><th></th><th>홈</th><th>무</th><th>원정</th></tr>
      ${probRow('모델', MK.model)}${probRow('시장', MK.market)}
      <tr><td>차이</td>${K3.map(k=>{
        const d = MK.edge[k]*100;
        const t = Math.abs(d) < 0.5 ? '0%p' : `${d>0?'+':''}${d.toFixed(0)}%p`;
        return `<td class="${d>=1.5?'why-up':(d<=-1.5?'why-down':'')}">${t}</td>`;
      }).join('')}</tr>
    </table>` : '';
  const lam = `<table class="why-t">
      <tr><th></th><th>홈</th><th>원정</th></tr>
      <tr><td>리그 평균 기준</td><td>${L.base.h.toFixed(2)}</td><td>${L.base.a.toFixed(2)}</td></tr>
      <tr><td>공격 강도</td><td>${fac(L.att.h)}</td><td>${fac(L.att.a)}</td></tr>
      <tr><td>상대 수비 강도</td><td>${fac(L.dfn.h)}</td><td>${fac(L.dfn.a)}</td></tr>
      <tr><td>부상·선발 보정</td><td>${fac(L.adj.h)}</td><td>${fac(L.adj.a)}</td></tr>
      <tr class="tot"><td>최종 λ</td><td>${L.final.h.toFixed(2)}</td><td>${L.final.a.toFixed(2)}</td></tr>
    </table>`;
  return `<details class="why"><summary><span>🔍 판단 근거 보기</span><span>▾</span></summary>
    <div class="why-lead">${esc(e.summary)}</div>
    ${(e.score && e.score.lines && e.score.lines.length) ? `<div class="why-mismatch"><div class="wm-h">왜 승부 예측과 최빈 스코어가 다른가</div>${e.score.lines.map(l=>`<div>${esc(l)}</div>`).join('')}</div>` : ''}
    <div class="why-h">1. 기대득점(λ) 분해</div>
    ${lam}
    <div class="why-note">리그 평균 기준에 공격 강도·상대 수비 강도·부상·선발 보정을 차례로 곱한 값이 최종 λ입니다. 클수록 그 팀의 득점 기대가 높습니다.</div>
    <div class="why-h">2. 모델 내부 비교</div>
    <table class="why-t">
      <tr><th></th><th>홈</th><th>무</th><th>원정</th></tr>
      ${probRow('Dixon-Coles<span class="mo2">(득점 통계 모델)</span>', M.dc)}${probRow('LightGBM<span class="mo2">(AI 지표 모델)</span>', M.lgbm)}${probRow('앙상블<span class="mo2">(60% DC + 40% AI)</span>', M.blend)}
    </table>
    <div class="why-note">${esc(M.note)}</div>
    <div class="why-h">3. 시장 배당과의 차이</div>
    ${mktTable}${MK.available ? '' : `<div class="why-note">${esc(MK.note)}</div>`}
    ${MK.available ? `<div class="why-note">${esc(MK.note)}${MK.book?` <span style="color:var(--ink3)">(${esc(MK.book)})</span>`:''}</div>` : ''}
    <div class="why-h">4. 변수·리스크</div>
    <ul class="why-risk">${(e.risks||[]).map(r=>`<li>${esc(r)}</li>`).join('')}</ul>
    <div class="why-note" style="color:var(--ink3)">‘출전 가능 %’는 FPL이 매긴 다음 경기 출전 가능 확률입니다(낮을수록 결장 가능성이 큼). ‘결장’은 출전이 불가능한 선수입니다.</div>
    <div class="why-note" style="color:var(--ink3)">Dixon-Coles 홈 이점 +${L.params.gamma.toFixed(2)} · 저득점 보정 ρ ${L.params.rho.toFixed(3)} · ${L.params.teams}팀 적합</div>
  </details>`;
}

function card(m){
  const h = D.teams[m.home], a = D.teams[m.away];
  const p = m.p;
  const sc = m.scores && m.scores[0] ? m.scores[0] : null;
  const S = m.explain && m.explain.score ? m.explain.score : {};
  const moTag = (S.modal && S.modal.o) ? `<span class="mo">${S.modal.o==='h'?'홈':(S.modal.o==='d'?'무':'원정')}</span>` : '';
  const best = p.h>=p.d&&p.h>=p.a ? 'h' : (p.a>=p.d ? 'a' : 'd');
  const scores = (m.scores||[]).slice(0,4).map(s=>`<span class="chip"><b>${s.s}</b> ${pct(s.p)}%</span>`).join('');
  const market = m.market ? `<div class="market">시장 배당 기준 <b>${pct(m.market.h)}% · ${pct(m.market.d)}% · ${pct(m.market.a)}%</b> <span style="color:var(--ink3)">(DraftKings = 실제 베팅 업체 배당, 마진 제거)</span></div>` : '';
  const state = m.state==='lineup' ? '<span class="state lineup">선발 XI 반영</span>'
              : '<span class="state injury">부상 반영 · 선발 미공개</span>';
  return `<article class="card">
    <div class="card-top">
      <div class="when"><span class="gw">${esc(m.gw||'')}</span>${esc(m.kst)}</div>
      ${state}
    </div>
    <div class="teams">
      <div class="team">${badge(h)}<span><span class="nm">${esc(h.ko)}</span><span class="en">${esc(h.name)}</span></span></div>
      <div class="vs">vs</div>
      <div class="team away">${badge(a)}<span><span class="nm">${esc(a.ko)}</span><span class="en">${esc(a.name)}</span></span></div>
    </div>
    <div class="bar"><span class="h" style="width:${(p.h*100).toFixed(1)}%"></span><span class="d" style="width:${(p.d*100).toFixed(1)}%"></span><span class="a" style="width:${(p.a*100).toFixed(1)}%"></span></div>
    <div class="pnums"><span>홈승 <b>${pct(p.h)}%</b></span><span>무 <b>${pct(p.d)}%</b></span><span>원정승 <b>${pct(p.a)}%</b></span></div>
    <div class="line">
      <span title="Dixon-Coles 득점 분포의 단일 최빈 스코어 — 승부 확률(앙상블)과 계산이 다릅니다">최빈 스코어 <b>${sc?sc.s:'-'}</b>${moTag}</span>
      <span>기대득점(λ) <b>${m.lambda.h.toFixed(2)}</b> : <b>${m.lambda.a.toFixed(2)}</b></span>
      <span title="Dixon-Coles — 베팅 사이트가 아닌 우리 득점 통계 모델: 공격·수비 강도(λ)로 스코어별 확률을 계산합니다(앙상블 60%)">Dixon-Coles<span class="mt">(득점통계)</span> <b>${pct(m.p_dc.h)}/${pct(m.p_dc.d)}/${pct(m.p_dc.a)}</b></span>
      <span title="LightGBM — 베팅 사이트가 아닌 우리 AI 머신러닝 모델: 경기 지표 32개를 학습해 승무패를 예측합니다(앙상블 40%)">LightGBM<span class="mt">(AI모델)</span> <b>${pct(m.p_lgbm.h)}/${pct(m.p_lgbm.d)}/${pct(m.p_lgbm.a)}</b></span>
    </div>
    <div class="chips">${scores}</div>
    ${S.short ? `<div class="scorehint">${esc(S.short)}</div>` : ''}
    ${market}
    ${whyBlock(m)}
    <details class="more"><summary><span>팀 정보 · 결장자 · 라인업</span><span>▾</span></summary>
      <div class="cols">${teamPanel(h)}${teamPanel(a)}</div>
    </details>
  </article>`;
}

document.getElementById('sub').textContent = D.subtitle || '';
document.getElementById('upd').textContent = '마지막 갱신 ' + D.updated_kst + ' (KST) · ' + (D.mode==='auto'?'자동 갱신':'수동 빌드');
document.getElementById('strip').innerHTML = (D.tags||[]).map(t=>`<span class="tag">${t}</span>`).join('');
document.getElementById('note').innerHTML = D.note || '';

/* ---------------------------------------------------------------- 누적 적중도 */
const koName = n => (D.teams && D.teams[n] && D.teams[n].ko) ? D.teams[n].ko : n;
const f1 = v => v==null ? '—' : (v*100).toFixed(1)+'%';
const f3 = v => v==null ? '—' : Number(v).toFixed(3);
const f4 = v => v==null ? '—' : Number(v).toFixed(4);
const fmt = v => (v==null || isNaN(v)) ? '—' : v;

function resRow(r){
  const p = r.p||{};
  const pickKo = r.pick_ko || (r.pick==='h'?'홈승':(r.pick==='d'?'무':'원정승'));
  const market = (r.market_hit==null) ? '' : ` · 시장 ${r.market_hit?'적중':'실패'}`;
  return `<div class="res">
    <div class="l">
      <div class="t">${esc(r.gw_label||'')}${r.gw_label?' · ':''}${esc(r.kickoff_kst||'')}${r.state==='lineup'?' · 선발 반영':''}</div>
      <div class="m"><b>${esc(koName(r.home_team))}</b> ${fmt(r.home_goals)} : ${fmt(r.away_goals)} <b>${esc(koName(r.away_team))}</b> <span style="color:var(--ink3)">(${esc(r.actual_ko||'')})</span></div>
      <div class="sub2">예측 ${esc(pickKo)} ${pct(p.h)}/${pct(p.d)}/${pct(p.a)} · 스코어 ${esc(r.predicted_score||'-')} → ${fmt(r.home_goals)}-${fmt(r.away_goals)} · log-loss ${f3(r.log_loss)}${market}</div>
    </div>
    <div class="r"><span class="hit ${r.hit?'y':'n'}">${r.hit?'O 적중':'X 실패'}</span></div>
  </div>`;
}

function trackBlock(T){
  if(!T) return '';
  const L = T.live||{}, B = T.backtest||{}, P = T.pending||{}, MK = T.market||{}, BY = T.by_outcome||{};
  const rows = T.results||[];
  const nEv = L.evaluated||0;
  const chip = nEv
    ? `<span class="state lineup">실시간 ${nEv}경기 채점</span>`
    : `<span class="state injury">${esc(((P.rounds&&P.rounds[0])?P.rounds[0].label:'') || '아직 채점 없음')} 시작 전</span>`;

  const tile = (k,v,s) => `<div class="metric"><div class="k">${k}</div><div class="v">${v}</div><div class="s">${s}</div></div>`;
  const tiles = [
    tile('채점 경기', `${nEv}경기`, nEv ? `적중 ${L.hits} · 실패 ${nEv-(L.hits||0)}` : '아직 없음'),
    tile('적중률', f1(L.accuracy), nEv ? '최고 확률 선택 기준' : '결과 확정 후 자동 계산'),
    tile('Log-loss', f3(L.log_loss), nEv ? `Brier ${f3(L.brier)}` : '낮을수록 좋음'),
    tile('시장 Log-loss', MK.evaluated ? f3(MK.log_loss) : '—', MK.evaluated ? `시장 적중률 ${f1(MK.accuracy)}` : '채점 전'),
  ].join('');

  const hintParts = [];
  if(P.label) hintParts.push(`<b>${esc(P.label)}</b>`);
  if(T.hint) hintParts.push(esc(T.hint));
  else if(P.label) hintParts.push('결과가 확정되면 자동으로 채점됩니다.');
  const hint = hintParts.length ? `<div class="hintline">${hintParts.join('<br>')}</div>` : '';

  const brk = nEv ? `<div class="break">${['h','d','a'].map(k=>{
      const o = BY[k]||{}; return `${esc(o.label||k)} <b>${o.hits||0}/${o.picks||0}</b>${o.accuracy!=null?` (${f1(o.accuracy)})`:''}`;
    }).join(' · ')}${L.score_exact!=null?` · 예상 스코어 일치 <b>${L.score_exact}</b>경기`:''}</div>` : '';

  const mkt = MK.evaluated ? `<div class="mkt">시장(마감 배당) 대비 같은 ${MK.evaluated}경기 — 모델 <b>${f3(MK.model_log_loss)}</b> vs 시장 <b>${f3(MK.log_loss)}</b> `
      + `<span style="color:var(--ink3)">(${(MK.model_log_loss-MK.log_loss>=0?'+':'')+(MK.model_log_loss-MK.log_loss).toFixed(3)} · 작을수록 우수)</span></div>`
    : `<div class="mkt">시장 배당 비교 — <span style="color:var(--ink3)">채점된 경기가 쌓이면 모델과 시장(마감 배당)의 log-loss를 나란히 표시합니다.</span></div>`;

  const base = `<div class="base">참고 백테스트(실시간 누적과 별개) — ${esc(B.label||'')} <b>log-loss ${f4(B.log_loss)}</b> · <b>적중률 ${f1(B.accuracy)}</b> · 시장 마감 <b>${f4(B.market_log_loss)}</b></div>`;

  let list = '';
  if(nEv){
    list = `<details class="more" ${nEv<=10?'open':''}><summary><span>경기별 채점 내역 (${nEv}경기)</span><span>▾</span></summary>
      ${rows.map(resRow).join('')}
    </details>`;
  } else {
    list = `<div class="small">완료된 경기가 쌓이면 경기별 예측 확률·예상 스코어·실제 스코어·적중 여부가 여기에 표시됩니다.</div>`;
  }

  return `<section class="card">
    <div class="card-top">
      <div class="when"><span class="gw">Live</span>누적 적중도</div>
      ${chip}
    </div>
    <div class="metrics">${tiles}</div>
    ${hint}${brk}${mkt}${base}${list}
  </section>`;
}

document.getElementById('track').innerHTML = trackBlock(D.track);
const list = document.getElementById('list');
list.innerHTML = (D.matches||[]).length ? D.matches.map(card).join('')
  : '<div class="empty">지금은 예측할 다음 라운드 경기가 없습니다. 라운드 일정이 잡히면 자동으로 채워집니다.</div>';
document.getElementById('foot').innerHTML = D.footer || '';

/* 테마 토글 */
const root = document.documentElement;
const saved = (()=>{try{return localStorage.getItem('epl-theme')}catch(e){return null}})();
if (saved) root.dataset.theme = saved;
document.getElementById('theme').onclick = () => {
  const dark = root.dataset.theme ? root.dataset.theme==='dark'
    : matchMedia('(prefers-color-scheme: dark)').matches;
  const next = dark ? 'light' : 'dark';
  root.dataset.theme = next;
  try{ localStorage.setItem('epl-theme', next); }catch(e){}
};
</script>
</body>
</html>
"""


def render(payload: dict) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    title = f"{payload.get('gameweek', {}).get('name', '')} {payload.get('season', '')}".strip()
    html = TEMPLATE.replace("__DATA__", data).replace("__TITLE_ROUND__", title)
    return html
