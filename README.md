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
| 课号对推荐与判明 | `GET /course-pairs/recommendations`（别名 `/pair-recommendations`）、`GET /course-pairs`、`GET /course-pairs/judgments` |
| 课号对判断与撤回 | `POST /course-pairs/judgments`（别名 `/pair-judgments`）、`POST /course-pairs/judgments/batch`、`POST /course-pairs/judgments/{id}/withdraw`、`POST /course-pairs/recompute` |

## 匹配口径

根据请求语种先执行不重叠最长词条匹配，再从已审核词典按候选课程语种展开。去除拉丁字母重音，保留拉丁单词边界，中文逐字匹配。每个概念只保留最强命中，标题给 3 分，简介给 1 分。总分除以查询概念数乘 3。同语种标题全文匹配可给 1 分。可提交候选优先，再按得分及课程编号稳定排序。无词条命中会生成空清单供审核。异步比对持久化命中译词、字段、分值与排除原因，提交时按目录数据再检查资格。

## 课号对推荐与判明传播

同一已审概念的命中只说明两个课号是候选，不直接等于同课。`GET /course-pairs/recommendations` 用与比对相同的词法口径计算候选对：两门课必须至少共享一个 `approved` 概念，并排除当前已由直接判断或传播结果判明的对。响应为每对给出 `probe.same` 与 `probe.different` 两种**不落库试答**，分别报告这次判断能新判清的 `cleared_pairs`、`new_pairs`，以及含有至少一个新判明整对的 `sheets_with_new_pair`；`floor.pairs`/`floor.sheets` 取两种试答的保守最小值。候选先按“同校同季、证据强度、共享概念数、规范课号”稳定排序；若另一对的两项保底数都不低于当前对且至少一项更高，推荐器按支配规则切换。`?same_school_season_only=true` 可把候选收窄到 `campus` 与 `semester` 都相同的课号。

判断写入 `course_pair_judgment`：`POST /course-pairs/judgments` 的 body 为 `{"course_a":"FR-208","course_b":"FR-312","verdict":"same|different","reason":""}`，仅 `admin` 可写，任何登录角色可读。同一规范对用事务级 advisory lock 串行化；重复提交相同判断返回原记录（`replayed:true`），同一对已有生效的相反判断时，后到请求返回 `409` 且不覆盖先到判断。批量请求在一个事务内顺序办理，冲突会整体回滚。

传播在 `domain/pair_graph.py` 的纯函数中重算：`same` 事实用并查集连组，组内所有未判对都成为可连推的同课推断；`different` 事实对两侧当前同课组的笛卡尔积整组生效，因此组间所有课号对都判为异课。每次提交或撤回后，`course_pair_resolution` 在同一事务内按全部 `active` 直接判断重算。撤回 `POST /course-pairs/judgments/{id}/withdraw` 会把该判断置为 `withdrawn`，随后失效的派生推断消失并重算；若某对仍有另一条生效直接判断或仍可由其他同课链/异课组覆盖，则继续照认，并在 `independently_retained` 中列出依据。纯逻辑测试见 `backend/tests/test_pair_graph.py`，进入 `backend/` 后运行 `python -m pytest tests`。

| 约束 | 代码 |
|---|---|
| 语种 `zh/en/fr` 与学期 `autumn/spring` | `domain/contracts.py`、`010_exchange_catalog.sql`、`020_equivalency_requests.sql` |
| 请求状态 `draft/queued/review/submitted` | `domain/briefs.py`、`domain/tasks.py`、`domain/submission.py`、`020_equivalency_requests.sql` |
| 课号对候选、判断互斥、组传播与撤回重算 | `domain/pair_graph.py`、`domain/pair_adjudication.py`、`domain/pair_routes.py`、`030_course_pair_adjudication.sql` |

`backend/domain/` 存放术语、目录、匹配、清单与提交模块。`backend/migrations/` 定义约束。`gateway/` 是 HTTP 反代配置。运行时包含 Python 3.11.2/FastAPI、PostgreSQL 16、Redis 7、独立 Python worker 和 Nginx。通过 Compose 日志诊断 API/worker，本地可用已启动的 PostgreSQL/Redis 启动 `uvicorn main:app` 并另起 `python -m core.queue_worker`。许可证见 `LICENSE`。
