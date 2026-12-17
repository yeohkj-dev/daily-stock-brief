# 观察清单每日简报

网页：https://yeohkj-dev.github.io/daily-stock-brief/ （历史报告：`archive/`）

GitHub Actions 每个交易日自动跑两次，不依赖任何 Claude 账号，也不用付费：

| 版本 | 美东时间 | 马来西亚时间（冬令时 / 夏令时） | 主要看 |
|---|---|---|---|
| 盘前版 | 约 07:15–09:15 | 约 20:15–22:15 / 19:15–21:15 | 盘前涨跌、昨日表现、隔夜新闻 |
| 收盘版 | 约 16:45–17:45 | 次日约 05:45–06:45 / 04:45–05:45 | 今日涨跌、盘后涨跌、量比、当天新闻 |

GitHub 的排程常常晚 10–60 分钟。周末和美股休市日会自动跳过。

## 每份报告的内容
1. **每日动向**：价格、盘前 / 今日 / 盘后涨跌、5 日、1 月、年初至今、量比
2. **阶段与趋势**：Stage 1–4（按 50 / 200 天线和 200 天线方向判断，均线与 TradingView 核对），中期 / 长期趋势
3. **为何大涨大跌**：涨跌超过门槛的股票，列出最相关的报道、原因类别（财报、指引、评级、订单、并购、融资、监管、板块……），以及和 QQQ / SMH 的对比（跟随大盘还是个股因素）
4. **新闻摘要**：每只股票最近 24 小时的新闻（Yahoo Finance + Google News），中文标题和摘要附英文原文，每条都有发布日期时间

## Telegram 推送
收盘版生成后（马来西亚早上），自动发一份简报到 Telegram：大盘、数据核对结果、每只大涨大跌股票的阶段和主要原因（附新闻时间）、各阶段名单、完整报告链接。
- 需要在 repo 的 **Settings → Secrets and variables → Actions** 加两个 secret：`TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID`（可以和 jlaw-daily-report 用同一个 bot）。
- 想改推哪一版：`config.yml` 的 `telegram:`（close / premarket / both / off）。
- 同一份只发一次；没设 secret 时只是跳过，不影响网站。

## 怎么改
- **改股票清单**：编辑 `watchlist.txt`（一行一个代号），按 Commit。
- **改门槛 / 新闻数量**：编辑 `config.yml`。
- **马上跑一次**：Actions → 观察清单简报 → Run workflow（可选盘前版或收盘版）。
- **没有自动更新时（手动补跑）**：
  1. 打开 https://github.com/yeohkj-dev/daily-stock-brief/actions ，左边点「观察清单简报」
  2. 按 Run workflow ▾ →「谁启动的」**留空**；「版本」选 close（收盘版）或 premarket（盘前版），留空 = 按美东时间自动判断
  3. 按绿色 Run workflow，约 3–5 分钟变绿；再等 1–2 分钟刷新网站
  4. Telegram 只发收盘版，同一天只发一次，手动跑不会重复
  5. 手机 GitHub App 没有这个按钮：用手机浏览器开 github.com（找不到就切「桌面版网站」）
- **休市日**：`tools/stock_brief.py` 里的 `HOLIDAYS`，每年底补下一年。

## 在自己电脑上跑
```
python tools/stock_brief.py --force
```
输出 `docs/index.html`。只用 Python 标准库，不用安装任何东西。

数据来自 TradingView（价格可能延迟约 15 分钟）、Yahoo Finance 和 Google News 的 RSS。中文是机器翻译；"原因"按新闻关键词和大盘对比自动归类，是推断，不保证正确。

**仅供学习，不构成投资建议。**

### 接力定时器（2026-12-02 加入）
GitHub 自己的定时触发（cron）2026-11-27 起常晚 5–13 小时、有时完全不触发，但「Run workflow」都是马上跑。所以 `.github/workflows/relay.yml` 一直接力：每一棒跑约 5 小时 40 分，每分钟看 `.github/relay.py` 的 `SCHEDULE`，到时间、而且那个工作流还没跑过，就用内建的 GITHUB_TOKEN 按它的 Run workflow（带 `source=timer`，工作流把它当成排程，不会像手动那样强制发送）；结束前按自己的 Run workflow 交棒。原本的 cron 保留当后备；relay.yml 的 cron（每 4 小时）只在接力断掉时重新起跑。不用外部服务、不用个人 token（用户不要 cron-job.org）。改排程时间要改 `SCHEDULE`（时区写在每一行，美股相关的用美东）。本机看会做什么：`python .github/relay.py --dry-run`。Actions 页面「接力定时器」应该一直有一个在跑；如果没有，按它的 Run workflow 重新起跑。

### Yahoo 没更新时（2026-12-17 加入）
2026-12-16 盘前版没发：Yahoo 日线里前一天已经有一根、但收盘是空的，程序把它丢掉，以为 Yahoo 落后一天，18 只全部「对不上」→ 不发布。现在：
1. Yahoo 日线最新一天收盘是空的 → 用 Yahoo 报价（`meta.regularMarketPrice`，美东 16:00 以后）的收盘补上，照样和 TradingView 核对（`yahoo_daily()` / `META_FILLED`）。
2. 核对还是不过 → 每 10 分钟重查，最多 `BRIEF_WAIT_TRIES`（预设 4）次；brief.yml 时间上限 70 分钟。
3. 等完对不上的几乎都只是「Yahoo 最新收盘是…」→ 照发，页面和 Telegram 写明只用 TradingView、没交叉核对（`YAHOO_LATE`）。
4. Yahoo 已更新但价格真的不同 → 照旧不发布，网站保留上一份。
