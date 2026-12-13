# EVT-05 报名审核与分流签到

线下活动管理系统的报名审核与现场签到子模块：同一人可同时是选手与嘉宾，双身份合并后保留两个身份、只产生一次有效到场；多个签到台并发签到也只落一条到场流水；断网后的离线补录表重复导入不新增人；待审 / 未通过 / 已取消 / 他场凭证不能签到；临时到场由负责人核准；组长撤销签到须填原因且保留原流水。

## 技术栈

- 后端：Python 3.11+，FastAPI，SQLAlchemy 2（2.0 风格），Alembic，PostgreSQL 16（表全部落在专用 schema `evt4567`）
- 前端：React 18 + TypeScript 5 + Vite 5，界面文字简体中文，桌面四页 + 手机五页（375 竖屏优先）
- 测试：pytest（10 个用例，含 500 人 / 5 并发台的压测用例）、Locust 压测脚本、Playwright 截图与录屏脚本

## 目录

```
backend/
  app/                 FastAPI 应用
    api/               routes_events.py（活动/审核/名单）、routes_checkin.py（签到/撤销/补录/查询）、routes_public.py（凭证页与二维码）
    ports/             EVT-09 鉴权桩、定向链接桩、EVT-04 跳转桩、EVT-10 疑似重复桩
    services/          签到、审核、合并、统计、名单、离线补录、凭证
    models.py          15 张表，含 partial unique index
  alembic/versions/    建表迁移（含 CREATE SEQUENCE participation_no_seq）
  scripts/seed.py      演示数据 + 500 人压测数据（输出 docs/checks/seed.json）
  scripts/locustfile.py
  tests/               10 个用例，逐条对应验收标准
frontend/src/pages/    桌面 4 页 + 手机 5 页 + 凭证页
docs/checks/           实跑日志：pytest.txt / locust.txt / seed.json / ui-capture.txt
docs/evidence/         Playwright 截图（桌面 4 张、手机 6 张）与签到流程录屏 mp4
```

## 运行环境

- Python 3.11+（开发机为 3.11.9）
- PostgreSQL 16（本机容器或云数据库均可；需要一个可建 schema 的账号）
- Node.js 20+（开发机为 26.x）与 pnpm / npm

## 安装与初始化

```bash
# 后端
cd backend
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # 填入数据库连接与 schema

# 建 schema + 建表（迁移内部会 CREATE SCHEMA IF NOT EXISTS evt4567）
alembic upgrade head

# 演示数据：18 人 + 1 条疑似重复，另建 500 人压测活动
python scripts/seed.py --load-count 500
```

`.env` 关键项：

```
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@DB_HOST:5432/DB_NAME
DB_SCHEMA=evt4567
SERVE_STATIC=1
```

> 连接串里的 schema 通过 `connect_args={"options": "-csearch_path=..."}` 固定到每条连接；不要只依赖一次 `SET search_path`，连接池归还连接时的回滚会把它清掉。

## 启动

```bash
# 后端 API（同时托管前端构建产物）
cd backend
uvicorn app.main:app --port 8000

# 前端开发模式（/api 反向代理到后端）
cd frontend
pnpm install && pnpm dev
# 生产构建：pnpm build，产物在 frontend/dist，由后端 SERVE_STATIC=1 直接托管
```

页面（桌面宽屏）：`/` 总览、`/review` 报名审核、`/checkin` 现场签到台、`/roster` 分流名单。
手机 375 竖屏：`/m/` 手机首页、`/m/checkin` 查人签到、`/m/scan` 扫码签到、`/m/onsite` 现场新增、`/m/offline` 离线补录；参与者凭证页 `/p/{token}`。

身份通过请求头 `X-Actor-Id` / `X-Actor-Role` 传递（网页顶栏可切换负责人 / 组长 / 操作员 / 志愿者）；角色到动作的映射在 `app/ports/authz.py`。

## 验证

```bash
cd backend
python -m pytest tests -q                  # 10 passed，含 slow 压测
python -m pytest tests -q -m "not slow"     # 9 passed，日常回归
python -m pytest tests/test_09_load.py -q -s   # 打印 P95 实测值

# Locust（需先 seed）
locust -f scripts/locustfile.py --headless -u 10 -r 5 -t 25s --host "$API_BASE"

# 截图与录屏（需先启动服务与 seed）
EVT05_BASE="$API_BASE" python docs/checks/capture_ui.py
```

已落盘的实跑结果：`docs/checks/pytest.txt`（10 passed）、`docs/checks/locust.txt`（1264 请求，0 失败，签到 P95 79ms）、`docs/checks/seed.json`。

## 接口

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/api/v1/events` | 活动列表 | stats.read |
| GET | `/api/v1/events/{code}` | 活动详情、签到处与分流规则、统计 | stats.read |
| GET | `/api/v1/events/{code}/participations` | 审核列表（支持 status / q 过滤） | participation.review |
| POST | `/api/v1/events/{code}/participations/{id}/review` | 通过 / 拒绝，写审计 | participation.review |
| POST | `/api/v1/events/{code}/merges` | 合并双身份 / 疑似重复，保留两个身份 | participation.review |
| GET | `/api/v1/events/{code}/merges/candidates` | 疑似重复候选（EVT-10 桩入口） | participation.review |
| GET | `/api/v1/events/{code}/checkins/lookup?q=` | 查人：姓名 / 编号 / 手机号后四位 | lookup.read |
| POST | `/api/v1/events/{code}/checkins` | 签到（token 或 member_no + area），重复签到返回 200 与首签信息 | checkin.perform |
| POST | `/api/v1/events/{code}/checkins/{id}/revoke` | 撤销，必须填原因，原流水保留 | checkin.revoke |
| GET | `/api/v1/events/{code}/checkins?limit=` | 现场流水 | stats.read |
| POST | `/api/v1/events/{code}/onsite-participations` | 临时到场：现场新增并签到 | onsite.approve |
| POST | `/api/v1/events/{code}/offline-batches` | 离线补录 CSV（multipart），同文件重复上传返回原批次 | offline.import |
| GET | `/api/v1/events/{code}/roster?area=&format=csv\|json` | 分流名单 / 身份构成，CSV 不含联系方式 | roster.export |
| GET | `/api/v1/events/{code}/stats/summary` | 报名 / 确认 / 到场 / 到场率 | stats.read |
| GET | `/api/v1/events/{code}/stats/identities` | 身份构成（一人一次、排除工作人员） | stats.read |
| GET | `/api/v1/events/{code}/next-session` | 下一环节跳转（EVT-04 桩） | checkin.perform |
| GET | `/api/v1/credentials/{token}` | 凭证页数据（无手机号 / 邮箱） | 公开（凭证串即凭据） |
| GET | `/api/v1/credentials/{token}/qr.png` | 二维码 PNG | 公开 |

错误统一为 `{"code": "...", "message": "中文提示"}`；签到相关 code：`credential_not_found`、`credential_expired`、`not_confirmed`、`transfer_to_owner`、`wrong_area`、`area_required`。

## 关键实现

- **只落一次到场**：`checkin` 表在 `participation_id` 上有 `UNIQUE INDEX ... WHERE valid`（partial unique index），签到走 `INSERT ... ON CONFLICT (participation_id) WHERE valid DO NOTHING RETURNING id`；拿不到 id 就回读已存在的那条，返回 200 与首签时间、地点。应用层不做“先查再插”。
- **双身份合并**：`participation.merged_into_id` 指向存活记录，`person.identities` 保留 `["contestant","guest"]`；被合并记录软删除但编号仍可解析，统计按存活记录 `COUNT(DISTINCT participation_id)`。
- **分流优先级**：`checkin_area_rule` 按 `priority` 升序，取该人身份集合里最早命中的规则；无规则时按 嘉宾 > 选手 > 观众 > 志愿者 兜底并在响应里标记 `identity_source=fallback`。
- **离线补录幂等**：批次键 `sha256(文件内容)` + 签到处，`offline_batch` 上有 `UNIQUE(event_id, area_id, file_sha256)`；每行记录结果（added / conflict / not_found / status_mismatch / unchecked / invalid_time），冲突行单独返回并附先到的时间与签到处，不覆盖在线流水。原始到场时间按活动时区解析后存 UTC。
- **响应白名单**：查人、名单、凭证页、CSV 均不返回手机号与邮箱；审核列表里手机号默认脱敏，只有 `contact.view` 返回全号。

## 与其它 EVT 工单的对接点

| 工单 | 方向 | 现状 |
| --- | --- | --- |
| EVT-01 活动与报名主档 | 读活动、报名记录；写 review 状态 | 表结构兼容 `event` / `participation`，活动编号即 `event.code`；`stats/summary` 字段名与 EVT-01 契约一致（event_code / registered / confirmed / attended） |
| EVT-04 现场执行表 | 签到成功后跳「下一环节」 | `app/ports/evt04.py` 生成 `执行表 URL` 桩；真实地址由 EVT-04 提供后改一个函数即可 |
| EVT-09 鉴权与角色 | 角色 → 动作 | `app/ports/authz.py` 为内存桩，`require(action, actor)` 签名固定；换 HTTP 客户端时调用方无需改动。`EVT09_DENY` 环境变量可强制拒绝某动作，用于演练 403 |
| EVT-10 疑似重复 | 名单查重 | `app/ports/evt10.py` 返回候选入口；合并动作本模块自带，写 `merge_log` |

所有外部依赖都收在 `app/ports/`，桩函数的返回结构写在各自模块 docstring 里，替换时不影响业务层。

## 证据

- `docs/checks/pytest.txt`：10 个用例全过，含 `LOAD people=500 desks=5 requests=200 wall=2.66s p50=0.063s p95=0.079s errors=0`
- `docs/checks/locust.txt` + `locust_stats.csv`：1264 请求 / 0 失败，签到 P95 79ms，查人 P95 210ms
- `docs/evidence/`：桌面 4 张、手机 6 张、`mobile-checkin-flow.mp4` 录屏（375×812，查人 → 签到 → 进入下一环节）
- 截图脚本：`docs/checks/capture_ui.py`（Playwright，可重跑）

## 已知边界

- 二维码由后端 `qrcode` 生成 PNG，前端只展示；扫码页在浏览器无摄像头时以“粘贴凭证串”代替，真实扫码枪按键盘输入处理。
- 撤销只允许 `checkin.revoke` 角色（组长 / 负责人 / 管理员），并且必须给非空原因；撤销后再次签到会产生新流水，旧流水 `valid=false` 保留。
- 导出权限走 EVT-09 桩：志愿者导出会得到 403 并记 `roster.export.denied` 审计；真实环境应换成 EVT-09 的在线校验。
- 时区依赖 `zoneinfo`；Windows 无 tzdata 时对 Asia/Shanghai 回退到 UTC+8（见 `services/offline.py`），Linux 生产环境建议安装 `tzdata`。