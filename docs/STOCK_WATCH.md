# A 股实时盯盘（本机 + 钉钉群）

面向自选股 **铂科新材 / 乔锋智能 / 斯达半导**，交易时段内约 **1 秒**刷新行情，**异动 / 板块轮动 / 资金流向** 推送到钉钉群。

## 能力说明

| 功能 | 说明 |
|------|------|
| 自选股行情 | 东方财富 `push2` 接口，默认 1s 轮询（仅 3 只，不拉全市场） |
| 异动提醒 | 60 秒内涨跌超阈值、涨速、量比（可在 `config/stock_watch.yaml` 调） |
| 板块轮动 | 行业板块主力净流入排名变化（默认 30s 拉一次） |
| 资金流向 | 定时简报：净流入 Top5 / 净流出 Top5 行业 |
| 钉钉推送 | 复用 `.env` 中 `DINGTALK_GROUP_WEBHOOK` |

**说明**：数据为东方财富网页同源接口，属于 **Level-1 准实时**，非交易所逐笔；高频全市场抓取可能触发限流，本方案已对板块接口降频。

## 配置钉钉群机器人

1. 钉钉群 → 设置 → 智能群助手 → 添加 **自定义机器人**
2. 安全设置若要求 **自定义关键词**，填 `盯盘`（或与 `.env` 中 `DINGTALK_WEBHOOK_KEYWORD` 一致）
3. 复制 Webhook 到 `.env`：

```bash
DINGTALK_GROUP_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=...
DINGTALK_WEBHOOK_KEYWORD=盯盘
```

## 运行

### 方式 A：macOS 定时任务（推荐，不用每天手动开）

安装一次后：

- **工作日 9:25** 自动启动盯盘，**15:10** 自动停止  
- **登录后** 自动常驻钉钉对话（`@大牛创造者` 改自选）

```bash
cd /Users/henaichishuge/Documents/AI_cursor
chmod +x scripts/install_stock_watch_launchd.sh
./scripts/install_stock_watch_launchd.sh
```

验证：`launchctl list | grep ai_cursor`  
日志：`logs/stock-watch.log`、`logs/dingtalk-bot.log`  
卸载：`./scripts/uninstall_stock_watch_launchd.sh`

**注意**：电脑需在工作日 **9:25 前开机并登录**；休眠/关机期间不会推送。

### 方式 B：手动

```bash
cd /Users/henaichishuge/Documents/AI_cursor
source .venv/bin/activate
python scripts/run_stock_watch.py          # 盯盘推送
python scripts/run_dingtalk_only.py      # 可选：群里对话
```

交易时段（北京时间 9:30–11:30、13:00–15:00）外进程会休眠，不请求行情。

### 收盘后怎么测试？

不启动长驻进程，只跑**一次**拉数 + 钉钉推送（自选股收盘价 + 板块资金流向）：

```bash
python scripts/run_stock_watch.py --test
```

群里应收到「【收盘测试】」消息。异动/板块轮动类告警需在**交易时段**运行正式命令才会触发（收盘后涨速一般为 0）。

## 在群里 @小牛 管理自选（实时生效）

需启动 **钉钉 Stream 机器人服务**（收消息）。终端忙时可用轻量脚本（不占 8000 端口）：

```bash
python scripts/run_dingtalk_only.py
```

完整搭建步骤见 [DINGTALK_SETUP.md](DINGTALK_SETUP.md)。

在群里 @小牛 发送：

| 指令 | 示例 |
|------|------|
| 加自选 | `加自选 宁德时代` / `加自选 300750` |
| 删自选 | `删自选 斯达半导` / `删自选 603290` |
| 自选列表 | `自选列表` |
| 帮助 | `自选帮助` |

修改会写入 `config/stock_watch.yaml`；正在运行的 `run_stock_watch.py` 约 **1 秒内热加载**，无需重启。

### 股票智能问答（可选）

在 `.env` 配置 OpenAI 兼容大模型（示例 DeepSeek）：

```bash
STOCK_AI_API_KEY=sk-...
STOCK_AI_BASE_URL=https://api.deepseek.com/v1
STOCK_AI_MODEL=deepseek-chat
```

重启 `run_dingtalk_only.py` 后，除「加自选」等固定指令外，可直接 @ 提问，例如：

- `铂科新材今天走势怎么样？`
- `分析一下自选里哪只更强`
- `300811 和半导体板块资金如何`

机器人会先拉东方财富实时行情与板块资金，再交给大模型整理回复（**不构成投资建议**）。未配置 API Key 时仍会提示如何开启，自选指令不受影响。

注意：仅 **Webhook 自定义机器人** 只能发不能收；对话请用开放平台应用机器人（已配置 `DINGTALK_CLIENT_ID`）。

### @ 了机器人没回复？

1. **本机必须先跑着对话服务**（只跑盯盘不够）：
   ```bash
   ./scripts/run_bot.sh
   ```
   或 `uvicorn app.main:app --host 0.0.0.0 --port 8000`，窗口不要关。
2. 群里 @ 的 **「小牛1号」** 必须与 `.env` 里 `DINGTALK_CLIENT_ID` 是**同一个钉钉应用**；Webhook 自定义机器人不能对话。
3. 钉钉开放平台 → 机器人 → 消息接收选 **Stream 模式**，应用已发布并安装到企业，机器人已拉进群。
4. 看终端是否出现 `钉钉收到消息`；没有则是应用/群配置问题，有但不回则是回复接口报错（看日志）。

## 调参

编辑 `config/stock_watch.yaml`：

- `refresh.quotes_sec`：行情间隔（默认 1）
- `refresh.sector_flow_sec`：板块资金（默认 30，不建议低于 15）
- `alerts.price_change_pct` / `speed_pct` / `volume_ratio`：异动灵敏度
- `watchlist`：增删自选股（`market`: `sz` 或 `sh`）

## 后续可升级

- **Tushare Pro / 券商 API**：更稳定、可商用，适合长期 7×24 跑在服务器
- **Level-2**：大单监控需付费行情
- **macOS 菜单栏 / Web 看板**：在现有数据层上叠 UI
