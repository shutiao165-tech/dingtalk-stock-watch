# 发布到 GitHub（维护者）

仓库地址：https://github.com/shutiao165-tech/dingtalk-stock-watch

## 首次上传

```bash
cd /path/to/dingtalk-stock-watch

git init
git add .
git status   # 确认无 .env、无 logs 内容、无 dingtalk_push_target.json
git commit -m "$(cat <<'EOF'
发布钉钉 A 股盯盘助手

含盯盘推送、群里改自选、macOS launchd 自启与 Cursor Skill「钉钉盯盘助手」。
EOF
)"

git branch -M main
git remote add origin https://github.com/shutiao165-tech/dingtalk-stock-watch.git
git push -u origin main
```

## 使用 GitHub CLI

```bash
gh auth login
gh repo create shutiao165-tech/dingtalk-stock-watch --public --source=. --remote=origin --push
```

## 发 Release 压缩包（可选）

在仓库根目录的上级项目执行打包脚本后，将 zip 上传到 Releases：

```bash
# 若在完整 AI_cursor 仓库内
bash scripts/build_stock_watch_kit.sh
# 上传 dist/dingtalk-stock-watch.zip
```

## 推送前检查清单

- [ ] `.env` 未纳入版本库
- [ ] `config/stock_watch.yaml` 未纳入（仅有 `.example`）
- [ ] `config/dingtalk_push_target.json` 未纳入
- [ ] `logs/` 仅有 `.gitkeep`
- [ ] README 中仓库链接为 `shutiao165-tech/dingtalk-stock-watch`
- [ ] Skill 目录名为 `.cursor/skills/钉钉盯盘助手/`
