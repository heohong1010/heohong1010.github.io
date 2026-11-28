# -*- coding: utf-8 -*-
"""
AI 시장 코멘트 자동 작성 (Claude API)
- get_bonds.py 가 끝나면 자동으로 실행됩니다. 따로 실행할 필요는 없습니다.
- 내키.txt 에  ANTHROPIC=키  를 적어 두면 동작하고, 없으면 조용히 건너뜁니다.
- 같은 데이터 날짜로는 하루 한 번만 작성합니다(요금 절약). 다시 쓰게 하려면:  python comment.py --force
- 새 버전을 받으면 이 파일만 덮어쓰면 됩니다.
"""
import json, os, re, sys, time, datetime as dt, urllib.request, urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "bond_data.json"
HIST = HERE / "comment_history.json"
MODEL = "claude-sonnet-5-5"
API = "https://api.anthropic.com/v1/messages"

EVENTS = [
 {
  "id": "brexit16",
  "date": "2016-06-24",
  "name": "브렉시트 국민투표 결과",
  "cat": "위험회피",
  "desc": "영국 국민투표에서 EU 탈퇴가 결정되며 글로벌 위험자산이 급락하고 안전자산 선호가 커졌습니다."
 },
 {
  "id": "trump16",
  "date": "2016-11-09",
  "name": "미국 대선, 트럼프 당선",
  "cat": "정치",
  "desc": "재정 확대·인플레이션 기대가 커지며 미국 장기금리가 빠르게 올랐고, 한국 금리도 따라 올랐습니다."
 },
 {
  "id": "inv19",
  "date": "2019-08-14",
  "name": "미국 10년-2년 금리 역전",
  "cat": "경기",
  "desc": "미중 무역분쟁 속에 미국 장단기 금리가 역전되며 경기침체 우려가 커졌습니다."
 },
 {
  "id": "covid20",
  "date": "2020-03-09",
  "name": "코로나19 공포와 유가 폭락",
  "cat": "주식 급락",
  "desc": "팬데믹 공포와 유가 급락이 겹치며 주식이 급락하고 신용스프레드가 크게 벌어졌습니다."
 },
 {
  "id": "krcut20",
  "date": "2020-03-16",
  "name": "한은 50bp 긴급 인하, 연준 제로금리",
  "cat": "KR정책",
  "desc": "연준이 제로금리로 내린 직후 한국은행도 임시 금통위를 열어 기준금리를 0.75%로 50bp 내렸습니다."
 },
 {
  "id": "krhike21",
  "date": "2021-08-26",
  "name": "한은 코로나 이후 첫 인상",
  "cat": "KR정책",
  "desc": "한국은행이 기준금리를 0.50%에서 0.75%로 올리며 주요국 가운데 먼저 긴축을 시작했습니다."
 },
 {
  "id": "fedhike22",
  "date": "2022-03-16",
  "name": "연준 첫 인상",
  "cat": "US정책",
  "desc": "연준이 제로금리를 끝내고 25bp 인상하며 2022년 긴축 사이클을 시작했습니다."
 },
 {
  "id": "fed75_22",
  "date": "2022-06-15",
  "name": "연준 75bp 인상",
  "cat": "US정책",
  "desc": "높은 물가에 연준이 1994년 이후 처음으로 한 번에 75bp를 올렸습니다."
 },
 {
  "id": "krbig22",
  "date": "2022-07-13",
  "name": "한은 첫 빅스텝(50bp)",
  "cat": "KR정책",
  "desc": "한국은행이 처음으로 한 번에 50bp를 올려 기준금리를 2.25%로 높였습니다."
 },
 {
  "id": "ukldi22",
  "date": "2022-09-23",
  "name": "영국 감세안·연기금(LDI) 사태",
  "cat": "위험회피",
  "desc": "대규모 감세안 발표 뒤 영국 국채가 급락하고 연기금 담보 부족이 겹치며 영란은행이 국채 매입에 나섰습니다."
 },
 {
  "id": "lego22",
  "date": "2022-09-28",
  "name": "레고랜드 사태",
  "cat": "신용",
  "desc": "강원도가 레고랜드 관련 보증채무에 대해 회생 신청 방침을 밝히며 단기자금·회사채 시장이 얼어붙었고, 정부가 10월 말 대규모 시장 안정 대책을 내놨습니다."
 },
 {
  "id": "stab22",
  "date": "2022-10-24",
  "base": "2022-10-21",
  "name": "정부 '50조원+α' 시장안정 대책",
  "cat": "정부 정책",
  "desc": "레고랜드 사태로 회사채·단기자금시장이 얼어붙자 정부가 10월 23일 채권시장안정펀드 확대 등 50조원 이상의 유동성 공급 대책을 발표했습니다."
 },
 {
  "id": "svb23",
  "date": "2023-03-10",
  "name": "SVB 파산",
  "cat": "신용",
  "desc": "미국 실리콘밸리은행이 예금 인출로 파산하며 은행 신용 우려가 커졌고, 금리 인상 기대가 급격히 낮아졌습니다."
 },
 {
  "id": "ust5_23",
  "date": "2023-10-19",
  "name": "미국 10년물 5% 근접",
  "cat": "US정책",
  "desc": "재정적자와 국채 공급 부담으로 기간 프리미엄이 오르며 미국 10년물 금리가 5% 가까이 올랐습니다."
 },
 {
  "id": "yen24",
  "date": "2024-08-05",
  "name": "엔캐리 청산 쇼크",
  "cat": "주식 급락",
  "desc": "일본 금리 인상과 미국 경기 우려가 겹치며 엔캐리 거래가 청산되고, 코스피가 하루 8%대 급락했습니다."
 },
 {
  "id": "fedcut24",
  "date": "2024-09-18",
  "name": "연준 첫 인하(50bp)",
  "cat": "US정책",
  "desc": "연준이 50bp 인하로 완화 사이클을 시작했습니다."
 },
 {
  "id": "wgbi24",
  "date": "2024-10-10",
  "base": "2024-10-08",
  "name": "세계국채지수(WGBI) 편입 결정",
  "cat": "정부 정책",
  "desc": "FTSE 러셀이 한국 국채의 세계국채지수 편입을 발표했습니다. 해외 자금 유입 기대로 국고채 수급 개선 요인이 됐습니다."
 },
 {
  "id": "krcut24",
  "date": "2024-10-11",
  "name": "한은 첫 인하",
  "cat": "KR정책",
  "desc": "한국은행이 기준금리를 3.50%에서 3.25%로 내리며 완화로 돌아섰습니다."
 },
 {
  "id": "martial24",
  "date": "2024-12-03",
  "name": "비상계엄 선포·해제 (12/3 밤)",
  "cat": "정치",
  "desc": "12월 3일 밤 비상계엄이 선포됐다가 해제되며 원화가 약세를 보였고, 당국이 시장 안정 조치를 발표했습니다.",
  "base": "2024-12-02"
 },
 {
  "id": "tariff25",
  "date": "2025-04-03",
  "name": "미국 상호관세 발표",
  "cat": "주식 급락",
  "desc": "미국이 광범위한 상호관세를 발표하며 글로벌 주식이 급락했고, 일주일 뒤 일부 관세 유예가 발표됐습니다."
 },
 {
  "id": "iran26",
  "date": "2026-03-03",
  "base": "2026-02-27",
  "name": "미국·이스라엘의 이란 공습, 호르무즈 봉쇄 위협",
  "cat": "지정학",
  "desc": "이란 공습 뒤 호르무즈 해협 봉쇄 위협이 커지며 유가가 급등했습니다. 코스피가 8% 넘게 급락하고 원/달러 환율이 2009년 이후 처음으로 1,500원을 넘었습니다."
 },
 {
  "id": "hormuz26",
  "date": "2026-04-13",
  "name": "호르무즈 긴장 재고조, 유가 9% 급등",
  "cat": "지정학",
  "desc": "호르무즈 해협 갈등이 다시 커지며 국제유가가 하루 9% 올라 105달러를 넘었고, 환율이 1,500원에 다시 다가섰습니다. 금리 인상 우려에 국내외 국채금리도 올랐습니다."
 },
 {
  "id": "krhike26z",
  "date": "2026-07-16",
  "name": "한은 3년 6개월 만의 인상(2.75%)",
  "cat": "KR정책",
  "desc": "고물가·고환율과 반도체발 고성장, 가계부채 증가를 이유로 한국은행이 만장일치로 기준금리를 2.50%에서 2.75%로 올리며 긴축으로 돌아섰습니다."
 },
 {
  "id": "krhike26a",
  "date": "2026-08-27",
  "name": "한은 2연속 인상(3.00%)",
  "cat": "KR정책",
  "desc": "반도체 호황에 따른 성장과 물가 부담으로 한국은행이 7월에 이어 8월에도 기준금리를 올려 3.00%로 높였습니다."
 },
 {
  "id": "ktb4_26",
  "date": "2026-09-11",
  "name": "국고 3년 4% 돌파 (유가 100달러·미국 금리 급등)",
  "cat": "US정책",
  "desc": "유가가 다시 배럴당 100달러를 넘고 미국 물가 지표와 재정 확대 우려로 미국 금리가 급등하면서, 국고 3년이 2023년 11월 이후 처음으로 4%를 넘었습니다."
 },
 {
  "id": "ust_sep26",
  "date": "2026-09-28",
  "name": "추석 연휴 중 미국 국채금리 급등",
  "cat": "US정책",
  "desc": "미국·이란 대치로 유가와 물가 우려가 커지며 연휴 동안 미국 장기금리가 급등했고, 연휴 뒤 국고 3년이 2022년 11월 이후 최고로 올랐습니다. AA- 회사채 금리도 연중 최고를 기록했습니다."
 },
 {
  "id": "ai1_26",
  "date": "2026-11-05",
  "base": "2026-11-04",
  "name": "미국 중간선거 뒤 AI 투매 (1차)",
  "cat": "주식 급락",
  "desc": "민주당이 상·하원을 차지하며 AI 데이터센터 규제 우려가 커졌습니다. 나스닥이 5.5%, 반도체지수가 12% 넘게 떨어졌고 미국 국채금리는 안전자산 선호로 크게 내렸습니다. 코스피는 이틀 새 11% 가까이 급락해 서킷브레이커가 발동됐습니다."
 },
 {
  "id": "ai2_26",
  "date": "2026-11-20",
  "name": "AI 쇼크 2차, 나스닥 하루 5%대 폭락",
  "cat": "주식 급락",
  "desc": "AI 투자 수익성 의구심에 연준 추가 긴축 우려가 겹치며 나스닥이 하루 5.28% 떨어졌습니다. 코스피는 일주일 새 9% 넘게 급락했고 외국인이 대규모로 팔면서 정부가 증시안정펀드 가동을 준비했습니다."
 },
 {
  "id": "krhike26b",
  "date": "2026-11-26",
  "name": "한은 3.25% 인상",
  "cat": "KR정책",
  "desc": "한국은행이 기준금리를 3.00%에서 3.25%로 올렸습니다. 올해 세 번째 인상이며, 6개월 뒤 금리 전망 점이 3.25~3.75%에 분포했습니다."
 }
]
POLICY_CAL = [{"date": "2026-08-27", "name": "한은 금통위 기준금리 결정", "imp": 3, "kind": "policy"}, {"date": "2026-09-16", "name": "FOMC 금리 결정", "imp": 3, "kind": "policy"}, {"date": "2026-10-22", "name": "한은 금통위 기준금리 결정", "imp": 3, "kind": "policy"}, {"date": "2026-10-28", "name": "FOMC 금리 결정", "imp": 3, "kind": "policy"}, {"date": "2026-11-26", "name": "한은 금통위 기준금리 결정", "imp": 3, "kind": "policy"}, {"date": "2026-12-09", "name": "FOMC 금리 결정 (한국시간 12/10 새벽)", "imp": 3, "kind": "policy"}, {"date": "2027-01-14", "name": "한은 금통위 기준금리 결정", "imp": 3, "kind": "policy"}, {"date": "2027-01-27", "name": "FOMC 금리 결정 (잠정)", "imp": 3, "kind": "policy"}, {"date": "2027-03-17", "name": "FOMC 금리 결정 (잠정)", "imp": 3, "kind": "policy"}, {"date": "2027-04-28", "name": "FOMC 금리 결정 (잠정)", "imp": 3, "kind": "policy"}]
AUTO = HERE / "events_auto.json"

# ---------------- 키 ----------------
def api_key():
    if os.environ.get("ANTHROPIC_API_KEY"): return os.environ["ANTHROPIC_API_KEY"].strip()
    kf = HERE / "내키.txt"
    if kf.exists():
        for line in kf.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                if k.strip().upper() in ("ANTHROPIC", "ANTHROPIC_API_KEY", "CLAUDE") and v.strip():
                    return v.strip().strip('"').strip("'")
    return None

# ---------------- 데이터 계산 ----------------
def val_on(arr, date):
    lo, hi, ans = 0, len(arr) - 1, None
    while lo <= hi:
        m = (lo + hi) // 2
        if arr[m][0] <= date: ans = arr[m]; lo = m + 1
        else: hi = m - 1
    return ans

def add_days(date, n):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=n)).isoformat()

RATE = ["콜금리(1일)", "CD(91일)", "국고채 3년", "국고채 10년", "국고채 30년", "회사채 3년 AA-", "한국 기준금리",
        "미국채 2년", "미국채 10년", "미국 정책금리 상단"]
PCT = ["원/달러 환율", "코스피", "S&P500", "달러인덱스", "WTI 유가", "금"]
SPREAD_FRED = ["미국 하이일드 스프레드", "미국 투자등급 회사채 스프레드"]

def spread_series(S):
    a, b = S.get("회사채 3년 AA-"), S.get("국고채 3년")
    if not a or not b: return []
    bd = dict(b); return [[d, round((v - bd[d]) * 100, 1)] for d, v in a if d in bd]

def change(arr, date_to, days, kind):
    if not arr: return None
    t = val_on(arr, date_to); f = val_on(arr, add_days(date_to, -days))
    if not t or not f: return None
    if kind == "pct": return round((t[1] / f[1] - 1) * 100, 2) if f[1] else None
    if kind == "bp100": return round((t[1] - f[1]) * 100, 1)
    return round(t[1] - f[1], 1)        # 이미 bp 단위

def zscore(arr, kind):
    """마지막 1일 변화가 최근 1년 일간 변화 대비 몇 표준편차인지"""
    if not arr or len(arr) < 60: return None
    xs = arr[-251:]
    ch = [(xs[i][1] / xs[i-1][1] - 1) * 100 if kind == "pct" else (xs[i][1] - xs[i-1][1]) * (100 if kind == "bp100" else 1)
          for i in range(1, len(xs)) if xs[i-1][1]]
    if len(ch) < 30: return None
    last, hist = ch[-1], ch[:-1]
    mu = sum(hist) / len(hist); sd = (sum((c - mu) ** 2 for c in hist) / len(hist)) ** .5
    return round((last - mu) / sd, 1) if sd else None

def snapshot(S):
    rows, trig = [], []
    items = [(n, "bp100") for n in RATE] + [(n, "pct") for n in PCT] + [(n, "bp100") for n in SPREAD_FRED]
    items.append(("회사채AA- − 국고3년 스프레드", "bp"))
    for n, kind in items:
        arr = spread_series(S) if kind == "bp" else S.get(n)
        if not arr: continue
        L = arr[-1]
        r = {"name": n, "date": L[0], "last": L[1], "unit": "%" if kind == "bp100" else ("bp" if kind == "bp" else ""),
             "chg_1d": change(arr, L[0], 1, kind) if len(arr) > 1 else None,
             "chg_1w": change(arr, L[0], 7, kind), "chg_1m": change(arr, L[0], 30, kind), "chg_1y": change(arr, L[0], 365, kind),
             "chg_unit": "%" if kind == "pct" else "bp"}
        # 1일 변화는 직전 관측치 기준
        if len(arr) > 1:
            p = arr[-2][1]
            r["chg_1d"] = round((L[1] / p - 1) * 100, 2) if kind == "pct" else round((L[1] - p) * (100 if kind == "bp100" else 1), 1)
        z = None if n in ("한국 기준금리", "미국 정책금리 상단") else zscore(arr, kind); r["z_1d"] = z
        rows.append(r)
        if z is not None and abs(z) >= 2 and L[0] >= add_days(S_last, -4):
            trig.append(f"{n} {L[0][5:].replace('-', '/')}: 하루 {'+' if r['chg_1d'] > 0 else ''}{r['chg_1d']}{r['chg_unit']} (최근 1년 평소 변동폭의 {abs(z)}배)")
    br = S.get("한국 기준금리")
    if br:
        for i in range(len(br) - 1, 0, -1):
            if br[i][1] != br[i-1][1]:
                if br[i][0] >= add_days(br[-1][0], -14):
                    trig.append(f"한국 기준금리 {br[i][0][5:].replace('-', '/')}: {br[i-1][1]}% → {br[i][1]}%")
                break
    return rows, trig

def reactions(S):
    out = {}
    sp = spread_series(S)
    for e in EVENTS:
        base_d = e.get("base") or add_days(e["date"], -1); r = {}
        for n, kind, arr in [("국고3년", "bp100", S.get("국고채 3년")), ("국고10년", "bp100", S.get("국고채 10년")),
                             ("AA-스프레드", "bp", sp), ("미국10년", "bp100", S.get("미국채 10년")),
                             ("원/달러", "pct", S.get("원/달러 환율")), ("코스피", "pct", S.get("코스피")), ("S&P500", "pct", S.get("S&P500"))]:
            if not arr: continue
            b = val_on(arr, base_d)
            if not b or b[0] < add_days(base_d, -7): continue
            vals = {}
            for lab, k in (("이틀", 1), ("1주", 7), ("1개월", 30), ("3개월", 90)):
                target = add_days(e["date"], k)
                if target > add_days(S_last, 1) and k > 1: continue
                t = val_on(arr, target)
                if not t or t[0] < e["date"]: continue
                vals[lab] = round((t[1] / b[1] - 1) * 100, 2) if kind == "pct" else round((t[1] - b[1]) * (100 if kind == "bp100" else 1), 1)
            if vals: r[n] = vals
        out[e["id"]] = r
    return out

# ---------------- API ----------------
SYSTEM = """당신은 한국 채권시장 데일리 코멘트를 쓰는 애널리스트입니다. 결과는 공개 웹사이트에 '마켓 코멘트'로 게시됩니다.

[반드시 지킬 것]
1. 한국어, 담백하고 구체적인 문장. 과장·감탄·유행어 금지. 한 문장은 짧게. 증권사 채권 애널리스트의 데일리 코멘트처럼 씁니다. "AI", "저는", "제가 분석한" 같은 표현이나 글쓴이에 대한 언급은 넣지 않습니다.
2. 숫자는 (a) 사용자가 준 데이터 표의 값, (b) 웹 검색으로 확인한 사실만 씁니다. 기억에 의존한 숫자는 쓰지 않습니다.
3. 원인 설명은 웹 검색으로 확인한 내용만 단정합니다. 확인 못 한 해석은 "~로 보입니다", "~일 가능성이 있습니다"로 씁니다.
4. 특정 종목·상품을 사라/팔라고 단정하지 않습니다. 대신 자산별로 "과거 비슷한 국면에서는 ~하는 대응이 상대적으로 유리했다/불리했다", "~하는 쪽이 무난해 보입니다" 형식으로 구체적인 대응 방향을 제시합니다. 한국은행뿐 아니라 정부 정책(재정·국채 발행, 시장안정 대책, 외환 대응, 대출 규제, 세제), 정치 이벤트가 시장에 준 영향도 함께 봅니다.
5. 시나리오 가능성은 숫자 확률 대신 높음/중간/낮음으로만 씁니다.
6. 과거 사례(analogs)는 사용자가 준 사례 목록의 id 중에서만 1~3개 고릅니다. 각 사례의 시장 반응 숫자는 사이트가 데이터로 따로 계산해 보여 주므로, lesson 에는 숫자를 반복하지 말고 '무엇이 비슷하고 무엇이 다른지, 그때 어떤 흐름이었는지'를 씁니다.
7. 채권만 보지 말고 주식·유가·환율 움직임이 채권에 준 영향(주가 급락에 따른 안전자산 수요, 유가발 물가 우려 등)도 함께 설명합니다.
8. 웹 검색은 최대 6번, 최근 거래일의 국고채·회사채 시장, 코스피·미국 증시 마감, 원/달러 환율, 국제유가, 미국 국채·연준 소식을 확인하는 데 씁니다.
9. 마지막 답변에는 아래 JSON 하나만 <json>와 </json> 사이에 넣습니다. 그 밖의 글은 쓰지 않습니다.

<json>
{
 "headline": "오늘 시장 전체를 아우르는 한 줄 제목 (45자 이내)",
 "summary": "전체 요약 2~3문장",
 "key": ["오늘의 핵심 3개 (각 한 문장, 숫자 포함)"],
 "sections": [
  {"sector": "채권·금리|크레딧|주식|외환|원자재|해외·미국 중 하나",
   "view": "그 시장의 오늘 흐름 한 단어 (예: 강세, 약세, 보합, 원화 강세, 금리 하락, 변동성 확대)",
   "headline": "분야 제목 (35자 이내)", "summary": "분야 요약 2문장",
   "points": ["주요 사실과 숫자 3~4개"],
   "bond": "이 분야 움직임이 채권시장에 주는 의미 1~2문장 (채권·금리 분야는 생략 가능)",
   "action": "과거 비슷한 국면을 근거로 한 대응 방향 1~2문장",
   "watch": ["지켜볼 것 2~3개"]}
 ],
 "what": ["오늘 가장 큰 사건에 대해 무슨 일이 있었나 (사실, 2~4개)"],
 "why": ["시장이 그렇게 반응한 이유 (2~4개)"],
 "analogs": [{"id": "사례 id", "similar": "비슷한 점", "different": "다른 점", "lesson": "그때 흐름과 시사점"}],
 "scenarios": [{"name": "시나리오 이름", "likelihood": "높음|중간|낮음", "path": "이렇게 되면 금리·스프레드·원화는 어떻게 움직일 수 있는지", "signal": "이 시나리오로 가는지 확인할 신호"}],
 "holders": [{"asset": "자산 (예: 국고채 장기물·장기채 ETF)", "view": "지금 상황이 이 자산에 주는 의미", "action": "과거 비슷한 국면을 근거로 한 대응 방향 1~2문장", "check": ["점검할 점 2~3개"]}],
 "releases": [{"date": "발표일", "name": "지표 이름", "result": "실제치와 시장 예상치 (검색으로 확인한 숫자)", "reaction": "발표 뒤 금리·주가·환율 반응 (데이터 표 기준)", "implication": "채권시장과 통화정책에 주는 의미 1~2문장"}],
 "new_events": [{"id": "영문소문자와 숫자로 된 짧은 id", "date": "YYYY-MM-DD (시장이 반응한 날)", "name": "사건 이름 (20자 이내)", "cat": "KR정책|US정책|정부 정책|주식 급락|지정학|신용|지표|정치 중 하나", "desc": "무슨 일이 있었고 시장이 어떻게 반응했는지 2문장"}],
 "watch": ["앞으로 지켜볼 일정·지표 (날짜 포함)"],
 "sources": [{"title": "출처 제목", "url": "https://..."}]
}
</json>
sections 는 채권·금리, 크레딧, 주식, 외환, 원자재, 해외·미국 6개를 이 순서대로 모두 씁니다.\nreleases 는 사용자가 준 [최근 발표된 지표·정책 일정] 각각에 대해 씁니다. 실제치·예상치는 검색으로 확인한 경우에만 숫자를 쓰고, 확인하지 못하면 "확인 필요"라고 씁니다. 목록이 비어 있으면 빈 배열로 둡니다.\nnew_events 는 정말 큰 사건(기준금리 결정, 지표 발표 뒤 금리 10bp 이상 급변, 주가 3% 이상 급락·급등, 정부의 큰 시장 대책, 지정학 충격 등)이 최근 1주일 안에 있었을 때만 0~2개 씁니다. 이미 과거 사례 목록에 있는 사건은 다시 쓰지 않습니다. 각 분야의 숫자는 데이터 표나 검색으로 확인한 것만 씁니다.\nholders 는 국고채 장기물, 국고채 단기물·MMF, 회사채(우량/비우량), 미국채·달러자산, 주식 중 오늘 상황과 관련 큰 3~5개를 고릅니다."""

def call_claude(key, user):
    msgs = [{"role": "user", "content": user}]
    body = {"model": MODEL, "max_tokens": 12000, "system": SYSTEM, "messages": msgs,
            "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 6,
                       "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}}]}
    content, usage = [], {}
    for _ in range(4):
        req = urllib.request.Request(API, data=json.dumps(body).encode("utf-8"), method="POST", headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r: res = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"API 오류 {e.code}: {e.read().decode('utf-8', 'ignore')[:500]}")
        content += res.get("content", []); usage = res.get("usage", usage)
        if res.get("stop_reason") == "pause_turn":
            msgs.append({"role": "assistant", "content": res["content"]}); continue
        break
    return content, usage

def parse(content):
    text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
    m = re.search(r"<json>\s*(\{.*\})\s*</json>", text, re.S) or re.search(r"(\{.*\})", text, re.S)
    if not m: raise RuntimeError("응답에서 JSON을 찾지 못했습니다:\n" + text[:800])
    j = json.loads(m.group(1))
    cites = []
    for b in content:
        for c in (b.get("citations") or []):
            if c.get("url"): cites.append({"title": c.get("title") or c["url"], "url": c["url"]})
    seen, src = set(), []
    for s in (j.get("sources") or []) + cites:
        u = (s or {}).get("url", "")
        if u.startswith("http") and u not in seen: seen.add(u); src.append({"title": s.get("title") or u, "url": u})
    j["sources"] = src[:10]
    ids = {e["id"] for e in EVENTS}
    j["analogs"] = [a for a in (j.get("analogs") or []) if a.get("id") in ids][:3]
    for k in ("what", "why", "scenarios", "holders", "watch", "key", "sections", "releases", "new_events"): j[k] = j.get(k) or []
    j["sections"] = [x for x in j["sections"] if isinstance(x, dict) and x.get("sector") and x.get("headline")]
    if not j.get("headline") or not j.get("summary"): raise RuntimeError("제목/요약이 비어 있습니다.")
    return j


# ---------------- 검색 노출용 정적 페이지 (GitHub Pages) ----------------
import html as _h
def site_cfg():
    url = os.environ.get("SITE_URL", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not url and "/" in repo:
        owner, name = repo.split("/", 1)
        url = f"https://{owner.lower()}.github.io/" + ("" if name.lower() == f"{owner.lower()}.github.io" else name + "/")
    if url and not url.endswith("/"): url += "/"
    return {"url": url, "goatcounter": os.environ.get("GOATCOUNTER", "").strip()}

def _e(x): return _h.escape(str(x or ""), quote=True)
GC = lambda code: (f'<script data-goatcounter="https://{_e(code)}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>' if code else "")
SITE_NAME = "허홍의 채권 마켓 코멘트"
CSS = ("body{margin:0;background:#f6f7f9;color:#1b2230;font-family:'Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif;line-height:1.75}"
       ".w{max-width:780px;margin:0 auto;padding:28px 18px 60px}a{color:#1f5fbf}h1{font-size:1.5rem;line-height:1.4;margin:6px 0 10px}"
       "h2{font-size:1.1rem;margin:28px 0 8px;border-top:1px solid #dfe3ea;padding-top:18px}.m{color:#5d6676;font-size:.88rem}"
       ".box{background:#fff;border:1px solid #dfe3ea;border-radius:12px;padding:14px 16px;margin:10px 0}table{border-collapse:collapse;width:100%;font-size:.88rem}"
       "td,th{border-bottom:1px solid #eceff3;padding:6px 8px;text-align:right}td:first-child,th:first-child{text-align:left}.lead{font-size:1.05rem}"
       "nav a{margin-right:14px}")

def post_html(c, cfg, rx):
    d = c.get("data_date", ""); url = cfg["url"]
    li = lambda a: "".join(f"<li>{_e(x)}</li>" for x in (a or []))
    ev = {e["id"]: e for e in EVENTS}
    an = ""
    for a in c.get("analogs") or []:
        e = ev.get(a.get("id"))
        if not e: continue
        r = rx.get(e["id"], {})
        rows = "".join(f"<tr><td>{_e(k)}</td>" + "".join(f"<td>{_e(v.get(w, '–'))}</td>" for w in ("이틀", "1주", "1개월", "3개월")) + "</tr>" for k, v in r.items())
        an += (f'<div class="box"><b>{_e(e["name"])}</b> <span class="m">{e["date"]}</span><p class="m">{_e(e["desc"])}</p>'
               f'<p><b>비슷한 점</b> {_e(a.get("similar"))}<br><b>다른 점</b> {_e(a.get("different"))}</p><p>{_e(a.get("lesson"))}</p>'
               + (f'<table><tr><th>사건 전날 대비 (금리 bp, 환율·주가 %)</th><th>이틀</th><th>1주</th><th>1개월</th><th>3개월</th></tr>{rows}</table>' if rows else "") + "</div>")
    sc = "".join(f'<div class="box"><b>{_e(s.get("name"))}</b> <span class="m">가능성 {_e(s.get("likelihood"))}</span><p>{_e(s.get("path"))}</p><p class="m">확인할 신호: {_e(s.get("signal"))}</p></div>' for s in c.get("scenarios") or [])
    ho = "".join(f'<div class="box"><b>{_e(h.get("asset"))}</b><p>{_e(h.get("view"))}</p>' + (f'<p><b>대응 방향</b> {_e(h.get("action"))}</p>' if h.get("action") else "") + f'<ul>{li(h.get("check"))}</ul></div>' for h in c.get("holders") or [])
    secs = "".join(f'<h2>{_e(x.get("sector"))} · {_e(x.get("headline"))}</h2><p class="m">흐름: {_e(x.get("view"))}</p><p>{_e(x.get("summary"))}</p><ul>{li(x.get("points"))}</ul>'
                   + (f'<p><b>채권시장에 주는 의미</b> {_e(x.get("bond"))}</p>' if x.get("bond") else "") + (f'<p><b>대응 방향</b> {_e(x.get("action"))}</p>' if x.get("action") else "") for x in c.get("sections") or [])
    src = "".join(f'<li><a href="{_e(s["url"])}" rel="noopener nofollow" target="_blank">{_e(s.get("title"))}</a></li>' for s in c.get("sources") or [] if str(s.get("url", "")).startswith("http"))
    canon = f'{url}posts/{d}.html' if url else ""
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(c.get('headline'))} | {SITE_NAME}</title><meta name="description" content="{_e(c.get('summary'))}">
{f'<link rel="canonical" href="{canon}">' if canon else ''}<meta property="og:type" content="article"><meta property="og:title" content="{_e(c.get('headline'))}">
<meta property="og:description" content="{_e(c.get('summary'))}">{f'<meta property="og:url" content="{canon}">' if canon else ''}
<meta property="article:published_time" content="{_e(c.get('written','').replace(' ','T'))}"><style>{CSS}</style>{GC(cfg['goatcounter'])}</head><body><div class="w">
<nav><a href="../index.html">채권 터미널</a><a href="index.html">코멘트 목록</a></nav>
<p class="m">{_e(d)} 기준 · 작성 {_e(c.get('written'))}</p><h1>{_e(c.get('headline'))}</h1><p class="lead">{_e(c.get('summary'))}</p>
{f'<div class="box"><b>오늘의 핵심</b><ol>{li(c.get("key"))}</ol></div>' if c.get('key') else ''}{secs}
<h2>무슨 일이 있었나</h2><ul>{li(c.get('what'))}</ul><h2>시장이 이렇게 반응한 이유</h2><ul>{li(c.get('why'))}</ul>
{f'<h2>과거 비슷한 사례</h2>{an}' if an else ''}{f'<h2>앞으로의 시나리오</h2>{sc}' if sc else ''}{f'<h2>이 자산을 들고 있다면</h2>{ho}' if ho else ''}
{f'<h2>지켜볼 일정·지표</h2><ul>{li(c.get("watch"))}</ul>' if c.get('watch') else ''}{f'<h2>출처</h2><ul>{src}</ul>' if src else ''}
<p class="m" style="margin-top:30px">공개 데이터(한국은행·공공데이터포털·DART·FRED)와 언론 보도를 바탕으로 작성했습니다. 사실과 다를 수 있으며 투자 권유가 아닙니다.</p>
<p><a href="../index.html#cmt">채권 터미널에서 최신 금리·스프레드 보기 →</a></p></div></body></html>"""

def build_site(hist, S, rx):
    cfg = site_cfg(); url = cfg["url"]
    pd = HERE / "posts"; pd.mkdir(exist_ok=True)
    for c in hist:
        if c.get("data_date"): (pd / f'{c["data_date"]}.html').write_text(post_html(c, cfg, rx), encoding="utf-8")
    items = "".join(f'<li><a href="{_e(c["data_date"])}.html">{_e(c.get("headline"))}</a> <span class="m">{_e(c["data_date"])}</span><br><span class="m">{_e(c.get("summary"))}</span></li>' for c in hist if c.get("data_date"))
    (pd / "index.html").write_text(f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>채권 마켓 코멘트 목록 | {SITE_NAME}</title><meta name="description" content="국고채·회사채 금리, 스프레드, 한국은행 기준금리와 주요 사건이 채권시장에 준 영향을 정리한 데일리 코멘트입니다.">
{f'<link rel="canonical" href="{url}posts/">' if url else ''}<link rel="alternate" type="application/rss+xml" title="{SITE_NAME}" href="../rss.xml"><style>{CSS} li{{margin-bottom:14px}}</style>{GC(cfg['goatcounter'])}</head><body><div class="w">
<nav><a href="../index.html">채권 터미널</a></nav><h1>채권 마켓 코멘트</h1><ul style="padding-left:18px">{items}</ul></div></body></html>""", encoding="utf-8")
    # 메인 페이지에 최신 글 링크를 정적으로 넣어 검색엔진이 따라올 수 있게
    ix = HERE / "index.html"
    if ix.exists():
        t = ix.read_text(encoding="utf-8")
        block = "<!--POSTS-->" + "".join(f'<li><a href="posts/{_e(c["data_date"])}.html">{_e(c.get("headline"))}</a> ({_e(c["data_date"])})</li>' for c in hist[:10] if c.get("data_date")) + "<!--/POSTS-->"
        t2 = re.sub(r"<!--POSTS-->.*?<!--/POSTS-->", lambda m: block, t, flags=re.S)
        if t2 != t: ix.write_text(t2, encoding="utf-8")
    if not url: return
    now = dt.datetime.now().strftime("%Y-%m-%d")
    urls = [(url, now), (url + "posts/", now)] + [(f'{url}posts/{c["data_date"]}.html', c["data_date"]) for c in hist if c.get("data_date")]
    (HERE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        "".join(f"<url><loc>{_e(u)}</loc><lastmod>{m}</lastmod></url>\n" for u, m in urls) + "</urlset>\n", encoding="utf-8")
    (HERE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {url}sitemap.xml\n", encoding="utf-8")
    def rfc(c):
        try: return dt.datetime.strptime(c.get("written", ""), "%Y-%m-%d %H:%M").strftime("%a, %d %b %Y %H:%M:00 +0900")
        except Exception: return ""
    (HERE / "rss.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>' +
        f"<title>{SITE_NAME}</title><link>{_e(url)}</link><description>국고채·회사채 금리와 채권시장 데일리 코멘트</description><language>ko</language>" +
        "".join(f'<item><title>{_e(c.get("headline"))}</title><link>{_e(url)}posts/{_e(c["data_date"])}.html</link><guid>{_e(url)}posts/{_e(c["data_date"])}.html</guid><pubDate>{rfc(c)}</pubDate><description>{_e(c.get("summary"))}</description></item>' for c in hist[:30] if c.get("data_date")) +
        "</channel></rss>\n", encoding="utf-8")


# ---------------- 무료 모드: AI 없이 데이터만으로 쓰는 데일리 브리핑 ----------------
def _last2(arr):
    return (arr[-1], arr[-2]) if arr and len(arr) > 1 else (None, None)

def _chg(S, name, kind="bp", days=None):
    arr = spread_series(S) if name == "AA" else (_bbb(S) if name == "BBB" else S.get(name))
    if not arr or len(arr) < 2: return None, None, None
    L = arr[-1]
    P = arr[-2] if days is None else val_on(arr, add_days(L[0], -days))
    if not P: return L, None, None
    v = (L[1] / P[1] - 1) * 100 if kind == "pct" else (L[1] - P[1]) * (1 if name in ("AA", "BBB") else 100)
    return L, P, v

def _bbb(S):
    a, b = S.get("회사채 3년 BBB-"), S.get("국고채 3년")
    if not a or not b: return []
    bd = dict(b); return [[d, round((v - bd[d]) * 100, 1)] for d, v in a if d in bd]

def _f(v, unit="bp", d=1):
    return "–" if v is None else f"{'+' if v > 0 else ''}{v:.{d}f}{unit}"

def _md(d): return f"{int(d[5:7])}/{int(d[8:10])}"

def auto_comment(D, S, today, recent, cal):
    g = lambda n, k="bp", days=None: _chg(S, n, k, days)
    k3L, _, k3 = g("국고채 3년"); k10L, _, k10 = g("국고채 10년"); k30L, _, k30 = g("국고채 30년")
    aaL, _, aa = g("AA"); bbL, _, bb = g("BBB"); cdL, _, cd = g("CD(91일)")
    ksL, _, ks = g("코스피", "pct"); spL, _, sp = g("S&P500", "pct")
    fxL, _, fx = g("원/달러 환율", "pct"); dxL, _, dx = g("달러인덱스", "pct")
    oilL, _, oil = g("WTI 유가", "pct"); auL, _, au = g("금", "pct")
    u2L, _, u2 = g("미국채 2년"); u10L, _, u10 = g("미국채 10년"); ffL, _, ff = g("미국 정책금리 상단")
    _, _, k3w = g("국고채 3년", days=7); _, _, ksw = g("코스피", "pct", 7); _, _, u10w = g("미국채 10년", days=7)
    slope = round((k10L[1] - k3L[1]) * 100) if k10L and k3L else None
    slope_ch = (k10 - k3) if k10 is not None and k3 is not None else None
    curve = None if slope_ch is None else ("평탄화" if slope_ch < -0.5 else "스티프닝" if slope_ch > 0.5 else "변화 없음")
    dirw = lambda v, up="상승", dn="하락", th=0.05: "보합" if v is None or abs(v) < th else (up if v > 0 else dn)
    br = S.get("한국 기준금리"); br_change = None
    if br:
        for i in range(len(br) - 1, 0, -1):
            if br[i][1] != br[i-1][1]:
                if br[i][0] >= add_days(br[-1][0], -3): br_change = (br[i][0], br[i-1][1], br[i][1])
                break
    # 헤드라인: 가장 크게 움직인 것 두 개
    movers = [(abs(k3 or 0) / 5, f"국고 3년 {_f(k3)}"), (abs(ks or 0) / 1.2, f"코스피 {_f(ks, '%', 2)}"),
              (abs(fx or 0) / 0.5, f"원/달러 {_f(fx, '%', 2)}"), (abs(u10 or 0) / 6, f"미국 10년 {_f(u10)}"),
              (abs(aa or 0) / 2, f"AA- 스프레드 {_f(aa)}"), (abs(oil or 0) / 2, f"유가 {_f(oil, '%', 2)}")]
    movers.sort(reverse=True)
    head = ("한은 기준금리 %.2f%%→%.2f%%, " % (br_change[1], br_change[2]) if br_change else "") + ", ".join(m[1] for m in movers[:2])
    if curve and curve != "변화 없음": head += f"… 커브 {curve}"
    summ = (f"국고 3년은 {k3L[1]:.3f}%로 하루 {_f(k3)}, 10년은 {k10L[1]:.3f}%로 {_f(k10)} 움직였고 10년-3년 금리차는 {slope}bp입니다. " if k3L and k10L else "") + \
           (f"코스피는 {ksL[1]:,.2f}({_f(ks, '%', 2)}), 원/달러는 {fxL[1]:,.1f}원({_f(fx, '%', 2)})입니다." if ksL and fxL else "")
    nxt = [c for c in cal if (c.get("imp") or 0) >= 3][:2]
    key = []
    if k3L: key.append(f"국고 3년 {k3L[1]:.3f}%({_f(k3)}), 1주 {_f(k3w)} · 10년-3년 금리차 {slope}bp" + (f"({curve})" if curve and curve != '변화 없음' else ""))
    if ksL: key.append(f"코스피 {ksL[1]:,.2f}({_f(ks, '%', 2)}), 1주 {_f(ksw, '%', 2)} · S&P500 {_f(sp, '%', 2)}({_md(spL[0]) if spL else ''})")
    if nxt: key.append("다가오는 주요 일정: " + ", ".join(f"{_md(c['date'])} {c['name']}" for c in nxt))
    def sec(sector, view, headline, summary, points, bond=None, watch=None):
        return {"sector": sector, "view": view, "headline": headline, "summary": summary, "points": [p for p in points if p], "bond": bond, "watch": watch or []}
    secs = []
    if k3L:
        v = "약세" if (k3 or 0) > 1 else "강세" if (k3 or 0) < -1 else "보합"
        secs.append(sec("채권·금리", v, f"국고 3년 {_f(k3)}, 10년 {_f(k10)}" + (f"… 커브 {curve}" if curve and curve != '변화 없음' else ""),
            f"국고채 금리가 단기물 기준 하루 {_f(k3)} 움직였습니다. 1주 기준으로는 3년물 {_f(k3w)}입니다." + (f" 한은은 {_md(br_change[0])} 기준금리를 {br_change[2]:.2f}%로 조정했습니다." if br_change else ""),
            [f"국고 3년 {k3L[1]:.3f}%({_f(k3)}), 10년 {k10L[1]:.3f}%({_f(k10)})" if k10L else None,
             f"국고 30년 {k30L[1]:.3f}%({_f(k30)})" if k30L else None,
             f"10년-3년 금리차 {slope}bp({_f(slope_ch)})" if slope is not None else None,
             f"CD 91일 {cdL[1]:.2f}%({_f(cd)})" if cdL else None],
            watch=[f"{_md(c['date'])} {c['name']}" for c in nxt]))
    if aaL:
        v = "악화" if (aa or 0) > 1 else "개선" if (aa or 0) < -1 else "보합"
        secs.append(sec("크레딧", v, f"AA- 스프레드 {aaL[1]:.0f}bp({_f(aa)})",
            f"회사채 AA- 스프레드는 {aaL[1]:.0f}bp, BBB- 스프레드는 {bbL[1]:.0f}bp입니다. 스프레드가 넓어지면 회사채가 국고채보다 약하다는 뜻입니다." if bbL else f"회사채 AA- 스프레드는 {aaL[1]:.0f}bp입니다.",
            [f"AA- 스프레드 {aaL[1]:.0f}bp({_f(aa)})", f"BBB- 스프레드 {bbL[1]:.0f}bp({_f(bb)})" if bbL else None],
            bond="비우량 스프레드가 먼저 벌어지는지가 신용 위험을 가늠하는 신호입니다."))
    if ksL:
        v = "강세" if (ks or 0) > 0.5 else "약세" if (ks or 0) < -0.5 else "보합"
        secs.append(sec("주식", v, f"코스피 {_f(ks, '%', 2)}, {ksL[1]:,.0f}선",
            f"코스피는 {ksL[1]:,.2f}로 하루 {_f(ks, '%', 2)}, 1주 {_f(ksw, '%', 2)} 움직였습니다." + (f" S&P500은 {_md(spL[0])} 기준 {_f(sp, '%', 2)}입니다." if spL else ""),
            [f"코스피 {ksL[1]:,.2f}({_f(ks, '%', 2)}, {_md(ksL[0])})", f"S&P500 {spL[1]:,.2f}({_f(sp, '%', 2)}, {_md(spL[0])})" if spL else None],
            bond=("주가 급락기에는 안전자산인 국채로 수요가 몰려 금리가 내리는 경우가 많았습니다." if (ks or 0) < -2 else
                  "주가가 크게 오르면 안전자산 수요가 줄어 장기 금리 하락세가 멈추는 경우가 있습니다." if (ks or 0) > 2 else None)))
    if fxL:
        v = "원화 약세" if (fx or 0) > 0.2 else "원화 강세" if (fx or 0) < -0.2 else "보합"
        secs.append(sec("외환", v, f"원/달러 {fxL[1]:,.1f}원({_f(fx, '%', 2)})",
            f"원/달러 환율은 {_md(fxL[0])} 기준 {fxL[1]:,.1f}원입니다." + (f" 달러인덱스는 {_f(dx, '%', 2)} 움직였습니다." if dxL else ""),
            [f"원/달러 {fxL[1]:,.1f}원({_f(fx, '%', 2)})", f"달러인덱스 {dxL[1]:.2f}({_f(dx, '%', 2)})" if dxL else None],
            bond="원화 약세가 이어지면 외국인 채권 자금이 빠지며 국고채 금리 상승 압력이 될 수 있습니다." if (fx or 0) > 0.5 else None))
    if oilL:
        v = "상승" if (oil or 0) > 1 else "하락" if (oil or 0) < -1 else "보합"
        secs.append(sec("원자재", v, f"WTI {oilL[1]:.2f}달러({_f(oil, '%', 2)})",
            f"WTI 유가는 {_md(oilL[0])} 기준 배럴당 {oilL[1]:.2f}달러, 금은 {auL[1]:,.1f}달러입니다." if auL else f"WTI 유가는 배럴당 {oilL[1]:.2f}달러입니다.",
            [f"WTI {oilL[1]:.2f}달러({_f(oil, '%', 2)})", f"금 {auL[1]:,.1f}달러({_f(au, '%', 2)})" if auL else None],
            bond="유가가 크게 오르면 물가 우려로 단기 금리가 오르는 경우가 많았습니다." if (oil or 0) > 3 else None))
    if u10L:
        v = "금리 상승" if (u10 or 0) > 1 else "금리 하락" if (u10 or 0) < -1 else "보합"
        secs.append(sec("해외·미국", v, f"미국 10년 {u10L[1]:.2f}%({_f(u10)})",
            f"미국채 10년은 {_md(u10L[0])} 기준 {u10L[1]:.2f}%, 1주 {_f(u10w)}입니다. 미국 정책금리 상단은 {ffL[1]:.2f}%입니다." if ffL else f"미국채 10년은 {u10L[1]:.2f}%입니다.",
            [f"미국채 2년 {u2L[1]:.2f}%({_f(u2)})" if u2L else None, f"미국채 10년 {u10L[1]:.2f}%({_f(u10)})"],
            bond="미국 금리는 국고채 방향을 크게 좌우해 왔습니다."))
    # 발표 리뷰: 데이터로 계산한 반응
    rel = []
    for c in recent:
        def usd(n):
            a = S.get(n)
            if not a: return None
            p0, p1 = val_on(a, add_days(c["date"], -1)), val_on(a, c["date"])
            return (p1[1] - p0[1]) * 100 if p0 and p1 and p1[0] == c["date"] else None
        a3 = S.get("국고채 3년"); kr = None
        if a3:
            b = val_on(a3, c["date"]); n = next((p for p in a3 if p[0] > c["date"]), None)
            if b and n: kr = (n[1] - b[1]) * 100
        r2, r10 = usd("미국채 2년"), usd("미국채 10년")
        react = ", ".join(x for x in [f"미국 2년 {_f(r2)}" if r2 is not None else "", f"미국 10년 {_f(r10)}" if r10 is not None else "",
                                       f"다음 날 국고 3년 {_f(kr)}" if kr is not None else ""] if x) or "반응 데이터 대기 중"
        imp = ("금리가 크게 올라 시장이 매파적(긴축 쪽)으로 받아들인 것으로 보입니다." if (r2 or kr or 0) >= 5 else
               "금리가 크게 내려 시장이 완화 쪽으로 받아들인 것으로 보입니다." if (r2 or kr or 0) <= -5 else
               "금리 반응이 크지 않아 시장 예상과 비슷한 결과로 보입니다.")
        res = ""
        if "금통위" in c["name"] and br:
            b0, b1 = val_on(br, add_days(c["date"], -1)), val_on(br, c["date"])
            if b0 and b1: res = (f"기준금리 {b0[1]:.2f}%→{b1[1]:.2f}% {'인상' if b1[1] > b0[1] else '인하'}" if b1[1] != b0[1] else f"기준금리 {b1[1]:.2f}% 동결")
        if "FOMC" in c["name"] and S.get("미국 정책금리 상단"):
            fa = S["미국 정책금리 상단"]; f0, f1 = val_on(fa, c["date"]), val_on(fa, add_days(c["date"], 1))
            if f0 and f1: res = (f"정책금리 상단 {f0[1]:.2f}%→{f1[1]:.2f}%" if f1[1] != f0[1] else f"정책금리 상단 {f1[1]:.2f}% 동결")
        rel.append({"date": c["date"], "name": c["name"], "result": res, "reaction": react, "implication": imp})
    # 자동 사건 감지
    newev = []
    if br_change: newev.append({"id": "auto_kr_br_" + br_change[0].replace("-", ""), "date": br_change[0], "name": "한은 기준금리 %.2f%%→%.2f%%" % (br_change[1], br_change[2]), "cat": "KR정책",
                                "desc": "한국은행이 기준금리를 %.2f%%에서 %.2f%%로 조정했습니다." % (br_change[1], br_change[2])})
    if ff is not None and abs(ff) >= 10: newev.append({"id": "auto_us_ff_" + ffL[0].replace("-", ""), "date": ffL[0], "name": f"연준 정책금리 상단 {ffL[1]:.2f}%", "cat": "US정책", "desc": f"미국 정책금리 상단이 {_f(ff)} 바뀌어 {ffL[1]:.2f}%가 됐습니다."})
    if k3 is not None and abs(k3) >= 10: newev.append({"id": "auto_ktb_" + k3L[0].replace("-", ""), "date": k3L[0], "name": f"국고 3년 하루 {_f(k3)} 급변", "cat": "지표", "desc": f"국고 3년 금리가 하루 {_f(k3)} 움직여 {k3L[1]:.3f}%가 됐습니다."})
    if ks is not None and abs(ks) >= 3: newev.append({"id": "auto_kospi_" + ksL[0].replace("-", ""), "date": ksL[0], "name": f"코스피 {_f(ks, '%', 2)} {'급등' if ks > 0 else '급락'}", "cat": "주식 급락" if ks < 0 else "지표", "desc": f"코스피가 하루 {_f(ks, '%', 2)} 움직여 {ksL[1]:,.2f}가 됐습니다."})
    if sp is not None and abs(sp) >= 3: newev.append({"id": "auto_spx_" + spL[0].replace("-", ""), "date": spL[0], "name": f"S&P500 {_f(sp, '%', 2)} {'급등' if sp > 0 else '급락'}", "cat": "주식 급락" if sp < 0 else "지표", "desc": f"S&P500이 하루 {_f(sp, '%', 2)} 움직였습니다."})
    if fx is not None and abs(fx) >= 1.5: newev.append({"id": "auto_fx_" + fxL[0].replace("-", ""), "date": fxL[0], "name": f"원/달러 하루 {_f(fx, '%', 2)}", "cat": "지표", "desc": f"원/달러 환율이 하루 {_f(fx, '%', 2)} 움직여 {fxL[1]:,.1f}원이 됐습니다."})
    news = [n["title"] for n in D.get("news", [])[:3] if n.get("title")]
    return {"headline": head, "summary": summ, "key": key, "sections": secs, "releases": rel, "new_events": newev,
            "what": [p for s in secs[:1] for p in s["points"]] + ([f"연준 보도자료: {t}" for t in news[:2]]),
            "why": [], "analogs": [], "scenarios": [], "holders": [],
            "watch": [f"{_md(c['date'])} {c['name']}" for c in cal[:5]],
            "sources": [{"title": "한국은행 경제통계시스템(ECOS)", "url": "https://ecos.bok.or.kr"}, {"title": "FRED(세인트루이스 연준)", "url": "https://fred.stlouisfed.org"}],
            "mode": "data"}

# ---------------- 실행 ----------------
def main(force=False):
    global S_last
    key = api_key()
    if not DATA.exists(): print("   (코멘트) bond_data.json 이 없습니다."); return
    D = json.loads(DATA.read_text(encoding="utf-8")); S = D["series"]
    S_last = max(v[-1][0] for v in S.values() if v)
    hist = json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else []
    auto = json.loads(AUTO.read_text(encoding="utf-8")) if AUTO.exists() else []
    base_ids = {e["id"] for e in EVENTS}
    for e in auto:
        if e.get("id") not in base_ids: EVENTS.append(e); base_ids.add(e["id"])
    if hist and hist[0].get("data_date") == S_last and not force:
        print(f"   (코멘트) {S_last} 기준 코멘트가 이미 있어 다시 쓰지 않습니다. (다시 쓰려면 python comment.py --force)")
    else:
        rows, trig = snapshot(S)
        rx = reactions(S)
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
        allcal = D.get("calendar", []) + POLICY_CAL
        cal = sorted([c for c in allcal if today <= c["date"] <= add_days(today, 21)], key=lambda c: c["date"])
        recent = sorted([c for c in allcal if add_days(today, -4) <= c["date"] < today], key=lambda c: c["date"])
        lib = [{**e, "reaction": rx.get(e["id"], {})} for e in EVENTS]
        user = (f"오늘 날짜: {today} (한국시간). 데이터 마지막 날짜: {S_last}.\n\n"
                f"[주요 지표: 최근값과 변화. 금리 변화는 bp, 환율·지수는 %]\n{json.dumps(rows, ensure_ascii=False)}\n\n"
                f"[자동으로 잡힌 큰 움직임]\n" + ("\n".join(trig) or "특이한 큰 움직임 없음") + "\n\n"
                f"[최근 발표된 지표·정책 일정 (미국 지표는 한국시간 발표일 밤에 나옴)]\n{json.dumps(recent, ensure_ascii=False)}\n\n"
                f"[다가오는 지표·정책 일정]\n{json.dumps(cal, ensure_ascii=False)}\n\n"
                f"[최근 연준 보도자료 제목]\n" + "\n".join(f"- {n['date'][:16]} {n['title']}" for n in D.get('news', [])[:8]) + "\n\n"
                f"[과거 사례 목록과 당시 시장 반응(사이트가 계산한 값, 기준: 사건 전날 대비. 이틀=사건 다음 날까지)]\n{json.dumps(lib, ensure_ascii=False)}\n\n"
                "위 자료와 웹 검색을 바탕으로 오늘의 채권시장 코멘트를 JSON으로 작성하세요.")
        c, usage = None, {}
        if key:
            print("   (코멘트) Claude가 코멘트를 쓰는 중… (1~2분)")
            try:
                content, usage = call_claude(key, user)
                c = parse(content)
            except Exception as e:
                print("   (코멘트) AI 작성 실패, 데이터 브리핑으로 대신합니다:", e)
        if c is None:
            c = auto_comment(D, S, today, recent, cal)
            print("   (코멘트) 데이터 브리핑 작성 (무료 모드)")
        if c:
            c.update({"data_date": S_last, "written": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"), "model": MODEL,
                      "triggers": trig})
            ids = {e["id"] for e in EVENTS}
            for ne in c.get("new_events") or []:
                nid = re.sub(r"[^a-z0-9_]", "", str(ne.get("id", "")).lower())[:30]
                if any(abs((dt.date.fromisoformat(e["date"]) - dt.date.fromisoformat(str(ne.get("date", "1900-01-01"))[:10])).days) <= 1 for e in EVENTS if re.match(r"^\d{4}-\d{2}-\d{2}$", str(ne.get("date", "")))): continue
                if not nid or nid in ids or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(ne.get("date", ""))) or not ne.get("name"): continue
                ev = {"id": nid, "date": ne["date"], "name": str(ne["name"])[:40], "cat": str(ne.get("cat") or "지표")[:10],
                      "desc": str(ne.get("desc") or "")[:300], "auto": True}
                auto.append(ev); EVENTS.append(ev); ids.add(nid)
            AUTO.write_text(json.dumps(auto, ensure_ascii=False, indent=1), encoding="utf-8")
            hist = [h for h in hist if h.get("data_date") != S_last]
            hist.insert(0, c); hist = hist[:60]
            HIST.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
            u = usage or {}
            print(f"   (코멘트) 완료: {c['headline']}  [입력 {u.get('input_tokens','?')} / 출력 {u.get('output_tokens','?')} 토큰]")
    D["comments"] = hist[:30]
    D["events_extra"] = auto
    D["site"] = {"goatcounter": site_cfg()["goatcounter"]}
    try:
        build_site(hist, S, reactions(S))
    except Exception as e:
        print("   (코멘트) 검색용 페이지 만들기 건너뜀:", e)
    DATA.write_text(json.dumps(D, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

S_last = "9999-12-31"
if __name__ == "__main__":
    main(force="--force" in sys.argv)
