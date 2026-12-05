# 课渡 · 国际交换课程跨语对照

为有 6 名教务协调员的模拟机构澄原大学交换办公室提供课程检索和学分对照 API。合作院校每学期交来不同语种的简章，学生用中文填写初选表，协调员在三个目录逐个查词。移动端简章的课程译名不统一，低学分课程容易被标题高分掩盖，复核时也容易找不到当初命中的字段。课渡将合作方目录和经审双语词表整理为可追溯的待审对照单，供教务审核后进入交换计划。

| 角色 | 权限 | 演示口令 |
|---|---|---|
| `viewer` | 查合作目录、词表、对照清单和任务状态 | `viewer-wangxu-demo` |
| `operator` | 提议词条、创建对照请求、安排比对 | `operator-wangxu-demo` |
| `admin` | 兼协调权限，审批词条、提交选定课程、查审计 | `admin-wangxu-demo` |

## 一天的教务流程

1. 09:00，协调员打开合作目录，确认秋季 FR-208 有 6 学分，EN-108 有 3 学分。
2. 09:15，协调员将学生常用的「汇水分析」登记为水文词条，状态为草稿。
3. 09:30，审核员确认语义对应后，将词条设为已审批。
4. 10:00，协调员打开种子请求 EX-27，要求秋季至少 5 学分并查询「水文 模拟」。
5. 10:10，后台计算保留两项标题命中的 FR-208，以及学分不够、学期不符、未开放交换的其他匹配。
6. 10:30，审核员尝试提交 EN-108，被学分准入规则拒绝，清单继续待审。
7. 10:40，审核员提交 FR-208，对照清单保留课程编号和匹配证据。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

Nginx 入口是 `http://localhost:18393`，FastAPI 是 `http://localhost:19393`，PostgreSQL 宿主端口是 17893。用 `POST /auth/login` 换取 Bearer JWT，读取 `GET /openapi.json` 查看接口合同。`SEED_DEMO` 控制启动种子，`DB_PASSWORD` 和 `JWT_SECRET` 按部署覆盖，端口可在 `.env` 中修改。

| 模块 | 入口 |
|---|---|
| 合作院校目录 | `GET /catalog` |
| 术语审核 | `GET/POST /glossary`、`POST /glossary/{id}/approve` |
| 对照清单 | `GET/POST /equivalencies`、`GET /equivalencies/{ref}` |
| 异步比对与提交 | `POST /equivalencies/{ref}/compare`、`GET /jobs/{id}`、`POST /equivalencies/{ref}/submit` |

## 匹配口径

根据请求语种先执行不重叠最长词条匹配，再从已审核词典按候选课程语种展开。去除拉丁字母重音，保留拉丁单词边界，中文逐字匹配。每个概念只保留最强命中，标题给 3 分，简介给 1 分。总分除以查询概念数乘 3。同语种标题全文匹配可给 1 分。可提交候选优先，再按得分及课程编号稳定排序。无词条命中会生成空清单供审核。异步比对持久化命中译词、字段、分值与排除原因，提交时按目录数据再检查资格。

| 约束 | 代码 |
|---|---|
| 语种 `zh/en/fr` 与学期 `autumn/spring` | `domain/contracts.py`、`010_exchange_catalog.sql`、`020_equivalency_requests.sql` |
| 请求状态 `draft/queued/review/submitted` | `domain/briefs.py`、`domain/tasks.py`、`domain/submission.py`、`020_equivalency_requests.sql` |

`backend/domain/` 存放术语、目录、匹配、清单与提交模块。`backend/migrations/` 定义约束。`gateway/` 是 HTTP 反代配置。运行时包含 Python 3.11.2/FastAPI、PostgreSQL 16、Redis 7、独立 Python worker 和 Nginx。通过 Compose 日志诊断 API/worker，本地可用已启动的 PostgreSQL/Redis 启动 `uvicorn main:app` 并另起 `python -m core.queue_worker`。许可证见 `LICENSE`。
