# 网站自动验收开发交接

> 交接版本 0.24｜交接日期 2026-11-29（Asia/Shanghai）。P9 已完成，本机 AC-11 验收通过。[工作台启动](#p91-本机工作台) · [P9 验收](../specs/task.md#2026-11-29-p9-验收与交付) · [作品入口](../README.md) · [P8 交付](P8_DELIVERY.md) · [任务记录](../specs/task.md) · [验收规范](../specs/spec.md) · [实施计划](../specs/plan.md) · [P6 评估](P6_EVALUATION.md) · [P7 验证](P7_VALIDATION.md)

## 1. 从哪里接手

- Windows 项目根目录为 `D:\Desktop\网站自动验收`，从 WSL 使用 `/mnt/d/Desktop/网站自动验收`。打开这份现有工作区。
- `main` 提交 `4fdf840` 已包含 P9.2。本轮新增的 P9.3、P9.4 和收口文档在工作区，尚未提交。新会话先用 `git status --short --branch --untracked-files=all` 核对实际状态。
- P6 的原始运行和报告保存在同一工作区的 `artifacts/p6/run.2026-11-27/`，Git 忽略 `artifacts/`。[P6 评估](P6_EVALUATION.md) · [逐次结果](../artifacts/p6/run.2026-11-27/runs.csv) · [复核记录](../artifacts/p6/run.2026-11-27/review.json)
- P7 的人工检查、十次自动尝试和离线复核保存在 `artifacts/p7/run.2026-11-27/`。最终新建和改名均通过。[P7 验证](P7_VALIDATION.md) · [全部尝试](../artifacts/p7/run.2026-11-27/attempts.json)
- P8 的验收在 `artifacts/p8/run.VNlOVd2A/`，四份演示报告和 147 项通过的日志都在。P9.1 已逐项核对该批 1,216 个原始文件。[P8 演示入口](../artifacts/p8/run.VNlOVd2A/index.html) · [保留核对](../artifacts/p9/run.4NpWiobF/preservation.txt)
- P9.1 的正常、故障、历史及窄屏验收在新的 P9 批次。换对话后先读本页、任务记录第 0 节、P9 计划和 AC-11。[工作台实测](../artifacts/p9/run.4NpWiobF/browser-verification.json) · [任务状态](../specs/task.md#0-当前接续状态每个工作单元结束即更新) · [P9 计划](../specs/plan.md#p9后期前端) · [验收清单](../specs/task.md#2-项目验收清单整项进度)
- P9.2 实测记录在独立批次，包含执行中、取消中、断线和恢复后的截图及任务正式记录。[P9.2 验收](../specs/task.md#2026-11-28-p92-浏览器验收) · [浏览器结果](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/verification.json)
- P9 收口记录另存一批。P6、P8、P9.1 和 P9.2 四批既有档案共 3,621 个文件已逐一核对。[最终验收](../specs/task.md#2026-11-29-p9-验收与交付) · [保留核对](../artifacts/p9/final.mx0l4v8brzm/preservation.txt)

## 2. 项目目标和技术栈

做一套能实际操作网站并留下证据的网页验收工具。设计上，固定脚本和 Agent 共用受限的浏览器操作层。独立检查器先确认必要的操作确实到达，再核验业务事实。页面提示成功、截图或模型自述只能作为观察，是否通过取决于冻结的验收合同与独立证据。

| 状态 | 技术与用途 |
| --- | --- |
| 已用并验证 | Windows 11 上的 WSL2 Ubuntu；Python 3.12.16、uv 0.13.9 与 `uv.lock`；练习站使用 FastAPI、Uvicorn、Jinja2，控制命令使用 argparse |
| 已用并验证 | Docker Compose、MySQL 8.4.13、SQLAlchemy、PyMySQL；项目专用数据卷和分离的读写角色 |
| 已用并验证 | Playwright Python 1.64.1 与 Chromium 无头浏览器、pytest、Ruff；已有正常站回归和六组开发复现 |
| 已用并验证 | P2.4 创建、修改、组合筛选及逐页浏览。记录实际请求、响应、目标及可见结果。写入不明时只读核对一次 |
| 已用并验证 | P2.5 独立验收及离线复核。每项结论带预期、实际、理由和证据 |
| 已用并验证 | P2.6 逐步保存运行、步骤、判定和证据关联。从验收库重建 HTML 报告，核对文件内容，支持用同一组起始数据关联复跑 |
| 已用并验证 | P3 单 Agent，LangGraph 1.2.24、HTTPX 0.28.1 与 DeepSeek 官方工具调用，沿用 P2 浏览器操作、验收和报告 |
| 已用并验证 | P4 本机中文模型 BGE、Qdrant 本地持久索引、jieba 与 BM25。资料版本、引用与网页运行关联保存 |
| 已用并验证 | P5 本机 FastAPI 任务接口、专用 Redis 7.4.12 和 Celery 5.7.0 串行执行。运行状态、执行权和取消由 MySQL 管理 |
| 已用并验证 | P7 官方 Kanboard v1.2.58 镜像在本机运行。复用浏览器动作、Agent、证据和报告，独立读取 SQLite |
| 已用并验证 | P8 在独立 WSL 项目环境重建，默认无密钥演示和全量 147 项均通过。GitHub 基础检查入口在本机已实测 |
| 已用并验证 | P9 工作台用 Node 24、pnpm、React、TypeScript、Vite 和 Ant Design 构建，由现有本机任务服务提供。提交、历史、实时进度、取消、重跑、证据和比较已在浏览器实测 |

## 3. 系统架构与关键文件

本地控制命令准备八条种子并建立隔离会话。Chromium 操作练习站，练习站用自己的账号读写事项。开发测试通过独立只读账号核对记录，或检查每一页的实际结果，并在本地保存证据。

控制端逐步保存真实操作。独立验收器只接收冻结合同、本次操作记录和只读事实，先确认目标及触发条件，再逐项比较。验收库保存运行及其前次编号、步骤、逐项结论、文件与检查之间的关联。本地文件含浏览器轨迹、截图、独立事实及清单。报告服务使用单独的本机端口。

P3 模型在受限工具中选择下一步，只接收公开目标和可见业务信息。本机配好的 DeepSeek 在每次请求前执行 5 元费用上界检查，调用后保存模型名、用量、耗时和许可结果。实际提交并刷新列表后，模型只可交验。

P4 在相同操作和验收边界内加入按需查找。开启检索的运行绑定资料快照，保存候选及实际提供给模型的引用。资料更替后，旧报告仍可查阅。在禁止使用的资料撤回后，运行和复跑都会检查快照状态。

P5 任务入口先保存运行及待投递记录，再将编号送给单个执行进程。每个浏览器动作授权后先登记意图，完成后写入步骤。取消时保留已取到的证据及已知的写入结果。执行进程或浏览器失联后，通过关联新编号重跑。

| 文件 | 作用 |
| --- | --- |
| [cli.py](../src/acceptance_fixture/cli.py) | 启动练习站、准备运行、读取快照。`run-create` 单独演示新建，`run-case` 执行并验收合同，`check-run` 离线重算 |
| [browser.py](../src/acceptance_fixture/browser.py) / [create_flow.py](../src/acceptance_fixture/create_flow.py) | 前者限制站点、动作与预算，记录请求响应及可见页面。后者仅用这些动作执行新建任务 |
| [新建流程实测](../tests/test_p24_create.py) | 正常、假成功、未提交，及缺少控件或响应、独立读取不可用、错标记、地址边界、隔离和预算 |
| [contracts.py](../src/acceptance_fixture/contracts.py) / [checker.py](../src/acceptance_fixture/checker.py) | 冻结版本、八条种子和预期页序。检查器先核对实际操作，再核对独立事实 |
| [case_runner.py](../src/acceptance_fixture/case_runner.py) / [case_files.py](../src/acceptance_fixture/case_files.py) | 准备单次运行、保存动作、读取事实及重算结果。准备时的故障标签留在控制端 |
| [readback.py](../src/acceptance_fixture/readback.py) / [paired_fixture.py](../src/acceptance_fixture/paired_fixture.py) | 首项以只读账号核对事项，第二项为 DEV-04 的专用双提交动作 |
| [独立验收实测](../tests/test_p25_checker.py) | 六组正常与故障、五类负对照，以及缺证据、跨运行、提前终止和命令行复核 |
| [002-p26.sql](../infra/mysql/002-p26.sql) / [records.py](../src/acceptance_fixture/records.py) | 追加验收表，登记运行、步骤、证据、判定与复跑关系，管理运行及报告状态 |
| [evidence.py](../src/acceptance_fixture/evidence.py) / [trace.py](../src/acceptance_fixture/trace.py) | 核对文件归属、大小及内容，保存可用 Playwright 本机查看器打开的脱敏轨迹 |
| [reporting.py](../src/acceptance_fixture/reporting.py) / [报告模板](../src/acceptance_fixture/templates/report.html) / [P2.6 实测](../tests/test_p26_reports.py) | 从持久记录生成报告，验证实时与本地副本、页面链接、异常恢复及关联复跑 |
| [control.py](../src/acceptance_fixture/control.py) | 八条种子、独立命名空间、按指定运行重置、保留运行模式和只读快照 |
| [conditions.py](../src/acceptance_fixture/conditions.py) | 正常模式、六种故障与双提交观察的合法组合 |
| [web.py](../src/acceptance_fixture/web.py) / [form.html](../src/acceptance_fixture/templates/form.html) / [list.html](../src/acceptance_fixture/templates/list.html) | 健康检查、会话校验、浏览器表单、筛选及分页。创建表单有独立提交标识 |
| [storage.py](../src/acceptance_fixture/storage.py) / [config.py](../src/acceptance_fixture/config.py) | 按运行读写、短事务、普通模式同表单去重、按角色建立连接 |
| [observations.py](../src/acceptance_fixture/observations.py) | DEV-04 的到达与响应时序观察。等待在数据库事务之外，最多约两秒 |
| [compose.yaml](../compose.yaml) / [基础初始化](../infra/mysql/init/00-bootstrap.sh) / [001-p23](../infra/mysql/001-p23.sh) | 专用 MySQL、初始表与权限、可重复执行的增量升级 |
| [environment.sh](../scripts/environment.sh) / [start-db.sh](../scripts/start-db.sh) / [verify-p23.sh](../scripts/verify-p23.sh) | 本机环境配置、启动并升级项目库、跑开发复现并保存证据 |
| [P2.1 数据库测试](../tests/test_p21_database.py) / [P2.2 浏览器回归](../tests/test_p22_browser.py) / [P2.3 对照测试](../tests/test_p23_cases.py) | 分别验证读写权限、正常站和隔离、六组故障对照及边界 |
| [agent.py](../src/acceptance_fixture/agent.py) / [model.py](../src/acceptance_fixture/model.py) / [P3 实测](../tests/test_p3_agent.py) | 单模型决策、工具校验、读取重试、取消、费用上限及运行记录 |
| [资料清单](../rag_corpus/manifest.json) / [rag.py](../src/acceptance_fixture/rag.py) / [P4 实测](RAG_DESIGN.md) | 审核资料、索引发布与撤回、来源引用和有无检索对照 |
| [task_api.py](../src/acceptance_fixture/task_api.py) / [task_queue.py](../src/acceptance_fixture/task_queue.py) / [task_store.py](../src/acceptance_fixture/task_store.py) / [003-p5.sql](../infra/mysql/003-p5.sql) | 本机任务入口和历史、Redis 投递、领取、取消和动作意图 |
| [task_worker.py](../src/acceptance_fixture/task_worker.py) / [retrieval_cache.py](../src/acceptance_fixture/retrieval_cache.py) / [P5 实测](../tests/test_p5_tasks.py) | 只读接续、失联核对、查询向量缓存和真实服务测试 |
| [eval_cases.py](../src/acceptance_fixture/eval_cases.py) / [evaluate_p6.py](../scripts/evaluate_p6.py) / [summarize_p6.py](../scripts/summarize_p6.py) | P6 独立样本、冻结次序、批次预算、正式执行及离线复算 |
| [p7_kanboard.py](../scripts/p7_kanboard.py) / [run_p7.py](../scripts/run_p7.py) | Kanboard 的本机准备、浏览器适配、保存检查、报告和离线复核入口 |
| [demo-p8.sh](../scripts/demo-p8.sh) / [run_p8_demo.py](../scripts/run_p8_demo.py) / [自动检查](../.github/workflows/check.yml) | 独立数据库启动与回收、无密钥演示、报告入口与基础回归 |
| [工作台](../frontend/src/main.tsx) / [任务读取](../frontend/src/tasks.ts) / [进度读取](../frontend/src/progress.ts) / [依赖锁](../frontend/pnpm-lock.yaml) | 登记用例提交、历史、详情和原报告，按编号自动读取进度，调用现有取消及重跑入口 |
| [证据页](../frontend/src/review.tsx) / [证据读取](../src/acceptance_fixture/task_review.py) | 按正式报告核对证据完整性，显示逐项预期与实际，保留来源和实际使用的引用 |
| [比较页](../frontend/src/comparison.tsx) / [归档读取](../src/acceptance_fixture/comparison.py) | 核对 P6 汇总与冻结场次，展示分组与各轮结果，按名单读取原始记录 |
| [pyproject.toml](../pyproject.toml) / [uv.lock](../uv.lock) | 项目版本、入口和当前依赖锁 |

## 4. 已验证事实与完成进度

- **P2.1 已完成并经用户审核。** 已锁定依赖，并实测项目库读写、只读账号写入被拒绝、验收记录账号跨库查询被拒绝、Chromium 可在 WSL 加载及操作页面。
- **P2.2 已完成并经用户审核。** 真实浏览器验证过新建、修改、标题查询、组合筛选和翻页；刷新后修改可见。不同运行的数据隔离，重置恢复八条种子并撤销旧会话。已有测试数据在专用容器重建后按快照核对一致。
- **P2.3 已完成开发验证。** 上次在桌面仓库运行 `bash scripts/verify-p23.sh`，19 项通过（12 个对照场景、5 项既有检查、2 项边界检查，10.32 秒）。六个正常场景均满足合同，六个单故障场景都观察到对应差异。项目库的 001-p23 重复应用，原八条快照保持一致。
- **P2.4 新建开工前复跑了既有检查。** 19 项全部通过。[当时的基线](../artifacts/p23/run.QKzVG9u2) · [P2.3 开发证据](../artifacts/p23/run.smlzHMyj)
- **P2.4 新建事项已在真实浏览器复验。** 正常站实际提交一次，刷新可见一条。假成功页也发出一次提交并提示成功，刷新和只读查询均为零条。只填写时提交次数、实际新增均为零。答复丢失时工具停止写入，控制端仍查到已保存的一条。各次运行、截图和记录见 [task.md 第 0 节](../specs/task.md)。
- **P2.5 已完成。** 接手先复跑原有 30 项。本轮最终 83 项通过。六组正常与六组故障均产生预期结论，五类负对照各六次均为无法判断。练习站关闭后从保存的证据重算 42 个结论，逐项一致。[12 个实测结果](../artifacts/p25/run.nWtTEDH9/acceptance/matrix.json) · [30 个负对照](../artifacts/p25/run.nWtTEDH9/acceptance/controls.json) · [复验经过与截图](../specs/task.md)

- **P2.6 已完成。** 最终 96 项通过，正常站六次通过，六个预置故障均检出，30 个负对照均为无法判断。缺件、同大小改动和错用另一运行的文件都在报告中标为失效。清理本批指定测试范围后，新运行重现旧失败，正常版复跑通过，原来的十个文件可逐字节核对。[正常报告](../artifacts/p26/run.jIMeisa8/reports/74f348b4-813b-4c30-9cbe-9051e24f28f2/report.html) · [原失败](../artifacts/p26/run.jIMeisa8/reports/77026ff7-50d0-4d00-819d-e8bd8fe35799/report.html) · [复跑通过](../artifacts/p26/run.jIMeisa8/reports/6084fd20-c3e0-467c-95d1-c9ed6b29f83c/report.html) · [关站复核](../artifacts/p26/run.jIMeisa8/reports/recheck.json)

- **P3 已完成。** DeepSeek 新建正常版实际保存一条，故障版页面报成功而实际保存零条，一次调用的对照停在打开表单。关站重算三份结果一致。[正常](../artifacts/p3/live.y_jdnkav/0aee8ea3-6568-40d0-a31e-fb0f648b2081/report.html) · [故障](../artifacts/p3/live.y_jdnkav/0c62d471-adfe-45f9-a23b-261968694cc0/report.html) · [无法判断](../artifacts/p3/live.y_jdnkav/3718aded-d179-45cc-b56c-7a7abceda105/report.html) · [本机回归](../artifacts/p3/run.w3ZsWkKz/agent/verification.json)

- **P4 已完成并经用户审核。** 七份正常站资料完成走查。混合检索找到全部 15 道正例的支持资料，五道无资料问题均返回无适用资料。实际 DeepSeek 回答带有可核对的原句，六次网页开发对照均从归档离线复核。最终本机检查 135 项通过。[设计与实测](RAG_DESIGN.md) · [本机回归](../artifacts/p4/run.EvPphxYq/agent/verification.json)

- **P5 已完成。** 最终 147 项本机检查通过。实测 Redis 不可用后补投、重复消息下只保存一次、保存前后取消、失联后新编号重跑及响应丢失后的只读接续。任务入口重启演示保留了原编号，旧故障与关联复跑均由独立报告确认。[故障与恢复记录](../specs/task.md#2026-11-27-p5-实测) · [全量实测](../artifacts/p5/run.q0HMGiew/tasks/verification.json) · [重启演示证据](../artifacts/p5/demo.3_2ttvhx/verification.json)

- **P6 开工前的一致性复核。** 核对了现有测试清单、15 份归档结论以及取消和中断后的两份写入记录。全量通过数来自 P5 交付批次。[当时的复核](../specs/task.md#2026-11-27-一致性复核)

- **P6 已完成。** 72 次正式比较全部结束。固定脚本完成 24/24，关闭检索完成 20/24，开启检索完成 24/24。三组达到预登记门槛。交接时从原始记录重算全部 72 次，与汇总及逐次结果表一致。[正式结果及失败分析](P6_EVALUATION.md) · [原报告和引用复核](../artifacts/p6/run.2026-11-27/review.json)

- **P7 已完成。** 在同一台机器的 Kanboard v1.2.58 独立副本，实际新建任务和改名各通过一次最终验证。人工复验确认空白工时保存为 0 的规则，保留了初版误报及全部适配尝试。关站重算 P7 的 10 份和 P6 的 72 份归档结论，均一致。[实测与复跑方法](P7_VALIDATION.md) · [离线复核](../artifacts/p7/run.2026-11-27/review.json)

- **P8 已完成并经用户审核。** 新环境和隔离数据上跑通四个演示与 147 项回归。基础检查的 131 项也在本机实际通过。P8 交付时浏览过四份报告和原始结论，并禁网复核 P8、P6 和 P7 的原始材料。P8 审核交接时从三批 P8 归档重算 12 份结论，均与原记录一致。[P8 交付](P8_DELIVERY.md) · [演示与简历](DEMO_AND_RESUME.md) · [P8 交付复核](../artifacts/p8/run.VNlOVd2A/review.json)

- **P9.1 已完成并经用户审核。** 浏览器实际提交正常和预设故障的新建任务，对照独立结论和原报告。核对旧任务、11 条历史翻页、读取失败后重试、提交答复丢失和手机宽度。项目全量 148 项通过。[P9.1 实测](../specs/task.md#2026-11-28-p91-浏览器验收) · [桌面截图](../artifacts/p9/run.4NpWiobF/output/playwright/history.png) · [手机截图](../artifacts/p9/run.4NpWiobF/output/playwright/mobile-history-final.png) · [全量检查](../artifacts/p9/run.dr8IBP74/regression.log)

- **P9.2 已完成并经用户审核。** 浏览器实测排队和执行中取消，断网期间完成取消，恢复后从原编号显示已取消和补记的进度。重跑继承设置并创建新编号，旧报告保留。模拟重跑答复丢失可从历史找回新编号。全量 150 项通过，P8 和 P9.1 原始文件逐一核对一致。[P9.2 实测](../specs/task.md#2026-11-28-p92-浏览器验收) · [断线现场](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/output/playwright/p92-offline.png) · [恢复后](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/output/playwright/p92-cancelled.png) · [全量检查](../artifacts/p9/p92.mx0kfvkjbms/regression.log)

- **P9.3 和 P9.4 已完成，AC-11 本机通过。** 证据页验证三种正式结论、取消及证据失效。比较页展示 P6 样本、版本和适用范围，可查看原汇总及下载逐次记录。只读复算 72 次一致。桌面、窄屏和空态复验通过，全量 152 项通过。[验收与交付](../specs/task.md#2026-11-29-p9-验收与交付) · [证据对照](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p93-0-saved.png) · [结果比较](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p94-comparison.png) · [全量检查](../artifacts/p9/final.mx0l4v8brzm/regression.log)

## 5. 重要决定

1. **控制端负责准备，浏览器只做业务动作。** 每次运行默认正常或只带一种故障。模式由控制端冻结。重置局限于该运行，浏览器页面和请求参数没有模式选择、重置、数据库管理能力。
2. **隔离与权威结果分开。** 项目专用 MySQL 同时承载 `fixture_p2` 和 `harness_p2`。练习站、初始化、只读核验和结果记录使用各自账号，浏览器只访问练习站。原有 MySQL 与 Redis 属于用户环境。
3. **真实触发先于事实判断。** 成功提示、单个 HTTP 状态和截图不能单独证明保存；筛选分页要逐页查实际编号。一次不确定的写入先只读核验，避免重复提交。正式判定只能使用实际动作与独立事实，准备时的故障标签只供维护者对照。
4. **专门验证同表单重复提交。** 正常版在短事务里用同一表单的标识检查重复，故障版会产生两条。服务端记录到达与响应准备的顺序，测试确认两个请求来自同一表单、内容相同，且第二次在约两秒内先于首次响应到达。只有一次到达时，重复提交证据不成立。
5. **冻结判断依据。** 人工种子表明确两页各应出现哪些编号。修改类记录实际打开的事项与实际提交目标。开发者掌握的故障代码、合同答案、开发证据与会话资料留在维护侧，运行中的 Agent 和 RAG 使用各自的白名单。

## 6. 已知问题、未验证项与待办

| 分类 | 当前情况 |
| --- | --- |
| 已验证的故障 | 六项均为专门植入：创建提示成功却不保存、同表单重复保存、修改刷新后消失、改错对象、筛选混入、分页重复与遗漏。对应 DEV-01—DEV-06 的完整正常/故障矩阵见 [task.md](../specs/task.md) |
| 已修复的历史问题 | WSL 浏览器原先中文显示成方框。本项目的字体配置可读取 Windows 已有中文字体，P2.2 截图复测正常 |
| 已观察的环境提示 | WSL 仍提示 Windows 的本机代理未在 NAT 模式镜像。现有本地环境已完成 P6 实测。 |
| 当前恢复范围 | 存活浏览器内已确认保存后的只读接续，以及进程或浏览器失联后用新编号重跑。缺少原提交响应的场景仍为无法判断。 |
| 尚未验证 | 其他机器部署、GitHub 托管执行、备份恢复、生产并发容量，以及 Kanboard 两条实测流程之外的外部站点适配。 |
| P6 结果范围 | 自建站六类业务，每类的正常和故障场景各跑两轮。开启检索在本批样本中多完成四次。 |

当前测试范围内，交接记录没有额外确认的正常站故障。上述未验证项和待办需要新的实测证据。

## 7. 环境、启动与测试

P5 在 WSL 项目专用 MySQL 和 Redis 上完成实测。P6 开工前复查了两项服务及常用任务队列，一条排队记录属于已关闭的早期隔离测试。P6 结束时已关闭测试练习站 8077 和 8078。[历史服务与队列核对](../specs/task.md#2026-11-27-一致性复核)

- 练习站默认 `127.0.0.1:8072`。项目专用 MySQL 使用 `127.0.0.1:3308`，Compose 项目名 `website-acceptance-p2`，命名卷 `website-acceptance-p2_mysql_data`。原 MySQL 的 3307 与本项目测试库分开。
- 任务 API 默认 `127.0.0.1:8074`。专用 Redis 使用 `127.0.0.1:6382`。任务服务和执行进程需要指向同一个 Redis 端口，复跑继承已登记的站点与资料版本。
- `source scripts/environment.sh` 选择本机 WSL 下的专用环境，默认位于 `~/.local/state/website-acceptance/p2`。依赖与凭据是本机状态，保留该目录与项目数据卷。凭据值留在本机受限配置及运行时，禁止写入交接、Git 或测试证据。
- 新环境先核对 uv、Python 3.12、Docker/Compose 和 Playwright 浏览器依赖。P8 已在本机的新项目环境和数据库上完成重建。其他机器部署仍待验证。[P8 重建记录](P8_DELIVERY.md)
- P9.1 在独立的临时数据库、Redis 和练习站上实测。临时任务的报告、日志、截图和原始结论存于 P9 证据目录。[验收环境](../artifacts/p9/run.4NpWiobF/environment.log)

在 WSL 项目根目录依次运行以下命令，启动项目库、安装锁定依赖并启动练习站。

~~~bash
cd '/mnt/d/Desktop/网站自动验收'
source scripts/environment.sh
bash scripts/start-db.sh
uv sync --locked
uv run --locked acceptance-fixture serve
~~~

`/healthz` 可检查练习站与项目数据库。业务页面需要控制端准备的合成会话，直接打开首页时看到未建立会话是正常行为。

复核整套 P2.1—P2.3 时，确认练习站端口空闲，再在 WSL 项目终端运行以下命令。

~~~bash
cd '/mnt/d/Desktop/网站自动验收'
source scripts/environment.sh
bash scripts/start-db.sh
bash scripts/verify-p23.sh
~~~

最后一个命令自行启动和关闭测试页面，包含 Ruff、依赖锁校验、MySQL 实测与浏览器回归，并输出新证据目录。已有页面正在提供服务时，可结束该项目的页面进程或使用 `P2_FIXTURE_PORT` 指定其他本机端口。单独执行无环境标志的 pytest 会跳过集成用例。

复跑包含新建流程的完整检查时，使用 `bash scripts/verify-p23.sh --with-create`。运行单次演示时，先按上文启动练习站，在同项目的另一个 WSL 终端加载 `scripts/environment.sh` 后执行 `uv run --locked acceptance-fixture run-create`。输出给出运行编号和步骤文件。写入答复不明时，同目录还会留下独立查询记录。

复跑至 P2.5 使用 `bash scripts/verify-p23.sh --with-checker`。每次使用新的 `artifacts/p25/run.*` 批次目录。单次运行的命令为 `uv run --locked acceptance-fixture run-case DEV-01`，可追加 `--variant fault` 或 `--exercise partial` 验证另两种结论。

关站后，在 WSL 项目根目录运行以下命令，读取本批正常新建的合同、操作及独立事实，重新得到逐项结论。通过、业务失败、无法判断的退出码依次为 0、1、2。[本例的原始结论](../artifacts/p25/run.nWtTEDH9/acceptance/22da565c-d3f0-4aee-866f-b527211e73b4/result.json)

~~~bash
source scripts/environment.sh
uv run --locked acceptance-fixture check-run artifacts/p25/run.nWtTEDH9/acceptance/22da565c-d3f0-4aee-866f-b527211e73b4
~~~

复跑至 P2.6 时在项目根目录执行 `bash scripts/start-db.sh`、`bash scripts/verify-p23.sh --with-reports`。批次中的 `reports/verification.json` 指向演示报告、复跑与故意损坏的副本。单次运行、重新核验已有报告及以同一设置复跑的入口见[实施计划 P2.6](../specs/plan.md)。旧 P2.5 证据可继续用 `check-run` 离线复核。

直接双击本次运行下的 `report.html` 可查看生成时的结论并核对本地副本。启动 `uv run --locked acceptance-fixture serve-reports` 后，访问本机 8073 的 `/runs/<运行编号>/` 可在每次打开时核验文件。报告服务只读本机验收记录，独立于练习站。

使用 `bash scripts/verify-p23.sh --with-agent` 复跑整套本机检查，模型调用由本机对照服务处理。真实调用先启动练习站，加载 `scripts/environment.sh` 后执行 `uv run --locked acceptance-fixture run-agent DEV-01`。DeepSeek 官方地址、模型名和人民币 5 元单次限额在 WSL 项目状态目录的 `model_config.json` 中，API Key 在同目录的 `model_api_key` 中。两份文件的权限已核对为 `0600`，报告记录用量及估计费用。[实测命令](../specs/plan.md) · [官方定价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)

使用 `bash scripts/verify-p23.sh --with-rag` 复跑含检索的本机检查。练习站运行时，可用 `uv run --locked acceptance-fixture run-agent DEV-03 --rag on`，对应对照用 `--rag baseline`。模型安装、资料构建、问答及独立复核见设计说明。[命令和证据](RAG_DESIGN.md)

使用 `bash scripts/verify-p23.sh --with-tasks` 复跑全量本机检查。启动常规任务服务时，先初始化项目 MySQL 并运行专用 Redis，再分别启动练习站、`serve-tasks` 和 `task-worker`。命令行入口为 `acceptance-fixture task`。[完整命令](../specs/plan.md#启动和演示)

### P9.1 本机工作台

在 Windows 的项目目录构建页面。已安装 pnpm 10.33.0 时，可直接运行两条命令中的 `pnpm --dir frontend …` 部分。

~~~powershell
npx.cmd --yes --package=pnpm@10.33.0 pnpm --dir frontend install --frozen-lockfile
npx.cmd --yes --package=pnpm@10.33.0 pnpm --dir frontend build
~~~

按 P5 的步骤在 WSL 启动练习站、任务服务和执行进程，然后在浏览器打开 `http://127.0.0.1:8074/`。构建完成后启动或重启任务服务，页面与任务请求共用该地址。[启动和演示](../specs/plan.md#启动和演示)

选择登记的用例及正常版或预设故障版并提交，页面会打开新任务的详情。历史按提交时间倒序，每页十条，可打开已有任务并回到原页。提交范围为事项管理练习站的六个固定脚本用例，命令行和原有任务入口仍可用。[提交与历史](../artifacts/p9/run.4NpWiobF/browser-verification.json)

详情自动显示最新步骤和执行状态，断线时保留上次记录，恢复后继续显示原编号。运行中可申请取消，已经发生的网站改动保留。任务结束后可按原设置重跑，新任务的详情链接到原任务。「查看验收证据」打开逐项对照、实际引用和原始文件，报告准备后可打开原报告。

页顶「结果比较」读取项目下的 `artifacts/p6/run.2026-11-27/`。本机归档存在时可看分组及逐轮结果，打开冻结协议、原始汇总和下载逐次记录。缺少该批归档时显示暂无正式比较记录。[P6 归档复核](../artifacts/p9/final.mx0l4v8brzm/p6-offline-review.json)

构建页面并准备测试库及 P6 原始批次后，使用 `P9_E2E=1 bash scripts/verify-p23.sh --with-tasks` 复跑全量和浏览器流程。[全量检查](../artifacts/p9/final.mx0l4v8brzm/regression.log) · [最终页面复验](../artifacts/p9/final.mx0l4v8brzm/release.log)

## 8. 下一步与优先级

P9 的四个工作单元均已完成本机验收。使用上面的工作台步骤及实测记录进行交付核对。[完成记录](../specs/task.md#2026-11-29-p9-验收与交付)

- P9.1 用 `GET /tasks/catalog` 读取登记用例，`GET /tasks` 读取同一任务队列的历史。详情使用任务编号读取状态，报告沿用 `/runs/<编号>/`。Kanboard 的 P7 实测继续使用其独立入口。[任务入口](../src/acceptance_fixture/task_api.py) · [报告](../src/acceptance_fixture/reporting.py) · [P7 验证](P7_VALIDATION.md)
- P9.2 通过 `GET /tasks/<编号>/progress` 读取正式状态、已登记步数及最近一步。执行时每秒读取，暂时不可用会放缓重试，恢复连接立即读取同一编号。取消与重跑由页面按钮调用原入口，已有任务和报告可以继续查看。[进度读取](../frontend/src/progress.ts) · [任务服务](../src/acceptance_fixture/task_api.py)
- P9.3 的 `GET /tasks/<编号>/review` 沿用原报告的完整性检查。逐项结果和整单结论各自读取正式记录，引用只展示实际提供给模型的内容。[证据页](../frontend/src/review.tsx) · [原报告](../src/acceptance_fixture/reporting.py)
- P9.4 的 `GET /comparison` 读取已冻结的 P6 汇总和协议。三个原始记录链接按文件名单提供，页面展示的结果适用于本次自建站、模型和样本。[归档读取](../src/acceptance_fixture/comparison.py) · [P6 评估](P6_EVALUATION.md)

AC-11 本机通过，结果与正式记录一致，已核对部分检查完成时的整单状态、同一编号的断线恢复、证据失效、比较页与空态。[验收清单](../specs/task.md#2-项目验收清单整项进度)

每个工作单元先写完成标准，再实施和实际验证，把结果、证据、失败与下一步记到 task.md。需求和约束变更同步 spec.md，阶段和实施路径变更同步 plan.md。再次换会话时刷新本页的快照。
