"""
채권터미널 매일 예측 기록 (GitHub Actions에서 get_bonds.py 다음에 실행)
- bond_data.json으로 모델을 다시 학습하고, '다음 영업일 국고채 10년 금리' 예측을 prediction_log.json에 남김
- 지난 예측은 실제 금리가 나오면 자동으로 채점
- 이 기록은 앞으로의 성적만 쌓임(과거를 다시 쓰지 않음). 몇 달 뒤 이 기록이 진짜 검증 결과가 됨
"""
import json, os, sys
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("BOND_DATA", "bond_data.json")
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
import ktb_v2 as M

TARGET, THR = "국고채 10년", 0.6
LOG = os.environ.get("PRED_LOG", "prediction_log.json")
KST = timezone(timedelta(hours=9))

df, cols, feat, y = M.build(TARGET, True, return_all=True)
model = make_pipeline(StandardScaler(), Ridge(alpha=300)).fit(df[cols], df.fwd.clip(-15, 15))
base = feat.index[-1]
pred_fall = float(-model.predict(feat.loc[[base], cols])[0])        # +면 금리 하락 예상(bp)
signal = "하락" if pred_fall > THR else ("상승" if pred_fall < -THR else "관망")

log = json.load(open(LOG, encoding="utf-8")) if os.path.exists(LOG) else {"model": {}, "rows": []}
log["model"] = {"대상": TARGET, "모델": "Ridge 회귀 + 이벤트 변수", "문턱_bp": THR,
                "설명": "예상 변화가 0.6bp보다 클 때만 방향 신호, 아니면 관망",
                "잠금시험_2025_2026": {"적중률": "55% 안팎", "연간bp_비용차감": "+19~29bp", "샤프": "0.5~0.7",
                                       "주의": "학습 기간을 조금만 바꿔도 결과가 흔들림. 실시간 기록으로 확인 중"}}
rows = {r["base"]: r for r in log["rows"]}
key = base.strftime("%Y-%m-%d")
if key not in rows:                                                   # 같은 날 두 번 돌아도 한 번만 기록
    rows[key] = {"base": key, "level": round(float(y.loc[base]), 3), "pred_bp": round(-pred_fall, 2),
                 "signal": signal, "made_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M")}
# 채점: 기준일 다음 영업일 금리가 나왔으면 기록
yi = y.dropna()
for r in rows.values():
    if r.get("actual_bp") is not None: continue
    d = M.pd.Timestamp(r["base"]); after = yi[yi.index > d]
    if len(after):
        a = round((float(after.iloc[0]) - r["level"]) * 100, 2)
        r["next"] = after.index[0].strftime("%Y-%m-%d"); r["actual_bp"] = a
        r["hit"] = None if r["signal"] == "관망" or a == 0 else (r["signal"] == ("하락" if a < 0 else "상승"))
log["rows"] = sorted(rows.values(), key=lambda r: r["base"])

# ---------- "그래서 뭘 하면 이득인가" 안내 (매일 숫자로 다시 계산) ----------
def pv01_per_100(y, coupon, years=10, freq=2):
    """금리 1bp 변화 때 액면 100당 가격 변화 (반기 이표)"""
    def price(r):
        n = years * freq; c = coupon / freq; q = r / freq
        return sum(c / (1 + q) ** k for k in range(1, n + 1)) + 100 / (1 + q) ** n
    return (price(y - 0.0001) - price(y + 0.0001)) / 2

yl = float(y.loc[base]) / 100
fut_bp = pv01_per_100(yl, 5.0) * 1_000_000          # 10년 국채선물 1계약(기초 10년 5% 쿠폰, 1포인트=100만원)
etf_bp = pv01_per_100(yl, yl * 100) / 100 * 10_000_000   # 10년 국고채 1,000만원어치 (액면 근처)
cost_bp = M.COST[TARGET]
# 과거 1년, 신호가 났던 날의 실제 평균 움직임
recent = df[df.index >= base - M.pd.Timedelta(days=365)]
p_hist = -model.predict(recent[cols])
sig_days = recent[abs(p_hist) > THR]
avg_move = float(sig_days.fwd.abs().mean()) if len(sig_days) else float(recent.fwd.abs().mean())
hit = 0.55
ev_bp = (2 * hit - 1) * avg_move - cost_bp
won = lambda v: f"{v:+,.0f}원"
pb = abs(pred_fall)
if signal == "관망":
    head = "오늘은 아무것도 안 하는 게 이득입니다"
    lines = [
        f"모델이 본 내일 10년물 금리 변화는 {-pred_fall:+.2f}bp로, 왕복 거래 비용(약 {cost_bp}bp)보다 작습니다. 사고팔면 맞혀도 비용 때문에 남는 게 없습니다.",
        "이미 채권이나 채권 ETF를 들고 있다면 그대로 두면 됩니다. 새로 사거나 팔 이유가 없는 날입니다.",
        f"참고로 이 정도 움직임은 10년 국고채 1,000만원어치 기준 약 {etf_bp*pb:,.0f}원 수준이라, 하루 손익으로 의미가 없습니다.",
    ]
else:
    up = signal == "하락"   # 금리 하락 = 채권 가격 상승
    head = ("채권을 사 두는 쪽(금리 하락에 베팅)이 유리한 날입니다" if up
            else "채권을 줄이는 쪽(금리 상승에 대비)이 유리한 날입니다")
    act = "사거나(매수) 들고 있던 채권을 유지" if up else "새로 사지 않거나, 들고 있던 채권 일부를 줄이기"
    lines = [
        f"모델은 내일 10년물 금리가 약 {pb:.1f}bp {'내릴' if up else '오를'} 것으로 봅니다. 금리가 {'내리면 채권 가격은 오르고' if up else '오르면 채권 가격은 내리고'}, 그래서 오늘은 '{act}'하는 쪽이 유리합니다.",
        f"예시 ① 10년 국고채 1,000만원어치: 예상대로 움직이면 약 {won(etf_bp*pb)}, 반대로 같은 폭 움직이면 약 {won(-etf_bp*pb)}입니다. 증권사 매매 비용이 수천 원 들어서 소액 하루 거래로는 거의 남지 않습니다.",
        f"예시 ② 10년 국채선물 1계약(액면 1억): 1bp에 약 {fut_bp:,.0f}원이 움직입니다. 예상대로면 약 {won(fut_bp*pb)}, 왕복 비용 약 {won(-fut_bp*cost_bp)}을 빼면 {won(fut_bp*(pb-cost_bp))}입니다. 틀리면 비용까지 더해 약 {won(-fut_bp*(pb+cost_bp))}입니다.",
    ]
lines.append(
    f"현실적인 기대값: 신호가 난 날 실제 금리는 최근 1년 평균 {avg_move:.1f}bp 움직였습니다. 55% 맞히고 45% 틀린다고 하면 한 번 거래의 평균 기대 이익은 "
    f"(0.55−0.45)×{avg_move:.1f}bp − 비용 {cost_bp}bp ≈ {ev_bp:+.2f}bp, 선물 1계약으로 약 {won(fut_bp*ev_bp)}입니다. "
    "한 번 한 번은 동전 던지기에 가깝고, 수백 번 반복해야 차이가 나는 구조입니다.")
lines.append("하루짜리 신호라 예금 가입이나 대출 고정·변동 선택 같은 결정에는 쓰면 안 됩니다. 연구용 기록이며 투자 권유가 아닙니다.")

# 실시간 기록을 따랐다면 (비용 차감, 선물 1계약 기준)
pnl_bp = 0.0
for r in log["rows"]:
    if r.get("hit") is None: continue
    s = 1 if r["signal"] == "하락" else -1
    pnl_bp += s * (-r["actual_bp"]) - cost_bp   # 왕복 비용 1회
log["guide"] = {"head": head, "lines": lines, "signal": signal, "pred_bp": round(-pred_fall, 2),
                "fut_won_per_bp": round(fut_bp), "etf1000_won_per_bp": round(etf_bp),
                "avg_move_bp": round(avg_move, 2), "ev_bp": round(ev_bp, 2),
                "live_pnl_bp": round(pnl_bp, 2), "live_pnl_won_fut": round(pnl_bp * fut_bp)}
done = [r for r in log["rows"] if r.get("hit") is not None]
log["summary"] = {"신호수": len(done), "적중": sum(r["hit"] for r in done),
                  "적중률": round(sum(r["hit"] for r in done) / len(done), 3) if done else None,
                  "갱신": datetime.now(KST).strftime("%Y-%m-%d %H:%M")}
json.dump(log, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"[예측] 기준일 {key} {TARGET} {y.loc[base]:.3f}% → 다음 영업일 예상 {-pred_fall:+.2f}bp, 신호: {signal}")
print(f"[누적] {log['summary']}")
