"""정적 대시보드(index.html) 생성 — 데이터를 그대로 박아 넣어 파일 하나로 열린다.

선발 XI 가 공개되면 카드 안에 초록 그라운드 위 포메이션 배치(pitch_svg)를 그린다.
"""
from __future__ import annotations

import json
from html import escape as _esc

TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>유럽 4대 리그 · UEFA 승부 예측</title>
<meta name="description" content="EPL(잉글랜드) · 라리가(스페인) · 세리에 A(이탈리아) · 분데스리가(독일) · 챔피언스리그 · 유로파리그 — 유럽 4대 리그와 UEFA 대회 다음 경기의 승·무·패 확률과 예상 스코어를 Dixon-Coles·LightGBM 자체 모델로 계산해 보여 줍니다.">
<link rel="canonical" href="https://woojeongryeol.github.io/eplsoccerpredict/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="유럽 4대 리그 · UEFA 승부 예측">
<meta property="og:title" content="유럽 4대 리그 · UEFA 승부 예측">
<meta property="og:description" content="EPL · 라리가 · 세리에 A · 분데스리가 · 챔피언스리그 · 유로파리그 — 유럽 4대 리그와 UEFA 대회 다음 경기의 승·무·패 확률과 예상 스코어를 직접 돌리는 자체 모델(Dixon-Coles · LightGBM)로 계산해 보여 줍니다.">
<meta property="og:url" content="https://woojeongryeol.github.io/eplsoccerpredict/">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="유럽 4대 리그 · UEFA 승부 예측">
<meta name="twitter:description" content="EPL · 라리가 · 세리에 A · 분데스리가 · 챔피언스리그 · 유로파리그 — 유럽 4대 리그와 UEFA 대회 다음 경기의 승·무·패 확률과 예상 스코어.">
<meta name="theme-color" content="#0b1220">
<style>
:root{
  --bg:#f4f6fb; --card:#ffffff; --ink:#111827; --ink2:#4b5563; --ink3:#8b93a5;
  --line:#e5e8f0; --home:#2f6df6; --draw:#9aa4b8; --away:#f4772e;
  --accent:#1f6feb; --chip:#eef2ff; --ok:#12a05a; --warn:#d97706; --bad:#dc2626;
  --shadow:0 1px 2px rgba(16,24,40,.06),0 8px 24px rgba(16,24,40,.06);
  /* 스코어 격자 — 확률이 낮은 칸/높은 칸의 색 농도와 영역 경계선 색 */
  --sg-lo:8%; --sg-hi:80%; --sg-bnd:#3f4756;
  --sg-base:var(--card); --sg-ink:#111827;
}
@media (prefers-color-scheme: dark){
  :root{ --bg:#0b1220; --card:#131c2e; --ink:#eef2ff; --ink2:#aab4c8; --ink3:#7d879b;
    --line:#243049; --chip:#1b2740; --shadow:0 1px 2px rgba(0,0,0,.4),0 10px 30px rgba(0,0,0,.35);
    --sg-lo:6%; --sg-hi:78%; --sg-bnd:#1b2438;
    --sg-base:#dfe4ec; --sg-ink:#151c29; }
}
html[data-theme="light"]{ --bg:#f4f6fb; --card:#ffffff; --ink:#111827; --ink2:#4b5563; --ink3:#8b93a5;
  --line:#e5e8f0; --chip:#eef2ff; --shadow:0 1px 2px rgba(16,24,40,.06),0 8px 24px rgba(16,24,40,.06);
  --sg-lo:8%; --sg-hi:80%; --sg-bnd:#3f4756;
  --sg-base:var(--card); --sg-ink:#111827; }
html[data-theme="dark"]{ --bg:#0b1220; --card:#131c2e; --ink:#eef2ff; --ink2:#aab4c8; --ink3:#7d879b;
  --line:#243049; --chip:#1b2740; --shadow:0 1px 2px rgba(0,0,0,.4),0 10px 30px rgba(0,0,0,.35);
  --sg-lo:6%; --sg-hi:78%; --sg-bnd:#1b2438;
  --sg-base:#dfe4ec; --sg-ink:#151c29; }
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",Roboto,sans-serif;
  -webkit-text-size-adjust:100%;line-height:1.45}
.wrap{max-width:860px;margin:0 auto;padding:20px 14px 56px}
header.top{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:10px}
.tabs{display:flex;gap:6px;margin:2px 0 4px;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tab{flex:0 0 auto;font:inherit;font-size:13px;font-weight:650;color:var(--ink2);background:var(--card);
  border:1px solid var(--line);border-radius:999px;padding:7px 14px;cursor:pointer;white-space:nowrap;
  -webkit-tap-highlight-color:transparent;touch-action:manipulation}
.tab.on{background:var(--accent);border-color:var(--accent);color:#fff;box-shadow:0 2px 9px rgba(31,111,235,.28)}
.tab:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.gloss-src{font-size:11px;color:var(--ink3);line-height:1.55;margin-top:8px;border-top:1px dashed var(--line);padding-top:7px}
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
.teams{display:grid;grid-template-columns:minmax(0,1fr) 44px minmax(0,1fr);align-items:center;gap:4px}
.team{display:flex;align-items:center;gap:8px;min-width:0}
.team.away{flex-direction:row-reverse;text-align:right}
.team img{width:28px;height:28px;object-fit:contain;flex:0 0 auto}
/* 팀명 영역 — 좁은 화면에서 긴 팀명이 반대편 팀명·가운데 vs 와 겹치지 않도록 남는 폭만큼만 차지하고 최대 2줄에서 접는다 */
.team .tn{display:block;flex:1 1 auto;min-width:0}
.team .nm{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;
  font-size:15px;font-weight:650;letter-spacing:-.02em;line-height:1.25;overflow-wrap:break-word;word-break:keep-all}
.team .en{display:block;font-size:10.5px;color:var(--ink3);font-weight:500;line-height:1.3;overflow-wrap:anywhere}
.vs{text-align:center;color:var(--ink3);font-size:11px;font-weight:600}
.bar{display:flex;height:10px;border-radius:6px;overflow:hidden;margin:12px 0 6px;background:var(--chip)}
.bar span{display:block;height:100%}
.bar .h{background:var(--home)}
.bar .d{background:var(--draw)}
.bar .a{background:var(--away)}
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
.panel h4 img{width:18px;height:18px;flex:0 0 auto}
/* 팀 이름(한글+영문)은 왼쪽에서 줄어들고, 최근 5경기 뱃지는 이름 길이와 상관없이 오른쪽 끝에 붙는다 */
.panel h4 .th{flex:1 1 auto;min-width:0;line-height:1.3}
.panel h4 .th .en{color:var(--ink3);font-weight:500;font-size:11.5px;margin-left:3px;overflow-wrap:anywhere}
.kv{display:flex;justify-content:space-between;font-size:11.5px;color:var(--ink2);padding:1.5px 0}
.kv b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums}
.form{display:inline-flex;gap:3px;margin-left:auto;flex:0 0 auto;align-self:center}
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
/* 그라운드 포메이션 배치 — 선발 XI 공개 시 카드 안에 그린다 */
.pitchbox{margin-top:10px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:9px 9px 10px}
.pitchbox .ph{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;margin:0 1px 7px}
.pitchbox .pt{font-size:12.5px;font-weight:700;color:var(--ink)}
.pitchbox .ps{font-size:10.5px;color:var(--ink3);line-height:1.4}
.pitchbox svg.pitch{display:block;width:100%;max-width:720px;height:auto;margin:0 auto;border-radius:8px}
.pitchbox svg.pitch text{pointer-events:none}
.pitchbox .pf{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:8px;font-size:10.5px;color:var(--ink2)}
.pitchbox .pf b{color:var(--ink);font-weight:600}
.pitchbox .dotk{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}
.lineup-note{font-size:11.5px;color:var(--ink2);margin-top:10px;background:var(--chip);border-radius:10px;padding:8px 10px;line-height:1.55}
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
/* 백테스트 비교표 — 3열(모델·오차·적중률) + 쉬운 기준선 설명 */
.note .bt-lead{font-size:11.5px;color:var(--ink2);line-height:1.6;margin-top:9px;background:var(--chip);
  border-radius:9px;padding:7px 9px}
.note .bt-lead b{color:var(--ink)}
.note table.bt{margin-top:7px}
.note .bt th{font-size:10.5px;font-weight:700;color:var(--ink3);text-align:right;padding:0 0 5px;
  border-bottom:1px solid var(--line);line-height:1.35}
.note .bt th:first-child{text-align:left}
.note .bt td{font-size:11.5px}
.note .bt td:first-child{text-align:left;padding-right:8px}
.note .bt td:nth-child(2),.note .bt td:nth-child(3){text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.note .bt tr.ours td{background:var(--chip);color:var(--ink);font-weight:700}
.note .bt tr.ref td{color:var(--ink3);font-size:10.5px;border-bottom:0}
/* Log-loss 눈금 — 숫자가 어느 정도인지 한눈에 */
.note .scale{margin-top:9px;border-top:1px dashed var(--line);padding-top:8px}
.note .sc-h{font-size:11px;font-weight:700;color:var(--ink2);margin-bottom:2px}
.note .scale ul{list-style:none;margin:4px 0 0;padding:0}
.note .scale li{position:relative;padding:3px 6px 3px 16px;font-size:11.5px;color:var(--ink2);line-height:1.5}
.note .scale li:before{content:"";position:absolute;left:0;top:9px;width:9px;height:9px;border-radius:50%;
  background:var(--card);border:2px solid var(--ink3);box-sizing:border-box}
.note .scale li:after{content:"";position:absolute;left:4px;top:20px;bottom:-1px;width:1px;background:var(--line)}
.note .scale li:last-child:after{display:none}
.note .scale li .v{display:inline-block;min-width:34px;font-weight:700;color:var(--ink);
  font-variant-numeric:tabular-nums}
.note .scale li em{font-style:normal;color:var(--ink3);font-size:10.5px}
.note .scale li.worst:before{border-color:var(--bad)}
.note .scale li.ours:before{border-color:var(--accent)}
.note .scale li.best:before{border-color:var(--ok)}
.note .scale li.ours{background:var(--chip);border-radius:8px;color:var(--ink2)}
.note .sc-note{font-size:10.5px;color:var(--ink3);margin-top:5px;line-height:1.5}
/* 누적 적중도 — Log-loss 기준선 한 줄 */
.metric-scale{font-size:11px;color:var(--ink2);background:var(--chip);border-radius:9px;padding:7px 9px;
  margin-top:9px;line-height:1.55}
.metric-scale b{color:var(--ink)}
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
.note .mh2{font-size:11.5px;color:var(--ink2);line-height:1.6;margin-top:6px;padding-top:6px;border-top:1px dashed var(--line)}
.note .mh2 b{color:var(--ink)}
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
.ht-src .ht-ring{display:block;font-size:10px;color:var(--ink3);margin-top:2px}
.ht-lead{font-size:11.5px;color:var(--ink2);line-height:1.6;background:var(--chip);border-radius:9px;padding:7px 9px;margin:7px 0 2px}
.ht-lead b{color:var(--ink)}
.ht-note{font-size:10.5px;color:var(--ink3);margin-top:7px;border-top:1px solid var(--line);padding-top:6px}
.empty{background:var(--card);border:1px dashed var(--line);border-radius:14px;padding:24px;text-align:center;color:var(--ink2);font-size:13px}
/* UEFA 휴식기 안내 — 다음 라운드 예정 + 백테스트 기준선 + 최근 채점 요약 */
.breakbox{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 16px;box-shadow:var(--shadow)}
.breakbox .bt-h{font-size:15px;font-weight:700;color:var(--ink);letter-spacing:-.01em}
.breakbox .bt-d{font-size:12.5px;color:var(--ink2);margin-top:5px;line-height:1.6}
.breakbox .bt-sec{margin-top:13px;border-top:1px dashed var(--line);padding-top:11px}
.breakbox .bt-k{font-size:11px;color:var(--ink3);font-weight:600}
.breakbox table{width:100%;border-collapse:collapse;margin-top:6px;font-size:11.5px;font-variant-numeric:tabular-nums}
.breakbox th{text-align:left;color:var(--ink3);font-weight:600;padding:4px 0;border-bottom:1px solid var(--line)}
.breakbox td{padding:5px 0;border-bottom:1px solid var(--line);color:var(--ink2)}
.breakbox td:last-child,.breakbox th:last-child{text-align:right}
.breakbox tr.ours td{color:var(--ink);font-weight:700}
.breakbox .bt-n{font-size:11px;color:var(--ink3);margin-top:6px;line-height:1.55}
.breakbox .bt-auto{margin-top:9px;background:var(--chip);border-left:3px solid var(--accent);border-radius:8px;
  padding:7px 9px;font-size:12px;color:var(--ink);line-height:1.6}
@media (max-width:560px){ .tabs{flex-wrap:wrap;overflow-x:visible} }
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
.resdays{display:flex;flex-direction:column;gap:6px;margin-top:8px}
.resday{border:1px solid var(--line);border-radius:10px;background:var(--bg);overflow:hidden}
.resday>summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px;
  padding:7px 10px;font-size:11.5px;font-weight:600;color:var(--ink2);-webkit-tap-highlight-color:transparent}
.resday>summary::-webkit-details-marker{display:none}
.resday>summary .dsum{min-width:0;overflow-wrap:anywhere;word-break:keep-all}
.resday>summary .dsum b{color:var(--ink);font-weight:700}
.resday[open]>summary{color:var(--ink);border-bottom:1px solid var(--line)}
.resday>summary .dchev{flex:0 0 auto;font-size:10px;color:var(--ink3);display:inline-block;transition:transform .15s}
.resday[open]>summary .dchev{transform:rotate(180deg)}
.resday .resbody{padding:0 10px}
.res{display:block;padding:9px 0;border-bottom:1px solid var(--line);font-size:12px;min-width:0;overflow-wrap:anywhere;word-break:keep-all}
.res:last-child{border-bottom:0}
.res .t{font-size:12px;font-weight:650;color:var(--ink);line-height:1.45}
.res .t .vsw{margin:0 3px;color:var(--ink3);font-weight:500}
.res .t .meta{font-weight:500;color:var(--ink3)}
.res .pred{font-size:11.5px;color:var(--ink2);margin-top:3px;font-variant-numeric:tabular-nums;line-height:1.5}
.res .pred b{color:var(--ink);font-weight:650}
.res .actual{font-size:11.5px;color:var(--ink2);margin-top:3px;font-variant-numeric:tabular-nums;line-height:1.5;
  display:flex;flex-wrap:wrap;align-items:center;gap:3px 6px}
.res .actual .sc{font-size:14px;font-weight:700;color:var(--ink);letter-spacing:-.01em}
.res .actual .rl{font-weight:600;color:var(--ink)}
.pick{display:inline-block;font-size:10.5px;font-weight:700;color:var(--ink);background:var(--chip);border:1px solid var(--line);
  border-radius:999px;padding:1px 7px;white-space:nowrap}
.pick.h{color:#1d4ed8;background:#e8effe;border-color:#bfd3fb}
.pick.d{color:#4b5563;background:#eef1f6;border-color:#d3d9e5}
.pick.a{color:#b84a0c;background:#fef0e6;border-color:#f7cfae}
html[data-theme="dark"] .pick.h{color:#93b4ff;background:#14264a;border-color:#27457f}
html[data-theme="dark"] .pick.d{color:#c3cbe0;background:#222c44;border-color:#3a4763}
html[data-theme="dark"] .pick.a{color:#fdba8c;background:#3a2210;border-color:#6b3d1b}
@media (prefers-color-scheme: dark){
  .pick.h{color:#93b4ff;background:#14264a;border-color:#27457f}
  .pick.d{color:#c3cbe0;background:#222c44;border-color:#3a4763}
  .pick.a{color:#fdba8c;background:#3a2210;border-color:#6b3d1b}
}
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
/* 용어 설명 — title 호버 대신 탭·클릭·키보드로 여는 팝오버 */
.term-tip{font:inherit;color:inherit;background:none;border:0;padding:0;margin:0;cursor:pointer;display:inline;
  text-align:left;line-height:inherit;border-bottom:1px dotted var(--ink3);
  -webkit-tap-highlight-color:transparent;-webkit-user-select:none;user-select:none;touch-action:manipulation}
.term-tip .ti{display:inline-grid;place-items:center;width:13px;height:13px;margin-left:3px;
  border:1px solid var(--line);border-radius:50%;background:var(--card);color:var(--ink3);
  font-size:9px;font-weight:700;line-height:1;vertical-align:1px;-webkit-user-select:none;user-select:none}
.term-tip:hover{border-bottom-color:var(--accent);color:var(--ink)}
.term-tip[aria-expanded="true"]{color:var(--accent);border-bottom-color:var(--accent)}
.term-tip[aria-expanded="true"] .ti{border-color:var(--accent);color:var(--accent);background:var(--chip)}
.term-tip:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
.term-pop{position:absolute;z-index:999;max-width:min(330px,calc(100vw - 20px));background:var(--card);
  border:1px solid var(--line);border-radius:11px;box-shadow:0 6px 22px rgba(16,24,40,.2);
  padding:8px 10px;font-size:12px;line-height:1.55;color:var(--ink2)}
.term-pop[hidden]{display:none}
.term-pop .tp-h{display:block;font-weight:700;color:var(--ink);font-size:12px;margin-bottom:2px}
.term-pop b{color:var(--ink)}
.why-up{color:var(--ok)!important;font-weight:700}
.why-down{color:var(--bad)!important;font-weight:700}
ul.why-risk{margin:2px 0 0;padding-left:15px;font-size:11.5px;color:var(--ink2);line-height:1.6}
ul.why-risk li{margin:2px 0}
/* 모델별 확률 — 홈 승·무승부·원정팀 승 라벨을 붙인 칩.
   두 모델 행을 하나의 그리드로 묶고(행은 display:contents) 라벨 열과 확률 3열을
   공유해, 모델 이름 길이가 달라도 홈 승·무승부·원정팀 승의 시작 X 좌표가 위아래로 같다. */
.mprobs{display:grid;grid-template-columns:max-content repeat(3,max-content);
  justify-content:start;align-items:center;gap:4px 5px;margin-top:9px}
.mprow{display:contents}
.mprow .mplabel{min-width:0}
@media (max-width:560px){
  /* 좁은 화면: 라벨이 한 줄을 다 쓰고 확률 3개가 다음 줄에 나란히 — 두 행이 같은 구조로 접힌다. */
  .mprobs{grid-template-columns:repeat(3,max-content);gap:5px 5px}
  .mprobs .mplabel{grid-column:1/-1}
}
@media (max-width:380px){
  /* 320px대 폰에서도 확률 3개가 한 줄에 들어가도록 칩만 살짝 줄인다(줄바꿈으로 어긋나지 않게). */
  .mprobs{gap:5px 4px}
  .mprobs .pchip{font-size:11px;padding:2px 5px}
}
.pchip{display:inline-flex;align-items:center;gap:4px;font-size:11.5px;border-radius:7px;
  padding:2px 6px;background:var(--chip);white-space:nowrap;color:var(--ink2)}
.pchip b{color:var(--ink);font-variant-numeric:tabular-nums;font-weight:700}
.pchip:before{content:"";width:6px;height:6px;border-radius:50%;flex:0 0 auto}
.pchip.h:before{background:var(--home)}
.pchip.d:before{background:var(--draw)}
.pchip.a:before{background:var(--away)}
/* Dixon-Coles 스코어 격자 (0~4골 5×5)
   칸 배경은 범례·상단 막대와 같은 색(--home 파랑 · --draw 회색 · --away 주황)을
   --card 바탕에 섞어 만든다(색조는 그대로, 진하기만 확률에 따라 달라진다). */
.sgrid{width:100%;max-width:420px;border-collapse:separate;border-spacing:2px;table-layout:fixed;
  font-size:10.5px;font-variant-numeric:tabular-nums;margin:2px 0 6px}
.sgrid th{font-weight:600;color:var(--ink3);font-size:10px;text-align:center;padding:0}
.sgrid td{text-align:center;padding:4px 0;border-radius:6px;color:var(--ink);position:relative}
.sgrid .rl{background:none;color:var(--ink3);font-weight:600;text-align:right;padding-right:4px;font-size:10px}
.sgrid td.cell b{display:block;font-weight:700;font-size:11px;line-height:1.15}
.sgrid td.cell b .sgpc{font-size:.78em;font-weight:600;opacity:.85;margin-left:.5px}
/* 영역 색: 범례·막대와 같은 변수를 그대로 쓴다 */
.sgrid td.cell{background:rgba(var(--sg-rgb,47,109,246),.14);
  background:color-mix(in oklab, var(--sg-c) calc(var(--sg-lo) + var(--sg-t,0) * (var(--sg-hi) - var(--sg-lo))), var(--sg-base));
  color:var(--sg-ink)}
.sgrid td.cell[data-r="h"]{--sg-c:var(--home);--sg-rgb:47,109,246}
.sgrid td.cell[data-r="d"]{--sg-c:var(--draw);--sg-rgb:154,164,184}
.sgrid td.cell[data-r="a"]{--sg-c:var(--away);--sg-rgb:244,119,46}
/* 홈 승 / 무승부 / 원정팀 승 경계 — 무승부 대각선 칸을 계단식으로 두른다 */
.sgrid td.dg{position:relative;z-index:1;box-shadow:0 0 0 2px var(--sg-bnd)}
.sgrid td.tau{outline:1.5px solid var(--ink3);outline-offset:-1.5px}
.sgrid td.tau:after{content:"τ";position:absolute;top:1px;right:2px;font-size:8px;color:var(--ink3);line-height:1}
/* 축 머리글 — 위(가로)=원정 골, 왼쪽(세로)=홈 골 */
.sgrid th.sg-x{font-size:9.5px;font-weight:700;color:var(--ink2);text-align:center;padding:0 0 3px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sgrid th.sg-x b{color:var(--ink);font-weight:700}
.sgrid th.sg-x .arw{color:var(--away);font-weight:700}
.sgrid th.sg-y{padding:0 2px 0 0;vertical-align:middle}
.sgrid th.sg-y span{display:inline-block;writing-mode:vertical-rl;text-orientation:upright;white-space:nowrap;
  font-size:9.5px;font-weight:700;color:var(--ink2);line-height:1;letter-spacing:.2px}
.sgrid th.sg-y b{color:var(--ink);font-weight:700}
.sgrid col.c0{width:15px}
.sgrid col.c1{width:34px}
.sgrid th.sg-corner{padding:0 2px 0 0;vertical-align:middle;line-height:1.2}
.sgrid th.sg-corner span{display:block;white-space:nowrap;font-size:8.5px;font-weight:700;letter-spacing:-.2px}
.sgrid th.sg-corner .ch{color:var(--home)}
.sgrid th.sg-c{font-size:10px;color:var(--ink3);padding:0 0 2px}
.sg-legend{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:10.5px;color:var(--ink2);margin:2px 0 6px}
.sq{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;vertical-align:0;
  background:var(--sg-c)}
.sq.h{--sg-c:var(--home)}
.sq.d{--sg-c:var(--draw)}
.sq.a{--sg-c:var(--away)}
.sg-tau{display:inline-block;border:1px solid var(--ink3);border-radius:3px;padding:0 3px;font-size:9.5px;line-height:1.3}
.sgt td,.sgt th{white-space:nowrap}
.sgt td{font-size:10.5px}
/* LightGBM TreeSHAP 기여도 */
.shap-bar{display:block;height:4px;border-radius:3px;background:var(--chip);margin-top:2px;overflow:hidden;max-width:110px}
.shap-bar i{display:block;height:100%;border-radius:3px}
.shap-bar i.h{background:var(--home)}
.shap-bar i.d{background:var(--draw)}
.shap-bar i.a{background:var(--away)}
.sh-h{color:var(--home)!important;font-weight:700}
.sh-d{color:var(--ink)!important;font-weight:700}
.sh-a{color:var(--away)!important;font-weight:700}
.sh-neg{color:var(--ink3)}
.shp td:first-child{font-size:11px;line-height:1.3}
/* '나머지 N개 지표 합' 행 — 누르면(탭하면) 바로 아래 행에 지표 이름 목록이 열린다 */
.shap-rest-btn{font:inherit;color:inherit;background:none;border:0;padding:0;margin:0;cursor:pointer;
  display:inline-flex;align-items:center;gap:3px;text-align:left;line-height:inherit;
  border-bottom:1px dotted var(--ink3);-webkit-tap-highlight-color:transparent;
  -webkit-user-select:none;user-select:none;touch-action:manipulation}
.shap-rest-btn .sr-arw{display:inline-block;font-size:9px;line-height:1;color:var(--ink3);transition:transform .15s}
.shap-rest-btn[aria-expanded="true"]{color:var(--accent);border-bottom-color:var(--accent)}
.shap-rest-btn[aria-expanded="true"] .sr-arw{transform:rotate(180deg);color:var(--accent)}
.shap-rest-btn:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
.shap-rest-row[hidden]{display:none}
.shap-rest-row td{text-align:left!important;padding:6px 0 5px}
.shap-rest-list{display:flex;flex-wrap:wrap;gap:4px 5px;max-width:100%;white-space:normal}
.shap-rest-chip{display:inline-block;max-width:100%;font-size:10.5px;line-height:1.35;padding:2px 6px;
  border-radius:6px;background:var(--chip);color:var(--ink2);white-space:normal;overflow-wrap:anywhere}
@media (max-width:560px){
  .shap-rest-chip{font-size:10px;padding:2px 5px}
}
.why-formula{font-size:11.5px;font-weight:600;color:var(--ink);background:var(--chip);border-radius:8px;
  padding:5px 8px;margin:2px 0 6px;line-height:1.6;overflow-x:auto}
.why-sub{font-size:10.5px;color:var(--ink3);margin-top:4px;line-height:1.55}
.why-t th.wout{color:var(--home)}
.why-t th.dout{color:var(--draw)}
.why-t th.aout{color:var(--away)}
/* 판단 근거 — 계산 과정 한 줄식 & 단계별 출현 */
.why-stage{display:block}
.calc{margin:2px 0 10px;padding:8px 9px;border:1px dashed var(--line);border-radius:11px;background:var(--card)}
.calc-top{display:flex;align-items:flex-start;justify-content:space-between;gap:6px 8px;flex-wrap:wrap}
.calc-h{font-size:11.5px;font-weight:700;color:var(--ink);display:flex;flex-direction:column;gap:1px}
.calc-hs{font-size:10.5px;font-weight:500;color:var(--ink3);line-height:1.45}
.calc-replay{font:inherit;font-size:10.5px;font-weight:600;color:var(--ink2);background:var(--chip);
  border:1px solid var(--line);border-radius:999px;padding:3px 9px;cursor:pointer;white-space:nowrap;
  -webkit-tap-highlight-color:transparent;touch-action:manipulation}
.calc-replay:hover{color:var(--accent);border-color:var(--accent)}
.calc-replay:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.calc-row{display:flex;flex-wrap:wrap;align-items:center;gap:5px 6px;margin-top:8px}
.calc-lbl{font-size:10.5px;font-weight:700;color:var(--ink2);min-width:56px;line-height:1.3}
.calc-chain{display:flex;flex-wrap:wrap;align-items:center;gap:4px}
.ctok{position:relative;display:inline-flex;flex-direction:column;align-items:center;gap:1px;
  padding:3px 7px;border-radius:9px;background:var(--chip);border:1px solid var(--line);line-height:1.15}
.ctok b{font-size:13px;font-weight:700;color:var(--ink);font-variant-numeric:tabular-nums}
.ctok i{font-style:normal;font-size:9px;color:var(--ink3);white-space:nowrap}
.ctok-final{background:var(--accent);border-color:var(--accent);box-shadow:0 2px 9px rgba(31,111,235,.32)}
.ctok-final b{color:#fff}
.ctok-final i{color:rgba(255,255,255,.9)}
.ctok-final::after{content:"";position:absolute;inset:-1px;border-radius:9px;border:2px solid var(--accent);
  opacity:0;pointer-events:none}
.cop{font-size:11.5px;font-weight:600;color:var(--ink3)}
@keyframes ctokIn{
  0%{opacity:0;transform:translateY(8px) scale(.9)}
  55%{opacity:1;transform:translateY(-1px) scale(1.08)}
  80%{transform:translateY(0) scale(.985)}
  100%{opacity:1;transform:none}
}
@keyframes copIn{0%{opacity:0}100%{opacity:1}}
@keyframes ctokRing{0%{opacity:.6;transform:scale(.92)}100%{opacity:0;transform:scale(1.45)}}
@keyframes stageIn{0%{opacity:0;transform:translateY(9px)}100%{opacity:1;transform:none}}
/* .play는 펼 때 JS가 붙인다 — 없으면 애니메이션 없이 전부 보인다 */
details.why.play .ctok{animation:ctokIn .44s cubic-bezier(.2,.85,.3,1) both}
details.why.play .cop{animation:copIn .26s linear both}
details.why.play .ctok-final::after{animation:ctokRing .9s ease-out both;animation-delay:inherit}
details.why.play .why-stage{animation:stageIn .42s cubic-bezier(.2,.85,.3,1) both}
@media (prefers-reduced-motion: reduce){
  details.why.play .ctok,details.why.play .cop,details.why.play .why-stage,
  details.why.play .ctok-final::after{animation:none!important;opacity:1!important;transform:none!important}
  .calc-replay{display:none}
}
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <div>
      <h1><span class="ball">⚽</span>유럽 4대 리그 · UEFA 승부 예측</h1>
      <div class="sub" id="sub"></div>
      <div class="updated" id="upd"></div>
    </div>
    <button class="toggle" id="theme" aria-label="테마 전환">◐</button>
  </header>
  <nav class="tabs" id="tabs" role="tablist" aria-label="리그 선택"></nav>
  <div class="strip" id="strip"></div>
  <main id="list"></main>
  <details class="gloss" id="gloss">
    <summary><span>📘 용어 풀이 — Elo · xG · λ · 우리 모델(Dixon-Coles·LightGBM·앙상블) · 출전 가능 % · 오차 점수</span><span>▾</span></summary>
    <dl>
      <dt>Elo</dt>
      <dd><b>팀 전력 지수</b> — 팀의 상대 전력을 점수로 나타낸 것입니다. 높을수록 강팀이고, 홈 경기에는 홈 이점(약 +70점)을 더해 비교합니다. ClubElo에서 가져옵니다.</dd>
      <dt>xG / xGA</dt>
      <dd><b>기대득점(xG) / 기대실점(xGA)</b>. 슈팅 위치·상황으로 계산한 '들어갈 만한 골' 수치라서, 실제 골보다 팀의 공격·수비 실력을 잘 보여 줍니다. 최근 5경기 xG는 그 팀의 최근 5경기 평균 기대득점입니다.</dd>
      <dt>λ (기대득점)</dt>
      <dd>이 경기에서 각 팀이 넣을 것으로 예상되는 평균 골 수. Dixon-Coles가 산출하고 부상·선발 보정을 곱해 최종값을 냅니다.</dd>
      <dt>최빈 스코어</dt>
      <dd>Dixon-Coles가 만든 스코어 확률표에서 확률이 가장 높은 <b>한 가지 스코어</b>(예: 1-1). 승무패 확률(앙상블)과는 따로 계산해서 방향이 다를 수 있습니다.</dd>
      <dt>Dixon-Coles</dt>
      <dd><b>베팅 사이트가 아니라 우리가 직접 돌리는 자체 예측 모델</b>입니다. <b>득점 통계 모델</b>로, 팀별 공격·수비 강도에서 기대득점을 구합니다 — <b>λ<sub>홈</sub> = exp(공격력<sub>홈</sub> + 수비력<sub>원정</sub> + 홈 이점 γ)</b>, <b>λ<sub>원정</sub> = exp(공격력<sub>원정</sub> + 수비력<sub>홈</sub>)</b>. 이 λ로 포아송 분포에 저득점 보정(ρ)을 더한 스코어 확률표를 만들어 0-0·1-0 같은 <b>스코어별 확률</b>을 내고, 이를 합쳐 승무패 확률도 구합니다. 앙상블에서 60% 비중입니다.</dd>
      <dt>LightGBM</dt>
      <dd><b>역시 베팅 사이트가 아닌 자체 AI 예측 모델</b>입니다. Elo·최근 xG·휴식일·시즌 승점 등 32개 경기 지표를 과거 2,000여 경기에서 학습한 <b>그래디언트 부스팅 결정 트리(GBDT) 250그루</b>에 소프트맥스를 적용해 승·무·패 확률을 내는 <b>머신러닝(AI) 모델</b>. 앙상블에서 40% 비중입니다.</dd>
      <dt>앙상블</dt>
      <dd>두 모델 확률의 가중 평균 — <b>P<sub>최종</sub> = 0.6 × Dixon-Coles + 0.4 × LightGBM</b>. 서로 다른 방식(득점 통계·AI)의 오차가 겹치지 않게 섞어 단독 모델보다 오차 점수(log-loss)가 낮습니다. 결과별로 0.6 × 통계 모델 확률 + 0.4 × AI 모델 확률을 계산합니다. <b>UEFA 대회</b>는 Dixon-Coles+Elo · Elo 로지스틱 · LightGBM 세 모델을 <b>1/3씩 동일가중</b>으로 섞습니다.</dd>
      <dt>포아송 분포 (Poisson)</dt>
      <dd>골처럼 드물게 일어나는 사건이 일정 시간에 평균 λ번 일어날 때 0골·1골·2골…이 나올 확률을 주는 분포입니다. Dixon-Coles는 홈·원정 골 수를 각각의 기대득점(λ)으로 따로 계산해 곱하고, 0-0·1-0·0-1·1-1 네 칸에만 저득점 보정(τ)을 붙입니다.</dd>
      <dt>ρ (저득점 보정)</dt>
      <dd>Dixon-Coles가 0-0·1-0·0-1·1-1 네 저득점 스코어에만 곱하는 보정 계수(τ)입니다. 실제 축구는 독립 포아송보다 저득점·무승부가 조금 더 자주 나와서, <b>ρ가 음수면 0-0·1-1 확률을 올리고 1-0·0-1은 낮춥니다</b>. 경기마다 학습으로 정해집니다(예: −0.05).</dd>
      <dt>스코어 격자</dt>
      <dd>홈 골(세로) × 원정 골(가로) 0~4골 칸에 각 스코어가 나올 확률(%)을 적은 표입니다. <b>홈 승 영역(홈 &gt; 원정, 파랑)·무승부 대각선(회색)·원정팀 승 영역(주황)</b> 칸을 모두 더하면 Dixon-Coles의 홈 승·무승부·원정팀 승 확률이 됩니다. 5골 이상은 '기타'로 따로 더합니다.</dd>
      <dt>기여도 (TreeSHAP)</dt>
      <dd>LightGBM 같은 트리 모델의 예측을 지표별로 나눈 몫입니다. <b>기준 확률</b>(모든 경기의 평균 예측)에서 각 지표가 <b>홈 승·무승부·원정팀 승 쪽으로 몇 %p 더하고 뺐는지</b> 보여 줍니다. softmax가 비선형이라 개별 몫을 단순히 더한 값과 최종 확률의 차이는 '비선형 상호작용' 줄로 따로 모아 합계를 정확히 맞춥니다.</dd>
      <dt>softmax</dt>
      <dd>여러 결과의 점수(logit)를 모두 양수이면서 합이 1인 확률로 바꾸는 함수입니다. LightGBM은 홈 승·무승부·원정팀 승 세 점수에 softmax를 적용해 세 확률을 냅니다.</dd>
      <dt>%p (퍼센트 포인트)</dt>
      <dd>확률의 차이를 나타내는 단위입니다. 40%에서 45%로 오르면 <b>+5%p</b>입니다(45%가 40%보다 5% 큰 것과는 다름).</dd>
      <dt>Log-loss / Brier</dt>
      <dd>예측 확률이 실제 결과에 얼마나 가까웠는지 재는 오차 점수. <b>낮을수록</b> 정확합니다. 눈금 — 아무렇게나 찍기(33%씩) <b>1.10</b> · 우리 앙상블 <b>0.98</b> · 베팅 시장 마감 배당 <b>0.96</b>(현실 최고치) · <b>0.00</b>은 전부 맞혔을 때(이론상).</dd>
      <dt>시장 배당(마진 제거)</dt>
      <dd>DraftKings 같은 <b>실제 북메이커(베팅 업체)</b>가 매긴 배당에서 수수료(마진)를 빼고 환산한 시장의 예상 확률. 우리 모델 예측이 아니라, 위 두 모델과 나란히 놓고 어느 쪽을 더 높게 보는지 확인하는 비교용 값입니다.</dd>
      <dt>xGI</dt>
      <dd>선수의 공격 기여도(골+도움 기대값). FPL 데이터에서는 <b>출전가능률 × xGI</b>로 부상 결장 시 전력 손실을 계산합니다.</dd>
      <dt>결손 전력</dt>
      <dd>부상·출전 불가 선수의 기여도를 합산한 비율. 이 값으로 기대득점(λ)을 최대 ±15% 보정합니다.</dd>
      <dt>출전 가능 %</dt>
      <dd>FPL이 매긴 <b>다음 경기 출전 가능 확률</b>(chance_of_playing_next_round). <b>출전 가능 75%</b>는 4번 중 3번 정도 뛸 수 있다는 뜻이고, <b>결장</b>은 출전이 불가능한 선수입니다. 결손 전력에는 (1−출전가능률)×선수 기여도로 들어갑니다.</dd>
    </dl>
    <div class="gloss-src" id="gloss-src"></div>
  </details>
  <section id="track"></section>
  <div class="note" id="models">
    <div class="mh">이 페이지의 예측은 <b>우리가 직접 돌리는 자체 예측 모델</b>로 만듭니다 — <b>베팅 사이트가 아닙니다</b>.</div>
    <div class="mh2">이 값은 <b>외부 예측 사이트에서 결과값을 가져온 게 아닙니다</b> — <b>논문 공식과 오픈소스 알고리즘을 코드로 직접 구현</b>하고, 과거 <b><span class="n-train">2,050</span>경기</b>로 학습해 <b>매번 새로 계산</b>하는 <b>자체 모델</b>입니다. 카드에서 점선이 깔린 용어를 <b>탭(클릭)</b>하면 설명이 바로 뜹니다.</div>
    <div class="mrow"><span class="mtag">Dixon-Coles</span><span class="mkind self">우리 모델 · 득점 통계</span>양 팀의 공격·수비 강도(λ)로 0-0, 1-0 같은 <b>스코어별 확률</b>을 계산하는 축구 통계 모델입니다. 4대 리그 앙상블 비중 60% (UEFA는 Elo 모델과 함께 3모델 동일가중).</div>
    <div class="mrow"><span class="mtag">LightGBM</span><span class="mkind self">우리 모델 · AI</span>Elo·최근 xG·휴식일·시즌 승점 등 32개 경기 지표를 과거 2,000여 경기에서 학습해 <b>승·무·패 확률</b>을 내는 AI(머신러닝) 모델입니다. 4대 리그 앙상블 비중 40% (UEFA는 46개 지표·3모델 동일가중).</div>
    <div class="mrow"><span class="mtag">시장 배당</span><span class="mkind">베팅 업체</span>DraftKings 같은 <b>실제 북메이커(베팅 업체)</b>가 매긴 배당으로, 우리 모델과 나란히 놓고 비교하는 참고값입니다.</div>
    <details class="howto" id="howto">
      <summary><span>⚙️ 모델 원리·공식 &amp; 출처</span><span>▾</span></summary>
      <div class="ht-lead">결론부터 — 예측값은 <b>외부 예측 사이트에서 가져온 값이 아닙니다</b>. Dixon-Coles <b>논문 공식</b>과 LightGBM <b>오픈소스</b>를 코드로 직접 구현하고, 과거 <b><span class="n-train">2,050</span>경기</b>로 학습해 경기가 있는 날마다 <b>새로 계산</b>합니다. 아래 링크는 <b>참고 논문·라이브러리 공식 문서</b>일 뿐, 예측값을 가져오는 사이트가 아닙니다.</div>
      <div class="ht-sec">
        <div class="ht-h">Dixon-Coles <span class="ht-k">득점 통계 모델</span></div>
        <div class="ht-f">λ<sub>홈</sub> = exp(홈 공격력 + 원정 수비력 + 홈 이점 γ) · λ<sub>원정</sub> = exp(원정 공격력 + 홈 수비력)</div>
        <div class="ht-f">P(X=i, Y=j) = τ(i, j; λ<sub>홈</sub>, λ<sub>원정</sub>, ρ) · Poisson(i; λ<sub>홈</sub>) · Poisson(j; λ<sub>원정</sub>)</div>
        <div class="ht-t">τ는 0-0·1-0·0-1·1-1 네 스코어에만 붙는 저득점 보정 계수(ρ)입니다. 학습할 때는 최근 경기에 큰 가중치 <b>exp(−ξ·경과일)</b>를 주고(<b>ξ = 0.0018</b>, 반감기 약 385일), 여기에 부상·선발 보정(최대 ±15%)을 곱해 최종 λ를 냅니다. 이 최종 λ로 0~4골 5×5 <b>스코어 격자</b>를 만들면, 홈 승·무승부·원정팀 승 영역의 합이 그대로 Dixon-Coles의 승무패 확률이 됩니다 — 카드의 <b>판단 근거 보기</b>에서 격자와 영역 합계를 볼 수 있습니다.</div>
        <div class="ht-src">참고 — Dixon &amp; Coles (1997), <i>Modelling Association Football Scores and Inefficiencies in the Football Betting Market</i>, JRSS-C · <a href="https://doi.org/10.1111/1467-9876.00065" target="_blank" rel="noopener">doi:10.1111/1467-9876.00065</a> <span class="ht-ring">(예측값을 가져오는 사이트가 아니라 참고 논문·라이브러리 공식 문서 — 이 공식을 우리가 코드로 구현)</span></div>
      </div>
      <div class="ht-sec">
        <div class="ht-h">LightGBM <span class="ht-k">AI 지표 모델</span></div>
        <div class="ht-f">F(x) = Σ<sub>m</sub> η · h<sub>m</sub>(x) &nbsp;→&nbsp; softmax &nbsp;→&nbsp; 승 · 무 · 패 확률</div>
        <div class="ht-t">그래디언트 부스팅 결정 트리(GBDT) 250그루(학습률 0.02)를 <b>32개 지표</b>로 학습합니다 — Elo(경기 전)와 Elo 차이, 최근 5·10경기 xG·xGA·득실·승점, 홈/원정 분리 폼, 휴식일, 시즌 승점, xG 매치업. 최근 경기에 큰 가중치(반감기 900일)를 주고, 마지막 softmax로 세 확률을 뽑습니다. 시장 배당은 <b>학습에 넣지 않고</b> 아래 3번처럼 비교 기준으로만 씁니다. 경기마다 각 지표가 확률을 어느 방향으로 밀었는지는 <b>TreeSHAP 기여도</b>(<code>pred_contrib=True</code>)로 분해해 <b>판단 근거 보기</b>에 보여 줍니다.</div>
        <div class="ht-src">참고 — LightGBM 공식 문서 · <a href="https://lightgbm.readthedocs.io/" target="_blank" rel="noopener">lightgbm.readthedocs.io</a> <span class="ht-ring">(예측값을 가져오는 사이트가 아니라 참고 논문·라이브러리 공식 문서 — 이 라이브러리를 우리가 직접 학습)</span></div>
      </div>
      <div class="ht-sec">
        <div class="ht-h">최종 앙상블</div>
        <div class="ht-f">P<sub>최종</sub> = 0.6 × P<sub>Dixon-Coles</sub> + 0.4 × P<sub>LightGBM</sub></div>
        <div class="ht-t" id="ht-ens">과거 <b>2,040경기</b>를, 결과를 보기 전에 미리 예측해 채점한 실전형 테스트에서 이 가중치의 오차(Log-loss)가 <b>0.9836</b>으로 가장 작았습니다 — <b>낮을수록 정확</b>하고, 세 확률을 1/3씩 찍으면 1.099입니다. 표와 눈금은 위 <b>적용</b> 문단 아래에 있습니다.</div>
      </div>
      <div class="ht-sec">
        <div class="ht-h">데이터 출처</div>
        <div class="ht-t" id="ht-text">결과·xG 이력은 Football-Data, 일정·부상·선수 xGI는 FPL, 선발 XI와 배당은 ESPN, 팀 전력(Elo)은 ClubElo에서 가져옵니다.</div>
        <div class="ht-src" id="ht-src"><a href="https://www.football-data.co.uk/englandm.php" target="_blank" rel="noopener">Football-Data</a> · <a href="https://fantasy.premierleague.com/" target="_blank" rel="noopener">Fantasy Premier League</a> · <a href="https://www.espn.com/soccer/league/_/name/eng.1" target="_blank" rel="noopener">ESPN EPL</a> · <a href="http://clubelo.com/" target="_blank" rel="noopener">ClubElo</a> <span class="ht-ring">(이 사이트들은 예측값을 주는 곳이 아니라 경기 결과·xG·부상 같은 원본 데이터 출처입니다)</span></div>
      </div>
      <div class="ht-note">공식으로 계산한 값은 모두 카드의 <b>판단 근거 보기</b>에서 항별로 확인할 수 있습니다(λ 분해 → Dixon-Coles 스코어 격자 → LightGBM TreeSHAP 기여도 → 모델 비교·최종 앙상블 0.6 × 통계 + 0.4 × AI → 시장 차이·리스크).</div>
    </details>
    <div id="note" class="notebody"></div>
  </div>
  <footer id="foot"></footer>
</div>
<script id="pitches" type="application/json">__PITCHES__</script>
<script id="payload" type="application/json">__DATA__</script>
<script>
const RAW = JSON.parse(document.getElementById('payload').textContent);
/* 리그별 페이로드 묶음 — 예전 단일 페이로드도 EPL 하나로 그대로 연다. */
const ALL = (RAW && RAW.leagues) ? RAW : {leagues: {'eng.1': RAW}, order: ['eng.1']};
const ORDER = (ALL.order || Object.keys(ALL.leagues));
let ACTIVE = ORDER[0];
try{ const lv = localStorage.getItem('epl-league'); if(lv && ALL.leagues[lv]) ACTIVE = lv; }catch(e){}
let D = ALL.leagues[ACTIVE];
/* 팀별 그라운드 포메이션 SVG — 서버(build_site)가 선발 XI 가 있는 경기만 골라 미리 그려 둔다. */
const PITCH = (() => { const el = document.getElementById('pitches');
  try { return el && el.textContent ? JSON.parse(el.textContent) : {}; } catch(e) { return {}; } })();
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
  const injNote = inj.note || '%는 FPL이 매긴 다음 경기 <b>출전 가능 확률</b> — 낮을수록 결장 가능성이 큽니다.';
  const lineup = t.lineup ? `<div class="xi"><span class="f">${esc(t.lineup.formation||'')}</span> 선발 ${(t.lineup.xi||[]).length}명 배치</div>` : '';
  return `<div class="panel">
    <h4>${badge(t)}<span class="th">${esc(t.ko)}<span class="en">${esc(t.name)}</span></span>${formPills(t.form)}</h4>
    <div class="kv"><span><button type="button" class="term-tip" aria-expanded="false" data-term="Elo" data-tip="상대 전력 점수 — 높을수록 강팀입니다. 홈 경기는 홈 이점(약 +70점)을 더해 비교합니다.">Elo<span class="ti" aria-hidden="true">?</span></button></span><b>${t.elo!=null?Math.round(t.elo):'-'}</b></div>
    <div class="kv"><span><button type="button" class="term-tip" aria-expanded="false" data-term="최근 5경기 xG" data-tip="기대득점 / 기대실점 — 슈팅 위치·상황으로 계산한 '들어갈 만한 골' 수치입니다. 실제 골보다 팀의 공격·수비 실력을 잘 보여 줍니다.">최근 5경기 xG<span class="ti" aria-hidden="true">?</span></button></span><b>${t.xgf5!=null?t.xgf5.toFixed(2):'-'} / ${t.xga5!=null?t.xga5.toFixed(2):'-'}</b></div>
    <div class="kv"><span>시즌 승점</span><b>${t.pts!=null?t.pts:'-'} <span style="color:var(--ink3)">(${t.rank?t.rank+'위':'-'})</span></b></div>
    <div class="kv"><span><button type="button" class="term-tip" aria-expanded="false" data-term="결손 전력" data-tip="부상·출전 불가 선수의 기여도(xGI)를 합산한 비율입니다. 이 값으로 기대득점(λ)을 최대 ±15% 보정합니다.">결손 전력<span class="ti" aria-hidden="true">?</span></button></span><b>${(inj.missing_share*100).toFixed(0)}%${t.mult&&t.mult!==1?` · λ ×${t.mult.toFixed(2)}`:''}</b></div>
    ${abs?`<div class="abs">${abs}${anyDoubt?`<div class="absh">${injNote}</div>`:''}</div>`:'<div class="abs" style="color:var(--ink3)">결장·출전 불확실 선수 없음</div>'}
    ${lineup}
  </div>`;
}

/* 선발 XI 가 있으면 그라운드 배치(서버가 그린 SVG)를, 아직 없으면 한 줄 안내를 넣는다. */
const pitchBox = m => PITCH[m.id] || (PITCH[ACTIVE] && PITCH[ACTIVE][m.id]) || '<div class="lineup-note">선발 XI 공개 시(킥오프 약 70분 전) 그라운드 포메이션 배치가 여기에 자동 표시됩니다.</div>';

/* ------------------------------------------------ 판단 근거 펼보기 */
const K3 = ['h','d','a'];
const bestKey = q => K3.reduce((a,k)=> q[k]>q[a] ? k : a, 'h');

/* 한 줄 계산식 빌더 — 리그 평균 → ×공격 → ×상대 수비 → ×보정 → =최종 λ
   토큰마다 data-step을 두고 왼쪽부터 순서대로 출현시킨다(홈·원정 같은 단계는 같이). */
function calcChain(side, ko, L){
  const items = [
    {op:'', v:L.base[side], label:'리그 평균'},
    {op:'×', v:L.att[side], label:'공격', mult:true},
    {op:'×', v:L.dfn[side], label:'상대 수비', mult:true},
  ];
  if(L.elo) items.push({op:'×', v:L.elo[side], label:'Elo', mult:true});
  items.push(
    {op:'×', v:L.adj[side], label:'보정', mult:true},
    {op:'=', v:L.final[side], label:'최종 λ', fin:true});
  const cells = items.map((it, i) => {
    let tag = it.label;
    if(it.mult){
      const d = (it.v - 1) * 100;
      tag = Math.abs(d) < 0.5 ? `${it.label} ±0%` : `${it.label} ${d>0?'+':''}${d.toFixed(0)}%`;
    }
    const op = it.op ? `<span class="cop" data-step="${i}">${it.op}</span>` : '';
    const cls = it.fin ? 'ctok ctok-final' : 'ctok';
    return `${op}<span class="${cls}" data-step="${i}"><b>${it.v.toFixed(2)}</b><i>${esc(tag)}</i></span>`;
  }).join('');
  return `<div class="calc-row"><span class="calc-lbl">${side==='h'?'홈':'원정'} · ${esc(ko)}</span>`
       + `<span class="calc-chain">${cells}</span></div>`;
}

function calcBlock(h, a, L){
  return `<div class="calc">
      <div class="calc-top why-stage" data-stage="0">
        <span class="calc-h">계산 과정 — 한 줄씩 따라가기<span class="calc-hs">리그 평균에 공격·상대 수비·부상 보정을 차례로 곱하면 최종 λ가 됩니다</span></span>
        <button type="button" class="calc-replay">↻ 계산 과정 다시 보기</button>
      </div>
      ${calcChain('h', h.ko, L)}
      ${calcChain('a', a.ko, L)}
    </div>`;
}

/* ------------------------------------------------ 모델별 계산 과정 (스코어 격자 · TreeSHAP · 앙상블) */
const OUT_LBL = {h:'홈 승', d:'무승부', a:'원정팀 승'};
const pct1 = v => (v*100).toFixed(1);
const ppTxt = v => { const d = v*100; return Math.abs(d) < 0.05 ? '0.0%p' : (d>0?'+':'−') + Math.abs(d).toFixed(1) + '%p'; };

/* Dixon-Coles: 최종 λ -> 포아송 + 저득점 보정(ρ) 스코어 격자 -> 영역 합계 = 통계 모델 확률 */
function dcGridBlock(e, h, a){
  const G = e && e.dc_grid;
  if(!G || !G.cells) return '';
  const n = G.n;
  const maxP = Math.max(...G.cells.flat());
  const hk = esc((h && h.ko) || '홈팀'), ak = esc((a && a.ko) || '원정팀');
  const tau = new Set(['0,0','0,1','1,0','1,1']);
  /* 위(가로) = 원정 골 →, 왼쪽(세로) = 홈 골 ↓. 두 축 머리글에 팀 이름을 같이 적는다. */
  const cols = '<colgroup><col class="c0"><col class="c1"><col span="5"></colgroup>';
  let head = `<tr><th class="sg-y" rowspan="${n+2}" scope="rowgroup"><span><b>${hk}</b></span></th>`
    + '<th class="sg-corner" rowspan="2"><span class="ch">홈 골 ↓</span></th>'
    + `<th class="sg-x" colspan="${n}" scope="colgroup">원정 ${ak} 골 <span class="arw">→</span></th></tr>`
    + '<tr>' + Array.from({length:n}, (_, j) => `<th class="sg-c" scope="col">${j}</th>`).join('') + '</tr>';
  let body = '';
  for(let i=0;i<n;i++){
    body += `<tr><th class="rl" scope="row">${i}</th>`;
    for(let j=0;j<n;j++){
      const p = G.cells[i][j];
      const reg = i>j ? 'h' : (i===j ? 'd' : 'a');
      /* 칸 색은 범례와 같은 색(파랑·회색·주황)을 바탕에 섞어 만든다 — 진하기만 확률에 비례 */
      const tint = 0.15 + (p/(maxP||1))*0.85;
      const cls = 'cell' + (i===j ? ' dg' : '') + (tau.has(i+','+j) ? ' tau' : '');
      body += `<td class="${cls}" data-r="${reg}" style="--sg-t:${tint.toFixed(3)}"><b>${pct1(p)}<span class="sgpc">%</span></b></td>`;
    }
    body += '</tr>';
  }
  const s = G.sums, t = G.tail, tot = G.total;
  return `<div class="why-h">2-1. Dixon-Coles — 스코어 격자에서 승무패 확률로</div>
    <div class="why-note">최종 기대득점 λ <b>홈 ${G.lambda.h.toFixed(2)}</b> · <b>원정 ${G.lambda.a.toFixed(2)}</b>로 만든 0~4골 스코어 격자입니다 — 표 왼쪽 세로가 <b>홈 ${hk}</b> 골(↓), 위쪽 가로가 <b>원정 ${ak}</b> 골(→)이고, 칸마다 적힌 숫자(예: 11.8%)는 그 스코어가 나올 확률입니다. <button type="button" class="term-tip" aria-expanded="false" data-term="포아송 분포" data-tip="골처럼 드물게 일어나는 사건이 평균 λ번 일어날 때 0골·1골·2골…이 나올 확률을 주는 분포입니다. Dixon-Coles는 홈·원정 골 수를 각각의 기대득점(λ)으로 따로 계산해 곱합니다.">포아송 분포<span class="ti" aria-hidden="true">?</span></button>에 <button type="button" class="term-tip" aria-expanded="false" data-term="ρ (저득점 보정)" data-tip="0-0·1-0·0-1·1-1 네 저득점 스코어에만 곱하는 보정 계수(τ)입니다. ρ가 음수면 0-0·1-1 확률을 올리고 1-0·0-1은 낮춥니다.">저득점 보정 ρ<span class="ti" aria-hidden="true">?</span></button> <b>${G.rho.toFixed(3)}</b>를 적용했습니다.</div>
    <div class="sg-legend"><span><i class="sq h"></i>홈 승 영역 (홈 &gt; 원정)</span><span><i class="sq d"></i>무승부 (동점)</span><span><i class="sq a"></i>원정팀 승 영역 (원정 &gt; 홈)</span><span><span class="sg-tau">τ</span> ρ 보정이 붙는 네 칸</span></div>
    <table class="sgrid" aria-label="Dixon-Coles 스코어 확률 격자 — 세로(행) 홈 ${hk} 골, 가로(열) 원정 ${ak} 골, 칸 숫자는 %">${cols}${head}${body}</table>
    <table class="why-t sgt">
      <tr><th>영역 합계</th><th>0~4골 칸 합</th><th>+ 5골 이상</th><th>= 통계 모델</th></tr>
      ${K3.map(k=>`<tr><td>${OUT_LBL[k]}</td><td>${pct1(s[k])}%</td><td>${pct1(t[k])}%</td><td><b>${pct1(tot[k])}%</b></td></tr>`).join('')}
    </table>
    <div class="why-sub">파란 칸(홈 승)을 모두 더한 값이 통계 모델의 홈 승 확률, 회색 대각선이 무승부, 주황 칸이 원정팀 승 확률입니다. 표에 적은 0~4골 격자 밖(5골 이상) 몫을 영역별로 더해 합계 100%를 맞췄습니다.</div>`;
}

/* LightGBM: TreeSHAP 기여도 — 기준 확률에서 각 지표가 몇 %p 밀고 당겼는지 */
let shapSeq = 0;
function shapBlock(e){
  const SH = e && e.shap;
  if(!SH) return '';
  const items = SH.items || [];
  const maxMag = Math.max(1e-9, ...items.map(it => Math.max(Math.abs(it.e.h||0), Math.abs(it.e.d||0), Math.abs(it.e.a||0))));
  const cell = (k, v) => {
    const d = (v||0)*100;
    const cls = Math.abs(d) < 0.05 ? 'sh-neg' : (d>0 ? ('sh-'+k) : 'sh-neg');
    return `<td class="${cls}">${ppTxt(v||0)}</td>`;
  };
  const rows = items.map(it => {
    const eff = it.e || {};
    let dom = 'h'; K3.forEach(k => { if(Math.abs(eff[k]||0) > Math.abs(eff[dom]||0)) dom = k; });
    const w = Math.max(4, Math.min(100, Math.round(Math.abs(eff[dom]||0) / maxMag * 100)));
    return `<tr><td>${esc(it.label)}<span class="shap-bar"><i class="${dom}" style="width:${w}%"></i></span></td>${K3.map(k=>cell(k, eff[k])).join('')}</tr>`;
  }).join('');
  /* '나머지 N개 지표 합' — 지표 이름만 칩으로 보여 주고, 개별 수치는 생략한다. */
  const rest = Array.isArray(SH.rest_features) ? SH.rest_features.filter(x => typeof x === 'string' && x) : [];
  const rid = 'shap-rest-' + (++shapSeq);
  const restBtn = rest.length
    ? `<button type="button" class="shap-rest-btn" aria-expanded="false" aria-controls="${rid}">나머지 ${SH.rest_n}개 지표 합<span class="sr-arw" aria-hidden="true">▾</span></button>`
    : `나머지 ${SH.rest_n}개 지표 합`;
  const restRow = rest.length
    ? `<tr class="shap-rest-row" id="${rid}" hidden><td colspan="4"><div class="shap-rest-list" aria-label="나머지 ${SH.rest_n}개 지표 이름">${rest.map(x=>`<span class="shap-rest-chip">${esc(x)}</span>`).join('')}</div></td></tr>`
    : '';
  return `<div class="why-h">2-2. LightGBM — <button type="button" class="term-tip" aria-expanded="false" data-term="기여도(TreeSHAP)" data-tip="LightGBM 같은 트리 모델의 예측을 지표별로 나눈 몫입니다. 기준 확률에서 각 지표가 홈 승·무승부·원정팀 승 쪽으로 몇 %p 더하고 뺐는지 보여 줍니다.">TreeSHAP 기여도<span class="ti" aria-hidden="true">?</span></button>로 본 지표별 밀고 당김</div>
    <div class="why-note">기준 확률(모든 경기의 평균 예측) <b>홈 승 ${pct1(SH.base.h)}% · 무승부 ${pct1(SH.base.d)}% · 원정팀 승 ${pct1(SH.base.a)}%</b>에서 이 경기의 지표 ${SH.n_features}개가 각 결과 쪽으로 몇 <button type="button" class="term-tip" aria-expanded="false" data-term="%p (퍼센트 포인트)" data-tip="확률의 차이를 나타내는 단위입니다. 40%에서 45%로 오르면 +5%p입니다.">%p<span class="ti" aria-hidden="true">?</span></button> 밀고 당겼는지 보여 줍니다. <button type="button" class="term-tip" aria-expanded="false" data-term="xG" data-tip="기대득점 — 슈팅 위치·상황으로 계산한 '들어갈 만한 골' 수치입니다. 실제 골보다 팀의 공격 실력을 잘 보여 줍니다.">xG<span class="ti" aria-hidden="true">?</span></button>·<button type="button" class="term-tip" aria-expanded="false" data-term="Elo" data-tip="팀 전력 지수 — 높을수록 강팀입니다. 홈 경기는 홈 이점(약 +70점)을 더해 비교합니다.">Elo<span class="ti" aria-hidden="true">?</span></button> 같은 지표가 어느 쪽을 밀었는지 막대 색(파랑 홈 승 · 회색 무승부 · 주황 원정팀 승)으로도 보여 줍니다.</div>
    <table class="why-t shp">
      <tr><th>지표</th><th class="wout">홈 승</th><th class="dout">무승부</th><th class="aout">원정팀 승</th></tr>
      <tr><td><b>기준 확률</b></td><td>${pct1(SH.base.h)}%</td><td>${pct1(SH.base.d)}%</td><td>${pct1(SH.base.a)}%</td></tr>
      ${rows}
      <tr><td>${restBtn}</td>${K3.map(k=>cell(k, SH.rest[k])).join('')}</tr>
      ${restRow}
      <tr><td>비선형 상호작용(softmax)</td>${K3.map(k=>cell(k, SH.interaction[k])).join('')}</tr>
      <tr class="tot"><td>= LightGBM 최종 확률</td><td>${pct1(SH.final.h)}%</td><td>${pct1(SH.final.d)}%</td><td>${pct1(SH.final.a)}%</td></tr>
    </table>
    <div class="why-sub">각 지표의 효과는 그 지표 하나만 기준 확률에 더했을 때의 확률 변화(%p)입니다. TreeSHAP 기여도를 <button type="button" class="term-tip" aria-expanded="false" data-term="softmax" data-tip="여러 결과의 점수(logit)를 모두 양수이면서 합이 1인 확률로 바꾸는 함수입니다.">softmax</button>로 확률로 바꿔 계산했고, 여러 지표가 겹칠 때의 비선형 몫은 '상호작용' 줄에 따로 모아 합계가 최종 확률과 정확히 맞도록 했습니다.</div>`;
}

/* 최종 앙상블: 결과별로 0.6 × 통계 모델 + 0.4 × AI 모델 = 최종 확률 (λ 계산 체인과 같은 토큰 UX) */
function ensembleBlock(M){
  if(M.elo){
    /* UEFA — 3모델 동일가중(1/3 씩): Dixon-Coles+Elo · Elo 로지스틱 · LightGBM */
    const rows = K3.map(k => {
      const tok = (v, lbl, cls) => `<span class="${cls}"><b>${v}</b><i>${lbl}</i></span>`;
      const op = t => `<span class="cop">${t}</span>`;
      return `<div class="calc-row"><span class="calc-lbl">${OUT_LBL[k]}</span><span class="calc-chain">`
        + tok('1/3','DC+Elo 비중','ctok') + op('×')
        + tok(pct1(M.dc[k])+'%','Dixon-Coles+Elo','ctok') + op('+')
        + tok('1/3','Elo 비중','ctok') + op('×')
        + tok(pct1(M.elo[k])+'%','Elo 로지스틱','ctok') + op('+')
        + tok('1/3','AI 비중','ctok') + op('×')
        + tok(pct1(M.lgbm[k])+'%','LightGBM','ctok') + op('=')
        + tok(pct1(M.blend[k])+'%','최종 확률','ctok ctok-final')
        + '</span></div>';
    }).join('');
    return `<div class="why-formula">P<sub>최종</sub> = ⅓ × P<sub>Dixon-Coles+Elo</sub> + ⅓ × P<sub>Elo 로지스틱</sub> + ⅓ × P<sub>LightGBM</sub></div>
      <div class="calc">
        <div class="calc-top"><span class="calc-h">앙상블 계산 — 세 모델 동일가중(1/3씩)<span class="calc-hs">Dixon-Coles+Elo(통계) · Elo 로지스틱(전력) · LightGBM(AI)의 확률을 같은 비중으로 평균하면 최종 확률이 됩니다(합계 100%)</span></span></div>
        ${rows}
      </div>`;
  }
  const rows = K3.map(k => {
    const tok = (v, lbl, cls) => `<span class="${cls}"><b>${v}</b><i>${lbl}</i></span>`;
    const op = t => `<span class="cop">${t}</span>`;
    return `<div class="calc-row"><span class="calc-lbl">${OUT_LBL[k]}</span><span class="calc-chain">`
      + tok('0.6','통계 비중','ctok') + op('×')
      + tok(pct1(M.dc[k])+'%','Dixon-Coles','ctok') + op('+')
      + tok('0.4','AI 비중','ctok') + op('×')
      + tok(pct1(M.lgbm[k])+'%','LightGBM','ctok') + op('=')
      + tok(pct1(M.blend[k])+'%','최종 확률','ctok ctok-final')
      + '</span></div>';
  }).join('');
  return `<div class="why-formula">P<sub>최종</sub> = 0.6 × P<sub>Dixon-Coles</sub>(통계 모델) + 0.4 × P<sub>LightGBM</sub>(AI 모델)</div>
    <div class="calc">
      <div class="calc-top"><span class="calc-h">앙상블 계산 — 결과별로 0.6 × 통계 모델 + 0.4 × AI 모델<span class="calc-hs">두 모델의 홈 승·무승부·원정팀 승 확률을 가중평균하면 최종 확률이 됩니다(합계 100%)</span></span></div>
      ${rows}
    </div>`;
}

function whyBlock(m, h, a){
  const e = m.explain;
  if(!e) return '';
  const pcv = v => (v*100).toFixed(0)+'%';
  const fac = v => {
    const d = (v-1)*100;
    const tag = Math.abs(d) < 0.5 ? '±0%' : `${d>0?'+':''}${d.toFixed(0)}%`;
    return `×${v.toFixed(2)}<span class="pc">${tag}</span>`;
  };
  const L = e.lam, M = e.models, MK = e.market;
  const OUT_TH = '<th class="wout">홈 승</th><th class="dout">무승부</th><th class="aout">원정팀 승</th>';
  const probRow = (label, q) => {
    const b = bestKey(q);
    return `<tr><td>${label}</td>${K3.map(k=>`<td>${k===b?`<b>${pcv(q[k])}</b>`:pcv(q[k])}</td>`).join('')}</tr>`;
  };
  const mktTable = MK.available ? `<table class="why-t">
      <tr><th></th>${OUT_TH}</tr>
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
      ${L.elo?`<tr><td>Elo 보정 (β·z)</td><td>${fac(L.elo.h)}</td><td>${fac(L.elo.a)}</td></tr>`:''}
      <tr><td>부상·선발 보정</td><td>${fac(L.adj.h)}</td><td>${fac(L.adj.a)}</td></tr>
      <tr class="tot"><td>최종 λ</td><td>${L.final.h.toFixed(2)}</td><td>${L.final.a.toFixed(2)}</td></tr>
    </table>`;
  const mismatch = (e.score && e.score.lines && e.score.lines.length)
    ? `<div class="why-mismatch"><div class="wm-h">왜 승부 예측과 최빈 스코어가 다른가</div>${e.score.lines.map(l=>`<div>${esc(l)}</div>`).join('')}</div>`
    : '';
  const grid = dcGridBlock(e, h, a);
  const shap = shapBlock(e);
  return `<details class="why"><summary><span>🔍 판단 근거 보기</span><span>▾</span></summary>
    ${calcBlock(h, a, L)}
    <div class="why-stage" data-stage="1">
      <div class="why-lead">${esc(e.summary)}</div>
      ${mismatch}
    </div>
    <section class="why-stage" data-stage="2">
      <div class="why-h">1. 기대득점(λ) 분해</div>
      ${lam}
      <div class="why-note">리그 평균 기준에 공격 강도·상대 수비 강도·부상·선발 보정을 차례로 곱한 값이 최종 λ입니다. 클수록 그 팀의 득점 기대가 높습니다.</div>
    </section>
    ${grid ? `<section class="why-stage" data-stage="3">${grid}</section>` : ''}
    ${shap ? `<section class="why-stage" data-stage="4">${shap}</section>` : ''}
    <section class="why-stage" data-stage="5">
      <div class="why-h">2-3. 모델 내부 비교 · 최종 앙상블</div>
      <table class="why-t">
        <tr><th></th>${OUT_TH}</tr>
        ${probRow(M.elo?'Dixon-Coles+Elo<span class="mo2">(득점 통계 모델)</span>':'Dixon-Coles<span class="mo2">(득점 통계 모델)</span>', M.dc)}${M.elo?probRow('Elo 로지스틱<span class="mo2">(하이브리드 Elo 모델)</span>', M.elo):''}${probRow('LightGBM<span class="mo2">(AI 지표 모델)</span>', M.lgbm)}${probRow(M.elo?'앙상블<span class="mo2">(세 모델 동일가중 1/3)</span>':'앙상블<span class="mo2">(0.6 × 통계 + 0.4 × AI)</span>', M.blend)}
      </table>
      ${ensembleBlock(M)}
      <div class="why-note">${esc(M.note)}</div>
    </section>
    <section class="why-stage" data-stage="6">
      <div class="why-h">3. 시장 배당과의 차이</div>
      ${mktTable}${MK.available ? '' : `<div class="why-note">${esc(MK.note)}</div>`}
      ${MK.available ? `<div class="why-note">${esc(MK.note)}${MK.book?` <span style="color:var(--ink3)">(${esc(MK.book)})</span>`:''}</div>` : ''}
    </section>
    <section class="why-stage" data-stage="7">
      <div class="why-h">4. 변수·리스크</div>
      <ul class="why-risk">${(e.risks||[]).map(r=>`<li>${esc(r)}</li>`).join('')}</ul>
      <div class="why-note" style="color:var(--ink3)">${esc(D.gloss_source || "‘출전 가능 %’는 FPL이 매긴 다음 경기 출전 가능 확률입니다(낮을수록 결장 가능성이 큼). ‘결장’은 출전이 불가능한 선수입니다.")}</div>
      <div class="why-note" style="color:var(--ink3)">Dixon-Coles 홈 이점 +${L.params.gamma.toFixed(2)} · <button type="button" class="term-tip" aria-expanded="false" data-term="ρ (저득점 보정)" data-tip="0-0·1-0·0-1·1-1 네 저득점 스코어에만 곱하는 보정 계수(τ)입니다. ρ가 음수면 0-0·1-1 확률을 올리고 1-0·0-1은 낮춥니다.">저득점 보정 ρ<span class="ti" aria-hidden="true">?</span></button> ${L.params.rho.toFixed(3)} · ${L.params.teams}팀 적합</div>
    </section>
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
  const market = m.market ? `<div class="market"><button type="button" class="term-tip" aria-expanded="false" data-term="시장 배당" data-tip="DraftKings 같은 실제 북메이커(베팅 업체)가 매긴 배당에서 수수료(마진)를 빼고 환산한 <b>시장의 예상 확률</b>입니다. 우리 모델 예측이 아니라 나란히 놓고 비교하는 참고값입니다.">시장 배당 기준<span class="ti" aria-hidden="true">?</span></button> <b>홈 승 ${pct(m.market.h)}% · 무승부 ${pct(m.market.d)}% · 원정팀 승 ${pct(m.market.a)}%</b> <span style="color:var(--ink3)">(DraftKings = 실제 베팅 업체 배당, 마진 제거)</span></div>` : '';
  const pch = (cls, lbl, v) => `<span class="pchip ${cls}">${lbl} <b>${pct(v)}%</b></span>`;
  const state = m.state==='lineup' ? '<span class="state lineup">선발 XI 반영</span>'
              : '<span class="state injury">부상 반영 · 선발 미공개</span>';
  return `<article class="card">
    <div class="card-top">
      <div class="when"><span class="gw">${esc(m.gw||'')}</span>${esc(m.kst)}</div>
      ${state}
    </div>
    <div class="teams">
      <div class="team">${badge(h)}<span class="tn"><span class="nm">${esc(h.ko)}</span><span class="en">${esc(h.name)}</span></span></div>
      <div class="vs">vs</div>
      <div class="team away">${badge(a)}<span class="tn"><span class="nm">${esc(a.ko)}</span><span class="en">${esc(a.name)}</span></span></div>
    </div>
    <div class="bar"><span class="h" style="width:${(p.h*100).toFixed(1)}%"></span><span class="d" style="width:${(p.d*100).toFixed(1)}%"></span><span class="a" style="width:${(p.a*100).toFixed(1)}%"></span></div>
    <div class="pnums"><span>홈 승 <b>${pct(p.h)}%</b></span><span>무승부 <b>${pct(p.d)}%</b></span><span>원정팀 승 <b>${pct(p.a)}%</b></span></div>
    <div class="line">
      <span><button type="button" class="term-tip" aria-expanded="false" data-term="최빈 스코어" data-tip="Dixon-Coles 득점 분포에서 확률이 가장 높은 <b>단일 스코어</b>입니다. 승무패 확률(앙상블)과는 계산이 달라 방향이 다를 수 있습니다.">최빈 스코어<span class="ti" aria-hidden="true">?</span></button> <b>${sc?sc.s:'-'}</b>${moTag}</span>
      <span><button type="button" class="term-tip" aria-expanded="false" data-term="기대득점(λ)" data-tip="이 경기에서 각 팀이 넣을 것으로 예상되는 평균 골 수입니다. Dixon-Coles가 산출하고 부상·선발 보정을 곱해 최종값을 냅니다.">기대득점(λ)<span class="ti" aria-hidden="true">?</span></button> <b>${m.lambda.h.toFixed(2)}</b> : <b>${m.lambda.a.toFixed(2)}</b></span>
    </div>
    <div class="mprobs">
      <div class="mprow"><span class="mplabel"><button type="button" class="term-tip" aria-expanded="false" data-term="Dixon-Coles" data-tip="<b>베팅 사이트가 아닌 우리 득점 통계 모델</b>입니다. 공격·수비 강도(λ)로 스코어별 확률을 계산하고, 이를 합쳐 승무패 확률도 냅니다(앙상블 60%).">Dixon-Coles<span class="mt">(득점통계)</span><span class="ti" aria-hidden="true">?</span></button></span>${pch('h','홈 승',m.p_dc.h)}${pch('d','무승부',m.p_dc.d)}${pch('a','원정팀 승',m.p_dc.a)}</div>
      <div class="mprow"><span class="mplabel"><button type="button" class="term-tip" aria-expanded="false" data-term="LightGBM" data-tip="<b>베팅 사이트가 아닌 우리 AI(머신러닝) 모델</b>입니다. Elo·최근 xG·휴식일 등 32개 경기 지표를 과거 경기에서 학습해 승무패 확률을 냅니다(앙상블 40%).">LightGBM<span class="mt">(AI모델)</span><span class="ti" aria-hidden="true">?</span></button></span>${pch('h','홈 승',m.p_lgbm.h)}${pch('d','무승부',m.p_lgbm.d)}${pch('a','원정팀 승',m.p_lgbm.a)}</div>
      ${m.p_elo ? `<div class="mprow elo"><span class="mplabel"><button type="button" class="term-tip" aria-expanded="false" data-term="Elo 로지스틱" data-tip="<b>우리 UEFA 모델</b>입니다. 하이브리드 Elo 격차로 승·무·패 확률을 계산합니다(3모델 동일가중 1/3).">Elo 모델<span class="mt">(하이브리드 Elo)</span><span class="ti" aria-hidden="true">?</span></button></span>${pch('h','홈 승',m.p_elo.h)}${pch('d','무승부',m.p_elo.d)}${pch('a','원정팀 승',m.p_elo.a)}</div>` : ''}
    </div>
    <div class="chips">${scores}</div>
    ${S.short ? `<div class="scorehint">${esc(S.short)}</div>` : ''}
    ${market}
    ${whyBlock(m, h, a)}
    <details class="more"><summary><span>팀 정보 · 결장자 · 라인업</span><span>▾</span></summary>
      <div class="cols">${teamPanel(h)}${teamPanel(a)}</div>
      ${pitchBox(m)}
    </details>
  </article>`;
}

/* ---------------------------------------------------------------- 누적 적중도 */
const koName = n => (D.teams && D.teams[n] && D.teams[n].ko) ? D.teams[n].ko : n;
const f1 = v => v==null ? '—' : (v*100).toFixed(1)+'%';
const f3 = v => v==null ? '—' : Number(v).toFixed(3);
const f4 = v => v==null ? '—' : Number(v).toFixed(4);
const fmt = v => (v==null || isNaN(v)) ? '—' : v;

/* 채점 경기 한 건 — (1) 매치업·라운드·시각 → (2) 예측(확률→최빈 스코어→예측 픽) → (3) 실제 결과 순서. */
function resRow(r){
  const p = r.p||{};
  const pickKo = r.pick_ko || (r.pick==='h'?'홈승':(r.pick==='d'?'무':'원정승'));
  const pickCls = (r.pick==='h'||r.pick==='d'||r.pick==='a') ? r.pick : 'd';
  const market = (r.market_hit==null) ? '' : `<span class="mktres"> · 시장 ${r.market_hit?'적중':'실패'}</span>`;
  const meta = [r.gw_label||'', r.kickoff_kst||'', r.state==='lineup'?'선발 반영':''].filter(Boolean).map(esc).join(' · ');
  return `<div class="res">
      <div class="t"><b>${esc(koName(r.home_team))}</b><span class="vsw">vs</span><b>${esc(koName(r.away_team))}</b>${meta?` <span class="meta">· ${meta}</span>`:''}</div>
      <div class="pred">예측 · <span class="pp">홈 승 ${pct(p.h)}% · 무승부 ${pct(p.d)}% · 원정팀 승 ${pct(p.a)}%</span> · 최빈 스코어 <b>${esc(r.predicted_score||'-')}</b> <span class="pick ${pickCls}">예측 픽 ${esc(pickKo)}</span></div>
      <div class="actual"><span class="rl">실제 결과</span> <span class="sc">${fmt(r.home_goals)} : ${fmt(r.away_goals)}</span> <span>(${esc(r.actual_ko||'')})</span> <span class="hit ${r.hit?'y':'n'}">${r.hit?'O 적중':'X 실패'}</span> <span>· log-loss ${f3(r.log_loss)}${market}</span></div>
  </div>`;
}

/* 날짜 라벨 — kickoff_kst '12.19 (토) 02:30' → '12.19 (토)'. 없으면 kickoff_utc 에서 만든다. */
function resDateLabel(r){
  const k = String(r.kickoff_kst||'');
  const m = k.match(/^(\d{1,2}\.\d{1,2})\s*(\([^)]*\))?/);
  if(m) return (m[1] + (m[2] ? ' ' + m[2] : '')).trim();
  const u = String(r.kickoff_utc||'').match(/^\d{4}-(\d{2})-(\d{2})/);
  if(u) return `${parseInt(u[1],10)}.${parseInt(u[2],10)}`;
  return '날짜 미상';
}

/* 채점 내역을 날짜별로 묶고 최신 날짜가 먼저 오게 정렬 */
function resDateGroups(rows){
  const map = new Map();
  const groups = [];
  for(const r of (rows||[])){
    const label = resDateLabel(r);
    let g = map.get(label);
    if(!g){ g = {label, rows: [], hits: 0, order: ''}; map.set(label, g); groups.push(g); }
    g.rows.push(r);
    if(r.hit) g.hits += 1;
    const ord = String(r.kickoff_utc||'');
    if(ord > g.order) g.order = ord;
  }
  groups.sort((a,b)=> (b.order||'').localeCompare(a.order||''));
  return groups;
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
    tile('Log-loss', f3(L.log_loss), nEv ? `Brier ${f3(L.brier)}` : '낮을수록 정확 · 찍기 1.10'),
    tile('시장 Log-loss', MK.evaluated ? f3(MK.log_loss) : '—', MK.evaluated ? `시장 적중률 ${f1(MK.accuracy)}` : '채점 전 · 현실 최고치 0.96'),
  ].join('');

  /* Log-loss 눈금 — 숫자의 기준선을 한 줄로 붙인다. */
  const scaleLine = `<div class="metric-scale"><button type="button" class="term-tip" aria-expanded="false" data-term="Log-loss" data-tip="예측 확률이 실제 결과에 얼마나 가까웠는지 재는 오차 점수입니다. 낮을수록 정확하고, 동전 던지기처럼 33%씩 찍으면 1.10입니다.">Log-loss<span class="ti" aria-hidden="true">?</span></button> 눈금 — <b>1.10</b> 아무렇게나 찍기(33%씩) · <b>0.98</b> 우리 앙상블 · <b>0.96</b> 시장 마감 배당(현실 최고치) · <b>0.00</b> 전부 맞힘(이론상). <b>낮을수록 정확</b>합니다.</div>`;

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
    const groups = resDateGroups(rows);
    const days = groups.map((g,i)=>`<details class="resday"${i===0?' open':''}>
        <summary><span class="dsum"><b>${esc(g.label)}</b> · ${g.rows.length}경기 · ${g.hits}적중</span><span class="dchev" aria-hidden="true">▾</span></summary>
        <div class="resbody">${g.rows.map(resRow).join('')}</div>
      </details>`).join('');
    list = `<details class="more" ${nEv<=10?'open':''}><summary><span>경기별 채점 내역 (${nEv}경기)</span><span>▾</span></summary>
      <div class="resdays">${days}</div>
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
    ${scaleLine}
    ${hint}${brk}${mkt}${base}${list}
  </section>`;
}

/* ------------------------------------------------ 리그 탭 렌더링 */
function renderTabs(){
  const nav = document.getElementById('tabs');
  if(!nav) return;
  nav.innerHTML = ORDER.map(code => {
    const L = ALL.leagues[code] || {}; const lg = L.league || {};
    const nm = lg.ko || lg.name || code;
    return `<button type="button" class="tab${code===ACTIVE?' on':''}" role="tab" aria-selected="${code===ACTIVE}" data-lg="${esc(code)}">${esc(nm)}</button>`;
  }).join('');
}

function renderPage(){
  D = ALL.leagues[ACTIVE];
  const lg = D.league || {};
  document.title = '유럽 4대 리그 · UEFA 승부 예측 · ' + (D.gameweek && D.gameweek.name ? D.gameweek.name + ' ' : '') + (D.season || '');
  document.getElementById('sub').textContent = (lg.ko ? lg.ko + ' · ' : '') + (D.subtitle || '');
  document.getElementById('upd').textContent = '마지막 갱신 ' + D.updated_kst + ' (KST) · ' + (D.mode==='auto'?'자동 갱신':'수동 빌드');
  document.getElementById('strip').innerHTML = (D.tags||[]).map(t=>`<span class="tag">${t}</span>`).join('');
  document.getElementById('note').innerHTML = D.note || '';
  document.getElementById('track').innerHTML = trackBlock(D.track);
  const list = document.getElementById('list');
  list.innerHTML = (D.matches||[]).length ? D.matches.map(card).join('')
    : (D.empty_html || '<div class="breakbox"><div class="bt-h">다음 라운드 일정 대기 중</div><div class="bt-d">지금은 예측할 다음 라운드 경기가 없습니다. 라운드 일정이 잡히면 자동으로 예측과 선발 라인업이 올라옵니다.</div><div class="bt-auto">앞으로 12일 내에 열리는 경기만 자동으로 불러옵니다.</div></div>');
  document.getElementById('foot').innerHTML = D.footer || '';
  const gs = document.getElementById('gloss-src');
  if(gs) gs.textContent = D.gloss_source || '';
  const H = D.howto || {};
  if(H.ens){ const e = document.getElementById('ht-ens'); if(e) e.innerHTML = H.ens; }
  if(H.src){ const e = document.getElementById('ht-src'); if(e) e.innerHTML = H.src; }
  if(H.text){ const e = document.getElementById('ht-text'); if(e) e.textContent = H.text; }
  const nTrain = (D.counts && D.counts.train) ? Number(D.counts.train) : null;
  if(nTrain && nTrain > 0){
    document.querySelectorAll('.n-train').forEach(el => { el.textContent = nTrain.toLocaleString('en-US'); });
  }
  document.querySelectorAll('details.why').forEach(det => {
    det.addEventListener('toggle', () => playWhy(det));
  });
  renderTabs();
}

document.getElementById('tabs').addEventListener('click', e => {
  const btn = (e.target && e.target.closest) ? e.target.closest('.tab') : null;
  if(!btn) return;
  const code = btn.getAttribute('data-lg');
  if(!code || code === ACTIVE || !ALL.leagues[code]) return;
  ACTIVE = code;
  tipClose();
  renderPage();
  try{ localStorage.setItem('epl-league', code); }catch(err){}
});
renderPage();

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

/* ------------------------------------------------ 용어 설명 팝오버 */

/* title 호버가 안 되는 터치 화면에서 용어를 탭하면 바로 설명이 뜨도록.
   데스크톱에서도 클릭·키보드(Enter/Space)로 같은 방식으로 열리고, 다시 탭하거나 바깥을 탭하거나 Esc로 닫힌다. */
const tipPop = document.createElement('div');
tipPop.className = 'term-pop';
tipPop.setAttribute('role', 'tooltip');
tipPop.hidden = true;
document.body.appendChild(tipPop);
let tipOpen = null;

function tipClose(){
  if(!tipOpen) return;
  tipOpen.setAttribute('aria-expanded', 'false');
  tipOpen = null;
  tipPop.hidden = true;
}

/* 버튼 바로 아래(화면 밖으로 나가면 위)에 붙이고, 좌우는 화면 안으로 밀어 넣는다. */
function tipPlace(btn){
  const r = btn.getBoundingClientRect();
  const sx = window.pageXOffset || 0, sy = window.pageYOffset || 0;
  tipPop.style.visibility = 'hidden';
  tipPop.style.left = '0px';
  tipPop.style.top = '0px';
  const pw = tipPop.offsetWidth, ph = tipPop.offsetHeight;
  const vw = document.documentElement.clientWidth || window.innerWidth;
  let left = r.left + sx + (r.width - pw) / 2;
  left = Math.max(sx + 10, Math.min(left, sx + vw - pw - 10));
  let top = r.bottom + sy + 6;
  if(r.bottom + ph + 14 > window.innerHeight && r.top - ph - 8 > 0) top = r.top + sy - ph - 8;
  tipPop.style.left = Math.round(left) + 'px';
  tipPop.style.top = Math.round(top) + 'px';
  tipPop.style.visibility = '';
}

function tipOpenFor(btn){
  tipClose();
  const term = btn.getAttribute('data-term') || '';
  tipPop.textContent = '';
  if(term){
    const h = document.createElement('span');
    h.className = 'tp-h';
    h.textContent = term;
    tipPop.appendChild(h);
  }
  const body = document.createElement('span');
  body.innerHTML = btn.getAttribute('data-tip') || '';
  tipPop.appendChild(body);
  tipPop.hidden = false;
  btn.setAttribute('aria-expanded', 'true');
  tipOpen = btn;
  tipPlace(btn);
}

document.addEventListener('click', e => {
  const btn = (e.target && e.target.closest) ? e.target.closest('.term-tip') : null;
  if(!btn){ tipClose(); return; }
  e.preventDefault();
  if(tipOpen === btn){ tipClose(); return; }
  tipOpenFor(btn);
});
document.addEventListener('keydown', e => { if(e.key === 'Escape') tipClose(); });
window.addEventListener('resize', tipClose);
window.addEventListener('orientationchange', tipClose);

/* '나머지 N개 지표 합' — 누르면(탭하면) 바로 아래 행에 지표 이름 목록이 열리고, 다시 누르면 닫힌다. */
document.addEventListener('click', e => {
  const btn = (e.target && e.target.closest) ? e.target.closest('.shap-rest-btn') : null;
  if(!btn) return;
  e.preventDefault();
  const tr = btn.closest('tr');
  const row = tr ? tr.nextElementSibling : null;
  const on = btn.getAttribute('aria-expanded') === 'true';
  btn.setAttribute('aria-expanded', String(!on));
  if(row && row.classList.contains('shap-rest-row')) row.hidden = on;
});

/* ------------------------------------------------ 판단 근거 단계별 출현 애니메이션 */
/* 근거를 펼 때/다시 볼 때: 수식 토큰을 왼쪽부터(165ms 간격), 이어서 아래 블록을(120ms 간격). */
const TOK_MS = 165;
const STAGE_MS = 120;
const STAGE_LEAD = 260;
const reduceMQ = window.matchMedia('(prefers-reduced-motion: reduce)');

function playWhy(det){
  const toks = [...det.querySelectorAll('.ctok, .cop')];
  const stages = [...det.querySelectorAll('.why-stage')];
  det.classList.remove('play');
  toks.forEach(el => { el.style.animationDelay = ''; });
  stages.forEach(el => { el.style.animationDelay = ''; });
  if(!det.open || reduceMQ.matches) return;  /* 줄인 동작 설정이면 전부 즉시 표시 */
  void det.offsetWidth;                      /* 리플로우로 같은 애니메이션 다시 재생 */
  toks.forEach(el => {
    const step = Number(el.getAttribute('data-step')) || 0;
    el.style.animationDelay = (step * TOK_MS) + 'ms';
  });
  const lastStep = toks.reduce((n, el) => Math.max(n, Number(el.getAttribute('data-step')) || 0), 0);
  const base = (lastStep + 1) * TOK_MS + STAGE_LEAD;
  stages.forEach(el => {
    const ord = Number(el.getAttribute('data-stage')) || 0;
    el.style.animationDelay = (base + ord * STAGE_MS) + 'ms';
  });
  det.classList.add('play');
}

/* details.why 토글 리스너는 renderPage() 가 카드를 새로 그릴 때마다 붙인다. */

document.addEventListener('click', e => {
  const btn = (e.target && e.target.closest) ? e.target.closest('.calc-replay') : null;
  if(!btn) return;
  e.preventDefault();
  const det = btn.closest('details.why');
  if(det) playWhy(det);
});

if(reduceMQ.addEventListener){
  reduceMQ.addEventListener('change', () => {
    document.querySelectorAll('details.why[open]').forEach(det => playWhy(det));
  });
}
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- 빈 일정 안내
AUTO_WINDOW_NOTE = "앞으로 12일 내에 열리는 경기만 자동으로 불러옵니다."

# 공식 일정으로 확인한 휴식기 메모 — 해당 시즌에 경기가 0경기일 때만 화면에 붙는다.
# (경기가 다시 잡히면 payload 의 empty_html 자체가 빠지므로 안내도 자동으로 사라진다.)
BREAK_NOTES = {
    "ger.1": {
        "season": "2026-27",
        "round": 15,
        "title": "2026-27 겨울 휴식기 · 15라운드 1월 8일(금) 재개 예정",
        "body": ("14라운드까지 치르고 겨울 휴식기입니다. 분데스리가 공식 일정 기준 "
                 "<b>15라운드가 2027년 1월 8일(금)</b>에 재개됩니다."),
        "resume_short": "1월 8일(금) 재개 예정",
        "from": "12월 27일경",
    },
}


def empty_subtitle(league: str, season: str, gw_name: str = "") -> str:
    """경기가 0경기인 리그의 부제 — '0경기'처럼 보이지 않게 휴식기·대기 상태를 적는다."""
    note = BREAK_NOTES.get(league) or {}
    if note.get("season") == season:
        return f"{season} · 겨울 휴식기 · {note['round']}라운드 {note['resume_short']}"
    gw = f"{gw_name} · " if gw_name else ""
    return f"{season} · {gw}다음 라운드 대기"


def empty_state_html(league: str, season: str, gw_name: str = "") -> str:
    """경기가 0경기인 리그의 빈 상태 안내 카드 — 12일 자동 수집 창을 공통으로 밝힌다."""
    note = BREAK_NOTES.get(league) or {}
    if note.get("season") == season:
        title, body = note["title"], note["body"]
        tail = (f" <b>{note['round']}라운드</b>가 12일 앞으로 들어오는 "
                f"<b>{note['from']}부터</b> 이 화면에 자동으로 표시될 예정입니다.")
    else:
        title = "다음 라운드 일정 대기 중"
        body = ("지금은 예측할 다음 라운드 경기가 없습니다. 라운드 일정이 잡히면 "
                "자동으로 예측과 선발 라인업이 올라옵니다.")
        tail = " 다음 라운드가 12일 앞으로 들어오면 자동으로 표시됩니다."
    return (f'<div class="breakbox"><div class="bt-h">{_esc(title)}</div>'
            f'<div class="bt-d">{body}</div>'
            f'<div class="bt-auto">{AUTO_WINDOW_NOTE}{tail}</div></div>')


# ---------------------------------------------------------------- 그라운드 포메이션
# 그라운드는 가로형 SVG 한 장. 왼쪽 골문이 홈, 오른쪽 골문이 원정 — 위쪽 팀 배치와 같은 결이다.
VIEW_W, VIEW_H = 620.0, 414.0
PX, PY, PW, PH = 10.0, 14.0, 600.0, 390.0    # 잔디 사각형(105m × 68m 비율)
HALF = PW / 2.0                              # 하프라인까지 = 300
MARK_R = 11.0                                # 유니폼 원형 반지름
NAME_DY = 19.0                               # 원형 아래 이름 기준선
JERSEY_FS, NAME_FS = 13.5, 14.0              # 등번호·이름 글자 크기(가로형은 칸이 좁아 키운다)
GK_DEPTH = 0.10                              # 골키퍼가 골문에서 떨어진 정도(진영 대비)
C_HOME, C_AWAY = "#2563eb", "#ea580c"        # 좌우 확률 막대와 같은 색(홈 파랑·원정 주황)

# ESPN 포지션 약어 → 수비(1)에서 공격(4)까지의 깊이
_D_DF = {"B", "D", "DF", "DEF", "CD", "CB", "SW", "FB"}
_D_WB = {"WB", "LWB", "RWB"}
_D_MF = {"M", "MF", "MID", "DM", "CDM", "CM", "RM", "LM", "WM"}
_D_AM = {"AM", "CAM", "SS", "CF", "S"}      # 처진 공격수·세컨드 스트라이커
_D_FW = {"F", "FW", "ST"}
_D_WING = {"W", "LW", "RW", "IF", "WF"}


_UNKNOWN_POS = {"", "?", "SUB", "N/A", "NA", "-", "NONE"}


def _is_known_pos(pos: str | None) -> bool:
    """실제 포지션 약어인지 — ESPN 과도기 응답의 'SUB'·빈값·'?' 는 포지션 미상."""
    return (pos or "").strip().upper().replace(" ", "") not in _UNKNOWN_POS


def _pos_layout(pos: str, place: int | None) -> tuple[float, float]:
    """포지션 약어 → (깊이, 좌우). 깊이 0=골키퍼, 1=수비 … 4=최전방. 좌우 0=왼쪽, 0.5=중앙, 1=오른쪽."""
    s = (pos or "").strip().upper().replace(" ", "").replace("_", "-")
    if not _is_known_pos(s):
        # 포지션 미상('?'·'SUB'·빈값) — 골키퍼로도, formationPlace 로도 깊이를 지어내지 않는다
        return 2.0, 0.5
    if s in {"G", "GK", "GOALKEEPER"}:
        return 0.0, 0.5
    lat = 0.5
    if s.endswith("-L"):
        lat, s = 0.3, s[:-2]
    elif s.endswith("-R"):
        lat, s = 0.7, s[:-2]
    elif s.startswith("L"):
        lat, s = 0.0, s[1:]
    elif s.startswith("R"):
        lat, s = 1.0, s[1:]
    s = s.strip("-")
    if s in _D_DF:
        depth = 1.0
    elif s in _D_WB:
        depth = 1.5
    elif s in _D_MF:
        depth = 2.0
    elif s in _D_AM:
        depth = 3.0
    elif s in _D_FW:
        depth = 4.0
    elif s in _D_WING:
        depth = 3.5
    else:
        # 모르는 약어 — formationPlace(2~11)를 수비~공격 사이로 펼쳐 자리만 잡는다
        depth = 1.0 + 3.0 * ((place - 2) / 9.0) if place and place > 1 else 2.0
    return depth, lat


def _formation_rows(formation: str) -> list[int]:
    """'4-2-3-1' → [4, 2, 3, 1]. 형태가 이상하면 빈 목록(폴백으로 넘긴다)."""
    s = (formation or "").replace(" ", "").replace("–", "-").replace("—", "-")
    try:
        rows = [int(p) for p in s.split("-") if p]
    except ValueError:
        return []
    if not 2 <= len(rows) <= 5 or any(r < 1 for r in rows) or sum(rows) != 10:
        return []
    return rows


def _scale_rows(rows: list[int], n: int) -> list[int]:
    """선수 수가 포메이션 합과 다를 때(퇴장 등) 비율을 유지하며 맞춘다."""
    if not rows or n <= 0:
        return []
    total = sum(rows)
    if total == n:
        return list(rows)
    out = [max(1, round(r * n / total)) for r in rows]
    while sum(out) > n and max(out) > 1:
        out[out.index(max(out))] -= 1
    while sum(out) < n:
        out[out.index(min(out))] += 1
    return out


def _three_line_rows(players: list[dict]) -> list[int]:
    """포메이션 문자열이 없을 때 — 깊이로 수비·미드필드·공격 세 줄."""
    def band(p):
        d = p["_depth"]
        return 0 if d < 1.5 else (1 if d < 3.25 else 2)
    rows = [sum(1 for p in players if band(p) == b) for b in range(3)]
    return [r for r in rows if r] or [len(players)]


def _lines(formation: str, xi: list[dict]) -> tuple[dict | None, list[list[dict]]]:
    """선발 XI → (골키퍼, 수비→공격 줄 목록). 각 줄은 왼쪽→오른쪽 순서."""
    players = []
    for p in xi or []:
        depth, lat = _pos_layout(p.get("pos") or "", p.get("place"))
        players.append({**p, "_depth": depth, "_lat": lat})
    # 골키퍼: 포지션이 G/GK 이거나 formationPlace 1
    gk_idx = next((i for i, p in enumerate(players) if p["_depth"] == 0.0), None)
    if gk_idx is None:
        gk_idx = next((i for i, p in enumerate(players) if p.get("place") == 1), None)
    if gk_idx is None and len(players) == 11:
        # 방어: ESPN 과도기 응답처럼 골키퍼의 포지션이 지워진 경우
        #  ① 포지션 미상(SUB·?·빈값)이 딱 한 명, 나머지 10명이 일반 포지션이면 그 한 명이 골키퍼
        #  ② 그래도 없으면 등번호 1번이 유일한 한 명
        unknown = [i for i, p in enumerate(players)
                   if not _is_known_pos(p.get("pos")) and p.get("place") is None]
        if len(unknown) == 1:
            gk_idx = unknown[0]
        else:
            ones = [i for i, p in enumerate(players)
                    if str(p.get("jersey") or "").strip() == "1"]
            if len(ones) == 1:
                gk_idx = ones[0]
    gk = {**players[gk_idx], "_depth": 0.0} if gk_idx is not None else None
    outfield = [p for i, p in enumerate(players) if i != gk_idx]
    if not outfield:
        return gk, []
    outfield.sort(key=lambda p: (p["_depth"], p.get("place") or 99))
    rows = _formation_rows(formation) or _three_line_rows(outfield)
    rows = _scale_rows(rows, len(outfield))
    lines, i = [], 0
    for r in rows:
        lines.append(outfield[i:i + r])
        i += r
    if i < len(outfield):
        lines[-1].extend(outfield[i:])
    for ln in lines:
        ln.sort(key=lambda p: (p["_lat"], p.get("place") or 99))
    return gk, [ln for ln in lines if ln]


def _line_depths(n: int) -> list[float]:
    """한 팀의 진영(0=자기 골문 ~ 1=하프라인) 안에서 줄마다 놓을 깊이."""
    if n <= 0:
        return []
    if n == 1:
        return [0.60]
    return [0.28 + (0.90 - 0.28) * i / (n - 1) for i in range(n)]


def _boxes_hit(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    """두 사각형(왼쪽·위·오른쪽·아래)이 겹치는지."""
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _short_label(p: dict) -> str:
    """그라운드에 적을 이름 — 짧은 이름의 성. 너무 길면 자른다."""
    short = str(p.get("short") or p.get("name") or "").strip()
    parts = short.split()
    name = parts[-1] if parts else short
    return name if len(name) <= 11 else name[:10] + "…"


def _pitch_markings(uid: str) -> str:
    """잔디·하프라인·페널티박스·센터서클 — 실제 비율(105m×68m)에 맞춘 가로형 좌표."""
    sx, sy = PW / 105.0, PH / 68.0                      # 1m 당 픽셀
    cx, mid = PX + PW / 2, PY + PH / 2
    pa_x, pa_y = 16.5 * sx, 40.32 * sy                  # 페널티 에리어 16.5m × 40.32m
    ga_x, ga_y = 5.5 * sx, 18.32 * sy                   # 골 에리어 5.5m × 18.32m
    spot = 11.0 * sx
    circle = 9.15 * (sx + sy) / 2                       # 센터서클 9.15m
    goal_w = 7.32 * sy
    cr = 1.0 * sx                                       # 코너 아크 반지름 1m
    stripe = PW / 10.0                                  # 잔디 세로 줄무늬
    bands = "".join(
        f'<rect x="{PX + i * stripe:.1f}" y="{PY:.1f}" width="{stripe:.1f}" height="{PH:.1f}" fill="{"#2f8552" if i % 2 else "#2b7a4b"}"/>'
        for i in range(10))
    line = 'stroke="rgba(255,255,255,.62)" stroke-width="1.6" fill="none"'
    boxes = "".join(
        f'<rect x="{x:.1f}" y="{mid - pa_y / 2:.1f}" width="{pa_x:.1f}" height="{pa_y:.1f}" {line}/>'
        f'<rect x="{x2:.1f}" y="{mid - ga_y / 2:.1f}" width="{ga_x:.1f}" height="{ga_y:.1f}" {line}/>'
        f'<circle cx="{x3:.1f}" cy="{mid:.1f}" r="2.2" fill="rgba(255,255,255,.75)"/>'
        for x, x2, x3 in ((PX, PX, PX + spot),
                          (PX + PW - pa_x, PX + PW - ga_x, PX + PW - spot)))
    corners = "".join(
        f'<path d="M {x1:.1f} {y1:.1f} A {cr:.1f} {cr:.1f} 0 0 {sw} {x2:.1f} {y2:.1f}" {line}/>'
        for x1, y1, x2, y2, sw in (
            (PX + cr, PY, PX, PY + cr, 1),
            (PX + PW - cr, PY, PX + PW, PY + cr, 0),
            (PX, PY + PH - cr, PX + cr, PY + PH, 1),
            (PX + PW, PY + PH - cr, PX + PW - cr, PY + PH, 0)))
    goal_h = f'fill="rgba(255,255,255,.35)"'
    return (
        f'<clipPath id="clip{uid}"><rect x="{PX:.1f}" y="{PY:.1f}" width="{PW:.1f}" height="{PH:.1f}" rx="6"/></clipPath>'
        f'<g clip-path="url(#clip{uid})">'
        f'<rect x="{PX:.1f}" y="{PY:.1f}" width="{PW:.1f}" height="{PH:.1f}" fill="#2b7a4b"/>{bands}'
        f'<line x1="{cx:.1f}" y1="{PY:.1f}" x2="{cx:.1f}" y2="{PY + PH:.1f}" {line}/>'
        f'<circle cx="{cx:.1f}" cy="{mid:.1f}" r="{circle:.1f}" {line}/>'
        f'<rect x="{PX:.1f}" y="{PY:.1f}" width="{PW:.1f}" height="{PH:.1f}" rx="6" {line}/>'
        f'{boxes}{corners}'
        f'</g>'
        f'<rect x="{PX - 8:.1f}" y="{mid - goal_w / 2:.1f}" width="8" height="{goal_w:.1f}" {goal_h}/>'
        f'<rect x="{PX + PW:.1f}" y="{mid - goal_w / 2:.1f}" width="8" height="{goal_w:.1f}" {goal_h}/>'
    )


def _side_svg(gk: dict | None, lines: list[list[dict]], *, home: bool, color: str,
              boxes: list | None = None) -> str:
    """한 팀의 선수 11명을 유니폼 원형 + 이름으로 배치.

    home=True 면 왼쪽 골문을 지키고 하프라인 쪽(오른쪽)으로 전진한다. 원정은 오른쪽
    골문에서 홈과 마주 보도록 180° 돌려(좌우·상하 모두 뒤집어) 같은 방식으로 놓는다.
    """
    marks: list[str] = []
    boxes = boxes if boxes is not None else []             # 이미 놓은 이름 자리(양 팀 공유)

    def put(p: dict, depth: float, lat: float) -> None:
        x = PX + (depth * HALF if home else PW - depth * HALF)
        y = PY + (lat * PH if home else (1.0 - lat) * PH)
        label = _short_label(p)
        w = 0.56 * NAME_FS * len(label)                       # 글자 폭 어림
        lx = min(max(x, PX + 1 + w / 2), PX + PW - 1 - w / 2)  # 잔디 밖으로 나가면 안쪽으로
        baseline = y + NAME_DY
        for dy in (NAME_DY, -(NAME_DY - 4), NAME_DY + 15, -(NAME_DY - 4) - 15):
            by = y + dy
            box = (lx - w / 2 - 1.5, by - NAME_FS * 0.8, lx + w / 2 + 1.5, by + NAME_FS * 0.25)
            if box[1] < PY + 1 or box[3] > PY + PH - 1:       # 잔디 위·아래로 넘침
                continue
            if any(_boxes_hit(box, b) for b in boxes):         # 옆 이름과 겹침
                continue
            baseline = by
            boxes.append(box)
            break
        jersey = str(p.get("jersey") or "").strip()
        marks.append(
            f'<g class="pl"><title>{_esc(str(p.get("name") or ""))} ({_esc(str(p.get("pos") or ""))})</title>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{MARK_R}" fill="{color}" stroke="rgba(255,255,255,.92)" stroke-width="1.6"/>'
            f'<text x="{x:.1f}" y="{y + 4.6:.1f}" text-anchor="middle" font-size="{JERSEY_FS}" font-weight="700" '
            f'fill="#fff">{_esc(jersey)}</text>'
            f'<text x="{lx:.1f}" y="{baseline:.1f}" text-anchor="middle" font-size="{NAME_FS}" fill="#fff" '
            f'stroke="rgba(0,0,0,.5)" stroke-width="3.0" paint-order="stroke" '
            f'stroke-linejoin="round">{_esc(label)}</text></g>')

    if gk:
        put(gk, GK_DEPTH, 0.5)
    depths = _line_depths(len(lines))
    for i, ln in enumerate(lines):
        k = len(ln)
        spread = min(0.32, 0.115 * k) if k > 1 else 0.0
        for j, p in enumerate(ln):
            lat = 0.5 - spread + (2 * spread) * (j / (k - 1)) if k > 1 else 0.5
            put(p, depths[i], lat)
    return "".join(marks)


def pitch_svg(home: dict | None, away: dict | None, uid: str = "pitch") -> str:
    """양 팀 선발 XI 를 초록 그라운드 위에 포메이션대로 배치한 SVG 한 장."""
    parts = [_pitch_markings(uid)]
    boxes: list = []
    for side, is_home, color in ((home, True, C_HOME), (away, False, C_AWAY)):
        if not side:
            continue
        gk, lines = _lines(side.get("formation") or "", side.get("xi") or [])
        parts.append(_side_svg(gk, lines, home=is_home, color=color, boxes=boxes))
    head = (f'<svg class="pitch" viewBox="0 0 {VIEW_W:.0f} {VIEW_H:.0f}" role="img" '
            f'aria-label="양 팀 선발 포메이션 배치" xmlns="http://www.w3.org/2000/svg">')
    return head + "".join(parts) + "</svg>"


def pitch_block(match_id, home: dict | None, away: dict | None, *, home_name: str = "홈",
                away_name: str = "원정") -> str:
    """카드의 '팀 정보 · 결장자 · 라인업' 안에 들어갈 그라운드 블록(제목·SVG·범례).

    선발이 아직 없으면 그 자리에 한 줄 안내만 넣는다.
    """
    if not home and not away:
        return ('<div class="lineup-note">선발 XI 공개 시(킥오프 약 70분 전) '
                '그라운드 포메이션 배치가 여기에 자동 표시됩니다.</div>')
    uni = f"m{int(match_id)}" if str(match_id).isdigit() else "m0"
    legend = []
    for side, name, color in ((home, home_name, C_HOME), (away, away_name, C_AWAY)):
        form = (side or {}).get("formation") or "포메이션 미상"
        legend.append(f'<span><i class="dotk" style="background:{color}"></i>{_esc(name)} '
                      f'<b>{_esc(str(form))}</b></span>')
    return ('<div class="pitchbox">'
            '<div class="ph"><span class="pt">🏟 그라운드 포메이션</span>'
            '<span class="ps">등번호 · 이름 — 홈은 왼쪽 골문, 원정은 오른쪽 골문을 지킵니다</span></div>'
            + pitch_svg(home, away, uid=uni)
            + f'<div class="pf">{"".join(legend)}</div>'
            '</div>')


def _league_pitches(payload: dict) -> dict:
    teams = payload.get("teams") or {}
    pitches = {}
    for m in payload.get("matches") or []:
        h = (teams.get(m.get("home")) or {}).get("lineup")
        a = (teams.get(m.get("away")) or {}).get("lineup")
        if not h and not a:
            continue
        pitches[str(m.get("id"))] = pitch_block(
            m.get("id"), h, a,
            home_name=(teams.get(m.get("home")) or {}).get("ko") or str(m.get("home")),
            away_name=(teams.get(m.get("away")) or {}).get("ko") or str(m.get("away")))
    return pitches


def render_multi(payloads: dict[str, dict]) -> str:
    """리그별 페이로드를 탭으로 묶은 index.html 한 장."""
    order = [c for c in ("eng.1", "esp.1", "ita.1", "ger.1", "uefa.champions", "uefa.europa")
             if c in payloads]
    order += [c for c in payloads if c not in order]
    leagues = {c: payloads[c] for c in order}
    data = json.dumps({"leagues": leagues, "order": order}, ensure_ascii=False, separators=(",", ":"))
    pitches = {c: _league_pitches(leagues[c]) for c in order}
    return (TEMPLATE.replace("__DATA__", data)
            .replace("__PITCHES__", json.dumps(pitches, ensure_ascii=False)))


def render(payload: dict) -> str:
    """단일(EPL) 페이로드로 페이지를 만든다(기존 호출·테스트 호환 — 구조는 예전 그대로)."""
    if isinstance(payload, dict) and "leagues" in payload:
        return render_multi(payload["leagues"])
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    pitches = _league_pitches(payload)
    return (TEMPLATE.replace("__DATA__", data)
            .replace("__PITCHES__", json.dumps(pitches, ensure_ascii=False)))
