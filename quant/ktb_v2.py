"""
국고채 금리 방향 예측 v2
1) 시험 기간 잠금: 2025-01-01 이후는 개발 중 절대 보지 않음. 모든 선택은 2018~2024 결과로만 하고, 마지막에 딱 한 번 시험.
2) 이벤트 변수: FOMC 발표, 기준금리 변경 이후 경과일, 월말·분기말
3) 크기 예측: 다음날 금리 변화(bp)를 회귀로 예측하고, 예측 크기가 문턱보다 클 때만 거래

사용법:
  python ktb_v2.py dev    # 개발: 2018~2024 결과만 출력
  python ktb_v2.py final  # 최종 시험: 개발에서 고른 설정 하나로 2025~ 결과 출력 (한 번만!)
"""
import json, sys, itertools
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

import os
MODE = sys.argv[1] if len(sys.argv) > 1 else "dev"
DATA = os.environ.get("BOND_DATA", "data/bond_data.json")
LOCK = pd.Timestamp("2025-01-01")
DEV_START = 2018
COST = {"국고채 3년": 0.5, "국고채 10년": 0.2}     # 국채선물 기준 1회 포지션 변경 비용(bp, 금리 기준)

# FOMC 성명 발표일(미국 날짜). 2022~2027은 연준 홈페이지로 확인, 그 이전은 기억 기반(긴급회의 포함). 해마다 다음 해 일정을 추가할 것
FOMC = """2015-01-28 2015-03-18 2015-04-29 2015-06-17 2015-07-29 2015-09-17 2015-10-28 2015-12-16
2016-01-27 2016-03-16 2016-04-27 2016-06-15 2016-07-27 2016-09-21 2016-11-02 2016-12-14
2017-02-01 2017-03-15 2017-05-03 2017-06-14 2017-07-26 2017-09-20 2017-11-01 2017-12-13
2018-01-31 2018-03-21 2018-05-02 2018-06-13 2018-08-01 2018-09-26 2018-11-08 2018-12-19
2019-01-30 2019-03-20 2019-05-01 2019-06-19 2019-07-31 2019-09-18 2019-10-30 2019-12-11
2020-01-29 2020-03-03 2020-03-15 2020-04-29 2020-06-10 2020-07-29 2020-09-16 2020-11-05 2020-12-16
2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09
2027-03-17 2027-04-28 2027-06-09 2027-07-28 2027-09-15 2027-10-27 2027-12-08""".split()  # 2027년 1월 회의는 확정되면 추가
FOMC = pd.to_datetime(FOMC)

raw = json.load(open(DATA, encoding="utf-8"))["series"]
def s(name):
    v = raw[name]; x = pd.Series({pd.Timestamp(d): val for d, val in v}, dtype=float)
    return x[~x.index.duplicated()].sort_index()

KR = ["국고채 3년", "국고채 10년", "국고채 1년", "CD(91일)", "콜금리(1일)", "회사채 3년 AA-",
      "원/달러 환율", "코스피", "IRS 3년(모델)", "한국 기준금리"]
FOREIGN = ["미국채 2년", "미국채 10년", "S&P500", "달러인덱스", "WTI 유가"]
kr = pd.concat({k: s(k) for k in KR}, axis=1)
kr = kr[kr["국고채 3년"].notna()].ffill()
kr = kr[kr.index >= "2015-03-01"]
fx = pd.concat({k: s(k) for k in FOREIGN}, axis=1).sort_index().ffill()
fu = pd.merge_asof(pd.DataFrame({"d": kr.index}), fx.rename_axis("fd").reset_index(),
                   left_on="d", right_on="fd", allow_exact_matches=False).set_index("d")
new = fu["fd"].ne(fu["fd"].shift())
bp = lambda x: x * 100

def features(target):
    y = kr[target]; f = pd.DataFrame(index=kr.index)
    for n in (1, 2, 5, 20): f[f"d{n}"] = bp(y.diff(n))
    f["z20"] = (y - y.rolling(20).mean()) / y.rolling(20).std()
    f["vol20"] = bp(y.diff()).rolling(20).std()
    f["slope_10_3"] = bp(kr["국고채 10년"] - kr["국고채 3년"])
    f["slope_3_1"] = bp(kr["국고채 3년"] - kr["국고채 1년"])
    f["d_slope5"] = f["slope_10_3"].diff(5)
    f["y_minus_base"] = bp(y - kr["한국 기준금리"])
    f["cd_minus_base"] = bp(kr["CD(91일)"] - kr["한국 기준금리"])
    f["call_minus_base"] = bp(kr["콜금리(1일)"] - kr["한국 기준금리"])
    f["credit"] = bp(kr["회사채 3년 AA-"] - kr["국고채 3년"])
    f["d_credit5"] = f["credit"].diff(5)
    f["swap"] = bp(kr["IRS 3년(모델)"] - kr["국고채 3년"])
    f["kospi_r1"] = kr["코스피"].pct_change() * 100
    f["kospi_r5"] = kr["코스피"].pct_change(5) * 100
    f["fx_r1"] = kr["원/달러 환율"].pct_change() * 100
    f["fx_r5"] = kr["원/달러 환율"].pct_change(5) * 100
    for k, nm in [("미국채 2년", "ust2"), ("미국채 10년", "ust10")]:
        f[f"{nm}_d1"] = bp(fu[k].diff()).where(new, 0)
        f[f"{nm}_d5"] = bp(fu[k].diff(5))
    f["spx_r1"] = (fu["S&P500"].pct_change() * 100).where(new, 0)
    f["dxy_r1"] = (fu["달러인덱스"].pct_change() * 100).where(new, 0)
    f["wti_r5"] = fu["WTI 유가"].pct_change(5) * 100
    return f, y

def event_features(idx):
    e = pd.DataFrame(index=idx)
    # FOMC: 미국 날짜 d 발표 → 한국에서는 d+1 장에 반영. 한국 t일 마감 기준 '내일 반영될 FOMC가 있는가'
    nxt = pd.Series(idx[1:].append(pd.DatetimeIndex([idx[-1] + pd.Timedelta(days=1)])), index=idx)
    e["fomc_tomorrow"] = [int(any((FOMC >= a) & (FOMC < b))) for a, b in zip(idx, nxt)]
    e["fomc_today"] = e["fomc_tomorrow"].shift(1).fillna(0)       # 오늘 장에 FOMC가 막 반영됨
    # 기준금리 변경 이후 경과일과 마지막 변경 방향
    base = kr["한국 기준금리"]; ch = base.diff().fillna(0)
    last_dir = np.sign(ch.replace(0, np.nan)).ffill().fillna(0)
    last_day = pd.Series(np.where(ch != 0, np.arange(len(ch)), np.nan), index=ch.index).ffill()
    e["days_since_bok"] = (np.arange(len(ch)) - last_day).fillna(999).clip(upper=500)
    e["bok_last_dir"] = last_dir
    e["month_end"] = (idx.to_series().dt.month != pd.Series(nxt.values, index=idx).dt.month).astype(int).values
    e["quarter_end"] = (e["month_end"].astype(bool) & idx.month.isin([3, 6, 9, 12])).astype(int)
    return e

def build(target, use_event, return_all=False):
    f, y = features(target)
    if use_event: f = f.join(event_features(f.index))
    fwd = bp(y.shift(-1) - y)
    cols = [c for c in f.columns]
    feat = f.replace([np.inf, -np.inf], np.nan).dropna()
    df = feat.assign(fwd=fwd).dropna()
    if return_all: return df, cols, feat, y
    return df, cols

def walk(df, cols, kind, years):
    pred = pd.Series(index=df.index, dtype=float)
    for yr in years:
        tr = df[df.index.year < yr]; te = df[df.index.year == yr]
        if MODE == "dev": te = te[te.index < LOCK]
        if not len(te): continue
        if kind == "logit":
            t2 = tr[tr.fwd != 0]
            m = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000))
            m.fit(t2[cols], (t2.fwd < 0).astype(int))
            pred.loc[te.index] = m.predict_proba(te[cols])[:, 1] - 0.5          # >0 이면 금리 하락 쪽
        else:
            m = make_pipeline(StandardScaler(), Ridge(alpha=300))
            m.fit(tr[cols], tr.fwd.clip(-15, 15))                                # 극단값 영향 줄이기
            pred.loc[te.index] = -m.predict(te[cols])                            # >0 이면 금리 하락 예상(bp)
    return pred.dropna()

def score(df, pred, thr, cost):
    mv = df.loc[pred.index, "fwd"]
    pos = pd.Series(np.where(pred > thr, 1.0, np.where(pred < -thr, -1.0, 0.0)), index=pred.index)
    pnl = pos * (-mv) - cost * pos.diff().abs().fillna(pos.abs())
    act = (pos != 0) & (mv != 0)
    hit = (np.sign(pos) == np.sign(-mv))[act].mean() if act.any() else np.nan
    ann = pnl.mean() * 250; sd = pnl.std() * np.sqrt(250)
    return dict(적중률=hit, 거래비중=(pos != 0).mean(), 연간bp=ann, 샤프=ann / sd if sd else np.nan, 일수=len(pnl))

def main():
  if MODE == "dev":
      years = range(DEV_START, 2025)
      rows = []
      for target, use_event, kind in itertools.product(COST, [False, True], ["logit", "ridge"]):
          df, cols = build(target, use_event)
          df = df[df.index < LOCK + pd.Timedelta(days=0)] if False else df
          p = walk(df, cols, kind, years)
          thrs = [0.0, 0.02, 0.05] if kind == "logit" else [0.0, 0.3, 0.6, 1.0]
          for thr in thrs:
              r = score(df, p, thr, COST[target])
              rows.append(dict(대상=target, 이벤트=use_event, 모델=kind, 문턱=thr, **r))
      res = pd.DataFrame(rows)
      pd.set_option("display.width", 200)
      print(f"[개발] 2018~2024 워크포워드, 비용 반영 (시도한 설정 {len(res)}개). 2025년 이후는 보지 않음")
      print(res.round(3).to_string(index=False))
      res.to_csv("dev_results.csv", index=False, encoding="utf-8-sig")
  else:
      cfg = json.load(open("chosen.json", encoding="utf-8"))
      df, cols = build(cfg["대상"], cfg["이벤트"])
      p = walk(df, cols, cfg["모델"], range(2025, df.index.year.max() + 1))
      r = score(df, p, cfg["문턱"], COST[cfg["대상"]])
      print("[최종 시험] 설정:", cfg)
      print(f"기간 {p.index[0].date()} ~ {p.index[-1].date()}")
      for k, v in r.items(): print(f"  {k}: {v:.3f}" if isinstance(v, float) else f"  {k}: {v}")
      # 연도별
      mv = df.loc[p.index, "fwd"]; pos = np.sign(p.where(p.abs() > cfg["문턱"], 0)); act = (pos != 0) & (mv != 0)
      h = (pos == np.sign(-mv))[act]
      print("  연도별 적중률:", h.groupby(h.index.year).mean().round(3).to_dict())


if __name__ == "__main__":
    main()
