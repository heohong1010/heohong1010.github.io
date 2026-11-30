# -*- coding: utf-8 -*-
"""채권 포지셔닝 뷰.
bond_data.json 의 금리·스프레드·환율·주가 데이터로
1) 시장 국면과 시장이 반영한 정책금리 경로를 판정하고
2) 운용 의사결정 축(듀레이션·커브·크레딧·단기물·해외·물가)별로 확대/중립/축소 뷰와 확신도를 내고
3) 만기별 캐리·롤다운과 손익분기, 리스크 버짓, 액티브 포지션 시나리오 손익, 규칙 백테스트를 붙여
bond_data.json 의 "strategy" 항목에 저장합니다. 유료 API 없이 데이터만으로 계산합니다.
"""
import json, math, datetime as dt, statistics as st
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "bond_data.json"
HIST = HERE / "strategy_history.json"
KST = dt.timezone(dt.timedelta(hours=9))
FWD = 20          # 성과 측정 기간(영업일, 약 1개월)

try:
    from comment import POLICY_CAL
except Exception:
    POLICY_CAL = []

# ---------------- 데이터 정렬 ----------------
def ffill(series, dates):
    out, j, last = [], 0, None
    for d in dates:
        while j < len(series) and series[j][0] <= d:
            last = series[j][1]; j += 1
        out.append(last)
    return out

def load(D):
    S = D["series"]
    dates = [d for d, _ in S["국고채 3년"]]
    g = lambda k: ffill(S[k], dates) if k in S else [None] * len(dates)
    A = {k: g(n) for k, n in {
        "K1": "국고채 1년", "K3": "국고채 3년", "K5": "국고채 5년", "K10": "국고채 10년",
        "K20": "국고채 20년", "K30": "국고채 30년", "CALL": "콜금리(1일)", "CD": "CD(91일)",
        "M2": "통안채(2년)", "M1": "통안채(1년)", "M91": "통안채(91일)", "AA": "회사채 3년 AA-", "BBB": "회사채 3년 BBB-", "BASE": "한국 기준금리",
        "U2": "미국채 2년", "U10": "미국채 10년", "U30": "미국채 30년", "FF": "미국 정책금리 상단",
        "IG": "미국 투자등급 회사채 스프레드", "HY": "미국 하이일드 스프레드", "FX": "원/달러 환율",
        "KOSPI": "코스피", "CP": "CP(91일)", "U3M": "미국채 3개월", "BEI": "BEI 10년", "SPX": "S&P500", "DXY": "달러인덱스", "GOLD": "금", "WTI": "WTI 유가"}.items()}
    k2 = ffill(S["국고채 2년"], dates) if "국고채 2년" in S else [None] * len(dates)
    A["K2"] = [a if a is not None else b for a, b in zip(k2, A["M2"])]
    return dates, A

# ---------------- 신호 계산 ----------------
def ch(a, i, n, mult=100):
    if i - n < 0 or a[i] is None or a[i - n] is None: return None
    return (a[i] - a[i - n]) * mult

def pct(a, i, n):
    if i - n < 0 or a[i] is None or not a[i - n]: return None
    return (a[i] / a[i - n] - 1) * 100

def zs(vals, i, win=750, minn=200):
    lo = max(0, i - win)
    xs = [v for v in vals[lo:i + 1] if v is not None]
    if len(xs) < minn or vals[i] is None: return None
    m = st.fmean(xs); sd = st.pstdev(xs)
    return (vals[i] - m) / sd if sd > 1e-9 else 0.0

def diff(a, b, mult=100):
    return [(x - y) * mult if x is not None and y is not None else None for x, y in zip(a, b)]

def build_signals(dates, A):
    n = len(dates)
    C310 = diff(A["K10"], A["K3"]); C1030 = diff(A["K30"], A["K10"])
    FLY = [(2 * a - b - c) * 100 if None not in (a, b, c) else None for a, b, c in zip(A["K5"], A["K3"], A["K10"])]
    K3B = diff(A["K3"], A["BASE"]); M1B = diff(A["M1"], A["BASE"])
    # 환헤지 비용: 커버드 금리평가(CIP) 근사 = 미국 3개월 − 원화 3개월(CD), 없으면 정책금리차
    HC = [(u - c) if None not in (u, c) else ((f - b) if None not in (f, b) else None)
          for u, c, f, b in zip(A["U3M"], A["CD"], A["FF"], A["BASE"])]
    A["HC"] = HC
    CPCD = diff(A["CP"], A["CD"])
    BEI = [x * 100 if x is not None else None for x in A["BEI"]]
    CR = diff(A["AA"], A["K3"]); BB = diff(A["BBB"], A["K3"])
    KRUS = diff(A["K10"], A["U10"]); UC = diff(A["U10"], A["U2"])
    dK10 = [None] + [(A["K10"][i] - A["K10"][i - 1]) * 100 if A["K10"][i] is not None and A["K10"][i - 1] is not None else None for i in range(1, n)]
    vol = [None] * n; volr = [None] * n
    for i in range(20, n):
        w = [abs(x) for x in dK10[i - 19:i + 1] if x is not None]
        if len(w) > 10: vol[i] = st.fmean(w)
    for i in range(270, n):
        hist = [v for v in vol[i - 250:i] if v is not None]
        if vol[i] is not None and hist: volr[i] = vol[i] / (st.median(hist) or 1)
    CRch = [ch(CR, i, 20, 1) for i in range(n)]
    sig = []
    for i in range(n):
        base6 = ch(A["BASE"], i, 125)
        # 최근 기준금리 변경 방향과 경과일
        last_move, since = 0, None
        for j in range(i, max(0, i - 500), -1):
            if A["BASE"][j] is not None and A["BASE"][j - 1] is not None and A["BASE"][j] != A["BASE"][j - 1]:
                last_move = 1 if A["BASE"][j] > A["BASE"][j - 1] else -1; since = i - j; break
        kos = A["KOSPI"]; dd = None
        if kos[i] is not None:
            w = [x for x in kos[max(0, i - 60):i + 1] if x is not None]
            dd = (kos[i] / max(w) - 1) * 100 if w else None
        crs = [x for x in CRch[max(0, i - 750):i] if x is not None]
        cr_ch_z = (CRch[i] / st.pstdev(crs)) if CRch[i] is not None and len(crs) > 100 and st.pstdev(crs) > 0 else None
        sig.append({
            "base": A["BASE"][i], "base6": base6, "last_move": last_move, "since": since,
            "y3c20": ch(A["K3"], i, 20), "y10c20": ch(A["K10"], i, 20), "y30c20": ch(A["K30"], i, 20), "y3c60": ch(A["K3"], i, 60),
            "c310": C310[i], "c310z": zs(C310, i), "c310c20": ch(C310, i, 20, 1),
            "c1030": C1030[i], "c1030z": zs(C1030, i), "c1030c20": ch(C1030, i, 20, 1),
            "fly": FLY[i], "flyz": zs(FLY, i),
            "k3b": K3B[i], "k3bz": zs(K3B, i), "m1b": M1B[i],
            "cr": CR[i], "crz": zs(CR, i), "crc20": CRch[i], "crcz": cr_ch_z,
            "bb": BB[i], "bbz": zs(BB, i), "bbc20": ch(BB, i, 20, 1),
            "cdb": (A["CD"][i] - A["BASE"][i]) * 100 if A["CD"][i] is not None and A["BASE"][i] is not None else None,
            "callb": (A["CALL"][i] - A["BASE"][i]) * 100 if A["CALL"][i] is not None and A["BASE"][i] is not None else None,
            "carry3": (A["K3"][i] - A["CALL"][i]) * 100 if A["K3"][i] is not None and A["CALL"][i] is not None else None,
            "roll3": (A["K3"][i] - A["K2"][i]) * 100 if A["K3"][i] is not None and A["K2"][i] is not None else None,
            "krus": KRUS[i], "krusz": zs(KRUS, i), "krusc20": ch(KRUS, i, 20, 1),
            "u10c20": ch(A["U10"], i, 20), "u2c20": ch(A["U2"], i, 20), "ucc20": ch(UC, i, 20, 1),
            "hedged": (A["U10"][i] - HC[i] - A["K10"][i]) * 100 if None not in (A["U10"][i], HC[i], A["K10"][i]) else None, "hc": HC[i] * 100 if HC[i] is not None else None,
            "cpcd": CPCD[i], "cpcdz": zs(CPCD, i), "bei": BEI[i], "beiz": zs(BEI, i, 750, 150), "beic20": ch(BEI, i, 20, 1),
            "fxc20": pct(A["FX"], i, 20), "fxz": zs(A["FX"], i, 250, 120),
            "kosc20": pct(kos, i, 20), "kosdd": dd, "spxc20": pct(A["SPX"], i, 20),
            "hy": A["HY"][i], "hyc20": ch(A["HY"], i, 20),
            "wtic60": pct(A["WTI"], i, 60), "goldc60": pct(A["GOLD"], i, 60), "dxyc20": pct(A["DXY"], i, 20),
            "vol": vol[i], "volr": volr[i],
        })
    return sig, {"BEI": BEI, "CPCD": CPCD, "K3B": K3B, "C310": C310, "C1030": C1030, "FLY": FLY, "CR": CR, "BB": BB, "KRUS": KRUS, "dK10": dK10, "vol": vol}

# ---------------- 도우미 ----------------
def cl(x, lo=-1.0, hi=1.0): return max(lo, min(hi, x))
def v(s, k, d=0.0):
    x = s.get(k); return d if x is None else x
def fb(x, n=0): return f"{x:+.{n}f}"

class R:
    """규칙 점수: + 는 축의 오른쪽(확대·스티프너 등), - 는 왼쪽."""
    def __init__(self): self.pts = 0.0; self.why = []
    def add(self, p, text=None):
        if abs(p) < 0.5: return
        self.pts += p
        if text: self.why.append((p, text))
    def note(self, text): self.why.append((0, text))
    def out(self): return max(-50, min(50, self.pts)), self.why

# ---------------- 축별 규칙 ----------------
def a_dur(s, c):
    r = R()
    if v(s, "base6") < 0: r.add(10, "기준금리 인하 사이클 진행 중")
    elif v(s, "base6") > 0: r.add(-8, f"기준금리 6개월 {fb(v(s,'base6'))}bp 인상: 긴축 사이클")
    r.add(cl(v(s, "k3bz") / 2) * 10, f"국고 3년 − 기준금리 {v(s,'k3b'):.0f}bp(과거 3년 대비 {v(s,'k3bz'):+.1f}σ): " +
          ("추가 인상을 이미 많이 반영, 금리 상단 제한" if v(s, "k3bz") > 0 else "인하 기대를 이미 많이 반영, 추가 하락 여지 제한"))
    r.add(cl(-v(s, "y10c20") / 25) * 8, f"국고 10년 1개월 {fb(v(s,'y10c20'),1)}bp: " + ("하락 추세" if v(s, "y10c20") < 0 else "상승 추세"))
    r.add(cl(-v(s, "u10c20") / 30) * 6, f"미국 10년 1개월 {fb(v(s,'u10c20'),1)}bp: 글로벌 금리 동조화")
    if v(s, "kosdd") < -8: r.add(8, f"코스피 고점 대비 {v(s,'kosdd'):.1f}%: 안전자산 선호")
    if v(s, "hyc20") > 50: r.add(5, "미국 하이일드 스프레드 급등: 위험회피")
    if v(s, "wtic60") > 20: r.add(-6, f"WTI 3개월 {v(s,'wtic60'):+.0f}%: 물가 상방 위험")
    elif v(s, "wtic60") < -20: r.add(4, f"WTI 3개월 {v(s,'wtic60'):+.0f}%: 물가 하방 압력")
    be = c.get("be10")
    if be is not None: r.add(cl(be / 10) * 4, f"국고 10년 캐리·롤다운 손익분기 {be:.1f}bp(3개월)")
    return r.out()

def a_curve(s, c):
    r = R()
    if v(s, "base6") < 0 or (v(s, "last_move") < 0 and v(s, "since", 999) < 130): r.add(10, "인하 국면: 단기금리가 먼저 내려가는 불 스티프닝 경향")
    if v(s, "last_move") > 0 and v(s, "since", 999) < 130: r.add(-8, "인상 국면: 단기금리가 먼저 오르는 베어 플래트닝 경향")
    r.add(cl(-v(s, "c310z") / 2) * 10, f"3-10년 금리차 {v(s,'c310'):.0f}bp({v(s,'c310z'):+.1f}σ): " + ("과거 대비 평평, 되돌림 여지" if v(s, "c310z") < 0 else "과거 대비 가파름, 축소 여지"))
    r.add(cl(v(s, "c310c20") / 15) * 6, f"최근 1개월 3-10년 금리차 {fb(v(s,'c310c20'),1)}bp")
    r.add(cl(v(s, "ucc20") / 20) * 4, f"미국 2-10년 1개월 {fb(v(s,'ucc20'),1)}bp")
    return r.out()

def a_ultra(s, c):
    r = R()
    r.add(cl(v(s, "c1030z") / 2) * 12, f"10-30년 금리차 {v(s,'c1030'):.0f}bp({v(s,'c1030z'):+.1f}σ): " + ("30년이 상대적으로 쌈" if v(s, "c1030z") > 0 else "30년이 상대적으로 비쌈"))
    r.add(cl(-v(s, "c1030c20") / 10) * 6, f"최근 1개월 10-30년 금리차 {fb(v(s,'c1030c20'),1)}bp")
    if c["month"] in (11, 12): r.add(4, "연말: 보험사·연기금 ALM 장기물 매수 집중 시기")
    r.note("초장기물은 보험사 K-ICS 듀레이션 매칭 수요가 구조적으로 받쳐 줌")
    return r.out()

def a_fly(s, c):
    r = R()
    r.add(cl(v(s, "flyz") / 2) * 12, f"3-5-10 버터플라이 {v(s,'fly'):.0f}bp({v(s,'flyz'):+.1f}σ): " + ("5년이 양 끝 대비 쌈, 바벨 매도·5년 매수 유리" if v(s, "flyz") > 0 else "5년이 양 끝 대비 비쌈, 5년 매도·양 끝 매수 유리") if False else None)
    # 위 문장은 방향 표기를 위해 아래처럼 다시 씀(+ = 바벨)
    r.pts = 0; r.why = []
    r.add(cl(-v(s, "flyz") / 2) * 12, f"3-5-10 버터플라이 {v(s,'fly'):.0f}bp({v(s,'flyz'):+.1f}σ): " + ("5년이 양 끝보다 비쌈" if v(s, "flyz") < 0 else "5년이 양 끝보다 쌈"))
    if v(s, "volr", 1) > 1.3: r.add(6, "금리 변동성 확대: 볼록성이 큰 바벨이 유리")
    elif v(s, "volr", 1) < 0.85: r.add(-4, "변동성 낮음: 중간 만기 캐리(불릿)가 유리")
    return r.out()

def a_credit(s, c):
    r = R()
    r.add(cl(v(s, "crz") / 2) * 12, f"AA- 3년 스프레드 {v(s,'cr'):.0f}bp({v(s,'crz'):+.1f}σ): " + ("과거 대비 넓음, 보상 충분" if v(s, "crz") > 0 else "과거 대비 좁음, 보상 부족"))
    r.add(cl(-v(s, "crc20") / 10) * 8, f"최근 1개월 스프레드 {fb(v(s,'crc20'),1)}bp " + ("축소" if v(s, "crc20") < 0 else "확대"))
    r.add(cl(v(s, "kosc20") / 6) * 5, f"코스피 1개월 {v(s,'kosc20'):+.1f}%: " + ("위험선호" if v(s, "kosc20") > 0 else "위험회피"))
    if v(s, "hyc20") > 50: r.add(-8, "미국 하이일드 스프레드 급등: 신용위험 전이 우려")
    if v(s, "crcz") > 2: r.add(-10, "스프레드가 짧은 기간에 비정상적으로 확대")
    if c["month"] == 12: r.add(4, "연초 효과: 1월 기관 자금 집행으로 크레딧 스프레드가 축소되는 경향")
    be = c.get("be_cr")
    if be is not None: r.note(f"AA- 3년 스프레드 손익분기 확대폭 {be:.1f}bp(3개월 보유 기준)")
    return r.out()

def a_hy(s, c):
    r = R()
    r.add(cl(v(s, "bbz") / 2) * 10, f"BBB- 3년 스프레드 {v(s,'bb'):.0f}bp({v(s,'bbz'):+.1f}σ)")
    r.add(cl(-v(s, "bbc20") / 15) * 8, f"최근 1개월 BBB- 스프레드 {fb(v(s,'bbc20'),1)}bp")
    r.add(cl(v(s, "kosc20") / 5) * 6, f"코스피 1개월 {v(s,'kosc20'):+.1f}%")
    if v(s, "kosdd") < -8 or v(s, "hyc20") > 40: r.add(-15, "위험회피 국면: 저신용물 유동성 급감 위험")
    return r.out()

def a_mm(s, c):
    r = R()
    r.add(cl(v(s, "cdb") / 25) * 8, f"CD 91일 − 기준금리 {v(s,'cdb'):.0f}bp: 단기 가산금리 수준")
    if s.get("cpcd") is not None and s.get("cpcdz") is not None:
        r.add(cl(s["cpcdz"] / 2) * 8, f"CP 91일 − CD 91일 {s['cpcd']:.0f}bp({s['cpcdz']:+.1f}σ): " + ("단기 크레딧 보상 큼" if s["cpcdz"] > 0 else "단기 크레딧 보상 작음"))
    if v(s, "c310", 50) < 20: r.add(6, f"3-10년 금리차 {v(s,'c310'):.0f}bp로 평평: 기간 프리미엄 부족, 단기 운용 유리")
    if v(s, "last_move") > 0 and v(s, "since", 999) < 130: r.add(6, "인상 국면: 단기 재투자 금리 상승")
    if v(s, "base6") < 0: r.add(-8, "인하 국면: 재투자 위험")
    if c["month"] == 12: r.add(5, "연말 자금 수요로 CP·전단채 금리 상승: 매수 기회")
    if v(s, "callb") > 10: r.add(4, f"콜금리 − 기준금리 {v(s,'callb'):.0f}bp: 단기자금 타이트")
    return r.out()

def a_ust(s, c):
    r = R()
    r.add(cl(v(s, "hedged") / 50) * 12, f"환헤지 미국 10년 − 국고 10년 {v(s,'hedged'):.0f}bp (헤지비용 {v(s,'hc'):.0f}bp = 미국 3개월 − CD 91일, CIP 근사)")
    r.add(cl(-v(s, "u10c20") / 25) * 8, f"미국 10년 1개월 {fb(v(s,'u10c20'),1)}bp")
    r.add(cl(-v(s, "krusz") / 2) * 4, f"한미 10년 금리차 {v(s,'krus'):.0f}bp({v(s,'krusz'):+.1f}σ)")
    return r.out()

def a_fx(s, c):
    r = R()
    r.add(cl(v(s, "fxc20") / 3) * 6, f"원/달러 1개월 {v(s,'fxc20'):+.1f}%: " + ("원화 약세 추세" if v(s, "fxc20") > 0 else "원화 강세 추세"))
    r.add(cl(-v(s, "fxz") / 2.5) * 10, f"원/달러 1년 평균 대비 {v(s,'fxz'):+.1f}σ: " + ("고점권, 되돌림 위험" if v(s, "fxz") > 0 else "저점권, 달러 매수 여지"))
    if v(s, "kosdd") < -8 or v(s, "hyc20") > 40: r.add(7, "위험회피 국면: 달러가 포트폴리오 방어")
    r.add(cl(v(s, "dxyc20") / 2) * 4, f"달러인덱스 1개월 {v(s,'dxyc20'):+.1f}%")
    return r.out()

def a_linker(s, c):
    r = R()
    if s.get("beiz") is not None:
        r.add(cl(-s["beiz"] / 2) * 12, f"BEI 10년 {s['bei']:.0f}bp(과거 3년 대비 {s['beiz']:+.1f}σ): " + ("기대인플레이션이 낮게 반영돼 물가채가 쌈" if s["beiz"] < 0 else "기대인플레이션이 이미 높게 반영"))
        if s.get("beic20") is not None: r.add(cl(s["beic20"] / 15) * 5, f"BEI 1개월 {fb(s['beic20'],1)}bp 변화")
    r.add(cl(v(s, "wtic60") / 25) * 10, f"WTI 3개월 {v(s,'wtic60'):+.0f}%: 물가 기대 " + ("상승" if v(s, "wtic60") > 0 else "하락") + " 방향")
    r.add(cl(v(s, "goldc60") / 15) * 4, f"금 3개월 {v(s,'goldc60'):+.0f}%: 인플레이션 헤지 수요 " + ("증가" if v(s, "goldc60") > 0 else "둔화"))
    if v(s, "base6") < 0: r.add(-6, "인하 국면: 물가 둔화 반영")
    if s.get("beiz") is None: r.note("BEI 자료가 아직 부족(150일 미만): 유가·금으로 대리 판단, 확신도 상한 '낮음'")
    return r.out()

# ---------------- 손익 함수(+ 방향, 20영업일) ----------------
def pnl_funcs(A, X):
    K3, K10, K2, CALL, CD, FX, U10, U2, FF, BASE = (A[k] for k in ("K3", "K10", "K2", "CALL", "CD", "FX", "U10", "U2", "FF", "BASE"))
    def d(a, i): return None if i + FWD >= len(a) or a[i] is None or a[i + FWD] is None else a[i + FWD] - a[i]
    def dur(i):
        x = d(K10, i)
        return None if x is None or CALL[i] is None else -md_par(K10[i], 10) * x * 100 + (K10[i] - CALL[i]) * 100 * FWD / 250
    def cr(arr, base):
        def f(i):
            x = d(arr, i)
            if x is None or base[i] is None: return None
            return -md_par(base[i], 3) * x + arr[i] * FWD / 250
        return f
    def mm(i):
        x = d(K3, i)
        if x is None or None in (CD[i], CALL[i]): return None
        st_ = A["CP"][i] if A["CP"][i] is not None else CD[i]
        return (st_ - CALL[i]) * 100 * FWD / 250 - ((K3[i] - CALL[i]) * 100 * FWD / 250 - md_par(K3[i], 3) * x * 100)
    def ust(i):
        du, dk = d(U10, i), d(K10, i)
        hc = A["HC"][i]
        if None in (du, dk, hc): return None
        return (-md_par(U10[i], 10) * du * 100 + (U10[i] - hc) * 100 * FWD / 250) - (-md_par(K10[i], 10) * dk * 100 + K10[i] * 100 * FWD / 250)
    def fx(i):
        if i + FWD >= len(FX) or None in (FX[i], FX[i + FWD], U2[i], K2[i]): return None
        return math.log(FX[i + FWD] / FX[i]) * 10000 + (U2[i] - K2[i]) * 100 * FWD / 250
    return {"dur": dur, "curve": lambda i: d(X["C310"], i), "ultra": lambda i: (None if d(X["C1030"], i) is None else -d(X["C1030"], i)),
            "fly": lambda i: d(X["FLY"], i), "credit": cr(X["CR"], A["AA"]), "hy": cr(X["BB"], A["BBB"]), "mm": mm, "ust": ust, "fx": fx,
            "linker": lambda i: (None if d(X["BEI"], i) is None or K10[i] is None else md_par(K10[i], 10) * d(X["BEI"], i))}

AXES = [
 dict(id="dur", name="듀레이션", q="금리 방향: 포트폴리오 만기를 늘릴까 줄일까", neg="축소", pos="확대", rule=a_dur, unit="bp(원금 대비)",
      inst={"+": "국고 10년 지표물 매수, 3·10년 국채선물 매수, IRS 리시브", "-": "국채선물 3·10년 매도로 듀레이션 축소, IRS 페이, 단기물 교체"},
      trig="K10", tname="국고 10년", tunit="%"),
 dict(id="curve", name="커브 (3-10년)", q="단기와 장기 중 어느 쪽 금리가 더 움직일까", neg="플래트너", pos="스티프너", rule=a_curve, unit="bp(3-10년 금리차)",
      inst={"+": "3년 매수·10년 매도(DV01 중립), 국채선물 3년 매수·10년 매도", "-": "3년 매도·10년 매수(DV01 중립), 국채선물 3년 매도·10년 매수"},
      trig="C310", tname="3-10년 금리차", tunit="bp"),
 dict(id="ultra", name="초장기 (10-30년)", q="10년과 30년 중 어느 쪽을 더 담을까", neg="10년 선호", pos="30년 선호", rule=a_ultra, unit="bp(10-30년 금리차)",
      inst={"+": "10년 매도·30년 매수(DV01 중립), 30년 지표물·50년물 편입", "-": "30년 매도·10년 매수(DV01 중립)"},
      trig="C1030", tname="10-30년 금리차", tunit="bp"),
 dict(id="fly", name="커브 형태 (3-5-10)", q="같은 듀레이션을 중간 만기에 모을까, 양 끝으로 나눌까", neg="불릿", pos="바벨", rule=a_fly, unit="bp(버터플라이)",
      inst={"+": "5년 매도·3년+10년 매수(바벨)", "-": "5년 매수·3년+10년 매도(불릿)"},
      trig="FLY", tname="3-5-10 버터플라이", tunit="bp"),
 dict(id="credit", name="크레딧 (AA- 우량)", q="국고채 대비 우량 회사채·여전채 비중", neg="축소", pos="확대", rule=a_credit, unit="bp(국고 대비 초과수익)",
      inst={"+": "같은 만기 국고 → AA 이상 회사채·은행채·여전채 교체", "-": "회사채 → 국고·통안 교체, 만기 단축"},
      trig="CR", tname="AA- 3년 스프레드", tunit="bp"),
 dict(id="hy", name="저신용 (BBB-)", q="BBB급 회사채 편입 여부", neg="축소", pos="확대", rule=a_hy, unit="bp(국고 대비 초과수익)",
      inst={"+": "개별 신용분석 후 BBB급 소량 분산 편입", "-": "BBB급 정리, A 이상으로 상향"},
      trig="BB", tname="BBB- 3년 스프레드", tunit="bp"),
 dict(id="mm", name="단기물 (CP·전단채·CD)", q="1년 미만 단기 크레딧으로 캐리를 받을까", neg="축소", pos="확대", rule=a_mm, unit="bp(국고 3년 대비)",
      inst={"+": "A1 등급 CP·전단채, CD, RP 비중 확대", "-": "단기물 축소, 만기 연장"},
      trig="CDB", tname="CD 91일 − 기준금리", tunit="bp"),
 dict(id="ust", name="해외채 (미국채, 환헤지)", q="국고 대신 환헤지 미국채를 담을까", neg="축소", pos="확대", rule=a_ust, unit="bp(국고 10년 대비)",
      inst={"+": "미국 국채 10년 매수 + FX 스와프 롤오버 헤지", "-": "해외채 축소, 국고로 환원"},
      trig="KRUS", tname="한미 10년 금리차", tunit="bp"),
 dict(id="fx", name="환노출 (달러)", q="해외채 환헤지 비율을 낮출까 높일까", neg="헤지 확대", pos="노출 확대", rule=a_fx, unit="bp(원화 기준)",
      inst={"+": "헤지 비율 축소(달러 노출 확대)", "-": "헤지 비율 확대(원화 기준 고정)"},
      trig="FX", tname="원/달러", tunit="원"),
 dict(id="linker", name="물가연동국고채", q="일반 국고 대신 물가채를 담을까", neg="축소", pos="확대", rule=a_linker, unit="bp(원금 대비)",
      inst={"+": "국고 10년 → 물가채 10년 교체(BEI 매수)", "-": "물가채 → 국고 10년 교체"},
      trig="BEI", tname="BEI 10년", tunit="bp"),
]

def step_of(x): return 0 if abs(x) < 8 else (1 if x > 0 else -1) * (1 if abs(x) < 20 else 2)

# ---------------- 캐리·롤다운 ----------------
def md_par(y, T):
    if T <= 0.5: return T / (1 + y / 100 * T)
    h = y / 200
    if h <= 0: return T
    mac = (1 + h) / (y / 100) * (1 - (1 + h) ** (-2 * T))
    return mac / (1 + h)

def carry_table(A, i):
    pts = [(0.25, A["M91"][i]), (1, A["K1"][i]), (2, A["K2"][i]), (3, A["K3"][i]), (5, A["K5"][i]), (10, A["K10"][i]), (20, A["K20"][i]), (30, A["K30"][i])]
    pts = [(t, y) for t, y in pts if y is not None]
    def yi(t):
        for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
            if t0 <= t <= t1: return y0 + (y1 - y0) * (t - t0) / (t1 - t0)
        return pts[0][1] if t < pts[0][0] else pts[-1][1]
    call = A["CALL"][i]; rows = []
    for t, y in pts:
        if t < 1: continue
        md = md_par(y, t)
        carry = (y - call) * 100 * 0.25
        roll = (y - yi(t - 0.25)) * 100 * md
        tot = carry + roll
        rows.append({"t": f"국고 {t}년", "y": round(y, 3), "md": round(md, 2), "carry": round(carry, 1), "roll": round(roll, 1),
                     "tot": round(tot, 1), "be": round(tot / md, 1), "eff": round(tot / md, 2)})
    aa = A["AA"][i]
    if aa is not None:
        md = md_par(aa, 3); carry = (aa - call) * 100 * 0.25; roll = (yi(3) - yi(2.75)) * 100 * md
        rows.append({"t": "회사채 AA- 3년", "y": round(aa, 3), "md": round(md, 2), "carry": round(carry, 1), "roll": round(roll, 1),
                     "tot": round(carry + roll, 1), "be": round((carry + roll) / md, 1), "eff": round((carry + roll) / md, 2)})
    best = max([r for r in rows if r["t"].startswith("국고")], key=lambda r: r["be"])
    return rows, best, call


# ---------------- 모델 IRS (CD 91일 연동 원화 이자율스와프 이론값) ----------------
# 1) 통안·국고 금리로 무위험 커브를 만들고  2) 3개월 선도금리를 뽑은 뒤
# 3) 오늘의 CD − 통안 91일 차이(은행 신용 프리미엄)를 더해 '앞으로 예상되는 CD 금리 경로'를 만들고
# 4) 고정 다리 현재가치 = 변동 다리 현재가치가 되는 고정금리(스와프 금리)를 계산합니다.
IRS_T = [1, 2, 3, 5, 10]
def _curve(A, i):
    pts = [(0.25, A["M91"][i]), (1, A["M1"][i]), (2, A["M2"][i]), (3, A["K3"][i]), (5, A["K5"][i]), (10, A["K10"][i]), (20, A["K20"][i])]
    pts = [(t, y / 100) for t, y in pts if y is not None]
    if len(pts) < 5: return None
    def z(t):  # 연속복리 제로금리 근사(수익률 선형보간)
        if t <= pts[0][0]: return pts[0][1]
        for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
            if t <= t1: return y0 + (y1 - y0) * (t - t0) / (t1 - t0)
        return pts[-1][1]
    return z
def model_irs(A, i):
    z = _curve(A, i)
    if z is None or A["CD"][i] is None or A["M91"][i] is None: return None
    basis = (A["CD"][i] - A["M91"][i]) / 100
    out = {}
    for T in IRS_T:
        num = den = 0.0; prev = 0.0
        for k in range(1, int(T * 4) + 1):
            t = k / 4
            fwd = (z(t) * t - z(prev) * prev) / 0.25 if k > 1 else z(0.25)
            L = (math.exp(fwd * 0.25) - 1) / 0.25 + basis      # 그 분기의 예상 CD 금리
            D_ = math.exp(-(z(t) + basis) * t)                  # 할인(스와프 커브)
            num += D_ * 0.25 * L; den += D_ * 0.25; prev = t
        out[T] = num / den * 100
    out["basis"] = basis * 10000
    return out

# ---------------- 과거 유사 국면 ----------------
FEAT = [("base6", 25), ("y10c20", 20), ("c310z", 1), ("crz", 1), ("kosc20", 6), ("fxc20", 3), ("volr", 0.4), ("u10c20", 25), ("k3bz", 1)]
def fvec(s):
    out = []
    for k, sc in FEAT:
        x = s.get(k)
        if x is None: return None
        if k == "volr": x = x - 1
        out.append(x / sc)
    return out

def analogs(sig, i_now, k=15, gap=20):
    f0 = fvec(sig[i_now])
    if f0 is None: return []
    cand = []
    for i in range(270, i_now - FWD - 5):
        f = fvec(sig[i])
        if f is not None: cand.append((math.dist(f0, f), i))
    cand.sort(); picked = []
    for dd, i in cand:
        if all(abs(i - j) >= gap for _, j in picked): picked.append((dd, i))
        if len(picked) >= k: break
    return picked

# ---------------- 백테스트(규칙만, 20영업일 비중첩) ----------------
def backtest(dates, sig, P, ctx_fn):
    out = {}
    for ax in AXES:
        f = P.get(ax["id"])
        if not f: continue
        n = hit = calls = 0; tot = 0.0
        for i in range(300, len(dates) - FWD - 1, FWD):
            p = f(i)
            if p is None: continue
            n += 1
            sc, _ = ax["rule"](sig[i], ctx_fn(i))
            stp = step_of(sc)
            if stp == 0: continue
            calls += 1; sgn = 1 if stp > 0 else -1
            hit += 1 if p * sgn > 0 else 0; tot += p * sgn
        if calls:
            out[ax["id"]] = {"n": n, "calls": calls, "hit": round(hit / calls * 100), "avg": round(tot / calls, 1), "since": dates[300][:4]}
    return out

# ---------------- 국면·경보·이벤트 ----------------
def regime(s):
    if v(s, "base6") > 0 or (v(s, "last_move") > 0 and v(s, "since", 999) < 130): pol = "인상 국면"
    elif v(s, "base6") < 0 or (v(s, "last_move") < 0 and v(s, "since", 999) < 130): pol = "인하 국면"
    else: pol = "동결 국면"
    y3, y10 = v(s, "y3c20"), v(s, "y10c20")
    if abs(y3) < 5 and abs(y10) < 5: cv = "커브 횡보"
    elif y10 - y3 < 0: cv = "베어 플래트닝" if y3 > 0 else "불 플래트닝"
    else: cv = "베어 스티프닝" if y10 > 0 else "불 스티프닝"
    crd = "크레딧 확대" if v(s, "crc20") > 5 else ("크레딧 축소" if v(s, "crc20") < -5 else "크레딧 안정")
    risk = "위험회피" if v(s, "kosdd") < -8 or v(s, "hyc20") > 40 else ("위험선호" if v(s, "kosc20") > 3 else "중립")
    vol = "높음" if v(s, "volr", 1) > 1.4 else ("낮음" if v(s, "volr", 1) < 0.8 else "보통")
    moves = v(s, "m1b") / 25
    path = f"약 {abs(moves):.1f}회 " + ("인상" if moves > 0 else "인하") if abs(moves) >= 0.3 else "변화 없음"
    chips = [
        {"k": "정책금리", "v": pol, "d": f"기준금리 {v(s,'base'):.2f}% · 6개월 {fb(v(s,'base6'))}bp"},
        {"k": "시장 반영 경로(1년)", "v": path, "d": f"통안 1년 − 기준금리 {v(s,'m1b'):.0f}bp (기간 프리미엄 포함 근사)"},
        {"k": "커브 움직임(1개월)", "v": cv, "d": f"3년 {fb(y3,1)}bp · 10년 {fb(y10,1)}bp"},
        {"k": "3-10년 / 10-30년", "v": f"{v(s,'c310'):.0f}bp / {v(s,'c1030'):.0f}bp", "d": f"과거 3년 대비 {v(s,'c310z'):+.1f}σ / {v(s,'c1030z'):+.1f}σ"},
        {"k": "크레딧", "v": crd, "d": f"AA- {v(s,'cr'):.0f}bp ({fb(v(s,'crc20'),1)}) · BBB- {v(s,'bb'):.0f}bp"},
        {"k": "위험선호", "v": risk, "d": f"코스피 1개월 {v(s,'kosc20'):+.1f}% · 고점 대비 {v(s,'kosdd'):.1f}%"},
        {"k": "금리 변동성", "v": vol, "d": f"국고 10년 일평균 {v(s,'vol'):.1f}bp (1년 중앙값의 {v(s,'volr',1):.1f}배)"},
        {"k": "한미 10년 / 원달러", "v": f"{v(s,'krus'):.0f}bp / {v(s,'fxc20'):+.1f}%", "d": f"환헤지 비용 연 {v(s,'hc')/100:.2f}%(CIP 근사) · 원/달러 1년 평균 대비 {v(s,'fxz'):+.1f}σ"},
    ]
    return " · ".join([pol, cv, crd, risk]), chips

def warnings(s):
    W = []
    if v(s, "crcz") > 2 or v(s, "crc20") > 20: W.append(("크레딧 경보", f"AA- 스프레드가 1개월 새 {fb(v(s,'crc20'),1)}bp 확대. 신용물 익스포저와 유동성 점검."))
    if v(s, "kosdd") < -10: W.append(("주식 급락", f"코스피 고점 대비 {v(s,'kosdd'):.1f}%. 안전자산 수요로 국고 강세 가능, 크레딧·저신용은 유동성 주의."))
    if v(s, "fxz") > 2: W.append(("원화 급약세", f"원/달러 1년 평균 대비 +{v(s,'fxz'):.1f}σ. 외국인 국채선물 매도·현물 자금 이탈 점검."))
    if v(s, "c310") < 0: W.append(("커브 역전", f"국고 10년이 3년보다 {abs(v(s,'c310')):.0f}bp 낮음. 경기 둔화 기대 반영."))
    if v(s, "callb") > 15: W.append(("단기자금 경색", f"콜금리 − 기준금리 {v(s,'callb'):.0f}bp. RP·CP 차환 여건 점검."))
    if v(s, "volr", 1) > 1.8: W.append(("변동성 급등", "국고 10년 일변동이 평소의 1.8배 이상. 포지션 한도 축소."))
    if v(s, "hyc20") > 75: W.append(("미국 신용 경보", f"미국 하이일드 스프레드 1개월 {fb(v(s,'hyc20'))}bp."))
    return [{"t": a, "d": b} for a, b in W]

AFFECT = [("금통위", ["dur", "curve", "mm"], "국고 3년·IRS 직접 영향. 결과 확인 전 커브·듀레이션 신규 진입 자제"),
          ("FOMC", ["ust", "dur", "fx"], "미국채·한미 금리차·환율 경로로 국고 10년 동조. 발표 전 해외채 헤지 롤오버 점검"),
          ("CPI", ["dur", "linker"], "장기금리·BEI 변동. 물가채·듀레이션 뷰 재점검"),
          ("PCE", ["dur", "linker"], "미국 물가 경로 확인. 장기금리 변동"),
          ("고용", ["ust", "dur"], "미국 2년물 급변 가능. 한미 금리차 점검"),
          ("GDP", ["credit", "dur"], "경기 판단 변화. 크레딧 뷰 점검")]
def upcoming(D, today):
    cal = sorted([c for c in (D.get("calendar", []) + POLICY_CAL) if c.get("date", "") >= today], key=lambda c: c["date"])
    t0 = dt.date.fromisoformat(today); out = []
    for c in cal:
        dday = (dt.date.fromisoformat(c["date"]) - t0).days
        if dday > 31: break
        eff, axes = "", []
        for k, ax, e in AFFECT:
            if k in c["name"]: eff, axes = e, ax; break
        out.append({"date": c["date"], "name": c["name"], "dday": dday, "effect": eff, "axes": axes})
    return out

def risk_budget(s, ev, warns):
    b, why = 100, []
    pol = [e for e in ev if any(k in e["name"] for k in ("금통위", "FOMC"))]
    if pol and pol[0]["dday"] <= 3: b -= 30; why.append(f"{pol[0]['name'][:8]} D-{pol[0]['dday']}")
    elif pol and pol[0]["dday"] <= 7: b -= 15; why.append(f"{pol[0]['name'][:8]} D-{pol[0]['dday']}")
    cpi = next((e for e in ev if "CPI" in e["name"]), None)
    if cpi and cpi["dday"] <= 2: b -= 10; why.append(f"미국 CPI D-{cpi['dday']}")
    if v(s, "volr", 1) > 1.5: b -= 20; why.append("금리 변동성 확대")
    for w in warns: b -= 10; why.append(w["t"])
    return max(40, b), why

# ---------------- 실행 ----------------
def compute(D):
    dates, A = load(D)
    sig, X = build_signals(dates, A)
    P = pnl_funcs(A, X)
    i = len(dates) - 1; s = sig[i]
    today = dt.datetime.now(KST).date().isoformat()
    rows, best, call = carry_table(A, i)
    be10 = next((r["be"] for r in rows if r["t"] == "국고 10년"), None)
    be_cr = None
    if s.get("cr") is not None: be_cr = s["cr"] * 0.25 / md_par(A["AA"][i], 3)
    ctx = {"month": dt.date.fromisoformat(dates[i]).month, "be10": be10, "be_cr": be_cr}
    ctx_fn = lambda j: {"month": dt.date.fromisoformat(dates[j]).month, "be10": None, "be_cr": None}
    # 모델 IRS: 전 기간 계산(시계열·백테스트용)
    irs_hist = [model_irs(A, j) if j % 1 == 0 else None for j in range(len(dates))]
    def irs_ser(T): return [[dates[j], round(h[T], 3)] for j, h in enumerate(irs_hist) if h]
    for T in (3, 10):
        D["series"][f"IRS {T}년(모델)"] = irs_ser(T)
        D.setdefault("meta", {})[f"IRS {T}년(모델)"] = {"src": "계산: 통안·국고 커브 + CD 베이시스", "code": "model", "country": "KR"}
    irs_now = irs_hist[i]; irs_tbl = []
    if irs_now:
        kt = {1: A["K1"][i], 2: A["K2"][i], 3: A["K3"][i], 5: A["K5"][i], 10: A["K10"][i]}
        j3m = max(0, i - 63)
        for T in IRS_T:
            S_ = irs_now[T]; md = md_par(S_, T)
            lower = irs_now[IRS_T[IRS_T.index(T) - 1]] if T > 1 else None
            roll = ((S_ - (lower + (S_ - lower) * (T - 0.25 - IRS_T[IRS_T.index(T) - 1]) / (T - IRS_T[IRS_T.index(T) - 1]))) * 100 * md) if lower is not None else None
            past = irs_hist[j3m]
            irs_tbl.append({"t": f"{T}년", "irs": round(S_, 3), "ktb": round(kt[T], 3) if kt[T] is not None else None,
                            "ss": round((S_ - kt[T]) * 100, 1) if kt[T] is not None else None,
                            "carry": round((S_ - A["CD"][i]) * 100 * 0.25, 1), "roll": round(roll, 1) if roll is not None else None,
                            "dv01": round(md * 100, 0), "ch3m": round((S_ - past[T]) * 100, 1) if past else None})
    ana = analogs(sig, i)
    bt = backtest(dates, sig, P, ctx_fn)
    # 재검토 레벨용 1개월 변화 표준편차(최근 3년)
    trig_series = {"K10": [x * 100 if x is not None else None for x in A["K10"]], "C310": X["C310"], "C1030": X["C1030"], "FLY": X["FLY"],
                   "CR": X["CR"], "BB": X["BB"], "KRUS": X["KRUS"], "BEI": X["BEI"],
                   "CDB": [(a - b) * 100 if a is not None and b is not None else None for a, b in zip(A["CD"], A["BASE"])], "FX": A["FX"]}
    def sd20(arr):
        xs = [arr[j] - arr[j - FWD] for j in range(max(FWD, i - 750), i + 1) if arr[j] is not None and arr[j - FWD] is not None]
        return st.pstdev(xs) if len(xs) > 50 else None
    hist = json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else []
    prev = next((h for h in hist if h["date"] < dates[i] and "axes" in h), None)
    axes = []
    for ax in AXES:
        sc, why = ax["rule"](s, ctx)
        stats = None; f = P.get(ax["id"])
        if f and ana:
            res = [f(j) for _, j in ana]; res = [r for r in res if r is not None]
            if len(res) >= 5:
                stats = {"n": len(res), "win": round(sum(1 for r in res if r > 0) / len(res) * 100), "avg": round(st.fmean(res), 1), "med": round(st.median(res), 1)}
        final = sc + ((stats["win"] - 50) * 0.3 if stats else 0)
        final = max(-50, min(50, final)); stp = step_of(final)
        agree = stats and ((stp > 0 and stats["win"] >= 55) or (stp < 0 and stats["win"] <= 45))
        conv = "높음" if abs(final) >= 20 and agree else ("보통" if abs(final) >= 12 else "낮음")
        bt_ax = bt.get(ax["id"])
        if bt_ax and bt_ax["hit"] < 52 and conv != "낮음": conv = "보통" if conv == "높음" else "낮음"
        if ax["id"] == "linker" and s.get("beiz") is None: conv = "낮음"
        side = "+" if stp > 0 else "-"
        label = "중립" if stp == 0 else ("강한 " if abs(stp) == 2 else "") + (ax["pos"] if stp > 0 else ax["neg"])
        trig = []
        if ax["trig"]:
            arr = trig_series[ax["trig"]]; now = arr[i]; sd = sd20(arr)
            if now is not None and sd:
                u = ax["tunit"]
                f2 = (lambda x: f"{x/100:.2f}%") if u == "%" else ((lambda x: f"{x:,.0f}원") if u == "원" else (lambda x: f"{x+0.0:.0f}bp" if round(x) != 0 else "0bp"))
                lo, hi = now - sd, now + sd
                trig.append(f"{ax['tname']} 현재 {f2(now)} · 1개월 1σ 범위 {f2(lo)} ~ {f2(hi)}")
                if stp != 0:
                    bad_up = {"dur": True, "curve": False, "ultra": True, "fly": False, "credit": True, "hy": True, "mm": False, "ust": False, "fx": False, "linker": False}[ax["id"]]
                    bad = hi if (bad_up == (stp > 0)) else lo
                    trig.append(f"{f2(bad)} {'상회' if bad == hi else '하회'} 시 {label} 뷰 재검토(손절 기준)")
                else:
                    trig.append("1σ 범위를 벗어나면 그 방향으로 뷰 전환 검토")
        p = (prev or {}).get("axes", {}).get(ax["id"])
        axes.append({"id": ax["id"], "name": ax["name"], "q": ax["q"], "neg": ax["neg"], "pos": ax["pos"], "score": round(final, 1), "rule": round(sc, 1),
                     "step": stp, "label": label, "conv": conv,
                     "why": [{"s": (1 if pp > 0 else -1 if pp < 0 else 0), "t": t} for pp, t in sorted(why, key=lambda x: -abs(x[0]))][:5],
                     "inst": ax["inst"][side] if stp != 0 else "벤치마크 비중 유지. 아래 재검토 레벨에서 방향 결정",
                     "trig": trig, "stats": stats, "unit": ax["unit"], "bt": bt.get(ax["id"]),
                     "prev": p["step"] if p else None})
    r3 = next((x for x in irs_tbl if x["t"] == "3년"), None)
    for a_ in axes:
        if a_["id"] == "dur" and r3 and a_["step"] != 0:
            side = "리시브" if a_["step"] > 0 else "페이"
            c3 = r3["carry"] if a_["step"] > 0 else -r3["carry"]
            a_["inst"] += f". IRS 3년 {side}(모델 {r3['irs']:.2f}%) 3개월 캐리 {c3:+.1f}bp, 100억당 DV01 {r3['dv01']:.0f}만원/bp"
    warns = warnings(s); ev = upcoming(D, today); rb, rbwhy = risk_budget(s, ev, warns)
    # 액티브 포지션 예시와 시나리오 손익
    g = {a["id"]: a["step"] for a in axes}; k = rb / 100
    tilt = {"dur": 0.25 * g["dur"] * k, "curve": 0.25 * g["curve"] * k, "ultra": 0.15 * g["ultra"] * k, "credit": 5 * g["credit"] * k,
            "hy": 1.5 * g["hy"] * k, "ust": 4 * g["ust"] * k, "fx": 3 * g["fx"] * k}
    tilt_rows = [
        {"k": "듀레이션", "v": f"BM 대비 {tilt['dur']:+.2f}년", "d": f"100억당 DV01 {tilt['dur']*100:+.0f}만원/bp"},
        {"k": "커브 3-10년", "v": ("스티프너" if tilt["curve"] > 0 else "플래트너" if tilt["curve"] < 0 else "없음"), "d": f"DV01 중립, 각 다리 듀레이션 {abs(tilt['curve']):.2f}년 상당"},
        {"k": "초장기 10-30년", "v": ("30년 선호" if tilt["ultra"] > 0 else "10년 선호" if tilt["ultra"] < 0 else "없음"), "d": f"DV01 중립, {abs(tilt['ultra']):.2f}년 상당"},
        {"k": "크레딧 AA-", "v": f"{tilt['credit']:+.1f}%p", "d": "국고 대비 비중"},
        {"k": "저신용 BBB-", "v": f"{tilt['hy']:+.1f}%p", "d": "국고 대비 비중"},
        {"k": "해외채(환헤지)", "v": f"{tilt['ust']:+.1f}%p", "d": "국고 10년 대비 교체"},
        {"k": "환노출", "v": f"{tilt['fx']:+.1f}%p", "d": "헤지 비율 조정분"},
    ]
    sc_def = [("국내 금리 평행 +25bp", {"dur": -25}), ("국내 금리 평행 −25bp", {"dur": 25}),
              ("3-10년 스티프닝 +10bp", {"curve": 10, "dur": -5}), ("3-10년 플래트닝 −10bp", {"curve": -10, "dur": 5}),
              ("10-30년 플래트닝 −10bp", {"ultra": 10}), ("신용 경색 (AA- +20bp, BBB- +60bp)", {"credit": -20, "hy": -60}),
              ("미국 10년 +25bp (국고 불변)", {"ust": -25}), ("원/달러 +5%", {"fx": 5})]
    mdAA = md_par(A["AA"][i], 3); mdBB = md_par(A["BBB"][i], 3); mdU = md_par(A["U10"][i] or 4, 10)
    scen = []
    for name, sh in sc_def:
        parts = {"듀레이션": tilt["dur"] * sh.get("dur", 0), "커브": tilt["curve"] * sh.get("curve", 0), "초장기": tilt["ultra"] * sh.get("ultra", 0),
                 "크레딧": tilt["credit"] / 100 * mdAA * sh.get("credit", 0), "저신용": tilt["hy"] / 100 * mdBB * sh.get("hy", 0),
                 "해외채": tilt["ust"] / 100 * mdU * sh.get("ust", 0), "환노출": tilt["fx"] / 100 * 100 * sh.get("fx", 0)}
        tot = sum(parts.values()); top = max(parts.items(), key=lambda x: abs(x[1]))
        scen.append({"name": name, "tot": round(tot, 1), "top": top[0] if abs(top[1]) > 0.05 else "-"})
    label, chips = regime(s)
    nz = sorted([a for a in axes if a["step"] != 0], key=lambda a: -abs(a["score"]))
    SH = {"dur": "듀레이션", "curve": "3-10년 커브", "ultra": "초장기", "fly": "3-5-10", "credit": "우량 크레딧", "hy": "저신용",
          "mm": "단기물", "ust": "환헤지 미국채", "fx": "달러", "linker": "물가채"}
    house = " · ".join(f"{SH[a['id']]} {a['label']}" for a in nz[:6]) or "모든 축 중립"
    hist = [h for h in hist if h["date"] != dates[i]]
    hist.insert(0, {"date": dates[i], "axes": {a["id"]: {"step": a["step"], "score": a["score"]} for a in axes}})
    HIST.write_text(json.dumps(hist[:120], ensure_ascii=False, indent=1), encoding="utf-8")
    return {"v": 2, "asof": dates[i], "written": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "label": label, "chips": chips, "house": house,
            "rb": rb, "rbwhy": rbwhy, "warnings": warns, "events": ev, "axes": axes, "carry": rows, "best": best["t"], "best_tot": max([r for r in rows if r["t"].startswith("국고") and not r["t"].startswith("국고 1년")], key=lambda r: r["tot"])["t"], "call": call,
            "tilt": tilt_rows, "irs": irs_tbl, "irs_basis": round(irs_now["basis"], 1) if irs_now else None, "cd": A["CD"][i], "scen": scen, "analog_dates": [dates[j] for _, j in ana], "fwd": FWD}

def main():
    if not DATA.exists(): print("   (포지셔닝) bond_data.json 이 없습니다."); return
    D = json.loads(DATA.read_text(encoding="utf-8"))
    D["strategy"] = compute(D)
    DATA.write_text(json.dumps(D, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("   (포지셔닝) 하우스뷰:", D["strategy"]["house"])

if __name__ == "__main__":
    main()
