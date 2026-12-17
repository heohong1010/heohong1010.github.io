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
done = [r for r in log["rows"] if r.get("hit") is not None]
log["summary"] = {"신호수": len(done), "적중": sum(r["hit"] for r in done),
                  "적중률": round(sum(r["hit"] for r in done) / len(done), 3) if done else None,
                  "갱신": datetime.now(KST).strftime("%Y-%m-%d %H:%M")}
json.dump(log, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"[예측] 기준일 {key} {TARGET} {y.loc[base]:.3f}% → 다음 영업일 예상 {-pred_fall:+.2f}bp, 신호: {signal}")
print(f"[누적] {log['summary']}")
