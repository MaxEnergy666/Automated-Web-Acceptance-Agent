# P8 交付与实测

实测日期 2026-11-28（Asia/Shanghai）。[作品入口](../README.md) · [演示和简历](DEMO_AND_RESUME.md) · [任务记录](../specs/task.md)

## 从新环境复跑

从已包含 P7 的 `9207c0a` 和本轮工作区开始。生成新的 WSL 项目运行目录，安装 Python 3.12.16，并按 `uv.lock` 安装 98 个当前平台包。使用 uv 0.13.9、Playwright 1.64.1、Chromium 156.0.8078.4、Docker Engine 29.9.3 和 MySQL 8.4.13。本机缺少的三项浏览器系统库从 Ubuntu 软件源重新下载并解包到新目录。补下载 Playwright 包后，复用了其余公开下载缓存、相同版本的浏览器文件和通过校验的本地中文检索模型。运行环境、数据库凭据和数据卷均新建。

首次运行采用以下入口。环境安装和端口说明见项目首页。第二条运行持续检查使用的用例集合。

~~~bash
bash scripts/demo-p8.sh --with-tasks
bash scripts/demo-p8.sh --with-checks
~~~

本轮将新建的工程目录通过 `ACCEPTANCE_P8_STATE_DIR` 传给演示。全量检查使用默认的 3318 和 8088 端口。持续检查实测另用 3320 和 8090。每个批次创建自己的数据库和测试运行，结束后保留报告。[全量环境记录](../artifacts/p8/run.VNlOVd2A/environment.log) · [持续检查环境记录](../artifacts/p8/run.Ex0LN1ri/environment.log)

这个工作区可以直接复用已经建好的 P8 环境执行默认演示。本轮实跑命令如下。

~~~bash
source scripts/environment.sh
ACCEPTANCE_P8_STATE_DIR="$HOME/.local/state/website-acceptance/p8-build.gYrcE7sM/state" \
  UV_OFFLINE=1 bash scripts/demo-p8.sh
~~~

## 四份实测报告

| 场景 | 保存的结果 | 报告 |
| --- | --- | --- |
| 正常新建 | 实际保存一条，刷新可见。 | [通过](../artifacts/p8/run.VNlOVd2A/cases/5d49fe77-8112-4c4a-a834-8018d1c87a6b/report.html) |
| 提示成功但没有保存 | 确认提交，页面提示成功。刷新和独立查询均得到零条。 | [发现问题](../artifacts/p8/run.VNlOVd2A/cases/1c57e4b8-1c39-414c-9844-089be96634fd/report.html) |
| 总数正确但有重复和遗漏 | 两页仍为四条，重复 T105，遗漏 T108。 | [发现问题](../artifacts/p8/run.VNlOVd2A/cases/380d511c-9735-48a7-b7f9-6b31ddb787f0/report.html) |
| 填完表单但没有提交 | 执行止于填写。检查器缺少实际提交证据。 | [无法判断](../artifacts/p8/run.VNlOVd2A/cases/adb86444-7f14-4631-99e7-2cc9128c5c89/report.html) |

浏览器逐份打开了结果、逐项检查及原始判定链接。在 390 像素宽度核对演示入口和假成功报告，两页均可查看。[演示入口](../artifacts/p8/run.VNlOVd2A/index.html) · [入口截图](../artifacts/p8/run.VNlOVd2A/demo-index.png) · [窄屏截图](../artifacts/p8/run.VNlOVd2A/small-screen.png) · [浏览器复核记录](../artifacts/p8/run.VNlOVd2A/visual-review.json)

## 费用和复核入口

默认演示跑固定流程。基础和全量检查在本机用对照服务回复模型请求，全量另运行本地的资料检索与任务服务测试。两批使用独立的验证目录，环境中没有配置付费模型凭据。

P6 的付费试验有 `run-p6.sh validate` 和 `run-p6.sh run` 两个显式入口。P7 使用 `run_p7.py run`。先准备各自的站点、数据与本机受限模型配置。两项实验沿用已登记的每批 5 元上限和逐请求估价。复看此前的模型结果可以直接打开归档。[P6 比较条件](P6_EVALUATION.md) · [P6 实施入口](../specs/plan.md#p6正式比较与失败分析) · [P7 执行与复验](P7_VALIDATION.md)

## 本轮通过的检查

| 入口 | 实际结果 | 记录 |
| --- | --- | --- |
| `demo-p8.sh` | 四个演示均得到预期结果。 | [默认批次](../artifacts/p8/run.7ERtnbHK/index.html) |
| `demo-p8.sh --with-tasks` | 全部 147 项通过，269.60 秒。本地中文分词依赖在首次导入时给出三条语法提示。 | [完整日志](../artifacts/p8/run.VNlOVd2A/regression.log) · [任务恢复记录](../artifacts/p8/run.VNlOVd2A/regression/run.EFfrpRVX/tasks/verification.json) |
| `demo-p8.sh --with-checks` | 131 项通过，按选定范围跳过 P4/P5 的 16 项，用时 157.25 秒。 | [基础检查日志](../artifacts/p8/run.Ex0LN1ri/regression.log) |

新增的 GitHub 自动检查使用同一个基础检查入口。本机验证了配置结构、命令和报告，GitHub 上的托管运行尚无记录。[自动检查配置](../.github/workflows/check.yml) · [uv 配置依据](https://docs.astral.sh/uv/guides/integration/github/)

关站后禁用网络，三批演示的 12 个结论全部从归档重新核对。缺少执行后数据的副本仍为无法判断。演示端口被占用时，启动在创建站点进程前停止。确认本轮临时数据库容器和数据卷均已清理。[交付复核](../artifacts/p8/run.VNlOVd2A/review.json)

## 必需验收项

| 项目 | 已核对的证据 |
| --- | --- |
| AC-01、AC-02、AC-03 | 合同及版本绑定，浏览器动作范围，重复失败、超时和调用上限。复跑来自对应的开发用例。 |
| AC-04、AC-05 | 六组正常及预设故障、三种判定、报告及原始证据链接。演示脚本关站后从归档验证四份报告。 |
| AC-06、AC-07 | 实际 MySQL、Redis 和浏览器的任务记录、取消、重复投递、中断、受控重跑与独立核对。 |
| AC-08 | 本机索引的版本与引用检查，资料撤回、冲突和不可用的对照。 |
| AC-09 | 原 P6 的 72 份结论重新计算一致。比对固定脚本、无资料和有资料三组的原始记录。 |
| AC-10 | 原 P7 的 10 份结论重新计算一致。Kanboard v1.2.58 两条流程的最终报告均通过。 |
| AC-12 | 实施计划、规范、任务和交接同步。演示和简历表述可追溯到原结果。 |

[P6 结果](P6_EVALUATION.md) · [P7 结果](P7_VALIDATION.md) · [完整验收记录](../specs/task.md)

本轮重建范围是同一台 WSL 宿主机上的新运行环境和新数据。其他机器的部署、备份恢复、生产并发与 Kanboard 以外的适配仍待验证。P6 和 P7 的原始报告、图和数据继续保存在本工作区的 `artifacts/`。
