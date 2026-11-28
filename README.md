# 网页业务流程验收 Agent

开发者可以用它检查网站交付前的业务流程。浏览器实际完成新建、修改和筛选翻页，独立检查器对照保存记录和刷新后的页面，给出通过、发现问题或无法判断。报告可以逐步打开操作记录、截图和原始数据。

演示覆盖四个场景。正常新建应保存一条。页面提示成功但实际未保存、分页总数正确却有重复和遗漏，都应发现问题。只填写表单便退出时，系统应给出无法判断。

![假成功验收中的预期一条与实际零条](docs/media/p8-false-success.png)

## 本机演示

在 Linux 或 WSL 中使用 Docker Compose v2 和 uv。项目固定安装 Python 3.12.16 和锁定的依赖。首次运行需要访问依赖与浏览器下载源。先为 Chromium 安装系统依赖，再运行演示。[uv 安装](https://docs.astral.sh/uv/getting-started/installation/) · [Chromium 系统依赖](https://playwright.dev/python/docs/browsers#install-system-dependencies)

~~~bash
export ACCEPTANCE_STATE_DIR="$HOME/.local/state/website-acceptance/p8"
source scripts/environment.sh
uv sync --locked --python 3.12.16
uv run --locked --no-sync playwright install-deps chromium
bash scripts/demo-p8.sh
~~~

在浏览器打开命令打印的 `artifacts/p8/run.*/index.html`。选择任意场景即可查看报告。演示每次创建独立的数据库和测试数据，退出后保存报告。默认端口为 MySQL 3318、练习站 8088。可用 `P8_MYSQL_PORT` 和 `P8_FIXTURE_PORT` 换到其他空闲端口。

如需连同现有用例一起核对，运行以下任一命令。

~~~bash
bash scripts/demo-p8.sh --with-checks
bash scripts/demo-p8.sh --with-tasks
~~~

两种检查都无需付费模型或模型密钥。`--with-checks` 覆盖独立验收、报告和 Agent 基本约束。`--with-tasks` 还使用本机中文检索模型和真实 Redis，验证资料与任务恢复。真实模型比较有单独的执行入口和费用上限。[自动检查](.github/workflows/check.yml) · [P6 正式比较](docs/P6_EVALUATION.md) · [P7 开源站试验](docs/P7_VALIDATION.md)

## 本机工作台

工作台支持提交、查看历史和实时进度、取消、按原设置重跑，以及逐项对照预期、实际和原始证据。顶部的「结果比较」读取已有的 P6 归档，展示三组结果、样本和版本，也能下载原始逐次记录。[工作台启动与使用](docs/HANDOFF.md#p91-本机工作台)

## 已验证的结果

- 自建站的正式比较覆盖 12 个最终场景。固定脚本、Agent 关闭资料检索、Agent 开启资料检索各跑 24 次，分别完成 24、20、24 次。[样本、指标与失败分析](docs/P6_EVALUATION.md)
- 在本机运行的 Kanboard v1.2.58 上，最终通过新建任务与修改指定任务标题两条流程。保留了早期适配失败和一次判据误报。[开源站验证](docs/P7_VALIDATION.md)

[三分钟介绍、面试演示与简历文字](docs/DEMO_AND_RESUME.md) · [重建与交付复核](docs/P8_DELIVERY.md) · [开发交接](docs/HANDOFF.md)
