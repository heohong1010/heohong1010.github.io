# -*- coding: utf-8 -*-
"""
미니 블룸버그(채권) 데이터 받기
- get_prices.py 와 같은 폴더에 두고 실행하세요. (ECOS / FRED 키는 그 파일에서, 나머지 키는 내키.txt 에서 읽습니다)
- 새 버전을 받으면 이 파일만 덮어쓰면 됩니다.
- 결과: bond_data.json  →  이 파일을 Claude 채팅에 올려 주세요.
"""
import json, re, sys, time, os, datetime as dt
import urllib.request, urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
START = "2015-01-01"

# ===== 인증키는 같은 폴더의 "내키.txt" 에 적어 두면 됩니다 (이 파일은 덮어써도 키가 지워지지 않습니다) =====
KEYFILE = HERE / "내키.txt"
KEY_TEMPLATE = """# 이 파일에 인증키를 한 번만 적어 두세요. = 뒤에 붙여 넣으면 됩니다. (따옴표 필요 없음)
# get_bonds.py 를 새 버전으로 덮어써도 이 파일은 그대로 두면 됩니다.
공공데이터포털=
DART=
# AI 시장 코멘트용 Claude API 키 (console.anthropic.com 에서 발급)
ANTHROPIC=
# ECOS / FRED 는 get_prices.py 에 있는 키를 자동으로 씁니다. 따로 쓰고 싶으면 아래에 적으세요.
ECOS=
FRED=
"""
ALIAS = {"공공데이터포털": "DATA_GO_KR_KEY", "DATA_GO_KR_KEY": "DATA_GO_KR_KEY", "DART": "DART_KEY", "DART_KEY": "DART_KEY",
         "ECOS": "ECOS_KEY", "ECOS_KEY": "ECOS_KEY", "FRED": "FRED_KEY", "FRED_KEY": "FRED_KEY"}
FILEKEYS = {}
if KEYFILE.exists():
    for line in KEYFILE.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k in ALIAS and v: FILEKEYS[ALIAS[k]] = v
else:
    KEYFILE.write_text(KEY_TEMPLATE, encoding="utf-8")
    print("[안내] 내키.txt 를 새로 만들었습니다. 메모장으로 열어 공공데이터포털·DART 키를 적으면 개별 채권·기업 재무도 받습니다.")

DATA_GO_KR_KEY = os.environ.get("DATA_GO_KR_KEY") or FILEKEYS.get("DATA_GO_KR_KEY") or "여기에_붙여넣기"
DART_KEY       = os.environ.get("DART_KEY") or FILEKEYS.get("DART_KEY") or "여기에_붙여넣기"
# ==========================================================================

# ---------- 1) 키 읽기 ----------
def read_key(name):
    if os.environ.get(name): return os.environ[name].strip()   # GitHub 자동 실행용
    if FILEKEYS.get(name): return FILEKEYS[name]
    gp = HERE / "get_prices.py"
    src = gp.read_text(encoding="utf-8") if gp.exists() else ""
    m = re.search(rf'^{name}\s*=\s*"([^"]+)"', src, re.M)
    if not m or "붙여넣기" in m.group(1):
        sys.exit(f"[오류] {name} 를 찾지 못했습니다. get_prices.py 가 같은 폴더에 있는지 보거나, 내키.txt 에 적어 주세요.")
    return m.group(1).strip()

ECOS_KEY = read_key("ECOS_KEY")
FRED_KEY = read_key("FRED_KEY")

def get_json(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1:
                print("   실패:", e); return None
            time.sleep(2)

# ---------- 2) 한국은행 ECOS: 시장금리(일별) 817Y002 ----------
WANT_KR = [  # (이름에 들어갈 글자, 화면에 쓸 이름)
    ("콜금리", "콜금리(1일)"),
    ("CD", "CD(91일)"),
    ("통안증권(91일)", "통안채(91일)"),
    ("통안증권(1년)", "통안채(1년)"),
    ("통안증권(2년)", "통안채(2년)"),
    ("국고채(1년)", "국고채 1년"),
    ("국고채(2년)", "국고채 2년"),
    ("국고채(3년)", "국고채 3년"),
    ("국고채(5년)", "국고채 5년"),
    ("국고채(10년)", "국고채 10년"),
    ("국고채(20년)", "국고채 20년"),
    ("국고채(30년)", "국고채 30년"),
    ("국고채(50년)", "국고채 50년"),
    ("회사채(3년, AA-)", "회사채 3년 AA-"),
    ("회사채(3년, BBB-)", "회사채 3년 BBB-"),
    ("CP(91일)", "CP(91일)"),            # 단기 크레딧(CP-CD 스프레드)용
    ("KORIBOR(3개월)", "KORIBOR(3개월)"),
    ("산금채(1년)", "산금채 1년"),
]

def ecos_items(stat):
    url = f"https://ecos.bok.or.kr/api/StatisticItemList/{ECOS_KEY}/json/kr/1/1000/{stat}"
    j = get_json(url) or {}
    return j.get("StatisticItemList", {}).get("row", [])

def ecos_series(stat, item, start, end):
    url = (f"https://ecos.bok.or.kr/api/StatisticSearch/{ECOS_KEY}/json/kr/1/100000/"
           f"{stat}/D/{start}/{end}/{item}")
    j = get_json(url) or {}
    rows = j.get("StatisticSearch", {}).get("row", [])
    out = []
    for r in rows:
        try:
            d = r["TIME"]; out.append([f"{d[:4]}-{d[4:6]}-{d[6:]}", round(float(r["DATA_VALUE"]), 3)])
        except Exception:
            pass
    return out

series, meta = {}, {}
print("[1/7] 한국은행 시장금리 목록 확인 중...")
items = ecos_items("817Y002")
if not items:
    sys.exit("[오류] ECOS 목록을 받지 못했습니다. 인증키 또는 인터넷 연결을 확인하세요.")
name2code = {}
for it in items:
    if it.get("CYCLE") not in (None, "D"):
        continue
    name2code.setdefault(it["ITEM_NAME"].replace(" ", ""), it["ITEM_CODE"])
today = dt.date.today().strftime("%Y%m%d")
for key, label in WANT_KR:
    k = key.replace(" ", "")
    code = name2code.get(k) or next((c for n, c in name2code.items() if n.startswith(k)), None)
    if not code:
        print(f"   - {label}: 목록에 없어 건너뜀"); continue
    data = ecos_series("817Y002", code, START.replace("-", ""), today)
    if data:
        series[label] = data; meta[label] = {"src": "한국은행 ECOS", "code": f"817Y002/{code}", "country": "KR"}
        print(f"   - {label}: {len(data)}일")

# 기준금리 (722Y001 / 0101000, 일별)
br = ecos_series("722Y001", "0101000", START.replace("-", ""), today)
if br:
    series["한국 기준금리"] = br; meta["한국 기준금리"] = {"src": "한국은행 ECOS", "code": "722Y001/0101000", "country": "KR"}
    print(f"   - 한국 기준금리: {len(br)}일")

# ---------- 3) FRED: 미국 국채 곡선, 정책금리, 회사채 스프레드, 환율 ----------
print("[2/7] 미국 금리(FRED) 받는 중...")
WANT_US = {
    "미국채 1개월": "DGS1MO", "미국채 3개월": "DGS3MO", "미국채 6개월": "DGS6MO",
    "미국채 1년": "DGS1", "미국채 2년": "DGS2", "미국채 3년": "DGS3", "미국채 5년": "DGS5",
    "미국채 7년": "DGS7", "미국채 10년": "DGS10", "미국채 20년": "DGS20", "미국채 30년": "DGS30",
    "미국 정책금리 상단": "DFEDTARU",
    "미국 투자등급 회사채 스프레드": "BAMLC0A0CM",
    "미국 하이일드 스프레드": "BAMLH0A0HYM2",
    "원/달러 환율": "DEXKOUS",
}
def fred(sid):
    q = urllib.parse.urlencode({"series_id": sid, "api_key": FRED_KEY, "file_type": "json",
                                "observation_start": START})
    j = get_json("https://api.stlouisfed.org/fred/series/observations?" + q) or {}
    out = []
    for o in j.get("observations", []):
        if o.get("value") not in (".", None, ""):
            out.append([o["date"], round(float(o["value"]), 3)])
    return out
for label, sid in WANT_US.items():
    data = fred(sid)
    if data:
        series[label] = data; meta[label] = {"src": "FRED", "code": sid, "country": "US"}
        print(f"   - {label}: {len(data)}일")

# ---------- 3-1) 미국 주요 지표 실제치(최근 발표값과 이전값) ----------
MACRO = {  # 이름: (FRED 코드, 변환, 단위)
    "소비자물가(CPI)": ("CPIAUCSL", "yoy", "% 전년비"), "근원 CPI": ("CPILFESL", "yoy", "% 전년비"),
    "개인소비지출(PCE)": ("PCEPI", "yoy", "% 전년비"), "근원 PCE": ("PCEPILFE", "yoy", "% 전년비"),
    "고용보고서": ("PAYEMS", "diff", "천명 증감"), "실업률": ("UNRATE", "lvl", "%"),
    "GDP": ("A191RL1Q225SBEA", "lvl", "% 전기비 연율"), "생산자물가(PPI)": ("PPIFIS", "yoy", "% 전년비"),
    "소매판매": ("RSAFS", "mom", "% 전월비")}
macro = {}
for name, (sid, how, unit) in MACRO.items():
    try:
        d = fred(sid)
        if len(d) < 14: continue
        vals = []
        for k in range(len(d) - 1, max(len(d) - 4, 12) - 1, -1):
            x, x1, x12 = d[k][1], d[k - 1][1], d[k - 12][1]
            v = {"yoy": (x / x12 - 1) * 100, "mom": (x / x1 - 1) * 100, "diff": x - x1, "lvl": x}[how]
            vals.append({"period": d[k][0][:7], "v": round(v, 1 if how != "diff" else 0)})
        macro[name] = {"unit": unit, "obs": vals, "code": sid}
    except Exception:
        pass
print(f"   - 미국 지표 실제치 {len(macro)}개")

# ---------- 4) 미국 지표 발표 일정 (앞으로 예정된 날짜 포함) ----------
print("[3/7] 미국 경제지표 발표 일정 받는 중...")
RELEASES = {"소비자물가(CPI)": (10, 3), "고용보고서": (50, 3), "개인소비지출(PCE)": (54, 3), "GDP": (53, 2),
            "생산자물가(PPI)": (46, 2), "소매판매": (9, 2), "산업생산": (13, 1), "구인·이직(JOLTS)": (192, 1),
            "주택착공": (27, 1), "미시간대 소비자심리": (91, 1), "고용비용지수(ECI)": (11, 1)}
calendar = []
since = (dt.date.today() - dt.timedelta(days=120)).isoformat()
for label, (rid, imp) in RELEASES.items():
    q = urllib.parse.urlencode({"release_id": rid, "api_key": FRED_KEY, "file_type": "json",
                                "realtime_start": since, "realtime_end": "9999-12-31",
                                "include_release_dates_with_no_data": "true", "sort_order": "asc"})
    j = get_json("https://api.stlouisfed.org/fred/release/dates?" + q) or {}
    for d in j.get("release_dates", []):
        calendar.append({"date": d["date"], "name": label, "imp": imp})
_seen = {}
for c in calendar: _seen[(c["date"], c["name"])] = c
calendar = sorted(_seen.values(), key=lambda c: (c["date"], -c["imp"]))
print(f"   - 일정 {len(calendar)}건")

import zipfile, io, xml.etree.ElementTree as ET
def has(k): return k and "붙여넣기" not in k
debug = {}
def get_raw(url, tries=2):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:
            if i == tries - 1:
                print("   실패:", str(e)[:120]); return None
            time.sleep(2)

# ---------- 5) 공공데이터포털: 채권 시세(KRX 장내) + 채권 기본정보 ----------
bonds, bondinfo = [], {}
if has(DATA_GO_KR_KEY):
    print("[4/7] 채권 종목 시세(공공데이터포털) 받는 중...")
    KEYQ = DATA_GO_KR_KEY if "%" in DATA_GO_KR_KEY else urllib.parse.quote(DATA_GO_KR_KEY, safe="")
    def gov(base, params):
        q = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in params.items())
        raw = get_raw(f"{base}?serviceKey={KEYQ}&resultType=json&{q}")
        if raw is None: return None, None
        txt = raw.decode("utf-8", "replace")
        try:
            j = json.loads(txt)
        except Exception:
            return None, txt[:500]
        body = j.get("response", {}).get("body", {})
        it = body.get("items", {})
        it = it.get("item", []) if isinstance(it, dict) else (it or [])
        if isinstance(it, dict): it = [it]
        return {"items": it, "total": int(body.get("totalCount") or 0)}, txt[:500]
    B = "https://apis.data.go.kr/1160100"
    PRICE_EP = [f"{B}/GetBondSecuritiesInfoService_V2/getBondPriceInfo_V2",
                f"{B}/GetBondSecuritiesInfoService_V2/getBondPriceInfo",
                f"{B}/service/GetBondSecuritiesInfoService_V2/getBondPriceInfo_V2",
                f"{B}/service/GetBondSecuritiesInfoService/getBondPriceInfo"]
    INFO_EP = [f"{B}/GetBondIssuInfoService_V2/getBondBasiInfo_V2",
               f"{B}/GetBondIssuInfoService_V2/getBondBasiInfo",
               f"{B}/service/GetBondIssuInfoService_V2/getBondBasiInfo_V2",
               f"{B}/service/GetBondIssuInfoService/getBondBasiInfo"]
    # 가장 최근 영업일 찾기 (최대 10일 전까지)
    ep_ok, day = None, None
    for back in range(1, 11):
        d = (dt.date.today() - dt.timedelta(days=back)).strftime("%Y%m%d")
        for ep in PRICE_EP:
            res, txt = gov(ep, {"numOfRows": 1, "pageNo": 1, "basDt": d})
            debug.setdefault("price_probe", {})[ep.split("1160100/")[1] + " " + d] = txt
            if res and res["total"] > 0:
                ep_ok, day = ep, d; break
        if ep_ok: break
    if not ep_ok:
        print("   - 시세를 받지 못했습니다. (키 승인 대기 중이거나 주소가 바뀐 경우) bond_api_debug.txt를 함께 올려 주세요.")
    else:
        page, rows = 1, []
        while True:
            res, txt = gov(ep_ok, {"numOfRows": 1000, "pageNo": page, "basDt": day})
            if not res or not res["items"]: break
            rows += res["items"]
            if len(rows) >= res["total"] or page >= 20: break
            page += 1
        debug["price_sample"] = rows[:3]
        bonds = rows
        print(f"   - {day[:4]}-{day[4:6]}-{day[6:]} 기준 {len(bonds)}개 종목")
        # 기본정보: 회사채·금융채 등 국고채 외 종목 위주로 최대 500개
        print("[5/7] 채권 기본정보 받는 중... (조금 걸립니다)")
        def score(b):
            n = str(b.get("itmsNm", ""))
            return (0 if ("국고" in n or "통안" in n) else 1, float(b.get("trPrc") or 0))
        cand = [b for b in sorted(bonds, key=score, reverse=True)[:500] if b.get("isinCd")]
        cache_f = HERE / "bond_info_cache.json"          # 한 번 받은 기본정보는 저장해 두고 다시 씀 (자동 덮어쓰기)
        try: cache = json.loads(cache_f.read_text(encoding="utf-8"))
        except Exception: cache = {}
        info_ep = None
        for b in cand[:4]:                                # 맞는 주소 먼저 찾기
            for ep in INFO_EP:
                res, txt = gov(ep, {"numOfRows": 1, "pageNo": 1, "isinCd": b["isinCd"]})
                if len(debug.setdefault("info_probe", {})) < 12: debug["info_probe"][ep.split("1160100/")[1]] = txt
                if res and res["items"]:
                    info_ep = ep; cache[b["isinCd"]] = res["items"][0]; break
            if info_ep: break
        if not info_ep:
            print("   - 기본정보 주소를 찾지 못해 건너뜁니다. bond_api_debug.txt를 함께 올려 주세요.")
        else:
            todo = [b["isinCd"] for b in cand if b["isinCd"] not in cache]
            print(f"   - 저장된 정보 {len(cand) - len(todo)}개, 새로 받을 종목 {len(todo)}개")
            from concurrent.futures import ThreadPoolExecutor
            def one(isin):
                res, _ = gov(info_ep, {"numOfRows": 1, "pageNo": 1, "isinCd": isin})
                return isin, (res["items"][0] if res and res["items"] else None)
            done = 0
            with ThreadPoolExecutor(max_workers=8) as ex:
                for isin, it in ex.map(one, todo):
                    done += 1
                    if it: cache[isin] = it
                    if done % 50 == 0: print(f"     {done}/{len(todo)}")
            cache_f.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        bondinfo = {b["isinCd"]: cache[b["isinCd"]] for b in cand if b["isinCd"] in cache}
        # ---- 물가연동국고채 실질금리 → BEI(국고 10년 − 물가채) 시계열 ----
        try:
            bei_f = HERE / "bei_hist.json"
            try: bei = json.loads(bei_f.read_text(encoding="utf-8"))
            except Exception: bei = {}
            def pick(rows_):
                byday = {}
                for r in rows_:
                    if "물가" not in str(r.get("itmsNm", "")): continue
                    try: y = float(r.get("clprBnfRt") or 0)
                    except Exception: y = 0
                    if not (-3 < y < 8) or y == 0 or float(r.get("trqu") or 0) <= 0: continue
                    k = (1 if r.get("itmsCtg") == "지표" else 0, float(r.get("trPrc") or 0))
                    d = str(r.get("basDt"))
                    if d not in byday or k > byday[d][0]: byday[d] = (k, {"real": y, "nm": r.get("itmsNm")})
                return {d: v for d, (k, v) in byday.items()}
            bei.update(pick(rows))
            if len(bei) < 300:                       # 처음 한 번: 과거 시세를 연도별로 받아 채움
                print("   - 물가채 과거 시세 받는 중... (처음 한 번만)")
                for yr in range(int(START[:4]), dt.date.today().year + 1):
                    got_rows, page = [], 1
                    while page <= 40:
                        res, txt = gov(ep_ok, {"numOfRows": 1000, "pageNo": page, "likeItmsNm": "물가",
                                               "beginBasDt": f"{yr}0101", "endBasDt": f"{yr}1231"})
                        if not res or not res["items"]: break
                        its = res["items"]
                        if page == 1 and sum("물가" in str(x.get("itmsNm", "")) for x in its) < len(its) * 0.5:
                            print("   - 이름 검색(likeItmsNm)이 지원되지 않아 과거 BEI는 건너뜁니다."); page = 99; break
                        got_rows += its
                        if len(got_rows) >= res["total"]: break
                        page += 1
                    bei.update(pick(got_rows))
                    if page == 99: break
            bei_f.write_text(json.dumps(dict(sorted(bei.items())), ensure_ascii=False), encoding="utf-8")
            nom = dict(series.get("국고채 10년", []))
            real = [[f"{d[:4]}-{d[4:6]}-{d[6:]}", v["real"]] for d, v in sorted(bei.items())]
            if real:
                series["물가채 10년(실질)"] = real
                meta["물가채 10년(실질)"] = {"src": "공공데이터포털(KRX 장내 시세)", "code": "물가연동국고채 지표·최다거래 종목", "country": "KR"}
                b_ = [[d, round(nom[d] - y, 3)] for d, y in real if d in nom]
                if b_:
                    series["BEI 10년"] = b_
                    meta["BEI 10년"] = {"src": "계산: 국고채 10년 − 물가채 실질금리", "code": "BEI", "country": "KR"}
                print(f"   - 물가채 BEI: {len(b_)}일")
        except Exception as e:
            print("   - 물가채 BEI 건너뜀:", e)
        debug["info_sample"] = list(bondinfo.values())[:3]
        print(f"   - 기본정보 {len(bondinfo)}개")
else:
    print("[4/7] 공공데이터포털 키가 없어 채권 종목 검색은 건너뜁니다.")

# ---------- 6) DART: 발행 기업 재무 ----------
issuers = {}
if has(DART_KEY) and bondinfo:
    print("[6/7] 발행 기업 재무(DART) 받는 중...")
    raw = get_raw(f"https://opendart.fss.or.kr/api/corpCode.xml?crtfc_key={DART_KEY}")
    corp = {}
    if raw:
        try:
            z = zipfile.ZipFile(io.BytesIO(raw)); root = ET.fromstring(z.read(z.namelist()[0]))
            for c in root.iter("list"):
                corp[c.findtext("corp_name").strip()] = (c.findtext("corp_code"), (c.findtext("stock_code") or "").strip())
        except Exception as e:
            print("   - 기업 목록 읽기 실패:", e)
    def issuer_name(info, item):
        for k in ("bondIsurNm", "isurNm", "bondIssuNm", "issuNm"):
            if info.get(k): return str(info[k]).strip()
        return re.sub(r"\d.*$", "", str(item.get("itmsNm", ""))).strip()
    names = {}
    for b in bonds:
        inf = bondinfo.get(b.get("isinCd"))
        if inf:
            n = issuer_name(inf, b); names.setdefault(n, 0); names[n] += 1
    year = dt.date.today().year - 1
    for n in sorted(names, key=lambda x: -names[x])[:200]:
        key = n.replace("(주)", "").replace("주식회사", "").strip()
        if key not in corp: continue
        code, stock = corp[key]
        q = urllib.parse.urlencode({"crtfc_key": DART_KEY, "corp_code": code, "bsns_year": year, "reprt_code": "11011"})
        j = get_json("https://opendart.fss.or.kr/api/fnlttSinglAcnt.json?" + q) or {}
        if j.get("status") != "000": continue
        acc = {}
        for r in j.get("list", []):
            if r.get("fs_div") not in ("CFS", "OFS"): continue
            if r.get("fs_div") == "OFS" and r["account_nm"] in acc: continue
            try: acc[r["account_nm"]] = [int(str(r.get("thstrm_amount") or "0").replace(",", "") or 0),
                                         int(str(r.get("frmtrm_amount") or "0").replace(",", "") or 0)]
            except Exception: pass
        issuers[n] = {"corp_code": code, "stock": stock, "year": year, "acc": acc, "bonds": names[n]}
        time.sleep(0.1)
    print(f"   - 기업 {len(issuers)}곳")
elif not has(DART_KEY):
    print("[6/7] DART 키가 없어 발행 기업 재무는 건너뜁니다.")

# ---------- 7) 세계 시장(기존 prices.csv) + 연준 보도자료 ----------
print("[7/7] 세계 시장, 연준 보도자료 정리 중...")
got = 0
try:   # 최신값을 위해 yfinance 를 먼저 시도
    import yfinance as yf
    for tk, label in {"^KS11": "코스피", "^GSPC": "S&P500", "DX-Y.NYB": "달러인덱스", "GC=F": "금", "CL=F": "WTI 유가"}.items():
        try:
            h = yf.download(tk, start=START, progress=False, auto_adjust=False)
            if len(h):
                c = h["Close"]; c = c.iloc[:, 0] if hasattr(c, "columns") else c
                series[label] = [[d.strftime("%Y-%m-%d"), round(float(v), 2)] for d, v in c.dropna().items()]
                meta[label] = {"src": "Yahoo Finance", "code": tk, "country": "GL"}; got += 1
        except Exception:
            pass
    print(f"   - 세계 시장 지표 {got}개 (yfinance, 최신)")
    try:   # 원/달러: FRED는 1주일가량 늦게 올라오므로 yfinance 최신값으로 뒤를 채움
        h = yf.download("KRW=X", start=(dt.date.today() - dt.timedelta(days=40)).isoformat(), progress=False, auto_adjust=False)
        if len(h):
            c = h["Close"]; c = c.iloc[:, 0] if hasattr(c, "columns") else c
            fx = series.get("원/달러 환율", []); last = fx[-1][0] if fx else ""
            add = [[d.strftime("%Y-%m-%d"), round(float(v), 2)] for d, v in c.dropna().items() if d.strftime("%Y-%m-%d") > last]
            if add: series["원/달러 환율"] = fx + add; print(f"   - 원/달러 최신 {len(add)}일 보충")
    except Exception:
        pass
except Exception as e:
    print("   - yfinance 사용 불가:", str(e)[:80])
# 한국 지표는 한국은행 ECOS 일별 자료로 맞춤(국고채와 같은 날짜 기준이 되도록)
def ecos_find(stat, keys):
    for it in ecos_items(stat):
        if it.get("CYCLE") not in (None, "D"): continue
        nm = it.get("ITEM_NAME", "").replace(" ", "")
        if all(k in nm for k in keys): return it["ITEM_CODE"]
    return None
for stat, keys, label, fb_code in [("731Y001", ["미국달러"], "원/달러 환율", "0000001"), ("802Y001", ["KOSPI"], "코스피", "0001000")]:
    try:
        code = ecos_find(stat, keys) or fb_code
        data = ecos_series(stat, code, START.replace("-", ""), today)
        old = series.get(label, [])
        if data and (not old or data[-1][0] >= old[-1][0]):
            series[label] = data; meta[label] = {"src": "한국은행 ECOS", "code": f"{stat}/{code}", "country": "KR"}
            print(f"   - {label}: ECOS 일별 {len(data)}일 (마지막 {data[-1][0]})")
    except Exception as e:
        print(f"   - {label} ECOS 건너뜀:", str(e)[:80])
# yfinance 가 막히면 FRED 무료 시계열로 보충(더 최신이면 교체)
for label, sid in {"S&P500": "SP500", "WTI 유가": "DCOILWTICO"}.items():
    try:
        data = fred(sid); old = series.get(label, [])
        if data and (not old or data[-1][0] > old[-1][0]):
            series[label] = data; meta[label] = {"src": "FRED", "code": sid, "country": "US"}
            print(f"   - {label}: FRED로 보충 (마지막 {data[-1][0]})")
    except Exception:
        pass
pc = HERE / "prices.csv"
if got < 5 and pc.exists():   # yfinance 가 안 되면 기존 prices.csv 로 채움
    import csv
    with open(pc, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for col, label in {"코스피": "코스피", "S&P500": "S&P500", "달러인덱스": "달러인덱스", "금": "금", "WTI유가": "WTI 유가"}.items():
        if label in series: continue
        data = [[r["날짜"], round(float(r[col]), 2)] for r in rows if r.get(col) not in (None, "", "nan")]
        if data:
            series[label] = data; meta[label] = {"src": "Yahoo Finance(get_prices)", "code": col, "country": "GL"}
    print("   - 나머지는 prices.csv 로 채움")
news = []
raw = get_raw("https://www.federalreserve.gov/feeds/press_all.xml")
if raw:
    try:
        root = ET.fromstring(raw)
        for it in root.iter("item"):
            news.append({"src": "Fed", "title": it.findtext("title"), "link": it.findtext("link"), "date": it.findtext("pubDate")})
        news = news[:30]
        print(f"   - 연준 보도자료 {len(news)}건")
    except Exception as e:
        print("   - 연준 보도자료 읽기 실패:", e)

KST = dt.timezone(dt.timedelta(hours=9))
out = {"updated": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "series": series, "meta": meta,
       "calendar": calendar, "bonds": bonds, "bondinfo": bondinfo, "issuers": issuers, "news": news, "macro": macro}
(HERE / "bond_data.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
(HERE / "bond_api_debug.txt").write_text(json.dumps(debug, ensure_ascii=False, indent=1, default=str)[:20000], encoding="utf-8")
if (HERE / "strategy.py").exists():
    print("[+] 포지셔닝 뷰 계산")
    try:
        sys.path.insert(0, str(HERE)); import strategy
        strategy.main()
    except Exception as e:
        print("   (포지셔닝) 건너뜀:", e)
# ---------- AI 시장 코멘트 (comment.py 가 같은 폴더에 있고 내키.txt 에 ANTHROPIC 키가 있을 때만) ----------
if (HERE / "comment.py").exists():
    print("[+] AI 시장 코멘트")
    try:
        sys.path.insert(0, str(HERE)); import comment
        comment.main(force="--force" in sys.argv)
    except Exception as e:
        print("   (코멘트) 건너뜀:", e)
print("\n끝! 이 폴더의 bond_data.json 파일을 Claude 채팅에 올려 주세요.")
