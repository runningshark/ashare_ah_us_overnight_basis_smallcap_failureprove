# -*- coding: utf-8 -*-
"""下载第二十一轮用的数据：
1. A股日线：chenditc/investment_data 的 qlib 格式数据，固定用 2026-12-01 这一版（约 570 MB，核对 SHA-256），解压到 data/qlib_bin；
2. 东方财富数据中心（akshare 用的同一个接口）：公司基本信息（H 股代码）、商誉、业绩报表；另有腾讯港股日线、雅虎美股、中金所每日行情，存到 data/em。
   东方财富的数据没有固定版本，本轮用的那一份的行数和 SHA-256 记在 em_snapshot.txt，重新下载的可能有小的差别。"""
import hashlib, os, sys, tarfile, urllib.request
from emdl import dl

URL = "https://github.com/chenditc/investment_data/releases/download/2026-12-01/qlib_bin.tar.gz"
SHA = "f75568b476c2d9e12d6d2326ac38c9894cd6d90944a12b2373a771ffa6c686a4"
H = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(H, "data"); EM = os.path.join(D, "em")
os.makedirs(EM, exist_ok=True)
if not os.path.exists(os.path.join(D, "qlib_bin", "calendars", "day.txt")):
    f = os.path.join(D, "qlib_bin.tar.gz")
    if not os.path.exists(f):
        print("下载", URL); urllib.request.urlretrieve(URL, f)
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    if h.hexdigest() != SHA: sys.exit("SHA-256 不一致：%s（应为 %s）" % (h.hexdigest(), SHA))
    with tarfile.open(f) as t: t.extractall(D, filter="data")
J = lambda n: os.path.join(EM, n)
import json, gzip, time, re
import concurrent.futures as cf
import pandas as pd
def fetch(u, ref="https://finance.sina.com.cn/", enc="utf8"):
    for k in range(6):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Referer": ref}), timeout=40).read().decode(enc, "ignore")
        except Exception: time.sleep(2 + 4 * k)
    raise RuntimeError(u)
if not os.path.exists(J("orginfo.jsonl.gz")): dl("RPT_F10_ORG_BASICINFO", "SECURITY_CODE,STR_CODEH,SECURITY_NAME_ABBR", "SECURITY_CODE", J("orginfo.jsonl.gz"), workers=2)
if not os.path.exists(J("goodwill.jsonl.gz")): dl("RPT_GOODWILL_STOCKDETAILS", "SECURITY_CODE,NOTICE_DATE,REPORT_DATE,GOODWILL,SUMSHEQUITY,SUMSHEQUITY_RATIO", "SECURITY_CODE,REPORT_DATE,NOTICE_DATE", J("goodwill.jsonl.gz"), workers=2)
if not os.path.exists(J("fin.jsonl.gz")): dl("RPT_LICO_FN_CPD", "SECURITY_CODE,NOTICE_DATE,UPDATE_DATE,REPORTDATE,BASIC_EPS,DEDUCT_BASIC_EPS,PARENT_NETPROFIT,TOTAL_OPERATE_INCOME,WEIGHTAVG_ROE,YSTZ,SJLTZ,BPS,MGJYXJJE,XSMLL,SECURITY_TYPE", "SECURITY_CODE,REPORTDATE", J("fin.jsonl.gz"), "(REPORTDATE>='2007-01-01')", workers=3)
# 港股日线（腾讯，不复权），每只每年一次请求
info = [json.loads(l) for l in gzip.open(J("orginfo.jsonl.gz"), "rt")]
hks = sorted({r["STR_CODEH"].split(".")[0] for r in info if r.get("STR_CODEH")})
os.makedirs(J("hk"), exist_ok=True)
def hk(c):
    f = os.path.join(J("hk"), c + ".json")
    if os.path.exists(f): return
    rows = []
    for y in range(2009, 2027):
        try: b = json.loads(fetch("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=hk%s,day,%d-01-01,%d-12-31,400," % (c, y, y), "https://gu.qq.com/"))
        except Exception: continue
        d = b.get("data") if isinstance(b.get("data"), dict) else {}
        rows += (d.get("hk" + c) or {}).get("day") or []
    json.dump(rows, open(f, "w"))
with cf.ThreadPoolExecutor(4) as ex: list(ex.map(hk, hks))
# 美股（雅虎）
for s in ["^GSPC", "^IXIC", "KWEB", "FXI"]:
    f = J("us_%s.json" % s.replace("^", ""))
    if not os.path.exists(f): open(f, "w").write(fetch("https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=1230768000&period2=1796000000&interval=1d" % urllib.request.quote(s)))
# 中金所每日行情（只留 IF/IH/IC/IM 期货收盘）
os.makedirs(J("cffex"), exist_ok=True)
cal = pd.DatetimeIndex(pd.read_csv(os.path.join(D, "qlib_bin", "calendars", "day.txt"), header=None)[0])
cal = cal[(cal >= "2010-04-16") & (cal <= "2026-11-30")]
def cf_one(d):
    f = os.path.join(J("cffex"), d.strftime("%Y%m%d") + ".json")
    if os.path.exists(f): return
    b = fetch("http://www.cffex.com.cn/sj/hqsj/rtj/%s/%s/%s_1.csv" % (d.strftime("%Y%m"), d.strftime("%d"), d.strftime("%Y%m%d")), enc="gbk")
    out = {}
    for line in b.splitlines()[1:]:
        p = [x.strip() for x in line.split(",")]
        if len(p) > 9 and p[0][:2] in ("IF", "IH", "IC", "IM") and "-" not in p[0] and p[8]: out[p[0]] = float(p[8])
    json.dump(out, open(f, "w"))
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(cf_one, cal))
print("数据就绪")
