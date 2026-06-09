# 钉钉 A 股盯盘助手

> 作者：[shutiao165-tech](https://github.com/shutiao165-tech)  
> 仓库：https://github.com/shutiao165-tech/dingtalk-stock-watch

在 macOS 本机运行的 **A 股自选股盯盘工具**：交易时段约每秒刷新行情，将 **【1 分钟倍量涨/跌】** 推送到钉钉群；在群里 `@机器人` 可随时加删自选，约 1 秒内生效。

**行情数据**来自东方财富网页同源接口（Level-1 准实时），**不构成投资建议**。

---

## 功能一览

| 功能 | 说明 |
|------|------|
| 实时盯盘 | 仅监控自选股，默认 1 秒刷新 |
| 倍量告警 | 1 分钟成交量达上分钟 N 倍 + 涨跌幅达标时推送 |
| 钉钉对话 | 群里加/删自选、查看列表、测试推送 |
| 定时运行 | macOS launchd：工作日 9:25 启动、15:10 停止 |
| 就绪通知 | 每个交易日 9:25 推送「盯盘就绪」 |
| 收盘复盘 | 15:10 后推送当日自选总结（可配置） |
| Cursor Skill | 内置 **「钉钉盯盘助手」** 技能，AI 可协助安装与排错 |

---

## 环境要求

- **系统**：macOS（launchd 定时任务；Linux 可手动运行，无 launchd）
- **Python**：3.11+（推荐 3.14）
- **钉钉**：开放平台企业内部应用 + Stream 机器人（见 [docs/DINGTALK_SETUP.md](docs/DINGTALK_SETUP.md)）
- **网络**：能访问东方财富、钉钉 API

---

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/shutiao165-tech/dingtalk-stock-watch.git ~/stock-watch
cd ~/stock-watch
```

> **重要**：请放在 `~/stock-watch` 等用户目录。**不要**放在 `Desktop` 或 `Documents`，否则 macOS 的 launchd 无法访问，定时任务会失败。

### 2. 安装依赖

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置钉钉

```bash
cp .env.example .env
```

编辑 `.env`，填入钉钉开放平台的 **Client ID** 与 **Client Secret**。详细步骤见 [docs/DINGTALK_SETUP.md](docs/DINGTALK_SETUP.md)。

### 4. 配置自选股（可选，也可稍后在群里加）

```bash
cp config/stock_watch.yaml.example config/stock_watch.yaml
# 按需编辑 watchlist 和 alerts
```

### 5. 启动

```bash
bash scripts/start_now.sh
```

在目标钉钉群里 **@你的机器人**，发送：

```text
自选列表
```

收到回复即表示推送群已绑定。可再发 `测试推送` 验证告警通道。

### 6. 开机自启（推荐）

```bash
bash scripts/install_stock_watch_launchd.sh
```

卸载：`bash scripts/uninstall_stock_watch_launchd.sh`

---

## 群里常用指令

| 指令 | 示例 |
|------|------|
| 加自选 | `加自选 宁德时代` / `加自选 300750` |
| 删自选 | `删自选 贵州茅台` |
| 自选列表 | `自选列表` |
| 测试推送 | `测试推送` |
| 帮助 | `自选帮助` |

修改自选后约 **1 秒**自动生效，无需重启盯盘进程。

---

## 告警调参

编辑 `config/stock_watch.yaml` 中 `alerts` 段，常用项：

```yaml
alerts:
  minute_vp_enabled: true          # 开启 1 分钟倍量告警
  minute_vp_multiple: 1.3          # 成交量倍数阈值
  minute_vp_min_abs_pct: 0.12      # 分钟涨跌幅下限（%）
  minute_intrabar_pct: 0.5         # 盘中自高/低点波动阈值（%）
  minute_vp_cooldown_sec: 90       # 同股同方向冷却（秒）
  eod_summary_enabled: true        # 收盘复盘
```

完整说明见 [docs/STOCK_WATCH.md](docs/STOCK_WATCH.md)。

---

## Cursor Skill：钉钉盯盘助手

本仓库内置 Cursor Agent Skill，技能名为 **「钉钉盯盘助手」**。

**路径**：`.cursor/skills/钉钉盯盘助手/SKILL.md`

用 Cursor 打开本项目后，Agent 可协助：安装 launchd、启动盯盘、排查不播报、同步自选配置等。

也可复制到个人技能目录，所有项目可用：

```bash
cp -r .cursor/skills/钉钉盯盘助手 ~/.cursor/skills/
```

---

## 日志与排错

| 日志 | 路径 |
|------|------|
| 盯盘业务 | `logs/stock-watch.log` |
| 钉钉对话 | `logs/dingtalk-bot.log` |
| launchd 调度 | `~/Library/Logs/dingtalk-stockwatch/` |

**不播报**时依次检查：

1. `pgrep -fl run_stock_watch` — 进程是否在跑  
2. `tail logs/stock-watch.log` — 是否有 `HTTP/1.1 200 OK`  
3. 群里 @ 机器人发 `自选列表` — 重绑推送群  
4. `.env` 中钉钉凭证是否正确  

---

## 安全提醒

以下内容 **切勿提交到 GitHub**（已在 `.gitignore` 中排除）：

- `.env`（钉钉密钥）
- `config/dingtalk_push_target.json`（群绑定信息）
- `config/stock_watch.yaml`（你的真实自选，请用 `.example` 作模板）

---

## 免责声明

本工具仅供学习与个人盯盘辅助，行情数据可能有延迟或误差，**不构成任何投资建议**。使用本工具产生的交易决策与盈亏，由使用者自行承担。

---

## License

[MIT](LICENSE) — Copyright (c) 2026 [shutiao165-tech](https://github.com/shutiao165-tech)
