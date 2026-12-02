# -*- coding: utf-8 -*-
"""从 r21/results/results21.json 生成 reports/、table_rows.md 和 expected.json。数字全部从结果文件读，不手填。"""
import json, os

H = os.path.dirname(os.path.abspath(__file__))
REPO = "https://github.com/runningshark/ashare_ah_us_overnight_basis_smallcap_failureprove"
ARCH = "https://github.com/runningshark/ashare-failure-archive"
R = json.load(open(os.path.join(H, "r21", "results", "results21.json"), encoding="utf-8"))
RN, RNAME, OFF, NTOT, LAST, THRS = 21, "第二十一轮", 143, 147, "U04", "3.5"
DATA_LINE = ("- 数据：A 股日线和指数同前几轮（chenditc/investment_data 2026-12-01 版，核对 SHA-256），2010-01-01 到 2026-11-30；训练段到 2018 年底。"
             "AH 配对来自东方财富公司基本信息，港股日线来自腾讯行情，美股来自雅虎财经，股指期货来自中金所每日行情，`r21/dl21.py` 下载；行数和 SHA-256 在 `r21/em_snapshot.txt`。")
DEFECTS = ["- 这些外部数据都会更新，没有固定版本。AH 配对是今天的名单，有幸存者偏差。",
           "- 第一次运行时 U03 的基差算错了（用了 qlib 归一化过的指数点位，而且新浪缺了很多合约），结果是空的；改成不复权点位、期货改用中金所每日行情以后重跑。U01、U02 的代码和结果没有变。"]
META = {
 "U01": ("us_overnight_intraday", "美股隔夜择时：标普500 前一个交易日涨，A 股当天开盘买沪深300、收盘卖",
         "A 股开盘前美股刚收盘，“美股涨了今天就做多”是很多人的习惯。",
         ["择时超额（对沪深300 开盘到收盘收益回归的截距）{mean}（t = {t}），显著为负；训练段 {mean_train}、验证段 {mean_val}；平移检验 p = {shift_p}。",
          "不扣成本是 {mean_cost0}（t {t_cost0}），接近零：美股涨跌对 A 股开盘以后的走势没有预测力，开盘价已经反映了隔夜消息；扣掉每天一买一卖的成本就显著为负。用中概 ETF（{v_用 KWEB}）、只在标普涨超过 1% 时（{v_标普涨 >1%}）、中证1000（{v_中证1000}）都显著为负。"]),
 "U02": ("ah_discount", "AH 溢价：每月在 AH 配对里买 A/H 价格比最低（A 股相对最便宜）的 20%",
         "同一家公司 A 股长期比 H 股贵；互联互通以后，“A 股相对 H 股便宜的会补涨”是常见的说法。",
         ["扣成本后超出全部 AH 配对 A 股等权 {mean}（t = {t}），没到 2；不扣成本 {mean_cost0}（t {t_cost0}）。训练段 {mean_train}（t {t_train}）、验证段 {mean_val}（t {t_val}），都为正但都不显著。",
          "扣成本后年化 {ann}，全部 AH 配对 A 股等权 {bench_ann}，最大回撤 {mdd}。最低 10%（{v_最低 10%}，t {v_t_最低 10%}）、每周（{v_每周}，t {v_t_每周}）略强，沪港通以后（{v_沪港通以后}）更弱。方向和说法一致，但配对只有一百多对，统计上不够。"]),
 "U03": ("ic_discount_timing", "IC 贴水择时：中证500 期货年化贴水 ≥ 10% 时持有中证500，否则空仓",
         "中证500 期货长期贴水，主要来自对冲盘被迫做空；贴水特别深常被当作“市场过度悲观、该抄底”的信号。",
         ["择时超额（对中证500 回归的截距）{mean}（t = {t}），为负；训练段 {mean_train}、验证段 {mean_val}；平移检验 p = {shift_p}。",
          "持仓时间约 {exposure}，策略年化 {ann}，中证500 {idx_ann}；最大回撤 {mdd}（中证500 {idx_mdd}）。阈值 −5%（{v_阈值 −5%}）、−15%（{v_阈值 −15%}）、IF 和沪深300（{v_IF 和沪深300}）都为负：深贴水以后指数继续跌，贴水反映的是真实的下跌预期。"]),
}
REMAIN = {}
EXTRA = {}
KIND_NAME = {"event": "事件类", "event_cc": "事件类（收盘买卖）", "xsec": "横截面类", "index": "指数类", "intraday": "日内择时类", "xsec_ah": "横截面类（AH 配对内）"}
CRIT = {"event": ["扣成本后 t ≥ " + THRS, "训练段、验证段 t 都 ≥ 2", "成本翻倍后 t ≥ 2", "变体全部为正"]}
CRIT["xsec"] = CRIT["event_cc"] = CRIT["event"]; CRIT["index"] = CRIT["intraday"] = CRIT["event"] + ["平移检验 p ≤ 0.01"]; CRIT["xsec_ah"] = CRIT["event"]


def pct(x, d=2, plus=True):
    s = ("%+." + str(d) + "f%%") % (100 * x) if plus else ("%." + str(d) + "f%%") % (100 * x)
    return s.replace("-", "−")


def tf(x): return ("%.2f" % x).replace("-", "−")


def headline(k, v):
    if v["kind"] in ("event", "event_cc"):
        s = "每笔超出随手进场 %s（t = %s）" % (pct(v["mean"]), tf(v["t"]))
    elif v["kind"] == "xsec_ah":
        s = "扣成本后超出全部 AH 配对 A 股等权 %s/年（t = %s）" % (pct(v["mean"]), tf(v["t"]))
    elif v["kind"] == "xsec":
        s = "扣成本后超出等权全市场 %s/年（t = %s）" % (pct(v["mean"]), tf(v["t"]))
    elif k == "D06":
        s = "扣成本后对沪深300 回归的超额 %s/年（t = %s）" % (pct(v["mean"]), tf(v["t"]))
    else:
        s = "择时超额 %s/年（t = %s）" % (pct(v["mean"]), tf(v["t"]))
    s += "；训练段 / 验证段 t %s / %s" % (tf(v["t_train"]), tf(v["t_val"]))
    if "shift_p" in v: s += "；平移检验 p = %.3f" % v["shift_p"]
    return s


def tag(k, v):
    if v["t"] <= -2: return "确认失败（显著为负）"
    if v["mean"] < 0: return "确认失败（为负）"
    if v["t_val"] < 0: return "确认失败（验证段为负）"
    return "确认失败（不显著）"


def fmtdict(k, v):
    f = {}
    for kk, x in v.items():
        if isinstance(x, float):
            if kk in ("t", "t_train", "t_val", "t_cost2", "t_cost0", "beta"): f[kk] = tf(x)
            elif kk == "shift_p": f[kk] = "%.3f" % x
            elif kk == "turnover": f[kk] = "%.0f" % x
            elif kk in ("win", "exposure"): f[kk] = pct(x, 0, False)
            elif kk in ("gross_on", "gross_day"): f[kk] = pct(x)
            else: f[kk] = pct(x)
    f["med"] = pct(v.get("med_net", 0))
    if "trades" in v: f["trades"] = str(int(v["trades"]))
    f["n"] = str(int(v.get("n", 0)))
    if v["kind"] not in ("event", "event_cc"):
        for kk in ("mean", "mean_train", "mean_val", "mean_cost0"): f[kk] += "/年"
    for name, z in v["variants"].items():
        f["v_" + name] = pct(z["mean"]) + ("/年" if v["kind"] not in ("event", "event_cc") else "")
        f["v_t_" + name] = tf(z["t"])
    return f


def table(k, v):
    rows = []
    if v["kind"] in ("event", "event_cc"):
        rows += [("每笔超出随手进场（按进场日平均）", "**%s**（t = %s）" % (pct(v["mean"]), tf(v["t"]))),
                 ("训练段 / 验证段", "%s（t %s）/ %s（t %s）" % (pct(v["mean_train"]), tf(v["t_train"]), pct(v["mean_val"]), tf(v["t_val"]))),
                 ("每笔净收益（扣成本）", "平均 %s，中位数 %s" % (pct(v["net"]), pct(v["med_net"]))),
                 ("不扣成本 / 同期随手进场", "%s / %s" % (pct(v["gross"]), pct(v["bench"]))),
                 ("胜率（净收益 > 0）", pct(v["win"], 1, False)),
                 ("交易笔数 / 有交易的天数", "%d / %d" % (v["n"], v["days"]))]
    elif v["kind"] in ("xsec", "xsec_ah"):
        lab = "全部 AH 配对 A 股等权" if v["kind"] == "xsec_ah" else "等权全市场"
        rows += [("扣成本后超出" + lab, "**%s/年**（t = %s）" % (pct(v["mean"]), tf(v["t"]))),
                 ("训练段 / 验证段", "%s（t %s）/ %s（t %s）" % (pct(v["mean_train"]), tf(v["t_train"]), pct(v["mean_val"]), tf(v["t_val"]))),
                 ("扣成本后年化 / " + lab, "%s / %s" % (pct(v["ann"]), pct(v["bench_ann"]))),
                 ("最大回撤", pct(v["mdd"], 1)),
                 ("每年换手（单边）", "%.1f 倍" % v["turnover"])]
    else:
        rows += [("择时超额（对指数回归的截距）", "**%s/年**（t = %s）" % (pct(v["mean"]), tf(v["t"]))),
                 ("训练段 / 验证段", "%s（t %s）/ %s（t %s）" % (pct(v["mean_train"]), tf(v["t_train"]), pct(v["mean_val"]), tf(v["t_val"]))),
                 ("年化 / 一直持有", "%s / %s" % (pct(v["ann"]), pct(v["idx_ann"]))),
                 ("最大回撤 / 一直持有", "%s / %s" % (pct(v["mdd"], 1), pct(v["idx_mdd"], 1))),
                 ("平均仓位", pct(v["exposure"], 1, False))]
        if "shift_p" in v: rows.append(("平移检验", "p = %.3f" % v["shift_p"]))
    unit0 = "" if v["kind"] in ("event", "event_cc") else "/年"
    rows.append(("不扣成本 / 成本翻倍", "%s%s（t %s）/ t %s" % (pct(v["mean_cost0"]), unit0, tf(v["t_cost0"]), tf(v["t_cost2"]))))
    unit = "" if v["kind"] in ("event", "event_cc") else "/年"
    rows.append(("邻近变体", "；".join("%s %s%s（t %s）" % (n, pct(z["mean"]), unit, tf(z["t"])) for n, z in v["variants"].items())))
    return "| 项目 | 复核结果 |\n|---|---|\n" + "\n".join("| %s | %s |" % r for r in rows)


def method(v):
    if v["kind"] == "intraday":
        return ("每个 A 股交易日开盘买、收盘卖（只在信号为真的日子），ETF 每边成本 0.05%，一天来回 0.10%。策略每天净收益对指数当天“开盘到收盘”收益回归的截距（年化 244 天），Newey-West 10 阶 t；"
                "平移检验：仓位序列循环平移 1000 次，p = 平移后截距不小于真实值的比例。")
    if v["kind"] == "xsec_ah":
        return ("每月最后一个交易日收盘，在有港股价格的 AH 配对 A 股里按 A/H 价格比排序，下一个交易日开盘调仓，只做多一组、等权；停牌和开盘跌停的卖不出、开盘涨停的买不进。"
                "基准是同样规则下全部 AH 配对 A 股等权。每天扣成本后的收益差，均值和 Newey-West 10 阶 t，年化按 244 天。")
    if v["kind"] == "index" and v.get("name", "").startswith("IC"):
        return ("中证500 收盘点位，收盘出信号、晚一个交易日按收盘成交，ETF 成本每边 0.05%。策略每天净收益对中证500 每天收益回归的截距（年化 244 天），Newey-West 10 阶 t；"
                "平移检验：仓位序列循环平移 1000 次，p = 平移后截距不小于真实值的比例。")
    if v["kind"] == "event_cc":
        return ("信号当天收盘买、按持有期收盘卖（收盘涨停的买不进，收盘跌停或停牌的卖不出、顺延）。每笔交易扣成本后的收益，减去同一段时间（同样的收盘到收盘）全股票池等权的收益，叫“超出随手进场”。同一天进场的几笔先平均，"
                "再对每天的平均值算均值和 Newey-West 10 阶 t。")
    if v["kind"] == "event":
        return ("明天开盘买、按持有期开盘卖（开盘涨停的买不进，开盘跌停或停牌的卖不出、顺延）。每笔交易扣成本后的收益，减去同一段时间（同样的开盘到开盘）全股票池等权的收益，叫“超出随手进场”。同一天进场的几笔先平均，"
                "再对每天的平均值算均值和 Newey-West 10 阶 t。")
    if v["kind"] == "xsec":
        return ("月末（或周末）收盘排序，下一个交易日开盘调仓，只做多一组、等权；停牌和开盘跌停的卖不出、开盘涨停的买不进。"
                "每天扣成本后的收益减去全股票池等权的收益，均值和 Newey-West 10 阶 t，年化按 244 天。")
    return (("中证1000" if v.get("code") == "sh000852" else "沪深300") + " 收盘点位，收盘出信号、按收盘成交，ETF 成本每边 0.05%。策略每天净收益对同一个指数每天收益回归的截距（年化 244 天），"
            "Newey-West 10 阶 t" + ("；平移检验：仓位序列循环平移 1000 次，p = 平移后截距不小于真实值的比例。" if v["kind"] == "index" and "shift_p" in v else "。"))


def reasons(k, v):
    f = fmtdict(k, v); lines = []
    for s in META[k][3]:
        for kk in sorted(f, key=len, reverse=True): s = s.replace("{" + kk + "}", f[kk])
        assert "{" not in s, s
        lines.append(s)
    names = CRIT[v["kind"]]; c = v["criteria"]
    lines.append("按登记的标准：" + "；".join(("满足" if ok else "不满足") + "“" + n + "”" for n, ok in zip(names, c)) + "。")
    return "\n".join("%d. %s" % (i + 1, s) for i, s in enumerate(lines))


CMD = "```bash\ngit clone %s\ncd %s\npip install numpy pandas\npy verify.py\n```" % (REPO, REPO.rsplit("/", 1)[1])


def fname(k): return "%s_%s.md" % (k, META[k][0])


def report(k, v):
    no = int(k[1:])
    txt = ["# %d · %s · %s" % (OFF + int(k[1:]), k, META[k][1]), "",
           "属于 [A股量化失败合集](%s)。来自A股%s，总览见 [FAILURE_REPORT.md](../FAILURE_REPORT.md)。" % (ARCH, RNAME), "",
           "## 一句话结论", "", headline(k, v) + "。" + tag(k, v) + "。", "",
           "## 原始声称", "", "- 出处：" + META[k][2] + "", "",
           "## 复核方法", "",
           "- 被检验的规则：%s。" % META[k][1],
           DATA_LINE,
           "- 股票池：沪深主板、创业板、科创板，上市满 60 个交易日，当天有成交。T+1；开盘涨停买不进，开盘跌停或停牌卖不出、顺延。",
           "- 成本：每边佣金 0.025% + 滑点 0.10%，卖出加印花税（2023-08-28 起 0.05%，之前 0.10%）；指数类按 ETF 每边 0.05%。",
           "- 统计（%s）：%s" % (KIND_NAME[v["kind"]], method(v)),
           "- 规则、参数、通过标准在计算任何收益之前写进了[《事先登记_A股" + RNAME + "》](../r%d/事先登记_A股%s.md)，SHA-256 在 [r%d/登记哈希.txt](../r%d/登记哈希.txt)。" % (RN, RNAME, RN, RN), "",
           "## 实际数字", "", table(k, v), "",
           "## 失败原因", "", reasons(k, v), "",
           "## 剩下的东西", "", REMAIN.get(k, "没有。" if v["t"] < 2 else "见上面的变体；没有达到登记的门槛。"), "",
           "## 复现命令", "", CMD, "",
           "## 已知缺陷 / 未验证部分", "",
           "- 没有 ST 标记：ST 股的涨跌停是 5%，这里按 10% 认，ST 股“开盘涨停买不进”会认漏。",
           "- 滑点 0.10% 是假设，没有考虑排队和容量。",
           EXTRA.get(k, ""),
           *DEFECTS,
           "- A股合集累计登记 %d 个主检验（A01–%s），t 的门槛 %s。" % (NTOT, LAST, THRS), "", "不构成任何投资建议。", ""]
    return "\n".join(txt)


rows = []
os.makedirs(os.path.join(H, "reports"), exist_ok=True)
for k, v in R.items():
    if v["verdict"] != "失败": continue
    open(os.path.join(H, "reports", fname(k)), "w", encoding="utf-8").write(report(k, v))
    rows.append("| %d | %s | %s | %s | %s | [详情](reports/%s) |" % (OFF + int(k[1:]), k, META[k][1], tag(k, v), headline(k, v), fname(k)))
TAB = "| # | 编号 | 规则 | 结论 | 关键数字 | 档案 |\n|---|---|---|---|---|---|\n" + "\n".join(rows)
open(os.path.join(H, "r%d" % RN, "table_rows.md"), "w", encoding="utf-8").write(TAB + "\n")
exp = {k: {"no": OFF + int(k[1:]), "value": v["mean"], "t": v["t"]} for k, v in R.items() if v["verdict"] == "失败"}
json.dump(exp, open(os.path.join(H, "expected.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("写了 %d 份档案" % len(R))
