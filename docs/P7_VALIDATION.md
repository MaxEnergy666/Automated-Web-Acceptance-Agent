# P7 开源站验证

实测日期 2026-11-27（Asia/Shanghai）。两条业务流程均通过，AC-10 通过。

## 站点与运行条件

选用 **Kanboard v1.2.58**。它是开源任务看板，提供真实的创建、编辑和保存流程。仓库为 `kanboard/kanboard`，许可为 MIT，发布提交固定为 `9879571e13a6fb141515505d5961b174fa51cd39`。[官方发布](https://github.com/kanboard/kanboard/releases/tag/v1.2.58) · [发布提交](https://github.com/kanboard/kanboard/commit/9879571e13a6fb141515505d5961b174fa51cd39) · [许可](https://github.com/kanboard/kanboard/blob/v1.2.58/LICENSE)

本轮使用官方镜像 `ghcr.io/kanboard/kanboard@sha256:51a912ecd3b6df0cca2cfb521edb2cb92462c59fff427a4938465178b1f54d19`，实际核对了镜像摘要、仓库和许可标记。WSL 中使用 Docker Engine 29.9.3（Linux amd64），浏览器和模型客户端沿用项目环境。启用 Kanboard 的地址重写配置，保留原版站点代码。Docker 为每次运行分配本机端口和全新的 SQLite 数据目录，退出时销毁本次容器与其匿名卷。[官方镜像](https://github.com/kanboard/kanboard/pkgs/container/kanboard) · [容器启动说明](https://docs.kanboard.org/v1/admin/docker/)

每次从同一套采购看板数据开始。在 Backlog 栏准备 `Review supplier quote` 和 `Check delivery estimate`，分别带有可核对的说明。浏览器使用该项目的测试成员账号，准备程序使用站点接口建立数据，验收时再用独立的只读连接查实际任务。所有操作均在本机独立实例中完成。[人工页面与数据](../artifacts/p7/run.2026-11-27/manual/board-after-edit.png) · [人工只读结果](../artifacts/p7/run.2026-11-27/manual/readback.json)

## 两条流程的最终结果

先在浏览器中人工操作并刷新，确认应看到的标题、所在栏、原说明和对照任务。随后用两份分别重置的数据进行自动验收。保存动作必须有目标正确的实际请求和应答，还要取得刷新后的页面和独立保存结果。

| 用例 | 要求和实际结果 | 最终报告 |
| --- | --- | --- |
| P7-01 新建任务 | 在 Backlog 栏新建 `Send purchase request`。刷新后只看到一条新增任务，并与只读查询的编号一致。项目、所在栏和默认字段正确，原两条任务保持原样。 | [通过](../artifacts/p7/run.2026-11-27/runs/e82d4f88-c284-4e6b-aaa5-f0f2e19cbd65/report.html) |
| P7-02 修改指定任务 | 把 `Review supplier quote` 改名为 `Confirm supplier quote`。刷新后显示新标题，保存的编号仍为原编号，原说明、所在栏和对照任务经独立查询一致。 | [通过](../artifacts/p7/run.2026-11-27/runs/45477826-9a37-41e1-8598-89c4b4f458ac/report.html) |

最终两次分别执行 5 和 6 次浏览器动作，调用 DeepSeek 6 和 7 次。单次含环境准备和关闭的耗时分别为 6.987 秒与 7.818 秒。完整批次保留 10 次自动运行，其中 4 次通过、5 次无法判断、1 次初版判据误报。60 次请求均收到用量，按复核当天的高峰价格合计估算为 0.05082080 元。[全部尝试](../artifacts/p7/run.2026-11-27/attempts.json) · [费用记录](../artifacts/p7/run.2026-11-27/cost.json) · [模型价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)

## 异常复验与归类

- 第一轮未打开网站脚本生成的保存按钮，两次均停在写入前。随后补齐弹窗操作，又因网站以带附件表单格式传送请求而没有识别到标题。数据库读到了两次真实写入，验收因证据不足给出无法判断。表单识别修正后，新建通过。修改曾在保存并刷新后耗尽调用次数，修正仅显示当前可用的入口和交验提示后完整执行。[全部尝试](../artifacts/p7/run.2026-11-27/attempts.json)
- 修改完整执行后，初版检查把原本为空的预计工时和已用工时变为 0 判成了失败。在另一份相同的数据上直接操作浏览器，复现了表单从留空到显示 0，数据库中两项从空值变为 0，任务编号、说明、所在栏和其他任务均无额外变化。官方发布代码的保存规则明确把这两个留空工时归零。初版报告保留为验收判据的误报。[原判定](../artifacts/p7/run.2026-11-27/runs/a4fdd7dc-6379-4b80-b74f-130bfc1118fd/report.html) · [独立复验结果](../artifacts/p7/run.2026-11-27/manual/empty-hours/verification.json) · [保存规则](https://github.com/kanboard/kanboard/blob/9879571e13a6fb141515505d5961b174fa51cd39/app/Model/TaskModificationModel.php#L109-L118)
- 第二版检查规则只在判断目标任务时将空白工时与 0 按同一值比较，保留原始前后值。用复核样本确认工时被改成非零、其他任务被误改仍判失败，缺少保存后数据仍无法判断。关站后禁用网络，重算了 P7 全部 10 份结论，逐份一致。两份最终报告均实际打开并点到各自的原始判定。此次未确认网站业务缺陷。[复核记录](../artifacts/p7/run.2026-11-27/review.json) · [新建报告截图](../artifacts/p7/run.2026-11-27/manual/report-create.png) · [修改报告截图](../artifacts/p7/run.2026-11-27/manual/report-edit.png)

## 适配范围与投入

复用现有的模型决策、受限动作入口、单次提交约束、费用上限、证据核验和报告。Kanboard 专用部分包括本机启动和重置、测试账号、页面控件和地址、弹窗提交取证、SQLite 只读数据以及这两条业务的检查规则。模型根据任务目标和当前可见控件选择动作。P6 冻结的 55 个文件核对一致，旧 72 个归档结论也已重算。[站点适配](../scripts/p7_kanboard.py) · [执行和离线检查](../scripts/run_p7.py) · [复核记录](../artifacts/p7/run.2026-11-27/review.json)

从登记开工到完成第一轮人工核实约 7 分 31 秒。其后适配、联调、独立复验及最终运行约 16 分 1 秒。以上是本次本机的工作时长。本轮覆盖 Kanboard 本机实例的这两条流程，P5 的队列与实时报告、检索、新环境重建和其他站点仍各有自己的验证范围。

## 复跑方法

本次在项目 WSL 工作目录运行以下命令。新批次可换一个输出目录，每次运行仍会保留单独的报告和证据。运行模型需预先配置项目已有的 DeepSeek 账户与费用上限。

~~~bash
cd '/mnt/d/Desktop/网站自动验收'
source scripts/environment.sh
docker pull ghcr.io/kanboard/kanboard@sha256:51a912ecd3b6df0cca2cfb521edb2cb92462c59fff427a4938465178b1f54d19
uv run --locked --offline --no-sync python -B scripts/run_p7.py run --output artifacts/p7/run.2026-11-27
~~~

关站后可从归档核对已有结果。给 `check` 传入该次运行的目录即可，不会调用模型。

~~~bash
uv run --locked --offline --no-sync python -B scripts/run_p7.py check \
  artifacts/p7/run.2026-11-27/runs/45477826-9a37-41e1-8598-89c4b4f458ac
~~~
