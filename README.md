# Stock Fundamental Data（A 股基本面：巨潮 × 宝塔）

本项目汇总 **巨潮资讯（法定披露）** 与 **Baostock（证券宝）** 的采集脚本、合成流程与 **限流 / 工程** 注意事项。仓库名原计划为 *tock fundamental data*（口误），GitHub 仓库使用更常见的 **`stock-fundamental-data`**。

> **法律声明**：自动化访问与再分发须遵守巨潮网站声明、著作权及监管要求；本仓库仅为技术研究脚本，不构成对第三方站点的使用授权证明。详见下文「合规」。

---

## 研究结论（摘要）

| 来源 | 提供什么 | 典型用途 |
|------|----------|----------|
| **巨潮 CNINFO** | 披露列表 API：公告标题、时间、`adjunctUrl` → 可拼 **PDF 直链**；**列表接口一般不返回 PDF 内文**。 | 事件驱动、溯源、下载财报/问询 PDF。 |
| **Baostock** | **季频结构化**：`query_profit_data` / `query_balance_data` / `query_cash_flow_data` / `query_dupont_data` + `query_stock_basic`。 | 快速 ROE、杜邦、偿债/现金流类**摘要指标**（非完整 XBRL 附注科目表）。 |
| **合并** | 单标的一块 JSON：`cninfo`（近窗披露清单 + PDF 链接）+ `baostock`（多期季度面板）。 | 叙事与量化因子对照；**不解析 PDF 正文**（仅链接）。 |

---

## 目录与脚本

```
scripts/
  cninfo_10_symbols_month_probe.py   # 10 只示例股：巨潮近窗披露全量拉取
  baostock_10_symbols_structured.py # 同上标的：宝塔季频结构化
  merge_cninfo_baostock_10.py        # 合并为单一 merged JSON
  split_merged_json.py                # 大文件按股票拆小（方便编辑器打开）
  probe_cninfo_baostock_fullday.py   # 全市场压力探测：单日巨潮分页 / 全 A 日线逐股
data/cninfo_probe/                   # 脚本输出目录（JSON 默认 gitignore，仅保留 .gitkeep）
```

### 推荐执行顺序

```bash
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt

python scripts/cninfo_10_symbols_month_probe.py --days 30
python scripts/baostock_10_symbols_structured.py
python scripts/merge_cninfo_baostock_10.py
python scripts/split_merged_json.py
```

- **合并结果**：`data/cninfo_probe/merged_10symbols_cninfo_baostock.json`（可能很大，**请用 split 或外部编辑器**）。
- **拆分结果**：`data/cninfo_probe/merged_split/<代码>_<简称>.json` 与 `index.json`。

---

## 限流与稳定性（实测摘要）

### 巨潮 `POST /new/hisAnnouncement/query`

- 分页直到 `rows_collected` 与 `totalAnnouncement` 对齐；服务端 **每页常固定约 30 条**，勿用「计划页数」提前结束。
- 高频连续请求可能出现 **HTTP 504** 等；脚本中采用 **随机微延迟 + 对 429/5xx 指数退避重试**。
- `column=szse` 在巨潮前端语义上覆盖 **沪深京** 全市场检索（与官方页面一致），但 **不等价于** 单独爬每个交易所门户。

### Baostock

- **无 Token**，库侧不限积分；**不等于** 服务端允许无节制并发。
- **全 A 单日 K 线**需对每只股票单独 `query_history_k_data_plus`，**总耗时可十几分钟级**，适合 **盘后批处理**，不适合 IDE 内长时间任务占线。
- 季频 `query_*_data` 单次延迟通常较低；仍建议串行 + 失败重试。

---

## PDF 与「财务全文」

- 巨潮列表里的 `announcementContent` 在多数样本中 **为空**；正文一般在 **`adjunctUrl` 指向的 PDF**（如 `http://static.cninfo.com.cn/finalpage/.../*.PDF`）。
- **本仓库脚本不解析 PDF**。若需报表科目级结构化，请自接 **PDF/XBRL 解析** 或商业数据授权。

---

## 合规与协议链接（公开可查）

- 公开信息页 **免责声明**（含进入网站即视为知悉声明的表述）：见巨潮站点「公开信息」等栏目入口（示例路径含 `commonUrl?url=data%2Fpublic-information`）。
- **APP 隐私政策**（规范个人信息处理）：[`https://static.cninfo.com.cn/cninfoapp/strategy/privacy.html`](https://static.cninfo.com.cn/cninfoapp/strategy/privacy.html)

爬取频率、商用再分发、镜像等请以 **最新官方文本** 为准，必要时向 **深圳证券信息有限公司** 或授权渠道书面确认。

---

## License

Scripts in this repository are provided as **research samples** (MIT-0 / public domain intent: use at your own risk). Data produced by running scripts remains subject to **third-party terms** and **Chinese law**.

---

## 维护者

由研究会话整理推送；/issues 欢迎补全更多数据源或解析管线。
