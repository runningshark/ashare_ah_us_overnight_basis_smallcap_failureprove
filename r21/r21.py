# -*- coding: utf-8 -*-
"""A股第二十一轮：AH 溢价、美股隔夜、股指期货贴水、小市值加风险剔除。先 py dl21.py 下载数据，再 py r21.py（写 results/results21.json）。
规则见《事先登记_A股第二十一轮.md》。成本、涨跌停、统计量沿用前几轮（engine1）。"""
import json, os, gzip, gc, glob
import numpy as np
import pandas as pd
import engine1 as E1
from engine1 import P, D, T, N, VALID, UNIV, CLOSE, xs_stats, xsec, idx_stats, IDX, T0, TS
from common import H, nw_t, ols_alpha, maxdd, ETF_SIDE, _read, Q

E1.THR = 3.5
XSEC_ANY = """def xsec_any(score, q, freq, low=True, extra=None, cost=1.0):
    rd = rebal_days(freq); rd = rd[rd >= rd[rd < T0].max()] if (rd < T0).any() else rd
    targets = {}
    for r in rd:
        ok = UNIV[r] & ~np.isnan(score[r])
        if extra is not None: ok &= extra[r]
        idx = np.where(ok)[0]
        if len(idx) < 1: continue
        v = score[r, idx]; k = max(1, int(round(q * len(idx))))
        o = np.argsort(v if low else -v, kind="stable")[:k]
        targets[r + 1] = idx[o]
    w = np.zeros(N); net = np.zeros(T); turn = np.zeros(T); bench = np.zeros(T)
    start = min(targets)
    for d in range(start, T - 1):
        if d in targets:
            tg = targets[d]; tw = np.zeros(N)
            can_sell = (VALID[d] & ~P["open_dn"][d]) | (np.arange(N) > -1) & (d > LASTV)
            locked = (w > 0) & ~can_sell
            tw[locked] = w[locked]
            free = max(0.0, 1 - w[locked].sum())
            buyable = np.zeros(N, bool); buyable[tg] = True
            buyable &= VALID[d] & ~P["open_up"][d] & ~locked
            tw[buyable] = free / len(tg)
            # 已经持有、本该继续持有但今天买不进（开盘涨停/停牌）的，保持原仓位
            keep_old = np.zeros(N, bool); keep_old[tg] = True
            keep_old &= (w > 0) & ~buyable & ~locked
            tw[keep_old] = np.minimum(w[keep_old], free / len(tg))
            dw = tw - w
            c = cost * (np.clip(dw, 0, None).sum() * (COMM + SLIP) + np.clip(-dw, 0, None).sum() * (COMM + SLIP + STAMP[d]))
            turn[d] = np.abs(dw).sum() / 2; w = tw
        else:
            c = 0.0
        r = np.nan_to_num(R_OO[d]); r[d > LASTV] = 0.0
        g = float(w @ r)
        net[d] = g - c
        bench[d] = BENCH_OO[d]
        w = w * (1 + r) / (1 + g) if (1 + g) > 0 else w
    return net, bench, turn


"""
exec(XSEC_ANY, E1.__dict__)
xsec_any = E1.xsec_any
CODES = list(P["codes"]); CIDX = {c: i for i, c in enumerate(CODES)}
EM = os.path.join(H, "data", "em")
np.seterr(invalid="ignore", divide="ignore")
RAW = pd.DataFrame(P["raw_close"]).ffill().values
ADJ = CLOSE
MAIN = np.array([c.startswith("sh60") or c.startswith("sz00") for c in CODES])
DPOS = {d: i for i, d in enumerate(D)}
CAL = pd.DatetimeIndex(pd.read_csv(os.path.join(Q, "calendars", "day.txt"), header=None)[0])
CPOS = np.searchsorted(CAL, D)


def rows(name):
    with gzip.open(os.path.join(EM, name), "rt", encoding="utf-8") as f:
        for l in f:
            yield json.loads(l)


def tidx(day):
    k = int(np.searchsorted(D, pd.Timestamp(day[:10])))
    return k if k < T else None


def code_of(s):
    s = str(s)
    return ("sh" if s.startswith("6") else "sz") + s


def idx_field(code, field):
    return _read(code, field, CAL)[CPOS]


def mcap():
    """同第十四轮：股本 = 归母净利润 ÷ 基本每股收益，财报首次公告后才用。"""
    by = {}
    for r in rows("fin.jsonl.gz"):
        c = code_of(r["SECURITY_CODE"])
        if c not in CIDX or not r["NOTICE_DATE"] or not r["REPORTDATE"]: continue
        by.setdefault(CIDX[c], []).append(r)
    K = np.full((T, N), np.nan, np.float32)
    for j, rs in by.items():
        rs.sort(key=lambda r: (r["NOTICE_DATE"], r["REPORTDATE"])); latest = ""
        for r in rs:
            a = tidx(r["NOTICE_DATE"])
            if a is None: continue
            rd = r["REPORTDATE"][:10]
            if rd < latest: continue
            latest = rd
            px, ad = RAW[a, j], ADJ[a, j]; npv, eps = r["PARENT_NETPROFIT"], r["BASIC_EPS"]
            if np.isfinite(px) and np.isfinite(ad) and px > 0 and npv is not None and eps is not None and abs(eps) >= 0.005 and npv * eps > 0:
                K[a, j] = (npv / eps) * px / ad
    return (pd.DataFrame(K).ffill().values * ADJ).astype(np.float32)




# ---------------------------------------------------------------- U01 美股隔夜
def us_series(name):
    d = json.load(open(os.path.join(EM, "us_%s.json" % name)))["chart"]["result"][0]
    ts = pd.to_datetime(d["timestamp"], unit="s").tz_localize("UTC").tz_convert("America/New_York").normalize().tz_localize(None)
    c = pd.Series(d["indicators"]["quote"][0]["close"], index=ts).dropna()
    c = c[~c.index.duplicated(keep="last")]
    return c.pct_change()


def us_signal(name, th=0.0):
    """A 股交易日 t：在 t 之前（美东日期 < t 的北京日期）最后一个收盘的美股交易日的涨跌。"""
    r = us_series(name).dropna(); idx = r.index.values
    k = np.searchsorted(idx, D.values, side="left") - 1          # 美东日期严格早于 A 股日期
    s = np.where(k >= 0, r.values[np.clip(k, 0, None)], np.nan)
    first = r.index[0]
    s[D <= first] = np.nan
    return np.where(np.isfinite(s), (s > th).astype(float), 0.0), np.isfinite(s)


def intraday_stats(pos, code, ok=None, shift=True, side=ETF_SIDE):
    o, c = idx_field(code, "open"), IDX[code]
    r = np.where(np.isfinite(o) & np.isfinite(c) & (o > 0), c / o - 1, 0.0)
    net = pos * r - pos * 2 * side
    sl = slice(T0, T)
    if ok is not None:
        a0 = int(np.argmax(ok)); sl = slice(max(T0, a0), T)
    a, t, b = ols_alpha(net[sl], r[sl])
    def part(lo, hi):
        if hi - lo < 50: return 0.0, float("nan")
        aa, tt_, _ = ols_alpha(net[lo:hi], r[lo:hi]); return float(aa * 244), float(tt_)
    mtr, ttr = part(sl.start, TS); mva, tva = part(max(sl.start, TS), T)
    yrs = (T - sl.start) / 244
    out = dict(mean=float(a * 244), t=float(t), beta=float(b), mean_train=mtr, t_train=ttr, mean_val=mva, t_val=tva,
               ann=float(np.prod(1 + net[sl]) ** (1 / yrs) - 1), idx_ann=float(np.prod(1 + r[sl]) ** (1 / yrs) - 1),
               mdd=maxdd(net[sl]), idx_mdd=maxdd(r[sl]), exposure=float(pos[sl].mean()), start=str(D[sl.start].date()))
    if shift:
        rng = np.random.default_rng(0); cnt = 0
        for _ in range(1000):
            k = int(rng.integers(60, T - 60)); pn = np.roll(pos, k); nn = pn * r - pn * 2 * side
            aa, _, _ = ols_alpha(nn[sl], r[sl], lag=0); cnt += aa >= a
        out["shift_p"] = cnt / 1000
    return out


# ---------------------------------------------------------------- U02 AH
def ah_ratio():
    pairs = {}
    for r in rows("orginfo.jsonl.gz"):
        h = r.get("STR_CODEH"); c = code_of(r["SECURITY_CODE"])
        if h and c in CIDX: pairs[CIDX[c]] = h.split(".")[0]
    ratio = np.full((T, N), np.nan, np.float32)
    for j, h in pairs.items():
        f = os.path.join(EM, "hk", h + ".json")
        if not os.path.exists(f): continue
        rows_ = json.load(open(f))
        if not rows_: continue
        s = pd.Series({pd.Timestamp(x[0]): float(x[2]) for x in rows_}).sort_index()
        s = s.reindex(D).ffill(limit=5).values
        ratio[:, j] = np.where(VALID[:, j] & (s > 0), RAW[:, j] / s, np.nan)
    return ratio, len(pairs)


# ---------------------------------------------------------------- U03 期货贴水
def third_friday(y, m):
    d = pd.Timestamp(y, m, 1); f = d + pd.Timedelta(days=(4 - d.weekday()) % 7)
    return f + pd.Timedelta(days=14)


def basis(prefix, code):
    """主力 = 离到期最近、还没到交割月第三个星期五的合约。期货收盘来自中金所每日行情；指数用不复权点位（qlib 的指数收盘 ÷ factor）。"""
    lvl = idx_field(code, "close") / idx_field(code, "factor")
    out = np.full(T, np.nan)
    for t in range(T):
        d = D[t]; f = os.path.join(EM, "cffex", d.strftime("%Y%m%d") + ".json")
        if not os.path.exists(f) or not np.isfinite(lvl[t]): continue
        px = json.load(open(f)); best = None
        for c, v in px.items():
            if not c.startswith(prefix): continue
            y, m = 2000 + int(c[2:4]), int(c[4:6]); exp = third_friday(y, m)
            if d >= exp: continue
            if best is None or exp < best[0]: best = (exp, v)
        if best: out[t] = (best[1] / lvl[t] - 1) * 365 / max((best[0] - d).days, 1)
    return out


NAMES = {"U01": "美股隔夜择时", "U02": "AH 溢价（A 股相对便宜）", "U03": "IC 贴水择时", "U04": "小市值剔除风险股"}


def main():
    R = {}

    def put(key, st, variants, timing, kind):
        st["variants"] = variants
        st["verdict"], st["criteria"] = E1.verdict(st, variants, timing); st["kind"] = kind; st["name"] = NAMES[key]; R[key] = st
        print(key, NAMES[key], st["verdict"], "超额 %+.2f%%/年 t %.2f 训练 %.2f 验证 %.2f" % (100 * st["mean"], st["t"], st["t_train"], st["t_val"]),
              "平移 p %.3f" % st["shift_p"] if "shift_p" in st else "", {k: round(v["t"], 2) for k, v in variants.items()}, flush=True)

    # U01
    p, ok = us_signal("GSPC"); pk, okk = us_signal("KWEB"); p1, _ = us_signal("GSPC", 0.01)
    st = intraday_stats(p, "sh000300"); st["t_cost2"] = intraday_stats(p, "sh000300", shift=False, side=2 * ETF_SIDE)["t"]
    z = intraday_stats(p, "sh000300", shift=False, side=0.0); st["mean_cost0"], st["t_cost0"] = z["mean"], z["t"]
    V = {"用 KWEB": intraday_stats(pk, "sh000300", ok=okk, shift=False), "标普涨 >1%": intraday_stats(p1, "sh000300", shift=False),
         "中证1000": intraday_stats(p, "sh000852", shift=False)}
    put("U01", st, {k: {kk: v[kk] for kk in ("mean", "t")} for k, v in V.items()}, True, "intraday")

    # U02
    ratio, npair = ah_ratio(); AH = np.isfinite(ratio)
    print("AH 配对", npair, "有港股价格的平均每天", int(AH[T0:].sum(1).mean()), flush=True)
    ONE = np.ones((T, N), np.float32)
    def ah(q, f="M", start=None, c=1.0):
        ex = AH.copy()
        if start: ex[: np.searchsorted(D, pd.Timestamp(start))] = False
        net, _, turn = xsec_any(ratio, q, f, True, extra=ex, cost=c)
        bn, _, _ = xsec_any(ONE, 1.0, f, True, extra=ex, cost=c)
        return net, bn, turn
    st = xs_stats(*ah(0.2)); st["t_cost2"] = xs_stats(*ah(0.2, c=2.0))["t"]; z = xs_stats(*ah(0.2, c=0.0)); st["mean_cost0"], st["t_cost0"] = z["mean"], z["t"]
    V = {"最低 10%": xs_stats(*ah(0.1)), "每周": xs_stats(*ah(0.2, "W")), "沪港通以后": xs_stats(*ah(0.2, start="2014-11-17"))}
    put("U02", st, {k: {kk: v[kk] for kk in ("mean", "t")} for k, v in V.items()}, False, "xsec_ah")
    del ratio, AH; gc.collect()

    # U03
    bic = basis("IC", "sh000905"); bif = basis("IF", "sh000300")
    print("IC 基差有值天数", int(np.isfinite(bic).sum()), "IF", int(np.isfinite(bif).sum()), flush=True)
    pos = lambda b, th: np.where(np.isfinite(b), (b <= th).astype(float), 0.0)
    p3 = pos(bic, -0.10)
    st = idx_stats(p3, code="sh000905", delay=1); st["t_cost2"] = idx_stats(p3, code="sh000905", delay=1, side=2 * ETF_SIDE, shift=False)["t"]
    z = idx_stats(p3, code="sh000905", delay=1, side=0.0, shift=False); st["mean_cost0"], st["t_cost0"] = z["mean"], z["t"]
    V = {"阈值 −5%": idx_stats(pos(bic, -0.05), code="sh000905", delay=1, shift=False), "阈值 −15%": idx_stats(pos(bic, -0.15), code="sh000905", delay=1, shift=False),
         "IF 和沪深300": idx_stats(pos(bif, -0.10), code="sh000300", delay=1, shift=False)}
    put("U03", st, {k: {kk: v[kk] for kk in ("mean", "t")} for k, v in V.items()}, True, "index")

    # U04
    MC = mcap()
    loss = np.full((T, N), np.nan, np.float32)
    for r in rows("fin.jsonl.gz"):
        if not r["NOTICE_DATE"] or not r["REPORTDATE"] or r["REPORTDATE"][5:10] != "12-31" or r["PARENT_NETPROFIT"] is None: continue
        c = code_of(r["SECURITY_CODE"]); t = tidx(r["NOTICE_DATE"])
        if c in CIDX and t is not None: loss[t, CIDX[c]] = 1.0 if r["PARENT_NETPROFIT"] < 0 else 0.0
    loss = pd.DataFrame(loss).ffill().to_numpy() == 1.0
    gw = np.full((T, N), np.nan, np.float32)
    for r in rows("goodwill.jsonl.gz"):
        if not r.get("NOTICE_DATE") or r.get("GOODWILL") is None or not r.get("SUMSHEQUITY"): continue
        c = code_of(r["SECURITY_CODE"]); t = tidx(r["NOTICE_DATE"])
        if c in CIDX and t is not None: gw[t, CIDX[c]] = r["GOODWILL"] / r["SUMSHEQUITY"] if r["SUMSHEQUITY"] > 0 else 9.9
    gw = pd.DataFrame(gw).ffill().to_numpy(); hig = np.nan_to_num(gw) >= 0.30
    print("剔除比例（股票池内）亏损 %.3f 高商誉 %.3f" % (loss[T0:][UNIV[T0:]].mean(), hig[T0:][UNIV[T0:]].mean()), flush=True)
    sc = lambda drop: np.where(drop, np.nan, MC).astype(np.float32)
    s_all = sc(loss | hig)
    st = xs_stats(*xsec(s_all, 0.1, "M", True)); st["t_cost2"] = xs_stats(*xsec(s_all, 0.1, "M", True, cost=2.0))["t"]
    z = xs_stats(*xsec(s_all, 0.1, "M", True, cost=0.0)); st["mean_cost0"], st["t_cost0"] = z["mean"], z["t"]
    V = {"只剔除亏损": xs_stats(*xsec(sc(loss), 0.1, "M", True)), "只剔除高商誉": xs_stats(*xsec(sc(hig), 0.1, "M", True)),
         "20%": xs_stats(*xsec(s_all, 0.2, "M", True))}
    put("U04", st, {k: {kk: v[kk] for kk in ("mean", "t")} for k, v in V.items()}, False, "xsec")

    os.makedirs(os.path.join(H, "results"), exist_ok=True)
    json.dump(R, open(os.path.join(H, "results", "results21.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda o: bool(o) if isinstance(o, np.bool_) else float(o))


if __name__ == "__main__":
    main()
