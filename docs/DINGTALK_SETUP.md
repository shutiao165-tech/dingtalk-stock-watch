# 钉钉群 + 机器人从零搭建（小牛对话 + 盯盘推送）

两套能力分开配置，不要混成一个机器人：

| 用途 | 机器人类型 | 能否在群里 @ 对话 |
|------|------------|-------------------|
| **加自选、回复命令** | 开放平台 **应用机器人**（Stream） | ✅ |
| **盯盘告警推群** | 群 **自定义 Webhook 机器人** | ❌ 只能发 |

---

## 一、开放平台创建「小牛」应用机器人（必做，才能收消息）

1. 打开 [钉钉开放平台](https://open-dev.dingtalk.com/) → 登录你公司/团队账号  
2. **应用开发** → **企业内部开发** → **创建应用**  
   - 名称随意，例如：`小牛盯盘`  
3. 左侧 **应用能力** → **机器人** → 开启  
4. **消息接收模式** 选 **Stream 模式**（不要选 HTTP 回调，本机没有公网也能用）  
5. **凭证与基础信息** 页面复制：  
   - **Client ID**（即 AppKey）→ 写入 `.env` 的 `DINGTALK_CLIENT_ID`  
   - **Client Secret**（即 AppSecret）→ 写入 `.env` 的 `DINGTALK_CLIENT_SECRET`  
   - **机器人** 页里的 **RobotCode** → `DINGTALK_ROBOT_CODE`（多数应用与 Client ID 相同，例如 `dingyoqptcqguasjirms`）  
6. **权限管理** → 申请并开通（至少与机器人、发消息相关；按开放平台提示勾选「机器人」类权限）  
7. **版本管理与发布** → 创建版本 → **发布**（未发布则群里用不了）  
8. **应用发布** → 将应用 **安装到本企业**（或你测试用的组织）

记下机器人在开放平台里的 **RobotCode**，一般与 Client ID 相同；群里 @ 的名字可在机器人配置里改（如「小牛1号」）。

---

## 二、新建钉钉群并拉机器人进群

1. 钉钉客户端 → **通讯录 / 消息** → **发起群聊**  
2. 选你的伙伴 + 自己，群名例如：`盯盘测试群`  
3. 群设置 → **群机器人** / **智能群助手** → **添加机器人**  
4. 选择 **企业自建应用** 里的 **`小牛盯盘`**（上一步发布的应用），**不要**只加「自定义 Webhook」  
5. 添加成功后，在输入框输入 `@` 应能看到该机器人（如 `@小牛1号`）

**自测：** 必须先在本机启动对话服务（见第四节），再在群里发：

```text
@小牛1号 自选列表
```

应收到当前自选列表回复。

---

## 三、盯盘推送：不用另建 Webhook 机器人

**「大牛创造者」一个就够**：对话（@ 回复）和盯盘告警都由同一应用机器人完成。

在目标群里 **@大牛创造者 随便发一条**（例如 `自选列表`），系统会自动把该群记为推送目标（`config/dingtalk_push_target.json`）。之后运行 `run_stock_watch.py` 会把异动/简报推到**这个群**。

可选：若仍想保留旧方案，可配置 `DINGTALK_GROUP_WEBHOOK` 作为备用（应用机器人推送失败时才用）。

---

## 四、本机配置 `.env`

在项目根目录 `AI_cursor/.env`：

```bash
DINGTALK_CLIENT_ID=你的ClientID
DINGTALK_CLIENT_SECRET=你的ClientSecret
DINGTALK_ROBOT_CODE=你的RobotCode

# 可选：盯盘单向推送
DINGTALK_GROUP_WEBHOOK=
DINGTALK_WEBHOOK_KEYWORD=盯盘
```

保存后无需改代码。

---

## 五、启动服务（终端被占用时的做法）

### 方式 A：只跑钉钉对话（推荐，占用小）

新开一个终端标签页，与现有任务互不干扰：

```bash
cd /Users/henaichishuge/Documents/AI_cursor
source .venv/bin/activate
python scripts/run_dingtalk_only.py
```

看到 `钉钉 Stream 机器人已启动` 后保持窗口不关。

### 方式 B：完整服务（钉钉 + 飞书 + HTTP API）

```bash
./scripts/run_bot.sh
```

占用 8000 端口；若端口被占用，先关掉占用进程或改用方式 A。

### 盯盘告警（另一个终端，交易时段）

```bash
python scripts/run_stock_watch.py
```

收盘测试：

```bash
python scripts/run_stock_watch.py --test
```

---

## 六、常见问题

### 1. @ 了机器人完全没反应

- 改过 `.env` 里的 Client ID/Secret 后，**必须重启** `run_dingtalk_only.py`（旧进程仍连着上一个应用，收不到「大牛创造者」的消息）  
- 本机 **没跑** `run_dingtalk_only.py` 或 `run_bot.sh`  
- 群里加的是 **Webhook 自定义机器人**，不是 **企业应用机器人**  
- 应用 **未发布 / 未安装到企业**  
- Stream 未选，仍用 HTTP 回调  
- `.env` 里 Client ID/Secret 填错或不是该应用的  

### 2. 终端没有 `钉钉收到消息` 日志

说明消息没到本机，问题在钉钉侧配置（第三节、第一节），不是自选命令逻辑。

### 3. 有日志但群里看不到回复

看终端是否 `钉钉回复失败`；多为应用未开通发消息权限或未发布。

### 4. 盯盘能推群，但 @ 不回

正常：Webhook 只能发。必须按第一节配置 **应用机器人** 并跑第四节。

---

## 七、群里可用指令（应用机器人在线时）

```text
@大牛创造者 自选列表
@大牛创造者 加自选 宁德时代
@大牛创造者 删自选 300811
@大牛创造者 自选帮助
@大牛创造者 铂科新材今天怎么样？   # 需配置 STOCK_AI_API_KEY
```

（机器人名以群里显示为准。智能问答见 `.env` 中 `STOCK_AI_*`，说明见 [STOCK_WATCH.md](STOCK_WATCH.md)。）
