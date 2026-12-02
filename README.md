# .

**美股隔夜择时、AH 溢价、中证500 期货贴水择时：A股第二十一轮，3 条失败。** 属于 [A股量化失败合集 ashare-failure-archive](https://github.com/runningshark/ashare-failure-archive)。

同一轮的 U04 按登记的标准不是失败，按合集的规矩不公开。

| # | 编号 | 规则 | 结论 | 关键数字 | 档案 |
|---|---|---|---|---|---|
| 144 | U01 | 美股隔夜择时：标普500 前一个交易日涨，A 股当天开盘买沪深300、收盘卖 | 确认失败（显著为负） | 择时超额 −15.65%/年（t = −6.91）；训练段 / 验证段 t −3.76 / −6.57；平移检验 p = 0.816 | [详情](reports/U01_us_overnight_intraday.md) |
| 145 | U02 | AH 溢价：每月在 AH 配对里买 A/H 价格比最低（A 股相对最便宜）的 20% | 确认失败（不显著） | 扣成本后超出全部 AH 配对 A 股等权 +5.01%/年（t = 1.84）；训练段 / 验证段 t 1.46 / 1.12 | [详情](reports/U02_ah_discount.md) |
| 146 | U03 | IC 贴水择时：中证500 期货年化贴水 ≥ 10% 时持有中证500，否则空仓 | 确认失败（显著为负） | 择时超额 −6.53%/年（t = −2.05）；训练段 / 验证段 t −1.79 / −1.09；平移检验 p = 0.963 | [详情](reports/U03_ic_discount_timing.md) |

- 总览：[FAILURE_REPORT.md](FAILURE_REPORT.md)；档案：[reports/](reports/)；登记和代码在 `r21/`（引擎沿用前几轮）
- 日线约 570 MB，不随仓库转发；其余数据从东方财富数据中心（akshare 用的同一个接口）下载。`py verify.py` 第一次运行时自动下载

```bash
git clone https://github.com/runningshark/.
cd .
pip install numpy pandas
py verify.py
```

不构成任何投资建议。
