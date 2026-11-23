# 网站自动验收开发交接

> 交接日期 2026-11-23（Asia/Shanghai）。P2.1—P2.3 已完成，P2.4 尚未开始。本文件是换会话时的快照。持续进度见 [task.md 第 0 节](../specs/task.md)，验收约束见 [spec.md](../specs/spec.md)，阶段安排见 [plan.md](../specs/plan.md)。

## 1. 从哪里接手

- Windows 项目根目录为 `D:\Desktop\网站自动验收`，从 WSL 使用 `/mnt/d/Desktop/网站自动验收`。打开这份现有工作区。
- 交接时分支为 `main`，`HEAD` 为 `a72e422`，与本地记录的 `origin/main` 一致，暂存区为空。三份 `specs` 文档有未提交修改。P2.1—P2.3 的代码、测试、配置及依赖锁都在未跟踪文件中，本次新增交接文件也留在工作区。
- **只克隆仓库或只打开 `a72e422` 会缺少已实现的 P2 代码。** 新会话先看 `git status --short --branch --untracked-files=all`，保留现有修改和未跟踪文件。需要跨机器迁移时，先由用户决定如何保存当前工作区。
- 读完本页后，依次读 [任务状态](../specs/task.md)、[P2.4 计划](../specs/plan.md) 和 [用例合同与动作约束](../specs/spec.md)。当前用户指令、实际工作区与运行结果优先于历史记录。

## 2. 项目目标和技术栈

做一套能实际操作网站并留下证据的网页验收工具。设计上，固定脚本和 Agent 共用受限的浏览器操作层。独立检查器先确认必要的操作确实到达，再核验业务事实。页面提示成功、截图或模型自述只能作为观察，是否通过取决于冻结的验收合同与独立证据。

| 状态 | 技术与用途 |
| --- | --- |
| 已用并验证 | Windows 11 上的 WSL2 Ubuntu；Python 3.12.16、uv 0.13.9 与 `uv.lock`；练习站使用 FastAPI、Uvicorn、Jinja2，控制命令使用 argparse |
| 已用并验证 | Docker Compose、MySQL 8.4.13、SQLAlchemy、PyMySQL；项目专用数据卷和分离的读写角色 |
| 已用并验证 | Playwright Python 1.64.1 与 Chromium 无头浏览器、pytest、Ruff；已有正常站回归和六组开发复现 |
| 规划 | P2.4 公共浏览器工具、P2.5 独立验收器、P2.6 正式运行记录与报告。Typer/Rich、结构迁移工具等按对应工作单元决定引入 |
| 规划 | P3 单 Agent、LangGraph 与百炼 Qwen 工具调用；P4 版本化 RAG、Qdrant、BM25；P5 Redis/Celery；P6 对照评估，P7 固定版本开源站，P9 可选展示前端 |

## 3. 系统架构与关键文件

本地控制命令准备八条种子并建立隔离会话。Chromium 操作练习站，练习站用自己的账号读写事项。开发测试通过独立只读账号核对记录，或检查每一页的实际结果，并在本地保存证据。

后续在这条路径上加入共用的浏览器操作层、独立验收器和报告，再接入 Agent、资料检索及调度。当前 MySQL 的验收库只有预留的运行登记表，正式运行、步骤、结论和证据表属于 P2.6。

| 文件 | 作用 |
| --- | --- |
| [cli.py](../src/acceptance_fixture/cli.py) | `acceptance-fixture` 的启动、准备运行与只读快照入口。网页服务监听本机 |
| [control.py](../src/acceptance_fixture/control.py) | 八条种子、独立命名空间、按指定运行重置、保留运行模式和只读快照 |
| [conditions.py](../src/acceptance_fixture/conditions.py) | 正常模式、六种故障与双提交观察的合法组合 |
| [web.py](../src/acceptance_fixture/web.py) / [form.html](../src/acceptance_fixture/templates/form.html) / [list.html](../src/acceptance_fixture/templates/list.html) | 健康检查、会话校验、浏览器表单、筛选及分页。创建表单有独立提交标识 |
| [storage.py](../src/acceptance_fixture/storage.py) / [config.py](../src/acceptance_fixture/config.py) | 按运行读写、短事务、普通模式同表单去重、按角色建立连接 |
| [observations.py](../src/acceptance_fixture/observations.py) | DEV-04 的到达与响应时序观察。等待在数据库事务之外，最多约两秒 |
| [compose.yaml](../compose.yaml) / [基础初始化](../infra/mysql/init/00-bootstrap.sh) / [001-p23](../infra/mysql/001-p23.sh) | 专用 MySQL、初始表与权限、可重复执行的增量升级 |
| [environment.sh](../scripts/environment.sh) / [start-db.sh](../scripts/start-db.sh) / [verify-p23.sh](../scripts/verify-p23.sh) | 本机环境配置、启动并升级项目库、跑开发复现并保存证据 |
| [P2.1 数据库测试](../tests/test_p21_database.py) / [P2.2 浏览器回归](../tests/test_p22_browser.py) / [P2.3 对照测试](../tests/test_p23_cases.py) | 分别验证读写权限、正常站和隔离、六组故障对照及边界 |
| [pyproject.toml](../pyproject.toml) / [uv.lock](../uv.lock) | 项目版本、入口和当前依赖锁 |

## 4. 已验证事实与完成进度

- **P2.1 已完成并经用户审核。** 已锁定依赖，并实测项目库读写、只读账号写入被拒绝、验收记录账号跨库查询被拒绝、Chromium 可在 WSL 加载及操作页面。
- **P2.2 已完成并经用户审核。** 真实浏览器验证过新建、修改、标题查询、组合筛选和翻页；刷新后修改可见。不同运行的数据隔离，重置恢复八条种子并撤销旧会话。已有测试数据在专用容器重建后按快照核对一致。
- **P2.3 已完成开发验证。** 上次在桌面仓库运行 `bash scripts/verify-p23.sh`，19 项通过（12 个对照场景、5 项既有检查、2 项边界检查，10.32 秒）。六个正常场景均满足合同，六个单故障场景都观察到对应差异。项目库的 001-p23 重复应用，原八条快照保持一致。
- **本轮交接重新核对了证据文件，沿用上述历史实测结果。** [证据目录](../artifacts/p23/run.smlzHMyj)有 12 份对应独立运行的场景 JSON、10 条服务端观察、[单次提交记录](../artifacts/p23/run.smlzHMyj/single-submission.json)和[假成功截图](../artifacts/p23/run.smlzHMyj/DEV-01-fault.png)。本轮未再次执行浏览器测试。
- **P2.4 及后续尚未开始。** 当前页面动作在开发测试中直接调用 Playwright。调用这些测试可复现现象，通用浏览器工具和正式独立验收结果留给后续阶段。源代码及数据层可以作为起点，开发场景通过不等于评测机或 Agent 已验收。

## 5. 重要决定

1. **控制端负责准备，浏览器只做业务动作。** 每次运行默认正常或只带一种故障。模式由控制端冻结。重置局限于该运行，浏览器页面和请求参数没有模式选择、重置、数据库管理能力。
2. **隔离与权威结果分开。** 项目专用 MySQL 同时承载 `fixture_p2` 和 `harness_p2`。练习站、初始化、只读核验和结果记录使用各自账号，浏览器只访问练习站。原有 MySQL 与 Redis 属于用户环境。
3. **真实触发先于事实判断。** 成功提示、单个 HTTP 状态和截图不能单独证明保存；筛选分页要逐页查实际编号。一次不确定的写入先只读核验，避免重复提交。正式判定只能使用实际动作与独立事实，准备时的故障标签只供维护者对照。
4. **专门验证同表单重复提交。** 正常版在短事务里用同一表单的标识检查重复，故障版会产生两条。服务端记录到达与响应准备的顺序，测试确认两个请求来自同一表单、内容相同，且第二次在约两秒内先于首次响应到达。只有一次到达时，重复提交证据不成立。
5. **缩小下一步交付。** 先让固定脚本和未来 Agent 共用一层浏览器动作，再做独立验收与真实报告。开发者掌握的故障代码、合同答案、开发证据与会话资料留在维护侧，运行中的 Agent 和 RAG 使用各自的白名单。

## 6. 已知问题、未验证项与待办

| 分类 | 当前情况 |
| --- | --- |
| 已验证的故障 | 六项均为专门植入：创建提示成功却不保存、同表单重复保存、修改刷新后消失、改错对象、筛选混入、分页重复与遗漏。对应 DEV-01—DEV-06 的完整正常/故障矩阵见 [task.md](../specs/task.md) |
| 已修复的历史问题 | WSL 浏览器原先中文显示成方框。本项目的字体配置可读取 Windows 已有中文字体，P2.2 截图复测正常 |
| 已观察的环境提示 | WSL 提示 Windows 的本机代理未在 NAT 模式镜像。本轮只核对本地运行状态。后续如需联网下载，按当时的实际结果处理 |
| 尚未验证 | 干净机器从零重建、跨进程恢复浏览器、多进程并行调度、项目数据备份恢复、模型账户与额度、RAG 收益、Redis 任务可靠性、开源站适配。已验证本地会话隔离与单进程的双提交观察 |
| 待办 | 固定脚本与 Agent 共用的浏览器动作及证据接口；正式独立检查器与无证据、半途、误操作等测试；持久化报告 |

当前测试范围内，交接记录没有额外确认的正常站故障。上述未验证项和待办需要新的实测证据。

## 7. 环境、启动与测试

交接时已确认 WSL Ubuntu 在运行，Docker Engine 为 29.9.3，Compose 为 v5.7.0，项目专用 MySQL 容器健康。原 MySQL 和 Redis 容器也显示运行，应用对 Redis 的接入未验证。WSL 的 8072 端口当时没有监听服务。

- 练习站默认 `127.0.0.1:8072`。项目专用 MySQL 使用 `127.0.0.1:3308`，Compose 项目名 `website-acceptance-p2`，命名卷 `website-acceptance-p2_mysql_data`。原 MySQL 的 3307 与本项目测试库分开。
- `source scripts/environment.sh` 选择本机 WSL 下的专用环境，默认位于 `~/.local/state/website-acceptance/p2`。依赖与凭据是本机状态，保留该目录与项目数据卷。凭据值留在本机受限配置及运行时，禁止写入交接、Git 或测试证据。
- 新环境先核对 uv、Python 3.12、Docker/Compose 和 Playwright 浏览器依赖。已有本机安装已核对；全新环境的构建仍需实际验证。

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

## 8. 下一步与优先级

1. **优先级 1，P2.4 首条路径。** 保留当前工作区，跑一次必要的基线核对。为 DEV-01 做可复用的受限浏览器操作，覆盖打开练习站、观察控件、填写、提交一次和刷新。提交前建立请求观察，记录可匹配的请求与响应、目标、结果和超时，去除凭据。仅使用本地合成会话。
2. **优先级 2，补足 P2.4 的通用行为。** 扩展到编辑、选择和翻页，检查非法参数、地址越界、定位失败、超时、不同运行隔离。动作层只报告真实发生的操作；通用能力采用显式白名单，DEV-04 的并发提交保留为专门开发场景。
3. **优先级 3，P2.5 后接 P2.6。** 独立验收器先覆盖 DEV-01 的正常、假成功、未提交三条路径，区分通过、失败和证据不足。之后扩展其余开发场景，再添加可回读的持久报告。完整的 Agent、RAG 和队列仍按 [计划顺序](../specs/plan.md)推进。

每个工作单元先写完成标准，再实施和实际验证，把结果、证据、失败与下一步记到 task.md。需求和约束变更同步 spec.md，阶段和实施路径变更同步 plan.md。再次换会话时刷新本页的快照。
