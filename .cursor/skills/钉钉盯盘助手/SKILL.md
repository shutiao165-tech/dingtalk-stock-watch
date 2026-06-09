---
name: 钉钉盯盘助手
description: >-
  钉钉 A 股自选股盯盘助手：安装 launchd、启动盯盘、群里加删自选同步、排查不播报。
  当用户提到盯盘、自选、倍量、钉钉推送、stock_watch、run_stock_watch 时使用。
---

# 钉钉盯盘助手

## 项目信息

- 仓库：https://github.com/shutiao165-tech/dingtalk-stock-watch
- 推荐安装路径：`~/stock-watch`（**勿放 Desktop**，macOS launchd 无权限）

## 安装与启动

```bash
git clone https://github.com/shutiao165-tech/dingtalk-stock-watch.git ~/stock-watch
cd ~/stock-watch
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp config/stock_watch.yaml.example config/stock_watch.yaml
bash scripts/start_now.sh
```

定时自启：`bash scripts/install_stock_watch_launchd.sh`

## 配置要点

| 文件 | 用途 |
|------|------|
| `.env` | `DINGTALK_CLIENT_ID` / `DINGTALK_CLIENT_SECRET` |
| `config/stock_watch.yaml` | 自选股与告警阈值 |
| `config/dingtalk_push_target.json` | 推送群绑定（自动生成，勿提交 Git） |

群里 **@机器人** 发 `自选列表` 绑定推送群。

## 群里改自选

- 指令：`加自选 宁德时代`、`删自选 300750`、`自选列表`
- 保存时**同步**到所有已知配置副本
- 盯盘每 1 秒热加载，一般无需重启
- 若「删了还在监控」→ 检查是否有多份 `stock_watch.yaml` 路径不一致

## 不播报排查

1. `pgrep -fl run_stock_watch` 进程是否在
2. `tail -f logs/stock-watch.log` 是否有 HTTP 200
3. 群里 @ 机器人发 `自选列表` 重绑推送群
4. launchd 日志：`~/Library/Logs/dingtalk-stockwatch/` 或 `~/Library/Logs/com.ai_cursor/`

## 默认告警

仅 **【1分钟倍量涨/跌】**，调参见 `config/stock_watch.yaml` 的 `alerts` 段。
