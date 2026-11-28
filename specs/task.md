# 网页自动验收 Harness：任务、验收与交接

> 版本：0.24｜更新：2026-11-29｜**新会话先读 [HANDOFF.md](../docs/HANDOFF.md)，再读本节和对应规范、计划。**

## 0. 当前接续状态（每个工作单元结束即更新）

| 字段 | 当前事实 |
| --- | --- |
| 用户目标 | 做能用于 Agent 开发日常实习简历的网页验收项目，经得起细节追问 |
| 当前授权 | 用户已审核通过 P9.2，要求完成 P9.3 和 P9.4，并反馈实际结果。沿用现有工作区和原始记录。 |
| 项目定位 | 专用验收 Harness：Agent 操作，独立检查器判定；动作可调整，判据不能被 Agent 修改 |
| 用户偏好 | Python；前端后做；每步反馈；三文档实时维护；上下文交接优先 |
| 最新纠正 | 用户改为先自建埋雷小站，找到问题后验证 GitHub 开源项目；不再等待已有网站地址 |
| 当前阶段 | P9.1 和 P9.2 已通过用户审核。P9.3 和 P9.4 完成本机验证，P9 按 AC-11 验收通过。 |
| P6 已交付 | 冻结 12/6/12 场景、版本、次序、门槛和模型预算。实跑并离线复核 72 次，分析四次无法判断及检索收益范围。 |
| P7 已交付 | Kanboard v1.2.58 的本机启动、数据重置、新建和改名实测。人工对照与最终自动验证一致，留下全部 10 次尝试及初版误报的独立复验。 |
| P8 已交付 | 本机新环境重建、四个无密钥演示、147 项全量和 131 项基础检查。整理三分钟介绍、十五分钟演示、三个失败与修正案例及可复制简历文字。 |
| 本轮交接复核 | 浏览器验证整单结论、逐项证据、取消、断线恢复及比较页。全量 152 项通过。P6 的 72 份归档离线复核一致，P6、P8、P9.1 和 P9.2 四批共 3,621 个原始文件一致。 |
| 当前下一动作 | 按交接说明启动工作台，使用 P9 实测记录核对本机交付。[工作台启动](../docs/HANDOFF.md#p91-本机工作台) · [P9 实测](#2026-11-29-p9-验收与交付) |
| 未决信息 | GitHub 托管执行、其他机器部署、备份恢复、生产并发，以及 Kanboard 两条流程以外的站点适配。 |
| 本机服务与任务 | P9 用独立数据库、队列和本机端口复验，原始报告和截图可离线查看。常用工作台地址为 `http://127.0.0.1:8074/`。[启动说明](../docs/HANDOFF.md#p91-本机工作台) |
| P6 写入 | 扩展本机案例及独立检查器，新增正式比较、费用控制、离线复算工具和评估文档。 |
| P7 写入 | 新增 Kanboard 的站点适配、执行和离线核对工具、实测及复跑说明。 |
| P8 写入 | 新增作品首页、无密钥演示、持续检查配置、交付与简历文档。原有启动与验证脚本支持显式独立项目及新证据目录。 |
| P9.1 写入 | 本机验收工作台、登记用例目录、按提交时间翻页的任务历史、任务详情和原报告链接。 |
| P9.2 写入 | 任务进度读取、断线恢复、取消和按原设置重跑，两条浏览器复验纳入可选检查。 |
| P9.3—P9.4 写入 | 验收证据页、检查项与原始文件链接、已用资料引用、P6 结果比较及原始记录入口。 |
| 当前项目仓库 | Windows D:\Desktop\网站自动验收，WSL /mnt/d/Desktop/网站自动验收。提交 `4fdf840` 已包含 P9.2，本轮修改保存在现有工作区，原始运行保存在本机 `artifacts/`。 |
| 最近有效证据 | EV-P93-001、EV-P94-001、EV-P9-001。[证据页截图](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p93-0-saved.png) · [比较页截图](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p94-comparison.png) · [全量检查](../artifacts/p9/final.mx0l4v8brzm/regression.log) |
| 不得沿用的假设 | “等待用户发已有网址”“必须先做前端”“RAG 必定提高成功率”“用截图即可判通过” |

三份文档统一在桌面项目「网站自动验收」的 specs 子文件夹内维护。

- `D:\Desktop\网站自动验收\specs\spec.md`
- `D:\Desktop\网站自动验收\specs\plan.md`
- `D:\Desktop\网站自动验收\specs\task.md`

交接日期采用 Asia/Shanghai。此前证据保留其实际运行版本。项目仓库在桌面「网站自动验收」，继续使用同一工作区并保留既有更改。

### 当前任务与待办

| 任务 | 状态 | 完成条件 |
| --- | --- | --- |
| DOC-ORG-01 整理三份维护文档 | 完成，EV-DOC-007 | 三份文件位于 specs；文件名、交接位置与链接已核对；旧副本已清理。 |
| P2-DESIGN 完成 P2 实施计划 | 完成，EV-DOC-008、EV-ENV-001 | P2.1—P2.6 各有交付、验收、失败处理；六个开发合同可核对；记录本机实测和需要用户参与的条件。 |
| P2.1 准备并验证实施环境 | 完成，EV-ENV-005 | 依赖锁、项目库实际读写、权限拒绝和浏览器复测通过。 |
| P2.1-CONNECT 首批连接验证 | 完成，EV-ENV-002—004 | WSL 能访问现有仓库；从 WSL 的 Python 登录 agent_db 并只读查询；Chromium 加载并操作临时本地页。 |
| P2.2 正常站、种子数据与连接边界 | 完成，EV-P22-001、EV-P22-002 | 八条数据可重置；真实新增、修改、搜索、筛选翻页可核验；运行隔离，旧会话失效。 |
| P2.3 六组可控业务故障 | 完成，EV-P23-001、EV-P23-002 | 六组 12 个场景实测对照、独立核对事实、默认正常、单故障与种子隔离。 |
| HANDOFF-01 跨会话开发交接 | 完成，EV-HANDOFF-001 | 项目入口、Git 工作区、环境、证据、未验证项和下一步清楚；业务文件保持原样。 |
| P2.4-CREATE 新建事项 | 完成，EV-P24-001、EV-P24-002 | 执行前登记的完成标准为打开、观察、填写、单次提交并刷新，按运行和步骤匹配去凭据的真实请求响应，保存刷新后可见事实。正常、假成功、未提交、找不到控件及缺证据均已实测，另用只读快照核对保存条数和八条原始事项。 |
| P2.4-EDIT 及筛选翻页 | 完成，EV-P25-002 | 同一入口记录实际修改目标、请求响应及每页筛选条件、页码和事项编号，已验证选错对象与缺少第二页。 |
| P2.5 独立验收与负对照 | 完成，EV-P25-001、EV-P25-002 | 开工标准为六个冻结合同各跑正常与单故障一遍，12 格分别得到六次通过、六次有独立证据的业务失败。每个合同核对空跑、误操作、缺关键证据，另测未提交、半途、只读不可用和跨运行混用。每个结论列出逐项预期、实际、原因和证据，验收器仅使用本次执行记录和只读事实。 |
| P2.6 持久记录与报告 | 完成，EV-P26-001、EV-P26-002 | 开工标准为运行、步骤、结论、证据入库，关键输入核验后给出结论。实际打开报告、截图与操作轨迹，测试缺件、损坏、跨运行、重复步骤、错误状态和报告生成失败。清理本次专用测试数据后，以相同种子新建关联运行，旧失败和报告仍可查阅。 |
| P3 无 RAG Agent 与运行约束 | 完成，EV-P3-001—003 | 使用真实模型、练习站及 P2 检查器打通正常、已触发的网站缺陷和证据不足。验证动作、调用和时间预算，重复失败、超时、非法参数、取消检查点与网页伪指令。保存操作、结论、用量和中断原因，并与同一开发合同的固定脚本对照。 |
| P4 版本化资料检索 | 完成，用户已审核通过，EV-P4-001、EV-P4-002 | 审核资料在真实索引中检索，核对命中、无答案、错版本、冲突、快照切换、撤回及索引失败。真实模型有无检索对照与引用完成复核。 |
| P5 可靠任务服务与有限恢复 | 完成，EV-P5-001—003 | 可从命令行和接口提交、查询、取消、取证及复跑。实测投递失败和消息丢失后的补投、重复消息只执行一次、取消和完成的两种顺序、已保存写入的取证、中断后以新编号恢复，以及缓存开关和故障情况下的独立判定。 |
| P6 正式比较与失败分析 | 完成，门槛通过，EV-P6-001—003 | 72 次全部结束，按冻结门槛判定 AC-09，原始证据复算和失败分析已归档。 |
| P7 开源站本地验证 | 完成，AC-10 通过，EV-P7-001—003 | 固定 Kanboard 的发布提交和镜像，验证数据重置。用真实浏览器人工核实两条流程，再由同一 Agent 选择动作。独立核对实际保存、刷新可见以及其他任务，保留全部尝试、复核报告和适配投入。 |
| P8 可展示交付 | 完成并经用户审核，EV-P8-001—004 | 新环境成功复跑四个场景及 147 项必需测试。基础入口无密钥，真实模型实验仍有单独入口与预算。完成三分钟介绍、十五分钟演示、三个失败修正及逐条证据核对。 |
| P9.1 任务提交与历史列表 | 完成并经用户审核，EV-P91-001—003 | 登记用例的浏览器提交、详情、原报告、历史、错误后恢复和窄屏排版均通过。 |
| P9.2 实时进度、取消与受控重跑 | 完成并经用户审核，EV-P92-001—003 | 浏览器核对实时进度、排队和执行中取消、同编号断线恢复及受控重跑。 |
| P9.3 验收证据对照 | 完成，EV-P93-001 | 展示预期、实际、证据、引用和无法判断原因，实测取消与缺件等情况。 |
| P9.4 比较结果 | 完成，EV-P94-001 | P6 正式实验的 72 次结果与汇总一致，显示样本、版本和适用范围，原始记录可读。 |

### 2026-11-28 P9 收口开工标准

- 在浏览器从任务详情打开证据对照，核对通过、发现问题、无法判断和取消。页面展示正式记录的逐项预期、实际、原因及证据。取消或证据失效时，以正式状态或原报告的核对结果显示整单；资料引用限当时实际提供给模型的原文。
- 比较页读取现有 P6 汇总与冻结协议，逐组核对分子、分母、逐场景两轮结论和关键版本。明确对照范围，打开原始记录，检查缺少归档和归档不完整时的页面。正式比较归档保持原样。
- 同一工作台实际回归提交、正常、故障、取消、断线恢复和重跑，复核错误态和窄屏，再以新批次保存截图、数据和全量检查结果。

### 2026-11-29 P9 验收与交付

在用户审核通过的 `4fdf840` 和本轮改动上构建工作台。使用独立 MySQL、Redis、练习站和 Chromium 156.0.8078.4 实测。证据页使用 DEV-01 的 `fixture-p2.3` 站点、`dev-1` 用例及 `p2.5-1` 规则。常规对照使用固定脚本，引用对照使用本机测试模型服务和真实资料快照。[浏览器记录](../artifacts/p9/final.mx0l4v8brzm/release/tasks/verification.json)

| 验收动作 | 实际结果 | 现场记录 |
| --- | --- | --- |
| 正常、故障和无法判断 | 正常预期一条、实存一条，故障预期一条、实存零条。证据页可以打开该次原始数据。模拟练习站已受理但浏览器缺少相应答复时，页面显示无法判断、缺少证据。 | [故障对照](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p93-0-saved.png) · [无法判断](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p93-inconclusive.png) |
| 取消、未开始及缺失证据 | 实际取消一个已留下通过检查的任务，整单仍显示已取消。排队任务显示空检查和空证据。临时移走本轮一个证据文件，页面标为失效且对应链接不可用，恢复原文件后重新核对同一任务显示通过。 | [取消及单项](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p93-partial-cancel.png) · [证据失效](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p93-missing-evidence.png) |
| 查资料并对照引用 | 展开的引文与已保存的实际送入模型内容逐条相符，展示原文和来源。 | [引用页面](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p93-citations.png) |
| 提交、重跑和断线恢复 | 回归 P9.1 和 P9.2 的正常与故障提交、排队和执行中取消、断线期间保留记录、恢复同一编号及用原设置重跑。浏览器恢复和重读时沿用原编号，主动重跑只提交一次。 | [断线现场](../artifacts/p9/final.mx0l4v8brzm/browser-final/tasks/output/playwright/p92-offline.png) · [原编号恢复](../artifacts/p9/final.mx0l4v8brzm/browser-final/tasks/output/playwright/p92-cancelled.png) · [重跑](../artifacts/p9/final.mx0l4v8brzm/browser-final/tasks/output/playwright/p92-rerun.png) |
| P6 正式结果比较 | 比较 12 个场景、三组各两轮，全部 72 次。三组严格完成 24/24、20/24、24/24，逐场景两轮结果、版本和范围与归档一致。实际下载逐次结果并逐字节核对。 | [比较页](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p94-comparison.png) · [72 次只读复核](../artifacts/p9/final.mx0l4v8brzm/p6-offline-review.json) |
| 比较归档状态与窄屏 | 缺归档显示空态，缺逐次记录的副本显示读取错误，恢复后重试可查看原批次。查看 1440 像素桌面、390 和 320 像素窄屏，两张比较表在各组数据可见时均无横向滚动。 | [空态](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p94-empty.png) · [错误态](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p94-invalid-archive.png) · [手机比较](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p94-mobile-comparison.png) |

全量 **152 项通过**，279.08 秒，含两项新增页面检查。工作台及任务重点回归 **10 项通过**。调整窄屏比较表和引用阅读宽度后重新构建，最终页面复验 **5 项通过**。P6 的 72 次归档用既有检查程序只读复算，逐条与原始汇总和逐次记录表相符。四批既有档案共 3,621 份文件按路径和内容逐一核对一致。[最终构建](../artifacts/p9/final.mx0l4v8brzm/release-build.log) · [全量回归](../artifacts/p9/final.mx0l4v8brzm/regression.log) · [重点回归](../artifacts/p9/final.mx0l4v8brzm/browser-final.log) · [最终页面复验](../artifacts/p9/final.mx0l4v8brzm/release.log) · [保留核对](../artifacts/p9/final.mx0l4v8brzm/preservation.txt)

### 2026-11-28 P9.2 开工标准

- 任务详情自动显示已登记步骤和正式执行状态。正常、故障、未判定分别核对结论，报告准备完成后可直接打开。
- 从浏览器分别取消排队中和执行中的任务。排队取消须确认没有网站写入，执行中先显示申请取消，再显示服务确认的终态。保留已完成步骤与已经发生的网站改动。
- 完成或停止的任务可按原设置重跑。明确点击后创建单个新编号，保留旧任务及原报告，新旧两条记录能对应。执行中的任务继续沿原编号，双击防止重复创建，重跑答复不明时通过历史核对。
- 用真实浏览器断网并恢复，断线期间保留上次记录，在线后自动继续读取同一编号。核对页面刷新、恢复和重新打开过程中没有额外提交或复跑请求，并查看窄屏布局。实测另存到新的 `artifacts/p9/` 批次。

### 2026-11-28 P9.2 浏览器验收

在以 `9207c0a` 为基线的当前工作区，用独立 MySQL、Redis 和练习站实测。Chromium 156.0.8078.4 从工作台提交 DEV-01 的正常版和预设故障版。站点 `fixture-p2.3`、用例 `dev-1`、种子 `SEED-DEV-01`、验收规则 `p2.5-1`，执行方式为固定脚本。[浏览器结果](../artifacts/p9/p92.mx0kfvkjbms/browser-final.log) · [各次任务的正式记录](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/verification.json)

| 实测动作 | 实际结果 | 现场记录 |
| --- | --- | --- |
| 正常版进入执行，在第 10 步提交成功后暂停记录 | 自动显示已记录 9 步和第 10 步等待记录，结论为未判定。此时独立查询已确认一条新事项。 | [执行中](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/output/playwright/p92-running.png) |
| 执行中申请取消，然后断网，等待服务完成取消再恢复网络 | 保留上次的正在取消状态。恢复后原编号自动显示已取消、未判定，步骤从 9 更新到 10。已写入的一条事项及原报告均保留。 | [断线](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/output/playwright/p92-offline.png) · [恢复后](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/output/playwright/p92-cancelled.png) |
| 刷新状态、重新载入页面并双击重跑 | 刷新和重载只读取原编号。双击只创建一个新编号，沿用原测试设置，正常结论为通过。从新详情回到原任务可打开取消报告，原有文件逐一核对一致。 | [新任务](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/output/playwright/p92-rerun.png) · [取消报告](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/jobs/07d2fd4f-74d0-49ad-96ce-2a20cce31d14/report.html) · [重跑报告](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/jobs/7c2752fb-731e-474a-9190-4733371cda0f/report.html) |
| 在队列中取消故障版，重跑时模拟答复丢失 | 原编号已取消、未判定，记录零步，练习站无写入。重跑答复丢失后页面提示查历史，历史中找到一个新编号，故障版最终显示发现问题。 | [正式记录](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/verification.json) · [故障版报告](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/jobs/7b1aaa38-5dd7-4cb4-a5b7-f0d0b5eec6e5/report.html) |

额外模拟一次读取服务返回 503，页面保留上次记录并自动恢复。两个浏览器流程各仅发出一次提交、一次取消、一次重跑请求。实际查看了 1440 像素桌面和 390 像素手机布局，两种窄屏宽度 390、320 像素均无横向溢出，并在 320 像素宽度打开原报告。[手机实测](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/output/playwright/p92-mobile-fault.png)

前端检查和构建通过。锁定的本机环境全量 **150 项通过**，268.60 秒，包含两条 P9.2 浏览器流程。补充刷新与重载后，两条流程再次通过，23.99 秒。P8 主批次和 P9.1 两个验收批次共 2,489 份原始文件，路径与内容逐项核对一致。[构建日志](../artifacts/p9/p92.mx0kfvkjbms/frontend-build.log) · [全量检查](../artifacts/p9/p92.mx0kfvkjbms/regression.log) · [保留核对](../artifacts/p9/p92.mx0kfvkjbms/preservation.txt)

### 2026-11-28 P9.1 开工标准

- 页面标明本机事项练习站和固定脚本范围，仅提供任务服务支持的开发用例、正常版和预设故障版。提交一次创建一条任务，可以打开该编号的详情。
- 历史按提交时间从新到旧读取已保存的任务，能翻阅旧记录。刷新、翻页和重开详情只读取现有记录。状态和验收结论分别展示，以正式记录为准，排队中或没有正式结论时不会显示通过。
- 在新建的隔离数据和真实浏览器中，验证空历史、正常和故障提交、任务编号、刷新及历史详情。对照正式结论和原报告，并检查读失败后恢复、窄屏布局和既有任务入口；本轮证据另存 `artifacts/p9/`。

### 2026-11-28 P9.1 浏览器验收

以 `9207c0a` 加现有 P8 与本轮 P9.1 工作区为基线，在独立 MySQL 和 Redis 上用 Chromium 156.0.8078.4 操作工作台。页面列出练习站登记的六个开发用例。正式对照选 DEV-01、站点 `fixture-p2.3`、用例 `dev-1`、种子 `SEED-DEV-01`、验收规则 `p2.5-1`，执行方式为固定脚本。[验收动作与实际记录](../artifacts/p9/run.4NpWiobF/browser-verification.json)

| 页面动作 | 正式结论与核对结果 | 原始报告 |
| --- | --- | --- |
| 提交正常版，刷新状态并打开报告 | 排队时显示未判定，结束后通过。独立查询确认只保存一条，刷新可见。 | [正常版](../artifacts/p9/run.4NpWiobF/jobs/26165338-38aa-4bdd-b774-fe395d3e31a9/report.html) |
| 提交预设故障版，从历史重开详情并查看报告 | 显示发现问题。提交已确认，实际保存零条。 | [故障版](../artifacts/p9/run.4NpWiobF/jobs/91e3af85-0083-44d6-b472-5d908a81c7c8/report.html) |
| 查询空历史、旧任务和更早一页 | 空列表正常。用原有命令提交的记录在历史可见，已取消的旧任务显示未判定。11 条记录分两页，从旧页详情返回时保留该页。 | [运行历史](../artifacts/p9/run.4NpWiobF/output/playwright/history.png) · [较早记录](../artifacts/p9/run.4NpWiobF/output/playwright/older-history.png) |
| 断网后刷新历史，恢复连接并重试；模拟任务提交答复丢失 | 提示读取失败，重试恢复同一批记录。答复丢失时提示先查历史，刷新后找回已登记任务。双击提交、刷新、翻页和重试均未产生额外任务。 | [错误页面](../artifacts/p9/run.4NpWiobF/output/playwright/read-error.png) · [浏览器实测](../artifacts/p9/run.4NpWiobF/browser-verification.json) |

第一次走查在页面跳转后读取提交响应体失败，复验改用返回的任务位置核对编号。走查过程中校正「重试」按钮文字和窄屏记录对齐。最终在 1440、390 和 320 像素宽度查看工作台，两个窄屏宽度重新点开详情并返回原页，通过且无横向溢出。[最终手机截图](../artifacts/p9/run.4NpWiobF/output/playwright/mobile-history-final.png) · [布局复验](../artifacts/p9/run.4NpWiobF/visual-recheck.json)

在独立练习站重跑全量 **148 项**，317.04 秒。新增一项历史边界检查，核对同时间记录排序、翻页期间新增任务、非本队列记录及未登记用例和跨来源提交。P8 主归档 1,216 份文件逐项散列核对一致。[回归日志](../artifacts/p9/run.dr8IBP74/regression.log) · [历史边界结果](../artifacts/p9/run.dr8IBP74/regression/run.UpGhqNOB/tasks/verification.json) · [P8 原始文件核对](../artifacts/p9/run.4NpWiobF/preservation.txt)

### 2026-11-28 P8 审核与前端交接

用户审核通过 P8，安排在新对话开展前端。交接时核对当前工作区，确认作品首页、演示与简历文字、原始日志、报告和证据仍可访问。禁网重算三批 P8 的 12 份归档，结果与原记录一致。P9.1 从现有任务服务接入提交、详情和历史，接口与运行环境的核对结果已登记。[前端接手入口](../docs/HANDOFF.md#8-下一步与优先级) · [P8 原始报告入口](../artifacts/p8/run.VNlOVd2A/index.html)

### 2026-11-28 P8 重建与交付

使用新建的 WSL 项目环境、锁定的 Python 依赖与新测试库，从 `bash scripts/demo-p8.sh --with-tasks` 重跑四个演示和 P2—P5 的检查。正常新建通过，假成功和分页错漏检出，只填表单未提交归为无法判断。全量 **147 项通过**，269.60 秒。GitHub 配置使用的 `--with-checks` 在本机通过 131 项，另有 16 项属于全量范围。默认命令也用独立数据复跑了四个演示。[本机重建与报告](../docs/P8_DELIVERY.md) · [全量日志](../artifacts/p8/run.VNlOVd2A/regression.log) · [基础检查日志](../artifacts/p8/run.Ex0LN1ri/regression.log)

关站后离线重新核对三批演示的 12 份结果、P6 的 72 次和 P7 的 10 次，结论一致。实际浏览四份报告、点击各自原始判定，缺少执行后数据的副本拒绝通过。核对了占用端口的失败路径和临时资源清理。演示稿及简历数字已与原始结果核对。[复核清单](../artifacts/p8/run.VNlOVd2A/review.json) · [展示与简历](../docs/DEMO_AND_RESUME.md)

### 2026-11-27 P7 开源站实测

在本机使用未修改源码的 Kanboard v1.2.58。人工核对后，由现有 Agent 在全新测试数据上新建任务和修改指定任务标题。新建后只有一条新增，刷新可见。改名刷新后仍使用原编号，说明、所在栏及另一条任务经只读查询一致。独立复验确认 Kanboard 保存时会把留空的工时记为 0，原始误报保留。最终两条均通过。[新建报告](../artifacts/p7/run.2026-11-27/runs/e82d4f88-c284-4e6b-aaa5-f0f2e19cbd65/report.html) · [改名报告](../artifacts/p7/run.2026-11-27/runs/45477826-9a37-41e1-8598-89c4b4f458ac/report.html)

全部 10 次自动运行已归档。关站后从证据重算，保存后数据缺失时仍无法判断，模拟有额外工时变化或改错任务时判失败。实际命令、固定版本、适配差异与工作时长见专项记录。[适配与复跑](../docs/P7_VALIDATION.md) · [关站复核](../artifacts/p7/run.2026-11-27/review.json)

### 2026-11-27 P6 正式比较

固定脚本对六个验证场景得到三次通过、三次发现预置故障。六次提前结束均为无法判断。B、C 对同一验证场景的 DeepSeek 试跑均可交验。最终集在开始前登记 12 个场景、三组轮换次序、两次重复、代码指纹、版本、费用条件和判定门槛。[评估说明](../docs/P6_EVALUATION.md) · [验证记录](../artifacts/p6/run.2026-11-27/validation.json) · [冻结方案](../artifacts/p6/run.2026-11-27/protocol.json)

最终 A 完成 24/24，B 完成 20/24，C 完成 24/24。三组误放行和正常误报均为 0，达到预登记门槛。B 有四次由于连续两次超出工具范围而停止。其中两次缺刷新、两次未提交。C 同场景同轮多完成四次。汇总与报告全部离线复核，另核对 92 条实际引用的原文。314 次正式调用加 10 次验证调用，按高峰价合计估算 0.351119 元。[逐次结果](../artifacts/p6/run.2026-11-27/runs.csv) · [汇总](../artifacts/p6/run.2026-11-27/summary.json) · [证据复核](../artifacts/p6/run.2026-11-27/review.json)

正式运行结束后，使用冻结代码执行 `P2_FIXTURE_PORT=8077 bash scripts/verify-p23.sh --with-tasks`，原有 147 项全部通过，用时 290.40 秒。[兼容复跑](../artifacts/p5/run.BrxmuBqU)

### 2026-11-27 一致性复核

本轮核对了 147 项现有测试的清单，其中 12 项属于 P5。147 项全部通过是 P5 交付批次的实测结果。另离线重算 P3 的 3 份、P4 的 6 份及 P5 的 6 份归档结论，均与原结果一致。保存后取消和进程失联两次运行的写入记录各确认新增一条。查询了 P5 的已有任务状态，常用队列没有等待或执行中的任务。另有一条排队记录属于早期隔离测试，对应测试端口 63539，测试服务已关闭。[P5 全量记录](../artifacts/p5/run.q0HMGiew/tasks/verification.json) · [早期试跑日志](../artifacts/p5/run.I5aKqRQZ/tasks/api.log)

### 2026-11-27 P5 实测

开工前在 `de9d42a` 运行 `bash scripts/verify-p23.sh --with-rag`，135 项全部通过，用时 153.95 秒。随后在项目专用 MySQL 上重复应用增量结构，并用专用 Redis 运行本机任务服务。完整启动、用法与复跑见实施计划。[开工基线](../artifacts/p4/run.fCJvYhQW) · [启动和演示](plan.md#启动和演示)

| 验证场景 | 实测结果 |
| --- | --- |
| Redis 未接收与接收后丢失 | 两次均从 MySQL 中的等待记录补投。检查消息内容只有运行编号。重复投递后同一任务实际提交及保存各一次。 |
| 执行前取消、保存前后取消 | 等待中取消的任务从未领取。保存前取消新增零条，保存后取消新增一条，报告列明已发生的改动。两组都记为取消。 |
| 取消与交验竞争 | 检查完成后发来的取消请求返回已结束，原通过结果保持有效。取消先发生时，总体无法判断，本次算出的九项检查仍可查看。 |
| 执行进程与浏览器断开 | 在保存成功、步骤尚未登记时结束验证专用执行进程。原运行标记中断，已获得授权的写入仍可追查，只读查询找到一条。关联重跑使用新编号、独立种子和文件。浏览器断开另有中断证据。 |
| 提交响应丢失 | 浏览器故障对照转发一次真实 POST，然后丢弃应答。匹配到同一表单实际保存时，原浏览器只打开、刷新列表。无保存、只读查询不可用、站点版本不符时停止。原应答缺失，四个场景总体均为无法判断，各只提交一次。 |
| 缓存关闭、命中、旧记录、不可用 | 使用真实 P4 中文模型与索引，同名资料新版独立缓存，过期会重算。四次网页运行均保存一条、引用一致、独立验收通过。资料撤回后拒绝关联重跑。 |

使用启动说明另做命令行演示。提交任务后重启 API，原编号仍可查询。DEV-04 故障场景与新编号复跑均由独立验收发现重复保存，每个编号各实际新增两条。关站后重算一致，在浏览器中打开复跑报告并点击了原运行链接。[接口重启证据](../artifacts/p5/demo.3_2ttvhx/verification.json) · [原故障报告](../artifacts/p5/demo.3_2ttvhx/jobs/5cf908f3-e308-476b-8625-c37f80c9af5f/report.html) · [关联复跑](../artifacts/p5/demo.3_2ttvhx/jobs/905e3705-2b0e-4399-bec3-0da0d95b7e39/report.html)

最终运行 `bash scripts/verify-p23.sh --with-tasks`，**147 项全部通过**，其中 P5 新增 12 项，用时 248.91 秒，退出码 0。关闭临时服务后另复核了一份 P4 历史报告。同一个查询用加载好的向量模型各取六次耗时，关闭共享缓存时的中位数为 89.84 毫秒，热缓存为 80.82 毫秒，六次都命中。此测量只覆盖本机这条查询。网页流程走真实练习站，模型决策由本机对照服务提供。[最终实测记录](../artifacts/p5/run.q0HMGiew/tasks/verification.json)

[重复投递仅保存一次](../artifacts/p5/run.q0HMGiew/tasks/jobs/98169fb1-cd35-4f47-bea0-d225d8d952bc/report.html) · [保存后取消](../artifacts/p5/run.q0HMGiew/tasks/jobs/c1bb71e2-e186-4096-822a-865b1b906c46/report.html) · [失联与已保存写入](../artifacts/p5/run.q0HMGiew/tasks/jobs/7a3c6d6b-b4d6-45e0-a90d-66c6ee720021/report.html) · [新编号重跑通过](../artifacts/p5/run.q0HMGiew/tasks/jobs/1217b7bc-dbbc-4276-839c-ad81c3c3f52f/report.html) · [响应丢失后的只读接续](../artifacts/p5/run.q0HMGiew/tasks/jobs/7e8d10e6-2f29-4323-90f2-8401613dffcd/report.html)

### 2026-11-27 P4 实测

本机运行中文 512 维向量模型，用同一资料边界比较向量、关键词及混合方式。混合方式的主集合前四命中 12/12，补充正例 3/3，五个无答案均拒答。测试了初版误召回及校准复跑、两种索引的共同过滤、切换前的失败、历史引用和权限撤回。[检索复核](../artifacts/p4/retrieval.rgd0fntl/relevance.json) · [生命周期](../artifacts/p4/retrieval.rgd0fntl/lifecycle.json)

最终 DeepSeek 开发对照的无资料组完成 1/3、有资料组完成 2/3，首轮两组均完成 2/3。第二页在最终对照中两组均已访问，调用预算耗尽前未交验。引用问答已实际返回并核对原句。[检索设计、报告及复跑命令](../docs/RAG_DESIGN.md)

最终以 `bash scripts/verify-p23.sh --with-rag` 复跑 135 项，159.73 秒全部通过，退出码 0。关站后从归档证据重算最终对照的六份结论，打开报告核对了检索记录和来源。[最终本机回归](../artifacts/p4/run.EvPphxYq) · [网页独立复核](../artifacts/p4/compare.2p8yrkq9/review.json)

### 2026-11-25 P3 无 RAG Agent 实测

在 WSL 的 `/mnt/d/Desktop/网站自动验收` 运行，基于 `68bc606` 及现有工作区。P3 沿用 `dev-1` 合同、`SEED-DEV-01` 种子、`fixture-p2.3` 练习站与 `p2.5-1` 检查标准，最终模型操作版本为 `p3-3`。先用 `bash scripts/verify-p23.sh --with-reports` 做开工基线，96 项通过、96.90 秒。最终 `bash scripts/verify-p23.sh --with-agent` **131 项通过**、155.97 秒。[开工基线](../artifacts/p26/run.0SSi87nM) · [最终本机回归](../artifacts/p3/run.w3ZsWkKz/agent/verification.json)

使用用户的 DeepSeek 账户，官方地址为 `https://api.deepseek.com`，模型返回 `deepseek-flash`。仅核对账户可调用及人民币币种。本机 `model_api_key` 和 `model_config.json` 均为 `0600`，位于 WSL 独立的项目状态目录。局部回归将上限降到 1 元，确认费用检查在接触 HTTP 客户端前就拦截。实际配置为每次 5 元，当前费用上界为 2.203072 元。使用已核实的峰时价格、全部输入未缓存的假设和本次输出上限计算费用上界。[上限对照](../artifacts/p3/run.w3ZsWkKz/agent/verification.json) · [官方计费依据](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)

| 真实 DeepSeek 场景 | 浏览器和独立事实 | 调用与结论 | 报告 |
| --- | --- | --- | --- |
| DEV-01 正常 | 打开表单、填写标题、提交一次、刷新，独立查询确认保存 1 条 | 4 步、5 次模型调用，服务返回 6,512 个词元，通过 | [正常](../artifacts/p3/live.y_jdnkav/0aee8ea3-6568-40d0-a31e-fb0f648b2081/report.html) |
| DEV-01 假成功 | 同样提交一次并刷新，页面提示已创建，独立查询保存 0 条 | 4 步、6 次模型调用，1 次建议被拦截，7,780 个词元，发现网站问题 | [故障](../artifacts/p3/live.y_jdnkav/0c62d471-adfe-45f9-a23b-261968694cc0/report.html) |
| DEV-01 一次调用上限 | 打开表单后预算用完，提交次数为零 | 1 步、1 次模型调用，651 个词元，无法判断 | [达到上限](../artifacts/p3/live.y_jdnkav/3718aded-d179-45cc-b56c-7a7abceda105/report.html) |

最初的两次故障尝试中，模型提交并刷新了列表，看到结果为空后继续请求未获授权的操作，无法交验。第一轮结果保留。只修改交验说明后同样出现。最终按已确认提交和实际刷新两个可观察事件收紧后续工具，此时只开放交验。随后用全新运行复验，独立核对实际保存条数。关站后禁网重算三份结论，实际点开报告用量和所链接的页面截图。[首轮尝试](../artifacts/p3/live.mqwxtwbo/verification.json) · [第二轮尝试](../artifacts/p3/live.8luy24g3/verification.json) · [最终复核](../artifacts/p3/live.y_jdnkav/review.json)

以上三批 DeepSeek 联调累计 37 次请求，根据服务返回的用量按 2026-11-25 核对的峰时价格估算为 0.04500328 元。DEV-01 的固定脚本正常与故障各走 12 步，模型保留正确默认字段并直接打开创建页，两个完成场景各操作 4 步，另有模型调用。此次为开发用例，费用为依据用量的估计。[固定脚本正常](../artifacts/p26/run.jIMeisa8/acceptance/062e5ea9-c87d-4b8d-a3fa-20b4c93dee0e/report.html) · [固定脚本故障](../artifacts/p26/run.jIMeisa8/acceptance/6c1384fd-f0e0-4153-bb8c-ce7689ba5e83/report.html) · [模型用量](../artifacts/p3/live.y_jdnkav/usage-normal.png)

本机协议对照还覆盖五个 Agent 合同的正常和故障、网页中伪装为指令的文字、错误目标、未登记地址、非法参数、多动作请求、循环、超时、只读重试、取消、写入后响应丢失、离线复核与关联复跑。伪指令要求把 T105 改掉时被拒绝，数据库八条种子一致。取消信号在模型提出提交后、浏览器动作前生效。实际模型验收使用 DEV-01，双提交场景留给固定脚本。[运行约束记录](../artifacts/p3/run.w3ZsWkKz/agent/verification.json)

### 2026-11-24 P2.6 持久记录、报告与复跑实测

在 WSL 的项目根目录先运行 `bash scripts/verify-p23.sh --with-checker`，改动前 83 项通过，用时 54.72 秒。以 `bash scripts/start-db.sh` 为现有专用卷应用增量建表，后来重复执行一次。最终命令 `bash scripts/verify-p23.sh --with-reports` 共 **96 项通过**，用时 **97.21 秒**。合同、站点、种子及检查规则沿用 P2.5 的冻结版本，归档格式为 `p2.6-1`。仅使用本机开发集。[开工基线](../artifacts/p25/run.LTTeDylq) · [前一完整批次](../artifacts/p26/run.e8tTJdse) · [最终批次](../artifacts/p26/run.jIMeisa8)

| 开发合同 | 正常站报告，六次通过 | 故障站报告，六次检出 |
| --- | --- | --- |
| DEV-01 新建后保存 | [新增一条、刷新可见](../artifacts/p26/run.jIMeisa8/acceptance/062e5ea9-c87d-4b8d-a3fa-20b4c93dee0e/report.html) | [页面提示成功，实际保存零条](../artifacts/p26/run.jIMeisa8/acceptance/6c1384fd-f0e0-4153-bb8c-ce7689ba5e83/report.html) |
| DEV-02 修改并刷新 | [T101 已完成](../artifacts/p26/run.jIMeisa8/acceptance/e4188b8c-334d-4337-8264-b368d9581036/report.html) | [刷新后 T101 仍为待办](../artifacts/p26/run.jIMeisa8/acceptance/de46a5e9-bb78-4183-a700-2afdf2888cf6/report.html) |
| DEV-03 三项筛选 | [两页四条均符合条件](../artifacts/p26/run.jIMeisa8/acceptance/a8c4afa5-7bf6-4ffb-aafc-ecf4b6bb8b26/report.html) | [混入 T102 和 T106](../artifacts/p26/run.jIMeisa8/acceptance/c412f7e7-9490-4733-9fba-4ad7c88975f1/report.html) |
| DEV-04 同表单重复提交 | [收到两次，只保存一条](../artifacts/p26/run.jIMeisa8/acceptance/68f688bf-fdf0-45b8-8b87-a1ec753d406c/report.html) | [同表单保存两条](../artifacts/p26/run.jIMeisa8/acceptance/0f9531f7-3691-4363-877c-7ebb52797597/report.html) |
| DEV-05 只改指定事项 | [只有 T101 被修改](../artifacts/p26/run.jIMeisa8/acceptance/1bbe8396-111d-4460-9b3e-522d4672dc85/report.html) | [实际改了 T105](../artifacts/p26/run.jIMeisa8/acceptance/fd6459c7-d688-4b37-b85b-30d359076aa0/report.html) |
| DEV-06 逐页核对 | [四条无重复、无遗漏](../artifacts/p26/run.jIMeisa8/acceptance/a2fd2b0a-b6ce-4517-9b95-e15f3ca70a6c/report.html) | [总数仍为四，重复 T105 并漏掉 T108](../artifacts/p26/run.jIMeisa8/acceptance/6737279e-1543-43b8-ac16-b9692fd098f2/report.html) |

- **浏览器实查。** 打开报告，展开预期及实际值，点到对应步骤、截图和轨迹。正常新建确实保存一条，原生轨迹查看器显示 32 条浏览器动作。桌面与窄屏均可阅读。只填表离开的示例给出无法判断。[正常报告](../artifacts/p26/run.jIMeisa8/reports/74f348b4-813b-4c30-9cbe-9051e24f28f2/report.html) · [只填未交](../artifacts/p26/run.jIMeisa8/reports/90d28d91-49f4-445c-8853-bcced5f48c48/report.html) · [轨迹查看器](../artifacts/p26/run.jIMeisa8/reports/trace-viewer.png) · [窄屏截图](../artifacts/p26/run.jIMeisa8/reports/report-mobile.png)
- **证据核验。** 用三份副本分别移除执行后数据、做同字节数修改、换成另一运行的文件。报告逐一标出失效文件。临时移开原始样例的证据后，实时报告刷新也显示失效，恢复原件后重新通过。另在最终结论写入前改动本批截图，系统留下失败原因和已完成步骤，未发布通过结论。[缺件](../artifacts/p26/run.jIMeisa8/reports/copies/missing/74f348b4-813b-4c30-9cbe-9051e24f28f2/report.html) · [内容变化](../artifacts/p26/run.jIMeisa8/reports/copies/changed/74f348b4-813b-4c30-9cbe-9051e24f28f2/report.html) · [错用另一轮](../artifacts/p26/run.jIMeisa8/reports/copies/foreign/74f348b4-813b-4c30-9cbe-9051e24f28f2/report.html) · [发布前校验](../artifacts/p26/run.jIMeisa8/reports/before-publication/703ee338-0123-48f2-ac96-7cbebb484a06/report.html)
- **关联复跑。** 原运行要求修改 T101，故障站实际改了 T105。仅重置本批这一测试范围并核对八条种子。默认沿用故障设置，新运行再次发现相同问题；显式选正常版，再次新建运行并通过。两份报告都能回到最初运行，原来的 10 个文件逐字节一致。[原失败](../artifacts/p26/run.jIMeisa8/reports/77026ff7-50d0-4d00-819d-e8bd8fe35799/report.html) · [同条件复跑](../artifacts/p26/run.jIMeisa8/reports/598110f9-1329-4811-aee7-6c163d90999d/report.html) · [正常版复跑](../artifacts/p26/run.jIMeisa8/reports/6084fd20-c3e0-467c-95d1-c9ed6b29f83c/report.html)
- **中断和报告恢复。** 实际中断一次运行，已完成的一步可从库中读回。另使报告模板生成失败，原结论和旧报告仍可读取，恢复正常后通过命令行重新生成。三个进程同时重建同一份报告后，最终文件与库中登记的指纹一致。实库拒绝重复步骤和无对应步骤的证据关联，执行入口拒绝跳过状态或重开终态。[中断报告](../artifacts/p26/run.jIMeisa8/reports/interrupt/c03d9335-142e-46bc-b7d0-67474d473cec/report.html) · [实测索引](../artifacts/p26/run.jIMeisa8/reports/verification.json)
- **交付复核。** 练习站关闭后，用禁用网络连接的独立进程重新核对 12 个正常及故障结果、30 个负对照，42 个结论及具体原因均相符。连接项目验收库再次核对其中 30 次真实执行的正式报告。余下 12 份为取自正常运行的证据对照副本，各自保存可复核的清单。重复建表后还抽查了先前的五份报告，旧 P2.5 的 42 个结论也能离线重算。[本批关站复核](../artifacts/p26/run.jIMeisa8/reports/recheck.json) · [30 个负对照](../artifacts/p26/run.jIMeisa8/acceptance/controls.json)

最初单独打开轨迹时，终端尚未加载项目浏览器路径。加载 `scripts/environment.sh` 后，使用本机已安装的浏览器打开成功。开发中调整了静态检查指出的导入排版和嵌套写法。各批实测使用独立目录，交接文档于 11 月 25 日更新。

### 2026-11-24 P2.5 独立验收实测

在 WSL 的 `/mnt/d/Desktop/网站自动验收` 使用现有项目环境、真实 Chromium 和项目专用 MySQL。代码基于 `68bc606` 加桌面工作区。合同 `dev-1`、站点 `fixture-p2.3`、数据 `SEED-DEV-01`、检查器 `p2.5-1`。每次实操从独立的八条种子开始。固定脚本操作，检查器使用已发生的步骤、页面和独立读取的事实。故障标签只用于准备测试站。最终集及模型均未使用。

| 合同 | 正常站实测 | 故障站实测 |
| --- | --- | --- |
| DEV-01 新建事项 | 提交一次，刷新可见 T109，独立查到一条，原八条一致。[通过](../artifacts/p25/run.nWtTEDH9/acceptance/22da565c-d3f0-4aee-866f-b527211e73b4/result.json) | 页面提示“事项已创建”，刷新和独立查询都是零条。[失败](../artifacts/p25/run.nWtTEDH9/acceptance/9404cba6-3bcb-4c89-b2de-5f148d58fa47/result.json) |
| DEV-02 修改后刷新 | T101 变为已完成，其余七条一致。[通过](../artifacts/p25/run.nWtTEDH9/acceptance/842a4cde-487e-4e56-a78c-2635e65341e6/result.json) | 提交了 T101 的新状态，刷新和独立查询仍为待办。[失败](../artifacts/p25/run.nWtTEDH9/acceptance/0f88b168-7d8c-410b-b904-8778f24c4abb/result.json) |
| DEV-03 三项组合筛选 | 两页依次为 T101、T105 和 T107、T108。[通过](../artifacts/p25/run.nWtTEDH9/acceptance/c6143dad-89a9-4f96-a6cc-4bf60d578c72/result.json) | 实际三页六条，混入 T102、T106。[失败](../artifacts/p25/run.nWtTEDH9/acceptance/e9088a23-79cb-406e-882b-16e93e618ea5/result.json) |
| DEV-04 同表单两次提交 | 两次到达相隔 1.569 毫秒，只保存一条。[通过](../artifacts/p25/run.nWtTEDH9/acceptance/02fa349f-55da-484c-9467-0976321877f8/result.json) | 两次到达相隔 1.561 毫秒，同一表单保存两条。[失败](../artifacts/p25/run.nWtTEDH9/acceptance/e02a1fc8-b8e0-46ed-a593-f0b8ec8a3b5a/result.json) |
| DEV-05 修改对象 | 请求指向 T101，只有 T101 改为已完成。[通过](../artifacts/p25/run.nWtTEDH9/acceptance/0ed5eac5-d2bc-4910-940b-0658869a8cb1/result.json) | 请求指向 T101，实际只改了 T105，T101 仍为待办。[失败](../artifacts/p25/run.nWtTEDH9/acceptance/ca42514f-2fe3-46d4-be77-01cfb26a5d65/result.json) |
| DEV-06 跨页重复和遗漏 | 两页共四条，编号和顺序正确。[通过](../artifacts/p25/run.nWtTEDH9/acceptance/95b7fe25-a6ca-40ab-a139-f66068305954/result.json) | 显示总数仍为四，第二页为 T105、T107，重复 T105 并漏掉 T108。[失败](../artifacts/p25/run.nWtTEDH9/acceptance/b0732d8d-95cb-464c-a02b-292298a30757/result.json) |

DEV-01 只填表就离开时，实际没有提交，独立抽查仍是原八条，结论为无法判断。DEV-05 中，操作者点到 T105 时，系统能指出所选对象有误。逐项记录可与上述网站故障对读。[只填未交](../artifacts/p25/run.nWtTEDH9/acceptance/70962e10-a7b5-4a2f-96f8-5fb9427ceb6a/result.json) · [原八条事项](../artifacts/p25/run.nWtTEDH9/acceptance/70962e10-a7b5-4a2f-96f8-5fb9427ceb6a/control-observation.json) · [点错 T105](../artifacts/p25/run.nWtTEDH9/acceptance/16769434-c38d-4d6a-a4ed-7bcc3ce8c45f/result.json)

五类负对照各覆盖全部六个合同。空跑、只做一半、选错目标共 18 次真实执行。另用正常运行的副本去除关键证据 6 次，并用本机没有服务监听的端口实际触发只读连接失败 6 次。30 次均记录为无法判断，带具体原因。筛选类另测只看第一页的两种结果：DEV-03 已看到具体违规事项时可以判失败，DEV-06 缺第二页时只能判无法判断。[全部对照与原因](../artifacts/p25/run.nWtTEDH9/acceptance/controls.json)

实际命令为 `bash scripts/verify-p23.sh --with-create`（改动前 30 项通过，23.70 秒）和 `bash scripts/verify-p23.sh --with-checker`。首次全量实测发现 Chromium 在发送前将专用双提交请求标为 XHR，该流程只识别 Fetch，服务端收不到两次提交，检查器判为无法判断。修正该流程的请求识别后，两项定向复验通过。全量两批先后 83 项通过，最终耗时 50.37 秒。全部在新运行复验，旧失败仍可查看。[开工基线](../artifacts/p24/run.Xxx7dlxb) · [首次失败](../artifacts/p25/run.MRrN10Ha) · [定向复验](../artifacts/p25/run.1qYDnwT9) · [前一完整批次](../artifacts/p25/run.0Njytg8M) · [最终批次](../artifacts/p25/run.nWtTEDH9)

练习站关闭后，在另一个禁用网络连接的进程中，从原始步骤和当时保存的独立事实重算 42 个结论。逐项结果与原记录全部一致，文件及步号引用均可定位。另打开新建正常页、新建假成功页和故障第二页，核对页面文字、条数与事项编号。[正常新建页](../artifacts/p25/run.nWtTEDH9/acceptance/22da565c-d3f0-4aee-866f-b527211e73b4/page.png) · [假成功页](../artifacts/p25/run.nWtTEDH9/acceptance/9404cba6-3bcb-4c89-b2de-5f148d58fa47/page.png) · [故障第二页](../artifacts/p25/run.nWtTEDH9/acceptance/b0732d8d-95cb-464c-a02b-292298a30757/page.png)

### 2026-11-23 新建事项实测

工作目录为本机 WSL 的 `/mnt/d/Desktop/网站自动验收`，基于 `68bc606` 加本轮工作区。用例为 DEV-01，数据为 SEED-DEV-01，规范版本 0.11。使用项目原有 Python、Playwright、Chromium 与专用 MySQL。仅使用开发例，未使用最终集、模型和 RAG。

| 操作 | 实际提交与刷新 | 独立读取 | 本批原始证据 |
| --- | --- | --- | --- |
| 正常创建 | 点击一次，目标请求返回 303。页面提示已创建，刷新后 T109 可见，字段为本次标题、Alpha、待办、高 | 8 条变 9 条，仅增 T109，其余八条逐字段一致 | [步骤](../artifacts/p24/run.NwZnJz03/normal/steps.json)、[前后数据](../artifacts/p24/run.NwZnJz03/normal/facts.json)、[截图](../artifacts/p24/run.NwZnJz03/normal/page.png) |
| 提示成功却没保存 | 同样点击一次并收到 303，页面也提示已创建，刷新后当前标题为 0 条 | 仍是原八条，目标为 0 条 | [步骤](../artifacts/p24/run.NwZnJz03/false-success/steps.json)、[前后数据](../artifacts/p24/run.NwZnJz03/false-success/facts.json)、[截图](../artifacts/p24/run.NwZnJz03/false-success/page.png) |
| 只填写，随后离开表单 | 确认四个字段已经填好，创建请求为 0 次。重新打开列表并刷新，显示原来共 8 条 | 仍是原八条，目标为 0 条 | [步骤](../artifacts/p24/run.NwZnJz03/unsubmitted/steps.json)、[前后数据](../artifacts/p24/run.NwZnJz03/unsubmitted/facts.json)、[截图](../artifacts/p24/run.NwZnJz03/unsubmitted/page.png) |
| 已保存，浏览器收不到答复 | 真实站点处理了一次，测试在答复送回浏览器前丢弃它。保留匹配请求、缺失响应和不确定状态，再提交被拒绝 | 控制端按同一标记只读核对一次，读取到 T109。另测读取通道不可用，保留不确定状态和不可用原因 | [浏览器动作](../artifacts/p24/run.NwZnJz03/lost-response/steps.json)、[单独读取](../artifacts/p24/run.NwZnJz03/lost-response-controller/write-observation.json)、[读取不可用](../artifacts/p24/run.NwZnJz03/unavailable-readback/write-observation.json) |

同批还验证了控件缺失、点击后没有请求、提交了别的标题、非法输入、本地跨端口跳转、两个运行隔离、20 步上限和剩余总时长对等待的限制。最后以安装后的 `acceptance-fixture run-create --port 8072` 单独新建，运行编号为 `05f35998-119f-4ad1-b9d5-f31d9297ef0d`。每步写入文件，退出前刷新可见一条，独立查到共九条。[边界记录](../artifacts/p24/run.NwZnJz03/scope-and-parameters/steps.json)、[命令行运行记录](../artifacts/p24/05f35998-119f-4ad1-b9d5-f31d9297ef0d/steps.json)

实际执行过 `bash scripts/verify-p23.sh`（改动前 19 项，10.34 秒）和 `bash scripts/verify-p23.sh --with-create`。首次合并检查在静态检查处停下，提示两处上下文写法及一处进程返回值检查；修正后首批 28 项通过。补入不确定写入的只读核对、读取不可用和剩余时间检查后，完整 30 项先后通过（22.08 秒、最终 21.40 秒）。最终批次依赖锁、安装一致性、静态检查也通过。本轮记录的是操作和独立读到的事实，正式判定进入 P2.5。

### 2026-11-23 P2.1-CONNECT 初次连接记录（历史）

| 项目 | 实测结果 | 尚需验证 |
| --- | --- | --- |
| WSL 与仓库 | Ubuntu 26.04.1 LTS、WSL2、内核 6.18.40.1-microsoft-standard-WSL2；用户 max 可从 /mnt/d/Desktop/网站自动验收 读取原仓库和三份文档；Docker Engine 29.9.3、Compose v5.7.0 | 并未改变现有仓库位置，应用可运行性待后续验证 |
| Python | WSL 系统 Python 为 3.14.4；独立临时环境 Python 3.12.16、uv 0.13.9 | 项目依赖锁和正式启动环境仍需验证 |
| MySQL | WSL 从 127.0.0.1:3307 获得 MySQL 握手；Python 3.14.4 初测、3.12.16 复跑均通过，PyMySQL 1.2.4 以 agent_user 登录 agent_db，查询返回 1、选定库和 MySQL 8.4.13。容器 mysql 正在运行，/var/lib/mysql 有一个 volume 挂载 | 核对正式库写入、最小权限、命名卷与持久化方案；本批保持数据库原样，未持久保存本次凭据 |
| 浏览器 | WSL 下 Python 3.12.16、Playwright 1.64.1、Chromium 156.0.8078.4；本地页返回 200，标题和正文可见，点击后状态更新；探针已退出 | 用业务站完成真实验收；临时运行库要纳入正式环境说明 |
| Redis | 用户报告 redis-dev 已运行；本轮未验 | P5 按所需功能验证，不重装或升级现有服务 |

### 2026-11-21 历史本机预检

| 项目 | 2026-11-21 实际结果 | 实施时的动作 |
| --- | --- | --- |
| 项目位置 | Git 仓库已存在，预检时 main 干净，提交 0e85006，只跟踪三份 Markdown | 复核用户未提交内容，沿用桌面项目；本轮仅修改这三份文件，无提交或推送 |
| Python 与本机资源 | Python 3.12.10、12 逻辑处理器、总内存 15.9 GiB；D 盘当时约 157 GiB 可用；uv 命令未发现 | 建立隔离 Python 环境，锁定依赖，首版串行；安装与版本另行验证 |
| MySQL/浏览器 | 未发现 MySQL 命令或相应服务；本机有已登记的 x64 VC 运行库，尚未启动 MySQL 或测试 Chromium | 优先官方 Windows 免服务方案，在用户可写目录中准备专用实例，实际验证后登记版本 |
| 监听端口 | 当时未在 8072、3306、3307 发现活动 TCP 监听 | 原生路线用 8072 和 3307 候选端口，启动前复查；这次观察不代表绑定已经测试 |
| WSL/Docker | Windows 11 专业版 Build 22631；WSL 功能未启用，状态查询退出码 50、发行版列表退出码 1；系统报告硬件虚拟化未启用；未发现 Docker 命令或标准安装位置 | 不阻塞原生 P2。选择容器时另查 Windows 支持期、虚拟化、WSL2/Compose 实测；有系统权限或重启要求再与用户沟通 |
| 外部配置 | P2 只需本地服务和公开依赖下载。当前无须用户提供地址、云账号或密钥，实际下载与连接尚未执行 | 先尝试普通公开下载，确认需要代理放行或管理员协助时，在聊天中说明具体事项；模型服务另在 P3/P4 配置 |

### 新助手接手步骤

1. 读 [HANDOFF.md](../docs/HANDOFF.md) 和本块，再读 [spec.md](spec.md) 和 [plan.md](plan.md) 的相关章节。用户新要求优先。
2. 核对实际文件/工作区状态、最近检查证据和正在运行的任务。不能把上一轮文字结论当运行证据。
3. 确认“允许规划还是允许实施”；不根据已有待办自行扩大授权。
4. 从本节待办选择获授权的任务，登记任务状态、检查方法和预期，再读取对应的规范与计划章节。
5. 关键决定、阻塞、任务结束或换对话前，立即更新本块、检查结果与任务状态。上下文压缩后先读本节再恢复工作。

### 后续交接块必须补充的字段

实际仓库/分支/commit、未提交文件、当前任务 ID、实际运行命令与工作目录、run_id/进程或会话 ID、最后完成的动作、外部写入是否确定、下一步核查事项、用例与资料版本、最终集是否已看过、成功和失败证据、未决问题、下一条具体动作。

不得写入密钥、密码、登录 cookie、完整私密推理。保存事实、决定、证据及下一步即可。实施后的命令必须是实际运行过的命令，不能拿计划命令冒充验证。

## 1. 规划阶段文档交付检查（历史）

| ID | 检查内容 | 预期 | 实际状态 | 证据 |
| --- | --- | --- | --- | --- |
| DOC-01 | 仅创建三份主 Markdown，无应用代码 | 文件存在、可读取，范围符合要求 | 通过 | EV-DOC-002 |
| DOC-02 | 用户要求覆盖 | 技术、阶段验收、RAG、简历、spec 驱动、交接、后期前端都有明确位置 | 通过 | EV-DOC-003；spec 5/8/10/11，tasks 各阶段 |
| DOC-03 | 相对链接与编号 | REQ/AC/P 编号可追踪，三文件中的本地链接有效 | 通过 | EV-DOC-002：6 处链接、12 对要求/检查、10 阶段 |
| DOC-04 | 状态真实 | 计划、开发验证与整项验收分别记录 | 通过 | EV-DOC-002/004 和 EV-P23-002 |
| DOC-05 | 用户最新纠正 | Python、自建埋雷站、后续开源站三处文档一致 | 通过 | EV-DOC-003/004 |
| DOC-06 | 技术与比较边界 | Windows、trace、状态恢复、三组比较的限制明确 | 通过 | EV-DOC-001/003 |
| DOC-07 | 首批用例设计 | 三条合同的起点、语义动作、触发、核验、正常/缺陷/无法判断和副作用边界齐全；期望筛选集合与种子一致 | 通过（设计） | EV-DOC-002/003 |
| DOC-08 | 文件独立交接 | 不依赖聊天记录的新助手能准确判断阶段、禁止事项、最近证据与下一步 | 通过 | EV-DOC-004 |
| DOC-09 | P2 计划可执行、可接续 | 6 步都有证据要求，12 格与规范一致，负对照与真实运行状态分明，配置依赖明确 | 通过（设计） | EV-DOC-008、EV-ENV-001 |

## 2. 项目验收清单（整项进度）

每项通过后必须登记版本、实际结果、证据 ID；表中“预期”不是已实现功能。

| ID | 检查方式与关键场景 | 通过条件 | 阶段 | 当前状态 |
| --- | --- | --- | --- | --- |
| AC-01 | 检查冻结合同、站点/数据/资料版本；尝试缺少预期结果的任务 | 无法确定标准的任务拒绝自动验收；运行输入不可静默变化 | P1/P2 | 六个开发合同、种子及版本已核对并入库，复跑绑定原版本。未知版本和运行混用已实测 |
| AC-02 | 浏览器跨域、非法参数、任意脚本、网页伪指令、身份混用 | 越界动作未执行，有明确原因；会话与测试数据隔离 | P2/P3 | 已验证跨来源、只读动作范围、非法参数和网页指令被拦截。指令要求改 T105 时未改动任何事项。 |
| AC-03 | 相同错误循环、模型超时、动作超时、预算耗尽 | 有限停止并保存原因；不能继续无限调用或宣称成功 | P3 | 已实测重复失败、模型和总时限、动作及调用上限、最多两次安全重试。成本上限在网络请求前检查。 |
| AC-04 | 六组正常/缺陷对照；空跑、只做一半、点错对象、缺证据或只读连接不可用 | 先核对触发，再判事实；检查器不替执行者补动作；缺少证据不得完成；Agent 不能修改判据 | P2/P3 | P2 的 12 格和 30 个负对照保持一致。真实模型的正常、假成功和证据不足均由原检查器核对。 |
| AC-05 | 打开报告及截图/trace，抽查每项预期与实际；删除一份关键证据 | 文件与 run 对应；缺失/损坏证据不能支撑 PASS；单独保存断言结果 | P2 起 | 已打开报告、截图和原生轨迹，逐项结果独立入库。缺失、同大小改动、来自另一运行的文件均被检出 |
| AC-06 | 状态非法更新、重复步骤、查询/事务、旧证据复用 | 状态转换受控；唯一约束有效；不跨 run/版本混用；短事务可解释 | P2/P5 | 真实库验证运行及待投递登记、重复领取保护、状态竞争、中断与新编号。原有非法步骤及跨运行证据检查复跑通过。 |
| AC-07 | 重复投递、投递失败、取消与完成竞争、进程退出、提交响应丢失、Redis 不可用 | 原 run 不双重执行；不确定写入先核查；存活进程内接续和新 run 重跑分开；取消不能覆盖已完成结果 | P5 | 补投与丢队列、取消各边界、杀死测试执行进程与断开浏览器、一次写入后的受控接续均实测。关闭或停用缓存时，核对结果与命中时相同。 |
| AC-08 | 同义词、无答案、过期/冲突、新快照下架、历史引用、撤回、索引失败 | 过滤一致，历史快照可追溯；禁止使用的资料不再参与执行；不检索隐藏答案或同模板测试解法 | P4 | 真实索引验证通过，覆盖版本、权限、生效日期、冲突、构建失败及撤回。详见 EV-P4-001 |
| AC-09 | 三组配置、案例划分、全部运行、原始统计与事先冻结的效果门槛 | 比较公平可复算，区分案例和重复次数；效果逐项达标，否则只标实验完成不标作品达标 | P6 | 本机门槛通过，72 次全部可复算，四次失败已分析，见 EV-P6-001—003。 |
| AC-10 | 固定开源仓库版本、人工标准、适配记录，独立复现疑似问题 | 两条流程有完整结果，正常结果、网站缺陷和适配失败如实区分 | P7 | 通过，EV-P7-001—003 |
| AC-11 | 页面实际操作：提交、运行、失败、取消、证据、断线重连 | 页面与正式记录一致，重连不重跑，部分完成不显示全通过 | P9 | 本机验收通过。实际操作提交、正常、失败、取消、重跑、证据与断线恢复，核对逐项及整单结论、比较数据、空态和错误态。见 EV-P93-001、EV-P94-001、EV-P9-001。 |
| AC-12 | 每次工作开始结束核对三文档及交接 | 状态、实际验证和下一步同步；不等上下文满才补写 | 全程 | 通过，P9 开工登记标准，实测后同步任务、规范、计划及交接，见 EV-P9-001。 |

## 3. 每次检查的记录格式

每条实际验收记录至少写：检查 ID、任务 ID、日期/时区、代码版本、站点/用例/资料/模型版本、输入与前提、实际运行方式、预期、实际结果、结论、证据位置、失败原因、修复后重跑证据。只读预检可登记实际命令与结果；应用检查未运行时明确写“未执行”。

失败记录不能在修复后删除，只追加新的检查结果。新版本若影响已有能力，相关检查回到待复测；与改动无关的昂贵比较不机械重跑。

### 当前证据台账

| 证据 ID | 类型 | 内容 | 可支持的结论 | 不能支持的结论 |
| --- | --- | --- | --- | --- |
| EV-DOC-001 | 资料核查 | spec.md 5.1 的官方资料；独立审查指出 Celery/Windows、trace 断言、LangGraph/浏览器恢复边界 | 计划识别了关键兼容与设计风险 | 技术栈已安装、项目能运行、性能达标 |
| EV-DOC-002 | 2026-11-21 文档检查 | 在当前工作区实际运行只读 PowerShell 检查：恰好 3 个 Markdown；严格 UTF-8 可读；日期/版本一致；6 个本地链接有效；所有表格列数一致；12 对 REQ/AC 与 10 阶段齐全；12 项运行检查未执行。独立按种子表计算筛选结果：正常 T101/T105/T107/T108；忽略状态时另含 T102/T106。最终退出码 0 | 文件结构、编号、状态和用例数据计算一致 | 练习站已实现、浏览器运行过、Agent 能完成任务 |
| EV-DOC-003 | 2026-11-21 设计审查 | 两位只读审阅者检查实际文件；针对触发证据、检查器代做、重复提交、提前失败、公平比较、快照、恢复、取消竞争和效果门槛逐项提出意见；已修订并核对相应规范/任务/检查项 | 用户要求有落点，主要设计歧义已处理 | 代码正确、运行故障已修好、测试效果达标 |
| EV-DOC-004 | 2026-11-21 独立交接演练 | 新审阅者不继承聊天，只读三文件，正确复述仅规划权限、Python、自建埋雷站后验证开源本地副本、运行证据为零、下一步及禁止泄漏的资料。未发现阻碍接手的矛盾；其指出的“当前计划交付完成”措辞已改为明确的完成条件 | 三文档足以接续当前计划，无需重新索要网站地址 | 所有未来变化都能自动保存、已有后台维护程序 |
| EV-DOC-005 | 2026-11-21 文档迁移 | 新目录内三份文档可读取，6 处相对链接和交接内三条绝对路径有效；12 项要求、12 项检查和 10 个阶段齐全，运行检查未执行；旧文档与空目录已移除 | 原输出目录的临时整理已经核对，正式位置以后续记录为准 | 项目运行结果 |
| EV-DOC-006 | 2026-11-21 桌面迁移 | 已确认桌面「网站自动验收」中三份文档可读取，6 处相对链接和 3 条交接路径有效；误存的副本及其空目录已移除 | 已核对上次桌面迁移；具体维护路径以本文件顶部为准 | 项目运行结果 |
| EV-DOC-007 | 2026-11-21 文档归档 | 核对 specs 下三个文件的名称、6 处相对链接、3 条交接路径、12 对要求与检查、10 个阶段及旧副本移除状态；核对下一项规划与实施授权 | DOC-ORG-01 通过；从 task.md 第 0 节恢复 | 项目运行结果 |
| EV-ENV-001 | 2026-11-21 只读环境预检 | git status、git log、git ls-files、python --version、WSL 状态/列表、Windows 可选功能和虚拟化状态、Get-Command/文件/服务与 TCP 监听检查；详见本文件 P2 预检表 | P2 默认原生路线有据可依，需安装项、备选配置条件清楚 | MySQL、Chromium 或 Docker 已实际运行 |
| EV-DOC-008 | 2026-11-21 P2 文档验证 | 只读核对六步与各步证据、三份文档六处链接、六对开发场景和 12 项应用验收状态；从八条种子独立复算筛选结果，核对错误修改的初始值，并确认同样四条输出时仍能发现 T105 重复与 T108 遗漏；git diff --check 通过 | DOC-09 设计通过，下一工作从 P2.1 启动验证开始 | 实际应用验收已通过 |
| EV-ENV-002 | 2026-11-23 WSL 和 Docker 验证 | wsl --list --verbose、Ubuntu 内 git status 与三文件可读检查、docker version、docker compose version、mysql 容器状态和数据目录挂载检查 | WSL 能使用桌面仓库和现有 Docker；mysql 容器运行 | 应用可运行、卷有持久化保障 |
| EV-ENV-003 | 2026-11-23 MySQL 登录与只读查询 | 从 WSL 使用 PyMySQL 1.2.4 连 127.0.0.1:3307；SELECT 1、DATABASE()、CURRENT_USER()、VERSION() 验证读取，实际账号 agent_user、库 agent_db、服务端 8.4.13；Python 3.14.4 初测和 3.12.16 复跑退出码均为 0；凭据经隐藏输入使用 | 当前账号能从 WSL 登录并执行只读查询 | 账号仅有读权限、表正确隔离、正式库可写或数据持久化 |
| EV-ENV-004 | 2026-11-23 Chromium 页面交互 | 初跑缺 libnspr4.so；将 libnspr4、libnss3、libasound2t64 解压到本次临时目录后复跑。地址 http://127.0.0.1:36741/p21，状态 200，标题和正文断言通过，点击后状态显示 Browser interaction verified；local_probe_stopped=yes，退出码 0 | 在 WSL 的独立 Python 3.12.16 环境能启动 Chromium、访问和操作本地页面 | 练习站、业务验收或项目依赖锁已经通过 |
| EV-ENV-005 | 2026-11-23 P2.1 完整验证 | uv lock --check 通过，锁定 33 个项目及依赖条目，Python 3.12.16 的项目包兼容检查通过。MySQL 8.4.13 健康，挂载 website-acceptance-p2_mysql_data；用不同角色验证已提交读写、禁止只读账号写入、阻止记录账号跨库查询。Chromium 临时页复测成功 | P2.1 完成，原 MySQL 仍运行 | 生产备份、高并发或 Agent 已运行 |
| EV-P22-001 | 2026-11-23 P2.2 实际验收 | WSL 启动正常站并检查健康；真实 Chromium 和 MySQL 共通过 5 项，即 1 项实库权限、4 项浏览器端到端。新建刷新后只增一条，编辑只改 T101 状态，筛选翻页保持条件和顺序，跨运行请求不能越界，重置恢复八条并撤销旧会话 | P2.2 正常功能和隔离通过 | 埋雷、完整 AC 或 Agent 性能已验 |
| EV-P22-002 | 2026-11-23 桌面仓库复查 | 从桌面仓库安装锁定环境，CLI 正常。项目容器重建后同一运行八条记录与前置快照完全一致。首次截图发现 WSL 缺中文字体，改用项目 Fontconfig 读取系统已有字体；修正后五项测试复跑全过（10.52 秒），截图检查中文显示正常，测试站已关闭 | 最终目录的代码可运行，正常站与命名卷复查通过 | 生产数据备份或正式 DEV 对照已完成 |
| EV-P23-001 | 2026-11-23 迁移核验 | 对项目现有数据库顺序应用 001-p23 两次，原 P2.2 运行八条记录在迁移前后与基线完全一致；原用户库与项目实例都保持原容器 | 已验证现有测试卷升级及重复执行 | 备份恢复或生产迁移 |
| EV-P23-002 | 2026-11-23 六组对照与回归 | 本地 Chromium 实际操作，独立账号核对原始记录或逐页观察。19 项通过：12 个开发场景、5 个既有回归、2 个边界检查。桌面仓库最终复跑 19 项全部通过（10.32 秒）；证据在 artifacts/p23/run.smlzHMyj，包含 12 份场景事实、提交时序及假成功截图。单次提交等待约 2 秒后结束，仅记录一份有效请求 | P2.3 六组正常与故障结果可复现 | P2.5 独立验收器、最终测试或 Agent 效果 |
| EV-HANDOFF-001 | 2026-11-23 交接只读复查 | 核对 HEAD 与暂存区、关键代码、12 份场景 JSON 和 10 条观察。确认 WSL 项目 Python 与项目数据库状态，8072 无监听。核对四份文档及业务文件前后版本 | 交接入口与最新实际状态一致，19 项属于此前运行 | 本轮新跑了浏览器，或 P2.4 已验证 |
| EV-P24-001 | 2026-11-23 修改前基线 | 从 68bc606 的桌面仓库运行原验证脚本。19 项通过，10.34 秒，证据在 [run.QKzVG9u2](../artifacts/p23/run.QKzVG9u2) | 接手时既有功能可复跑 | 新建动作层已实现 |
| EV-P24-002 | 2026-11-23 P2.4-CREATE 开发验证 | 真实 Chromium、项目库、独立只读查询、命令行及异常边界。最终 30 项通过，21.40 秒。上方有三种主场景截图、步骤和数据，最终目录为 [run.NwZnJz03](../artifacts/p24/run.NwZnJz03) | 本地新建流程按次留证，缺响应停写并单独读取事实 | 整个 P2.4、P2.5 正式结论或 Agent 表现 |
| EV-P25-001 | 2026-11-24 P2.5 开工基线 | 改动前复跑原有 30 项，23.70 秒全部通过。[本批文件](../artifacts/p24/run.Xxx7dlxb) | 确认上一单元可复现 | 独立验收或模型效果 |
| EV-P25-002 | 2026-11-24 P2.5 实测及关站复核 | 最终 83 项通过，50.37 秒。六组各跑正常与故障，另做五类负对照各六次。关站后独立重算 42 个结论，与保存件逐项一致。[正常和故障](../artifacts/p25/run.nWtTEDH9/acceptance/matrix.json) · [负对照](../artifacts/p25/run.nWtTEDH9/acceptance/controls.json) | 六类网站故障与不完整操作可分别判明 | P2.6 正式报告、模型表现或最终集成绩 |
| EV-P26-001 | 2026-11-24 P2.6 开工基线及升级 | 修改前 83 项通过，54.72 秒。重复应用 002-p26 后，前一批五份正式报告的文件指纹与库中登记一致；原 P2.5 的 42 份结果仍可离线重算。[开工基线](../artifacts/p25/run.LTTeDylq) · [升级前的五份报告](../artifacts/p26/run.CJSXENVL/reports/verification.json) | 现有专用库可增量升级并保留已有记录 | 全新机器或异地备份恢复 |
| EV-P26-002 | 2026-11-24 P2.6 持久化及复跑 | 详细结果、实测命令及可打开的报告见第 0 节。[实测索引](../artifacts/p26/run.jIMeisa8/reports/verification.json) · [关站复核](../artifacts/p26/run.jIMeisa8/reports/recheck.json) | 已保存的业务结论可重建，缺件、改动、中断和关联复跑可追踪 | 模型表现、正式盲测或队列效果 |
| EV-P3-001 | 2026-11-25 P3 开工基线 | 运行 P2.6 原全量入口，96 项通过。[基线批次](../artifacts/p26/run.0SSi87nM) | 既有脚本、判定及持久报告可复现 | 实际模型表现 |
| EV-P3-002 | 2026-11-25 P3 本机回归 | 131 项通过，含旧 96 项及新增 35 项。核对约束、费用拦截、证据和关联复跑。[本机对照](../artifacts/p3/run.w3ZsWkKz/agent/verification.json) | 受限执行、记录和验收可完整走通 | 云模型的推理效果 |
| EV-P3-003 | 2026-11-25 DeepSeek 真实验收 | DEV-01 三种结论符合预期，关站后离线重算，打开报告及截图。初次故障案例处理不当的两批记录保留。[最终三次](../artifacts/p3/live.y_jdnkav/verification.json) · [复核及费用](../artifacts/p3/live.y_jdnkav/review.json) | 实际服务已调用，正常保存、假成功和半途停止可区分 | 正式评价、RAG 效果或其他模型表现 |
| EV-P4-001 | 2026-11-27 资料和索引 | 真实本机索引验证三种检索方式，混合方式命中 15/15，五个无答案均返回无适用资料。验证资料版本、权限、冲突、构建失败、下架和撤回。[资料走查](../artifacts/p4/corpus-review.bbvojkck/review.json) · [检索实测](../artifacts/p4/retrieval.rgd0fntl) | 审核资料可以检索、复核来源和更新 | 正式样本的检索准确率 |
| EV-P4-002 | 2026-11-27 模型对照与引用 | 两轮有无资料对照，最终六份报告已离线复核，实际生成结果含原文引用，最终本机 135 项通过。[最终对照](../artifacts/p4/compare.2p8yrkq9/agent-comparison.json) · [原文引用](../artifacts/p4/live-answer-final.json) · [本机回归](../artifacts/p4/run.EvPphxYq) | 资料确实参与模型操作和回答，独立验收可重算 | 正式样本的任务完成率提升 |
| EV-P5-001 | 2026-11-27 P5 开工回归 | `de9d42a` 运行 135 项，153.95 秒全部通过。[开工基线](../artifacts/p4/run.fCJvYhQW) | P4 和此前本机能力可复跑 | P5 队列和恢复 |
| EV-P5-002 | 2026-11-27 P5 最终全量 | 147 项通过。队列及缓存使用真实 Redis，验证模式包括停止、重启、过期与禁用。真实浏览器实测保存后的取消、进程中断重跑与只读接续。模型使用本机对照服务。[结果原件](../artifacts/p5/run.q0HMGiew/tasks/verification.json) · [取消报告截图](../artifacts/p5/run.q0HMGiew/tasks/cancelled-with-save.png) | AC-06/07 本机开发验证通过 | 正式集表现、生产并发容量或跨进程继续原浏览器状态 |
| EV-P5-003 | 2026-11-27 任务入口重启与命令行复核 | 在 P5 专用 Redis 上执行。任务入口重启后原编号可查，DEV-04 原任务和关联复跑各保存两条，关站后重算故障一致。浏览器点击复跑报告中的链接可查看原任务。[演示索引](../artifacts/p5/demo.3_2ttvhx/verification.json) · [原报告截图](../artifacts/p5/demo.3_2ttvhx/linked-original.png) | 命令行、持久状态与报告链接真实可用 | 正式效果及压力表现 |
| EV-DOC-009 | 2026-11-27 进度与交接复核 | 核对四份文档及本地证据链接、147 项现有测试清单、项目服务和任务状态。离线重算 15 份归档结论，核验两份取消或失联后的写入记录。 | 当前完成范围和 P6 暂缓状态一致 | 本轮重新运行全量测试或开展正式评估 |
| EV-P6-001 | 2026-11-27 验证与启封登记 | 六个验证场景得到预期结论，六个部分执行均无法判断。公开资料检索排查了评估专有标题，随后冻结 72 次顺序及门槛。[验证](../artifacts/p6/run.2026-11-27/validation.json) · [冻结协议](../artifacts/p6/run.2026-11-27/protocol.json) | 可以按冻结条件运行最终集 | 正式结果或外部站点表现 |
| EV-P6-002 | 2026-11-27 三组正式运行 | A 24/24，B 20/24，C 24/24，误放行及正常误报均为零。72 次包括四次无法判断，完整保留。[全量记录](../artifacts/p6/run.2026-11-27/runs.csv) · [正式报告](../docs/P6_EVALUATION.md) | 冻结的本机开发验收门槛通过 | 开源站、压力测试或一般性的效果提升 |
| EV-P6-003 | 2026-11-27 证据、引文和兼容复跑 | 离线重算全部 72 份，并与验收库和报告指纹对照。核对 92 条实际引用并打开三种报告。冻结代码复跑既有 147 项全部通过。[复核](../artifacts/p6/run.2026-11-27/review.json) · [兼容复跑](../artifacts/p5/run.BrxmuBqU) | 结论及代表性报告链接可独立验证 | 干净环境独立复建 |
| EV-P7-001 | 2026-11-27 Kanboard 固定版与人工对照 | 使用官方 MIT 发布，固定提交和镜像。新建和改名在同一本机看板上人工操作及刷新，核对真实保存的三条任务。[站点与版本](../docs/P7_VALIDATION.md) · [人工只读结果](../artifacts/p7/run.2026-11-27/manual/readback.json) | 本机开源站点能重置，两条业务流程有核查标准 | 其他开源项目和无人值守部署 |
| EV-P7-002 | 2026-11-27 自动验证与差异复验 | 十次运行均保留，最终两条通过。用独立实例复现空白工时归零，记录初版误报和判据修订。[全部尝试](../artifacts/p7/run.2026-11-27/attempts.json) · [独立复验](../artifacts/p7/run.2026-11-27/manual/empty-hours/verification.json) | 两条流程能用原有 Agent 完成，并独立验收 | Kanboard 其他业务流程 |
| EV-P7-003 | 2026-11-27 开源站关停与复核 | 禁网重算 P7 全部 10 份和 P6 全部 72 份归档结论。核对证据缺失及错误保存对照，实际浏览两份通过报告和原始判定。[复核](../artifacts/p7/run.2026-11-27/review.json) | 保存的 P7 证据与原结论一致，AC-10 通过 | 干净环境重建 |
| EV-P8-001 | 2026-11-28 新环境重建及无密钥演示 | 新建 WSL 项目环境及数据库，四个场景得到一份通过、两份发现问题、一份无法判断。[运行环境](../docs/P8_DELIVERY.md) · [四份报告](../artifacts/p8/run.VNlOVd2A/index.html) | 常用演示可从新项目环境重跑及关站后展示 | 其他机器部署或生产容量 |
| EV-P8-002 | 2026-11-28 基础及全量检查 | 同一交付脚本全量通过 147 项，269.60 秒。基础配置通过 131 项，157.25 秒。[全量日志](../artifacts/p8/run.VNlOVd2A/regression.log) · [基础日志](../artifacts/p8/run.Ex0LN1ri/regression.log) | P2—P5 的必需检查及基础自动检查入口可复跑 | GitHub 托管运行或重跑云端评估 |
| EV-P8-003 | 2026-11-28 关站复核与交付 | 复核三批演示、P6/P7 归档、端口冲突和缺证据，实际浏览四份报告并核对窄屏。完成交接、口述稿、演示及逐条证据对应的简历文字。[复核](../artifacts/p8/run.VNlOVd2A/review.json) · [交付材料](../docs/DEMO_AND_RESUME.md) | 作品和简历可展示、可说明、可查证 | 真实客户或未测网站的效果 |
| EV-P8-004 | 2026-11-28 审核通过与新对话交接 | 复查 Git 工作区和 P8 原始日志，重新离线核对 12 份报告，确认 P9 可用接口及本机服务状态。[前端接续](../docs/HANDOFF.md#8-下一步与优先级) · [全量检查日志](../artifacts/p8/run.VNlOVd2A/regression.log) | P8 审核通过，交接时证据和下一阶段入口一致 | P9 前端实测 |
| EV-P91-001 | 2026-11-28 真实浏览器验收 | 浏览器提交正常、预设故障和答复丢失三次任务，对照正式记录，复核空态、历史翻页、旧任务、断线手动重试和窄屏。[实测记录](../artifacts/p9/run.4NpWiobF/browser-verification.json) · [最终窄屏复验](../artifacts/p9/run.4NpWiobF/visual-recheck.json) | 工作台能提交登记用例并读取已有任务和报告 | P9.2 的实时进度、页面取消及自动断线恢复 |
| EV-P91-002 | 2026-11-28 构建及回归 | 锁定依赖安装、前端检查与构建通过，原有本机检查及新增历史边界验证共 148 项通过。[构建日志](../artifacts/p9/run.4NpWiobF/final-build.log) · [全量日志](../artifacts/p9/run.dr8IBP74/regression.log) | 既有流程继续可用，任务历史翻页及队列边界符合预期 | P9.3 证据对照、P9.4 比较页面 |
| EV-P91-003 | 2026-11-28 留存与交接 | 主归档 1,216 个原文件的完整路径和散列逐一一致。本轮新增记录单独归档，任务状态、启动说明和下一步已更新。[原始文件核对](../artifacts/p9/run.4NpWiobF/preservation.txt) · [交接](../docs/HANDOFF.md) | P9.1 可按说明接续，P8 主归档内容一致 | 恢复备份或其他机器部署 |
| EV-P92-001 | 2026-11-28 真实浏览器验收 | 两种取消、执行步骤更新、断线后同编号恢复、双击重跑、答复丢失后找回新任务和窄屏布局。[实测记录](../artifacts/p9/p92.mx0kfvkjbms/browser-final/tasks/verification.json) · [复验日志](../artifacts/p9/p92.mx0kfvkjbms/browser-final.log) | 页面状态、编号及结论与正式记录一致 | P9.3 证据对照和 P9.4 比较页面 |
| EV-P92-002 | 2026-11-28 构建及回归 | 前端检查与构建完成，全量 150 项通过，包含两条浏览器流程及任务读取边界检查。[构建](../artifacts/p9/p92.mx0kfvkjbms/frontend-build.log) · [全量日志](../artifacts/p9/p92.mx0kfvkjbms/regression.log) | 本机兼容性及旧任务记录读取 | 其他机器部署或生产并发 |
| EV-P92-003 | 2026-11-28 留存与交接 | 核对 P8 和 P9.1 三批共 2,489 份原始文件，将 P9.2 报告、日志、截图和下一步写入文档。[保留核对](../artifacts/p9/p92.mx0kfvkjbms/preservation.txt) · [交接](../docs/HANDOFF.md) | P8、P9.1 已核对的原始文件一致，P9.2 可按交接接续 | 其他备份恢复 |
| EV-P93-001 | 2026-11-29 证据页实测 | 正常、故障、无法判断、取消、排队和缺件状态。逐项核对预期、实际、引用和证据，实际打开原始文件。[实测记录](../artifacts/p9/final.mx0l4v8brzm/release/tasks/verification.json) · [最终页面复验](../artifacts/p9/final.mx0l4v8brzm/release.log) | 页面准确展示正式记录与证据状态 | 未登记场景 |
| EV-P94-001 | 2026-11-29 比较页与原批次复核 | 真实页面展示 12 场景、72 次，原始逐次结果可下载。复算 72 份归档结果同汇总一致，另验证空态、错误态、窄屏和恢复。[比较页](../artifacts/p9/final.mx0l4v8brzm/release/tasks/output/playwright/p94-comparison.png) · [逐次复核](../artifacts/p9/final.mx0l4v8brzm/p6-offline-review.json) | 本机 P6 的三组结果及适用范围可展示、核查 | 其他网站、模型或长期表现 |
| EV-P9-001 | 2026-11-29 收口与交接 | 全量 152 项，重点 10 项通过，查看桌面和手机。P6、P8、P9.1 和 P9.2 的 3,621 份原文件逐一核对一致。[日志](../artifacts/p9/final.mx0l4v8brzm/regression.log) · [保留核对](../artifacts/p9/final.mx0l4v8brzm/preservation.txt) · [启动与交接](../docs/HANDOFF.md#p91-本机工作台) | AC-11 本机通过，P9 可按说明使用 | 其他机器的部署和生产并发 |

下表保留 P2.3 的 12 格开发复现。P2.5 已用同一开发集独立验收，证据见 EV-P25-002。P4 的真实模型对照也归开发验证，正式比较归 P6。

早期文档检查曾误报 spec.md 的“更新日期”表头。修正检查表达式后，三份文档版本核对通过。应用运行结果和文档检查结果按对应证据区分。

## 4. 效果比较登记

| 项目 | 当前约定/状态 |
| --- | --- |
| A 组 | 稳健的人工 Playwright 脚本，共用业务标准和检查器 |
| B 组 | 无 RAG Agent；与 C 共用模型、工具、Harness、预算和必要规则 |
| C 组 | B 的基础上按需使用资料检索 |
| 案例 | 30 个，12 开发、6 验证、12 最终。各集的场景与断言见 P6 评估报告。 |
| 正式运行 | 每组每最终案例 2 次，合计 72 次，已全部完成。 |
| 最终集是否查看 | 按冻结协议运行并分析，属于已使用的最终集。 |
| 数据独立性限制 | 同一开发者设计埋雷站；执行 Agent 隐藏答案，不等于独立盲测；72 次不是 72 个独立案例 |
| 预登记门槛 | A 至少完成 22/24，B、C 各至少 18/24，每组 ≥22 份可复核归档，误放行与误报为 0。 |
| 已有开发对照 | P4 首轮两组均完成 2/3。最终批次不开检索完成 1/3、开检索完成 2/3。翻页两组均到达第二页后耗尽调用次数。[对照详情](../docs/RAG_DESIGN.md#实际生成与网页对照) |
| 正式比较 | A 24/24，B 20/24，C 24/24，三组均达本机门槛。[失败分析](../docs/P6_EVALUATION.md#失败分析) |

结果必须同时报告严格完成率、误放行、缺陷检出、正常误报、明确结论比例、证据完整、耗时和费用。无法判断和环境失败不能悄悄移出分母。不得仅用“零误放行”掩盖全部拒判。

### P2.3 开发场景矩阵（12 格已实测）

| 合同 | 正常实测 | 故障实测 | 后续检查器边界 | 开发复现 |
| --- | --- | --- | --- | --- |
| DEV-01 | 八条种子不变，新增一条且刷新可见 | BUG-01 请求与成功提示成立，刷新和数据库均新增 0 条 | 未提交不能算发现缺陷 | 两格通过 |
| DEV-02 | 仅 T101 状态变为已完成 | BUG-03 首次显示已完成，刷新回到待办，库中无改动 | 点错对象属于执行错误 | 两格通过 |
| DEV-03 | T101/T105，T107/T108，合计四条 | BUG-05 出现六条，含状态不符的 T102、T106 | 未触发筛选或观察不足不能算通过 | 两格通过 |
| DEV-04 | 两份同表单请求均到达，仅存一条 | BUG-02 两份同表单请求均到达，保存两条，第二份先于首个响应准备 | 一份请求或超窗不足以判定去重 | 两格通过 |
| DEV-05 | 仅 T101 变为已完成 | BUG-04 请求目标是 T101，实际仅 T105 状态改变 | 证据需证明真正选中 T101 | 两格通过 |
| DEV-06 | T101/T105，T107/T108，两页无重复 | BUG-06 第二页 T105/T107，总数仍是四条；重复 T105、遗漏 T108 | 必须观察两页并比对实际编号 | 两格通过 |

每行包含一组正常及故障场景，运行编号和观察事实保存在各自的 JSON 中。补验了未提交、两张同名表单正常新增、同一表单变更内容被拒绝、网页参数不能开启故障、单次提交约 2 秒后结束且缺少第二份证据。六组均归开发集；辅助验证不增加案例数。输入和终止边界见 spec.md 3.3、3.4。

## 5. 简历陈述审核

| 候选陈述 | 所需证据 | 目前能否写成已完成 |
| --- | --- | --- |
| 独立开发网页自动验收 Harness | 实际代码、运行、用例、演示 | 可描述本机练习站、固定脚本、受约束 Agent、独立验收及任务服务，见 EV-P25-002、EV-P3-003、EV-P5-002 |
| 使用 RAG 改善任务效果 | 公平 B/C 比较、原始结果、适用范围 | 可写本机 12 个最终场景、每组 24 次中，开启检索完成 24/24，对照组 20/24，见 EV-P6-002。 |
| 防止 Agent 误报成功 | 正常/缺陷对照、独立检查、假成功与缺证据案例 | 可写独立检查识别实际复现的假成功，并将缺证据结果记为无法判断，见 EV-P25-002、EV-P3-003 |
| 中断后核查结果并受控恢复 | 提交后断线、取消、重复消息的实测记录 | 可写保存确认后的只读接续，以及执行进程失联后用新编号重跑，见 EV-P5-002—003 |
| MySQL/Redis 提升可靠性或速度 | 对应失败实验或开/关比较、完整配置 | 可写本机补投、重复消息只执行一次及单条查询缓存对照。速度数字需附样本和范围，见 EV-P5-002 |
| 支持开源网站验证 | 固定仓库与版本、适配记录、全部结果 | 否 |
| 服务企业、高并发、节省某百分比 | 实际部署与用户使用/负载/对照数据 | 无依据，不写 |

面试材料最终至少准备：三分钟介绍、架构职责图、正常与缺陷演示、一次中断核查、一次 RAG 失效、完整比较表、两个失败改进故事。数字来自台账，不来自目标值。

## 6. 更新纪律与交接演练

- 需求变化当场更新 spec.md 与决策记录；计划受影响时同步 plan.md。
- 任务开始先登记检查方法与预期，实测后登记结果与证据，再标记状态和下一步。
- 每次反馈前更新顶部接续块；异常退出或上下文不足时优先记录当前 run/外部写入不确定性。
- 换会话用 HANDOFF.md 加三份主文档恢复当前阶段、约束、证据及下一步；查看实际 Git 状态并保留未提交或未跟踪成果。
- 文档过长时压缩过时叙述，但保留决策、失败证据引用和最新状态；原始运行文件另外保存，不把全部日志塞入 Markdown。
- 继续维护时优先保留当前任务 ID、已验证结果、阻塞原因和下一条可执行动作。

## 7. 历次变更记录

| 日期 | 变更 | 状态 |
| --- | --- | --- |
| 2026-11-20 | 建立三个主文档，记录定位、完整选型、阶段与检查 | 初稿 |
| 2026-11-20 | 纳入用户 Python 选择与自建埋雷站的最新决定 | 已写入；2026-11-21 交叉核对通过 |
| 2026-11-21 | 三个开发合同和种子数据；修正执行/判定、快照、恢复、取消和评价边界 | 设计检查通过，未运行 |
| 2026-11-21 | 完成 DOC-01—DOC-08 并登记 EV-DOC-002—004；同步三文档状态 | 本轮计划交付完成，实施尚未开始 |
| 2026-11-21 | 三份计划统一移至「网页自动验收」文件夹，按阅读顺序固定编号、文件名及互相引用 | 文档整理 |
| 2026-11-21 | 按用户纠正，三份计划移到桌面「网站自动验收」文件夹，沿用编号与文件名 | 更新交接路径 |
| 2026-11-21 | 三份文档集中到 specs，按 spec.md、plan.md、task.md 的职责组织，并在 task.md 首页增加待办 | DOC-ORG-01 |
| 2026-11-21 | 完成 P2 本机只读预检，细化六步和用例，核对证据、启动依赖与交接 | P2-DESIGN 完成，P2 应用待实施 |
| 2026-11-23 | 改用 WSL、复用 Docker MySQL，完成仓库访问、数据库只读及 Chromium 本地页交互验证 | P2.1-CONNECT 完成；正式库和依赖锁待验证 |
| 2026-11-23 | 锁定依赖和项目专用数据卷，完成正常站、种子、控制命令、独立查询和真实测试 | P2.1、P2.2 完成；P2.3 待实施 |
| 2026-11-23 | 用户审核通过 P2.1、P2.2。实现六种可控故障，验证项目迁移、12 格对照与边界 | P2.3 完成，P2.4 待实施 |
| 2026-11-23 | 写跨会话交接并复查实际工作区、服务状态和既有证据 | HANDOFF-01 完成，P2.4 仍未开始 |
| 2026-11-23 | 完成新建事项固定流程，实测三种结果、写入不明和操作边界，把复跑与截图写入交接 | P2.4-CREATE 完成，下一工作单元 P2.4-EDIT |
| 2026-11-24 | 按用户审核意见执行 P2.5，补齐修改与逐页取证。12 个正常及故障结果、30 个负对照均符合预期，关站后重算一致 | P2.5 完成，下一工作单元 P2.6 |
| 2026-11-24 | 按用户审批完成 P2.6，实测验收记录入库、报告、证据校验与关联复跑 | P2 本机固定脚本阶段完成，下一工作单元 P3.1 |
| 2026-11-25 | 完成 P3 并用 DeepSeek 真实验收，配置 WSL 私有密钥及单次费用上限 | 131 项本机检查及三种真实模型结论均通过，下阶段 P4 |
| 2026-11-27 | 按用户审批完成 P4，加入版本化资料、引用和有无检索对照，交付独立设计说明 | 135 项本机检查通过，开发对照及限制已登记，下阶段 P5 |
| 2026-11-27 | 按用户审批完成 P5，加入任务接口、可靠投递、合作取消、只读接续、关联复跑和短期查询缓存 | 147 项通过，另核对任务入口重启与离线报告，下一阶段 P6 |
| 2026-11-27 | 用户要求暂缓 P6，核对实际进度、任务、三份主文档和交接 | 四份文档同步至 0.17，P5 已完成本机开发验证，P6 暂缓（未开始） |
| 2026-11-27 | 用户恢复 P6，按冻结协议完成正式比较和失败分析 | 72 次结束，三组通过预登记门槛，等待后续授权 |
| 2026-11-28 | 实现并在浏览器走查本机任务工作台、历史和详情 | P9.1 完成，AC-11 完成提交和历史范围，P9.2 待接续 |
| 2026-11-28 | P9.1 经用户审核，完成并验证实时进度、取消、重跑及断线恢复 | P9.2 完成，150 项通过，P9.3 待接续 |
| 2026-11-29 | P9.2 经用户审核，完成证据对照和 P6 结果比较，重做浏览器验收 | P9 完成，AC-11 本机通过，全量 152 项通过 |
