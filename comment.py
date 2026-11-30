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

# ---------------- 언론 보도 수집(무료 RSS) ----------------
# 구글 뉴스 RSS 검색으로 국내외 주요 언론의 채권·금리 기사 제목과 링크만 모읍니다(본문은 가져오지 않음).
import xml.etree.ElementTree as _ET, urllib.parse as _up, email.utils as _eu
PRESS_Q = [("국고채 금리 마감", "ko"), ("채권시장 국고채", "ko"), ("회사채 스프레드 크레딧", "ko"),
           ("국채선물 외국인", "ko"), ("한국은행 금통위 기준금리", "ko"), ("원달러 환율 마감", "ko"),
           ("Treasury yields", "en")]
TRUST = ["연합인포맥스", "연합뉴스", "한국은행", "Reuters", "로이터", "Bloomberg", "블룸버그", "이데일리", "뉴스1", "뉴시스",
         "한국경제", "매일경제", "서울경제", "머니투데이", "조선비즈", "파이낸셜뉴스", "헤럴드경제", "아시아경제", "더벨",
         "비즈니스포스트", "CNBC", "Wall Street Journal", "Financial Times", "MarketWatch", "Barron's"]
THEMES = [  # (보도 해석 문구, 제목에 모두 들어가야 하는 단어 묶음 중 하나)
    ("외국인 국채선물 매수", [("외국인", "선물", "매수"), ("외인", "선물", "매수")]),
    ("외국인 국채선물 매도", [("외국인", "선물", "매도"), ("외인", "선물", "매도")]),
    ("외국인 현물 매수", [("외국인", "국채", "순매수"), ("외국인", "채권", "순매수")]),
    ("매파적 해석", [("매파",), ("hawkish",), ("인상 기대",)]),
    ("비둘기파적 해석", [("비둘기",), ("dovish",), ("인하 기대",)]),
    ("국채 공급 부담", [("추경",), ("적자국채",), ("국채 발행",), ("발행 물량",), ("발행 확대",)]),
    ("국고채 입찰", [("입찰",)]),
    ("WGBI 편입 수급", [("WGBI",), ("세계국채지수",)]),
    ("물가 지표", [("물가",), ("CPI",), ("inflation",), ("PCE",)]),
    ("美 고용 지표", [("고용",), ("payroll",), ("jobs",)]),
    ("연준 통화정책", [("연준",), ("FOMC",), ("파월",), ("Fed",)]),
    ("금통위·한은 통화정책", [("금통위",), ("한은", "금리"), ("한국은행", "금리")]),
    ("환율 변동성", [("환율",), ("원화",)]),
    ("크레딧·PF 우려", [("PF",), ("신용 우려",), ("부실",), ("미매각",)]),
    ("회사채 발행·수요예측", [("수요예측",), ("회사채 발행",)]),
    ("연말 수급", [("연말",), ("북클로징",)]),
    ("엔화·일본은행", [("일본은행",), ("BOJ",), ("엔화",)]),
    ("관세·무역 갈등", [("관세",), ("tariff",)]),
    ("美 국채 금리 상승", [("Treasury", "rise"), ("Treasury", "jump"), ("yields", "climb"), ("yields", "rise"), ("美 국채", "상승")]),
    ("美 국채 금리 하락", [("Treasury", "fall"), ("yields", "fall"), ("yields", "drop"), ("yields", "slip"), ("美 국채", "하락")]),
]

def fetch_press(since_days=2, limit=10):
    out, seen = [], set()
    now = dt.datetime.now(dt.timezone.utc)
    for q, lang in PRESS_Q:
        hl = "ko&gl=KR&ceid=KR:ko" if lang == "ko" else "en-US&gl=US&ceid=US:en"
        url = f"https://news.google.com/rss/search?q={_up.quote(q + ' when:2d')}&hl={hl}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (bond-terminal; +https://heohong1010.github.io)"})
            with urllib.request.urlopen(req, timeout=20) as r: root = _ET.fromstring(r.read())
        except Exception as e:
            print("   (보도) 수집 실패:", q, str(e)[:80]); continue
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip(); link = (it.findtext("link") or "").strip()
            srcel = it.find("source"); src = (srcel.text or "").strip() if srcel is not None else ""
            if src and title.endswith(" - " + src): title = title[: -len(src) - 3].strip()
            try: pd = _eu.parsedate_to_datetime(it.findtext("pubDate"))
            except Exception: continue
            if (now - pd).total_seconds() > since_days * 86400 + 6 * 3600: continue
            key = re.sub(r"[^가-힣A-Za-z0-9]", "", title)[:28]
            if not title or key in seen: continue
            seen.add(key)
            trust = next((i for i, t in enumerate(TRUST) if t.lower() in src.lower()), None)
            if trust is None: continue                      # 신뢰 매체만
            out.append({"title": title, "source": src, "url": link, "lang": lang, "q": q,
                        "date": pd.astimezone(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"), "_r": trust})
    out.sort(key=lambda x: (x["date"][:10], -x["_r"]), reverse=True)
    for x in out: x.pop("_r", None)
    return out[:40]

def press_themes(items):
    cnt = {}
    for x in items:
        t = x["title"]; tl = t.lower()
        for name, groups in THEMES:
            if any(all(w.lower() in tl for w in g) for g in groups):
                cnt.setdefault(name, []).append(x)
    res = sorted(cnt.items(), key=lambda kv: -len(kv[1]))
    # 서로 반대되는 해석이 함께 있으면 둘 다 보여 줌
    return [{"theme": k, "n": len(v), "ex": {"title": v[0]["title"], "source": v[0]["source"], "url": v[0]["url"]}} for k, v in res[:6]]

def press_view(items, themes):
    if not items: return None
    lead = [t["theme"] for t in themes[:3]]
    srcs = sorted({x["source"] for x in items})[:5]
    s = f"최근 2일 {', '.join(srcs)} 등 {len(items)}건의 보도 기준, "
    s += (f"주요 재료로 {', '.join(lead)} 언급." if lead else "특정 재료가 두드러지지 않음.")
    return s


def _rank(arr, n=250):
    """최근 n영업일 중 현재값의 위치를 리포트 표현으로."""
    if not arr or len(arr) < 30: return ""
    cur = arr[-1][1]
    for win, lab in ((n, "1년"), (125, "6개월"), (63, "3개월")):
        w = [x[1] for x in arr[-win:]]
        if len(w) < win * 0.8: continue
        if cur >= max(w): return f"{lab}래 최고"
        if cur <= min(w): return f"{lab}래 최저"
    return ""

def _tone(bp):
    if bp is None: return "보합"
    return "약세" if bp >= 2 else "약보합" if bp >= 0.5 else "강세" if bp <= -2 else "강보합" if bp <= -0.5 else "보합"

def _shape(d3, d10):
    if d3 is None or d10 is None: return ""
    gap = d10 - d3
    if abs(gap) < 0.5: return "평행 이동"
    if d3 <= 0 and d10 <= 0: return "불 플래트닝" if gap < 0 else "불 스티프닝"
    if d3 >= 0 and d10 >= 0: return "베어 스티프닝" if gap > 0 else "베어 플래트닝"
    return "플래트닝(트위스트)" if gap < 0 else "스티프닝(트위스트)"

def _bp(v, d=1): return "–" if v is None else f"{v:+.{d}f}bp"
def _pc(v, d=2): return "–" if v is None else f"{v:+.{d}f}%"

def auto_comment(D, S, today, recent, cal):
    """무료 데이터 브리핑: 증권사 Fixed Income Daily 형식(개조식)으로 작성."""
    g = lambda n, k="bp", days=None: _chg(S, n, k, days)
    T = {}
    for t in ("1년", "3년", "5년", "10년", "30년"):
        L, _, c = g(f"국고채 {t}"); _, _, w = g(f"국고채 {t}", days=7); T[t] = (L, c, w)
    k3L, k3, k3w = T["3년"]; k10L, k10, k10w = T["10년"]; k30L, k30, _ = T["30년"]
    aaL, _, aa = g("AA"); bbL, _, bb = g("BBB"); cdL, _, cd = g("CD(91일)")
    ksL, _, ks = g("코스피", "pct"); spL, _, sp = g("S&P500", "pct"); _, _, ksw = g("코스피", "pct", 7)
    fxL, fxP, fx = g("원/달러 환율", "pct"); dxL, _, dx = g("달러인덱스", "pct")
    oilL, _, oil = g("WTI 유가", "pct"); auL, _, au = g("금", "pct")
    u2L, _, u2 = g("미국채 2년"); u10L, _, u10 = g("미국채 10년"); ffL, _, ff = g("미국 정책금리 상단"); _, _, u10w = g("미국채 10년", days=7)
    base = S.get("한국 기준금리"); baseL = base[-1][1] if base else None
    G = D.get("strategy") or {}
    mon = int((k3L or [today])[0][5:7])
    sp310 = round((k10L[1] - k3L[1]) * 100, 1) if k10L and k3L else None
    sp1030 = round((k30L[1] - k10L[1]) * 100, 1) if k30L and k10L else None
    d310 = (k10 - k3) if None not in (k10, k3) else None
    d1030 = (k30 - k10) if None not in (k30, k10) else None
    tone = _tone(((k3 or 0) + (k10 or 0)) / 2)
    shape = _shape(k3, k10)
    ch = [c for _, c, _ in T.values() if c is not None]
    rng = "전 구간" if ch and (all(c < -0.3 for c in ch) or all(c > 0.3 for c in ch)) else ("단기물 위주" if abs(k3 or 0) > abs(k10 or 0) + 1 else "장기물 위주" if abs(k10 or 0) > abs(k3 or 0) + 1 else "")
    updn = "하락" if ((k3 or 0) + (k10 or 0)) < 0 else "상승"
    # 원인 추정(데이터로 확인되는 것만). 국고채 기준일과 날짜가 맞는 지표만 원인으로 씀
    kd = k3L[0] if k3L else today
    fresh = lambda L, lag=0: bool(L) and L[0] >= add_days(kd, -lag)
    ks_d = ks if fresh(ksL) else None; fx_d = fx if fresh(fxL) else None
    oil_d = oil if fresh(oilL, 3) else None; u10_d = u10 if fresh(u10L, 4) else None
    stale = [n for n, L, lag in (("코스피", ksL, 0), ("원/달러", fxL, 0), ("美 국채", u10L, 4)) if L and not fresh(L, lag)]
    drv = []
    if base and k3L:
        for j in range(len(base) - 1, 0, -1):
            if base[j][1] != base[j-1][1]:
                if base[j][0] >= add_days(k3L[0], -3):
                    bpch = round((base[j][1] - base[j-1][1]) * 100)
                    drv.append(f"{_md(base[j][0])} 금통위 기준금리 {abs(bpch)}bp {'인상' if bpch > 0 else '인하'}({base[j][1]:.2f}%) 여파")
                break
    if u10_d is not None and k10 is not None and abs(u10_d) >= 3 and u10_d * k10 > 0:
        drv.append(f"간밤 美 국채 10년물 {abs(u10_d):.1f}bp {'하락' if u10_d < 0 else '상승'}에 연동")
    if ks_d is not None and k3 is not None and ks_d <= -1.5 and k3 < 0: drv.append(f"국내 증시 약세({_pc(ks_d)})에 따른 안전자산 선호")
    if ks_d is not None and k3 is not None and ks_d >= 1.5 and k3 > 0: drv.append(f"증시 강세({_pc(ks_d)})로 위험선호 회복")
    if fx_d is not None and k10 is not None and fx_d >= 0.5 and k10 > 0: drv.append("원화 약세에 따른 외국인 수급 부담")
    if oil_d is not None and k10 is not None and oil_d >= 2 and k10 > 0: drv.append(f"유가 상승({_pc(oil_d)})에 따른 물가 부담")
    pol = next((c for c in cal if any(x in c["name"] for x in ("금통위", "FOMC"))), None)
    pold = (dt.date.fromisoformat(pol["date"]) - dt.date.fromisoformat(today)).days if pol else None
    if pol and pold is not None and pold <= 5 and abs(k3 or 0) < 1.5: drv.append(f"{_md(pol['date'])} {pol['name'].split('(')[0].strip()} 앞둔 관망세")
    if u10_d is not None and k10 is not None and abs(u10_d) >= 3 and u10_d * k10 < 0 and abs(k10) >= 1:
        contra = f"美 국채 {'강세' if u10_d < 0 else '약세'}({_bp(u10_d)})에도 불구하고 "
    else: contra = ""
    if not drv: drv.append("뚜렷한 방향성 재료 부재 속 수급 장세")
    wrap = f"국고채 금리는 {contra}{' 및 '.join(drv[:2])} 속 {rng + ' ' if rng else ''}{updn if tone not in ('보합',) else '보합권'} 마감({tone})."
    if k30 is not None and k10 is not None and abs(k30) >= 1 and k30 * k10 < 0:
        wrap += f" 다만 30년물은 {_bp(k30)}로 초장기 구간은 {'강세' if k30 < 0 else '약세'}."
    lv = ", ".join(f"{t} {L[1]:.3f}%({_bp(c)})" for t, (L, c, _) in T.items() if L)
    head = f"국고채 {tone}, 커브 {shape}" + (f" · 3년 {k3L[1]:.3f}%({_bp(k3)})" if k3L else "")
    summ = wrap + (f" 3년물 {k3L[1]:.3f}%, 10년물 {k10L[1]:.3f}% 기록." if k3L and k10L else "") + \
           (f" 3/10년 스프레드 {sp310:.1f}bp({_bp(d310)})로 {shape}." if sp310 is not None and shape else "")
    if stale: summ += f" ※ {', '.join(stale)}는 마지막 자료가 국고채 기준일({_md(kd)})보다 이전 날짜라 원인 분석에서 제외."
    def sec(sector, view, headline, summary, points, bond=None, watch=None, action=None):
        return {"sector": sector, "view": view, "headline": headline, "summary": summary, "points": [p for p in points if p],
                "bond": bond, "watch": watch or [], "action": action}
    secs = []
    # 1) 금리
    if k3L:
        irs = next((r for r in (G.get("irs") or []) if r["t"] == "3년"), None)
        bei = S.get("BEI 10년")
        r310 = _rank([[d, round((a - b) * 100, 1)] for (d, a), (_, b) in zip(S["국고채 10년"][-260:], S["국고채 3년"][-260:])]) if S.get("국고채 10년") else ""
        pts = [f"금리: {lv}",
               f"주간 누적: 3년 {_bp(k3w)}, 10년 {_bp(k10w)}",
               f"커브: 3/10년 {sp310:.1f}bp({_bp(d310)})" + (f", {r310}" if r310 else "") + (f" · 10/30년 {sp1030:.1f}bp({_bp(d1030)})" if sp1030 is not None else ""),
               f"단기: CD 91일 {cdL[1]:.2f}%({_bp(cd)}), 기준금리({baseL:.2f}%) 대비 {(cdL[1]-baseL)*100:+.0f}bp" if cdL and baseL is not None else None,
               f"IRS 3년(모델) {irs['irs']:.3f}%, 스와프 스프레드 {irs['ss']:+.1f}bp" if irs and irs.get("ss") is not None else None,
               f"BEI 10년 {bei[-1][1]*100:.0f}bp" if bei else None]
        rk = _rank(S.get("국고채 3년"))
        bond = (f"3년물 {rk} 레벨. " if rk else "") + \
               ("단기물 중심 상승은 추가 인상 기대 반영 과정. 기준금리 대비 스프레드 확대 구간에서는 단기 캐리 매력 부각." if (k3 or 0) > 2 and (k3 or 0) > (k10 or 0) else
                "장기물 중심 약세는 기간 프리미엄 확대 신호. 듀레이션 확대는 레벨 확인 후 분할 접근이 유효." if (k10 or 0) > 2 else
                "장기물 강세 지속 시 커브 플래트닝 압력 확대. 초장기 구간 수요 여부가 관건." if (k10 or 0) < -2 else
                "방향성보다는 캐리·롤다운 중심의 대응이 유효한 구간.")
        secs.append(sec("채권·금리", tone, f"국고채 {tone} 마감, 커브 {shape}", wrap, pts, bond=bond,
                        watch=[f"{_md(c['date'])} {c['name']}" for c in cal[:3]]))
    # 2) 크레딧
    if aaL:
        v = "약세" if (aa or 0) >= 1 else "강세" if (aa or 0) <= -1 else "보합"
        word = "확대" if (aa or 0) >= 1 else "축소" if (aa or 0) <= -1 else "보합"
        rk = _rank(spread_series(S))
        bond = ("스프레드 레벨 부담 누적. 캐리 대비 추가 축소 여지 제한적이라 우량물 중심의 선별 접근 필요." if rk.endswith("최저") else
                "스프레드 확대 구간. 단기간 확대 폭이 커지면 크레딧 비중 조절과 유동성 점검 필요." if rk.endswith("최고") or (aa or 0) >= 3 else
                "크레딧 스프레드 안정. 국고 대비 캐리 확보 목적의 우량물 편입 유효.")
        if mon == 12: bond += " 연말 북클로징으로 발행·수요 모두 위축되는 구간이며 연초 효과(1월 기관 자금 집행) 기대는 유효."
        secs.append(sec("크레딧", v, f"AA- 3년 스프레드 {aaL[1]:.0f}bp, {word}" + (f"({rk})" if rk else ""),
                        f"회사채 스프레드 {word}. AA- 3년 {aaL[1]:.1f}bp({_bp(aa)})" + (f", BBB- 3년 {bbL[1]:.1f}bp({_bp(bb)})" if bbL else "") + " 기록.",
                        [f"AA- 3년 {aaL[1]:.1f}bp({_bp(aa)})" + (f", {rk}" if rk else ""), f"BBB- 3년 {bbL[1]:.1f}bp({_bp(bb)})" if bbL else None,
                         f"우량-비우량 격차 {bbL[1]-aaL[1]:.0f}bp" if bbL else None], bond=bond))
    # 3) 해외
    if u10L:
        v = "약세" if (u10 or 0) >= 2 else "강세" if (u10 or 0) <= -2 else "보합"
        ucurve = round((u10L[1] - u2L[1]) * 100) if u2L else None
        secs.append(sec("해외·미국", v, f"美 국채 {v}, 10년 {u10L[1]:.2f}%({_bp(u10)})",
                        f"美 국채 금리 {('하락' if (u10 or 0) < 0 else '상승') if v != '보합' else '보합권'} 마감. 2년 {u2L[1]:.2f}%({_bp(u2)}), 10년 {u10L[1]:.2f}%({_bp(u10)})." if u2L else f"美 국채 10년 {u10L[1]:.2f}%.",
                        [f"2/10년 스프레드 {ucurve}bp" if ucurve is not None else None, f"주간 누적 10년 {_bp(u10w)}",
                         f"정책금리 상단 {ffL[1]:.2f}%" if ffL else None,
                         f"한미 10년 금리차 {(k10L[1]-u10L[1])*100:+.0f}bp" if k10L else None],
                        bond="美 금리 방향은 익일 국고채 장기물에 높은 상관으로 전이. 한미 금리차와 환헤지 비용 동반 점검 필요."))
    # 4) 주식
    if ksL:
        v = "강세" if (ks or 0) >= 0.5 else "약세" if (ks or 0) <= -0.5 else "보합"
        secs.append(sec("주식", v, f"코스피 {ksL[1]:,.2f}pt({_pc(ks)})",
                        f"코스피 {_pc(ks)} {'상승' if (ks or 0) > 0 else '하락'} 마감, 주간 {_pc(ksw)}." + (f" S&P500 {_pc(sp)}." if spL else ""),
                        [f"코스피 {ksL[1]:,.2f}pt({_pc(ks)}, {_md(ksL[0])})" + (f", {_rank(S.get('코스피'))}" if _rank(S.get('코스피')) else ""),
                         f"S&P500 {spL[1]:,.2f}pt({_pc(sp)}, {_md(spL[0])})" if spL else None],
                        bond=("위험회피 심리 확산 시 국고채 안전자산 수요 유입, 크레딧은 유동성 프리미엄 확대 유의." if (ks or 0) <= -1.5 else
                              "위험선호 회복 시 장기물 강세 제한, 크레딧 우호적." if (ks or 0) >= 1.5 else None)))
    # 5) 외환
    if fxL:
        won = fxL[1] - fxP[1] if fxP else None
        v = "원화 약세" if (fx or 0) >= 0.2 else "원화 강세" if (fx or 0) <= -0.2 else "보합"
        secs.append(sec("외환", v, f"원/달러 {fxL[1]:,.1f}원({won:+.1f}원)" if won is not None else f"원/달러 {fxL[1]:,.1f}원",
                        f"원/달러 환율 {fxL[1]:,.1f}원 마감({_pc(fx)})." + (f" 달러인덱스 {_pc(dx)}." if dxL else ""),
                        [f"원/달러 {fxL[1]:,.1f}원" + (f", {_rank(S.get('원/달러 환율'))}" if _rank(S.get('원/달러 환율')) else ""),
                         f"달러인덱스 {dxL[1]:.2f}({_pc(dx)})" if dxL else None],
                        bond="원화 약세 심화 시 외국인 국채선물 매도 가능성 점검 필요." if (fx or 0) >= 0.5 else None))
    # 6) 원자재
    if oilL:
        v = "상승" if (oil or 0) >= 1 else "하락" if (oil or 0) <= -1 else "보합"
        secs.append(sec("원자재", v, f"WTI ${oilL[1]:.2f}({_pc(oil)})",
                        f"WTI 배럴당 ${oilL[1]:.2f}({_pc(oil)})" + (f", 금 ${auL[1]:,.1f}({_pc(au)})" if auL else "") + " 기록.",
                        [f"WTI ${oilL[1]:.2f}({_pc(oil)})", f"금 ${auL[1]:,.1f}({_pc(au)})" if auL else None],
                        bond="유가 급등은 BEI 상승 및 장기물 약세 요인." if (oil or 0) >= 3 else None))
    # 7) 전략(포지셔닝 뷰 연동)
    if G.get("axes"):
        top = sorted([a for a in G["axes"] if a["step"] != 0], key=lambda a: -abs(a["score"]))[:4]
        why = lambda a: (a["why"][0]["t"] if a.get("why") else "")
        best = next((r for r in G.get("carry", []) if r["t"] == G.get("best_tot")), None)
        secs.append(sec("전략", "모델 뷰", "포지셔닝: " + (G.get("house") or "전 축 중립"),
                        f"리스크 버짓 {G.get('rb', 100)}%" + (f"(감액 요인: {', '.join(G.get('rbwhy') or [])})" if G.get("rbwhy") else "") + ". 모델 기준 주요 포지션은 아래와 같음.",
                        [f"{a['name']}: {a['label']} (확신도 {a['conv']}) — {why(a)}" for a in top],
                        action=(f"캐리·롤다운 기준 2년 이상 구간 중 {best['t']}이 3개월 {best['tot']:.1f}bp로 가장 높음." if best else None),
                        watch=[t for a in top[:2] for t in a.get("trig", [])[1:2]]))
    nxt = [c for c in cal if (c.get("imp") or 0) >= 3][:3] or cal[:3]
    key = [(f"국고 3년 {k3L[1]:.3f}%({_bp(k3)}), 10년 {k10L[1]:.3f}%({_bp(k10)}): {rng + ' ' if rng else ''}{tone}" if k3L and k10L else wrap),
           (f"커브 {shape}: 3/10년 {sp310:.1f}bp({_bp(d310)})" if sp310 is not None else "") + (f" · 크레딧 AA- {aaL[1]:.0f}bp({_bp(aa)})" if aaL else ""),
           ("모델 포지셔닝: " + G["house"]) if G.get("house") else None,
           ("주요 일정: " + ", ".join(f"{_md(c['date'])} {c['name']}" for c in nxt)) if nxt else None]
    # 발표 리뷰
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
        react = ", ".join(x for x in [f"美 2년 {_bp(r2)}" if r2 is not None else "", f"美 10년 {_bp(r10)}" if r10 is not None else "",
                                       f"익일 국고 3년 {_bp(kr)}" if kr is not None else ""] if x) or "반응 데이터 대기"
        m = r2 if r2 is not None else kr
        imp = ("금리 급등. 시장은 매파적으로 해석." if (m or 0) >= 5 else "금리 급락. 시장은 비둘기파적으로 해석." if (m or 0) <= -5 else "금리 반응 제한적. 컨센서스 부합으로 해석.")
        res = ""
        if "금통위" in c["name"] and base:
            b0, b1 = val_on(base, add_days(c["date"], -1)), val_on(base, c["date"])
            if b0 and b1: res = (f"기준금리 {b0[1]:.2f}%→{b1[1]:.2f}% {'인상' if b1[1] > b0[1] else '인하'}" if b1[1] != b0[1] else f"기준금리 {b1[1]:.2f}% 동결")
        if "FOMC" in c["name"] and S.get("미국 정책금리 상단"):
            fa = S["미국 정책금리 상단"]; f0, f1 = val_on(fa, c["date"]), val_on(fa, add_days(c["date"], 1))
            if f0 and f1: res = (f"정책금리 상단 {f0[1]:.2f}%→{f1[1]:.2f}%" if f1[1] != f0[1] else f"정책금리 상단 {f1[1]:.2f}% 동결")
        rel.append({"date": c["date"], "name": c["name"], "result": res, "reaction": react, "implication": imp})
    # 자동 사건 감지(기존과 동일)
    br_change = None
    if base:
        for i in range(len(base) - 1, 0, -1):
            if base[i][1] != base[i-1][1]:
                if base[i][0] >= add_days(base[-1][0], -3): br_change = (base[i][0], base[i-1][1], base[i][1])
                break
    newev = []
    if br_change: newev.append({"id": "auto_kr_br_" + br_change[0].replace("-", ""), "date": br_change[0], "name": "한은 기준금리 %.2f%%→%.2f%%" % (br_change[1], br_change[2]), "cat": "KR정책",
                                "desc": "한국은행이 기준금리를 %.2f%%에서 %.2f%%로 조정했습니다." % (br_change[1], br_change[2])})
    if ff is not None and abs(ff) >= 10: newev.append({"id": "auto_us_ff_" + ffL[0].replace("-", ""), "date": ffL[0], "name": f"연준 정책금리 상단 {ffL[1]:.2f}%", "cat": "US정책", "desc": f"미국 정책금리 상단이 {_bp(ff, 0)} 바뀌어 {ffL[1]:.2f}%가 됐습니다."})
    if k3 is not None and abs(k3) >= 10: newev.append({"id": "auto_ktb_" + k3L[0].replace("-", ""), "date": k3L[0], "name": f"국고 3년 하루 {_bp(k3)} 급변", "cat": "지표", "desc": f"국고 3년 금리가 하루 {_bp(k3)} 움직여 {k3L[1]:.3f}%가 됐습니다."})
    if ks is not None and abs(ks) >= 3: newev.append({"id": "auto_kospi_" + ksL[0].replace("-", ""), "date": ksL[0], "name": f"코스피 {_pc(ks)} {'급등' if ks > 0 else '급락'}", "cat": "주식 급락" if ks < 0 else "지표", "desc": f"코스피가 하루 {_pc(ks)} 움직여 {ksL[1]:,.2f}가 됐습니다."})
    if sp is not None and abs(sp) >= 3: newev.append({"id": "auto_spx_" + spL[0].replace("-", ""), "date": spL[0], "name": f"S&P500 {_pc(sp)} {'급등' if sp > 0 else '급락'}", "cat": "주식 급락" if sp < 0 else "지표", "desc": f"S&P500이 하루 {_pc(sp)} 움직였습니다."})
    if fx is not None and abs(fx) >= 1.5: newev.append({"id": "auto_fx_" + fxL[0].replace("-", ""), "date": fxL[0], "name": f"원/달러 하루 {_pc(fx)}", "cat": "지표", "desc": f"원/달러 환율이 하루 {_pc(fx)} 움직여 {fxL[1]:,.1f}원이 됐습니다."})
    news = [n["title"] for n in D.get("news", [])[:3] if n.get("title")]
    return {"headline": head, "summary": summ, "key": [k for k in key if k], "sections": secs, "releases": rel, "new_events": newev,
            "what": (secs[0]["points"] if secs else []) + [f"연준 보도자료: {t}" for t in news[:2]],
            "why": [], "analogs": [], "scenarios": [], "holders": [],
            "watch": [f"{_md(c['date'])} {c['name']}" for c in cal[:6]],
            "sources": [{"title": "한국은행 경제통계시스템(ECOS)", "url": "https://ecos.bok.or.kr"}, {"title": "FRED(세인트루이스 연준)", "url": "https://fred.stlouisfed.org"},
                        {"title": "공공데이터포털 금융위원회 채권시세", "url": "https://www.data.go.kr"}],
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
            try:
                pr = fetch_press(); th = press_themes(pr)
                c["press"] = pr[:8]; c["press_themes"] = th; c["press_view"] = press_view(pr, th)
                if c.get("press_view") and c.get("key") is not None: c["key"].insert(1, "보도 해석: " + c["press_view"])
                if th and c.get("mode") == "data":
                    c["summary"] = c.get("summary", "") + f" 언론 보도에서는 {'·'.join(t['theme'] for t in th[:2])}이 재료로 지목됨({th[0]['ex']['source']} 등)."
                for sct in c.get("sections") or []:
                    if sct.get("sector") == "채권·금리" and th:
                        sct["points"].append("보도 언급 재료: " + ", ".join(f"{t['theme']}({t['n']}건)" for t in th[:4]))
                print(f"   (보도) {len(pr)}건 수집, 재료: {', '.join(t['theme'] for t in th[:3]) or '없음'}")
            except Exception as e:
                print("   (보도) 건너뜀:", e)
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
