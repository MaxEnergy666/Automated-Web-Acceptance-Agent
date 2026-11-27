import argparse
import json
import os
from collections.abc import Iterable
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from .conditions import Fault


def port_number(value: str) -> int:
    try:
        result = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Port must be an integer") from None
    if not 1 <= result <= 65535:
        raise argparse.ArgumentTypeError("Port must be between 1 and 65535")
    return result


def record_creation(steps: Iterable[dict], run_id: str, title: str, folder: Path) -> dict:
    """Keep completed steps; take one independent reading if a write is uncertain."""
    from sqlalchemy.exc import SQLAlchemyError

    from .control import snapshot

    folder.mkdir(parents=True, exist_ok=False)
    destination = folder / "steps.json"
    pending = destination.with_suffix(".tmp")
    history = []
    for step in steps:
        history.append(step)
        pending.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pending.replace(destination)
    last = history[-1]
    result = {"run_id": run_id, "actions_status": last["status"], "steps_file": str(destination)}
    if last["action"] == "submit" and last["status"] == "uncertain":
        observation = {"run_id": run_id, "step_id": last["step_id"], "title": title}
        try:
            matches = [row for row in snapshot(run_id) if row["title"] == title]
            observation.update(read_status="ok", matching_rows=matches)
        except (OSError, RuntimeError, SQLAlchemyError):
            observation.update(read_status="unavailable")
        path = folder / "write-observation.json"
        path.write_text(json.dumps(observation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["write_observation_file"] = str(path)
    return result


def run_creation(port: int) -> int:
    from playwright.sync_api import sync_playwright

    from .browser import browser_session
    from .control import prepare
    from .create_flow import create_item_steps, creation_title

    session = prepare()
    title = creation_title(session.run_id)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            with browser_session(browser, port, session, title) as actions:
                result = record_creation(create_item_steps(actions, title), session.run_id, title,
                                         Path("artifacts/p24") / session.run_id)
        finally:
            browser.close()
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["actions_status"] == "ok" else 1


def load_rerun(args, records):
    from .evidence import verified_bytes
    from .records import TERMINAL, RecordError

    data = records.details(args.run_id)
    old = data["run"]
    if old["state"] not in TERMINAL:
        raise RecordError("只能复跑已结束的运行")
    saved_agent = None
    if old["exercise"] == "agent":
        entry = next((f for f in data["files"] if f["evidence_id"] == "agent.json"), None)
        if not entry:
            raise RecordError("上次运行的模型配置记录不可用")
        try:
            saved_agent = json.loads(verified_bytes(Path(old["directory"]), entry))
        except (OSError, ValueError):
            raise RecordError("上次运行的模型配置记录无法核验") from None
    args.case_id = old["case_id"]
    args.exercise = "full" if saved_agent else old["exercise"]
    args.root = args.root or Path(old["directory"]).parent
    args.variant = args.variant or old["variant"]
    args.port = args.port or old["fixture_port"]
    return saved_agent


def run_case_command(args, parser):
    with ExitStack() as resources:
        return execute_run_command(args, parser, resources)


def execute_run_command(args, parser, resources):
    from playwright.sync_api import sync_playwright

    from .case_runner import run_case
    from .observations import DEFAULT_OBSERVATIONS
    from .records import RecordError, record_store

    agent = saved_agent = parent = None
    try:
        if args.command == "rerun":
            parent = args.run_id
            with record_store() as records:
                saved_agent = load_rerun(args, records)
        if args.command == "run-agent" or saved_agent:
            from .agent import AgentLimits, AgentRun
            from .model import ChatModel, ModelConfig

            model = ModelConfig.from_environment()
            if saved_agent:
                if model.model != saved_agent["model"]:
                    raise RecordError("复跑须配置原运行使用的模型")
                keys = ("actions", "calls", "seconds", "model_seconds")
                limits = AgentLimits(**{key: saved_agent["limits"][key] for key in keys})
            else:
                limits = AgentLimits(args.max_actions, args.max_calls, args.seconds, args.model_timeout)
            knowledge = knowledge_settings(args, saved_agent, resources)
            agent = AgentRun(ChatModel(model), limits, args.cancel_file, knowledge=knowledge)
    except (KeyError, ValueError) as error:
        parser.error(str(error))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            folder, result = run_case(
                browser, args.port, args.case_id, output=args.root, fault=args.variant == "fault",
                exercise=args.exercise, observations=args.observations or DEFAULT_OBSERVATIONS, rerun_of=parent, agent=agent,
            )
        finally:
            browser.close()
    with record_store() as records:
        saved = records.get(result["run_id"])
    output = {"run_id": result["run_id"], "verdict": result["verdict"],
              "reason": result["reason"], "result_file": str(folder / "result.json"),
              "report_state": saved["report_state"], "report_error": saved["report_error"],
              "report_file": str(folder / "report.html") if saved["report_state"] == "ready" else None}
    if agent:
        output.update(agent_file=str(folder / "agent.json"), stop=agent.stop)
    print(json.dumps(output, ensure_ascii=False))
    return 3 if saved["report_state"] == "failed" else verdict_exit(result)


def rag_store(root):
    from .config import state_dir
    from .rag import RagStore

    return RagStore(root or state_dir() / "rag")


def knowledge_settings(args, saved, resources):
    from .rag_integration import KnowledgeRun

    if saved:
        if not saved.get("knowledge_tool"):
            return None
        mode = "on" if saved.get("rag") else "baseline"
        snapshot = saved.get("rag_snapshot")
        question = saved.get("reference_question", "")
    else:
        mode, snapshot, question = args.rag, args.rag_snapshot, args.reference_question
    if not isinstance(question, str) or len(question) > 160:
        raise ValueError("参考问题最多 160 个字符")
    if (snapshot or question) and mode == "off":
        raise ValueError("指定参考资料时请选择 --rag on 或 --rag baseline")
    if snapshot and mode != "on":
        raise ValueError("只有检索开启时可指定快照")
    if mode == "off":
        return None
    session = resources.enter_context(rag_store(args.rag_root).session(snapshot)) if mode == "on" else None
    return KnowledgeRun(session, question)


def rag_command(args, parser):
    try:
        store = rag_store(args.rag_root)
        if args.command == "rag-build":
            result = {"snapshot_id": store.build(args.corpus)}
        elif args.command == "rag-list":
            result = store.list_snapshots()
        elif args.command == "rag-withdraw":
            store.withdraw(args.snapshot, document_id=args.document)
            result = {"snapshot_id": args.snapshot, "status": "withdrawn"}
        else:
            with store.session(args.snapshot, version=args.site_version) as session:
                result = session.retrieve(args.query, mode=args.mode)
                if args.command == "rag-answer":
                    from .rag_answer import answer

                    result = answer(session, result)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def verdict_exit(result):
    return {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}[result["verdict"]]


def task_cli(commands, cases):
    server = commands.add_parser("serve-tasks", help="Run the local task API and dispatch pending tasks")
    server.add_argument("--port", type=port_number, default=8074)
    server.add_argument("--fixture-port", type=port_number, default=8072)
    server.add_argument("--root", type=Path, default=Path("artifacts/p5/jobs"))
    worker = commands.add_parser("task-worker", help="Run one serial acceptance worker in Linux/WSL")
    worker.add_argument("--observations", type=Path, help="Same paired observation file as the fixture")
    worker.add_argument("--no-query-cache", action="store_true")
    for command in (server, worker):
        command.add_argument("--redis-port", type=port_number, default=os.getenv("ACCEPTANCE_REDIS_PORT", "6382"))
        command.add_argument("--rag-root", type=Path)

    task = commands.add_parser("task", help="Submit or inspect tasks through the local task API")
    task.add_argument("--port", type=port_number, default=8074)
    operation = task.add_subparsers(dest="operation", required=True)
    submit = operation.add_parser("submit")
    submit.add_argument("case_id", choices=tuple(cases))
    submit.add_argument("--executor", choices=("script", "agent"), default="script")
    submit.add_argument("--variant", choices=("normal", "fault"), default="normal")
    submit.add_argument("--rag", choices=("off", "baseline", "on"), default="off")
    submit.add_argument("--rag-snapshot")
    submit.add_argument("--reference-question", default="")
    for name in ("get", "evidence", "cancel", "rerun"):
        operation.add_parser(name).add_argument("run_id")


def task_command(args, parser):
    if args.command == "task":
        import httpx

        with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", timeout=10, trust_env=False) as client:
            request = None
            if args.operation == "submit":
                method, path = "POST", "/tasks"
                request = {key: getattr(args, key) for key in (
                    "case_id", "executor", "variant", "rag", "rag_snapshot", "reference_question",
                )}
            else:
                from .task_store import TaskNotFound, task_id

                try:
                    path = f"/tasks/{task_id(args.run_id)}"
                except TaskNotFound as error:
                    parser.error(str(error))
                if args.operation != "get":
                    path += f"/{args.operation}"
                method = "POST" if args.operation in ("cancel", "rerun") else "GET"
            try:
                response = client.request(method, path, json=request)
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                parser.error("无法读取本机任务服务，请检查启动状态")
            if response.is_error:
                parser.error(str(payload.get("detail", response.status_code)))
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    from .observations import DEFAULT_OBSERVATIONS
    from .task_queue import TaskSettings, serve_worker

    if args.command == "serve-tasks":
        import uvicorn

        from .task_api import create_task_app

        settings = TaskSettings(redis_port=args.redis_port, fixture_port=args.fixture_port,
                                root=args.root, rag_root=args.rag_root)
        uvicorn.run(create_task_app(settings), host="127.0.0.1", port=args.port)
    else:
        if os.name != "posix":
            parser.error("请在 WSL/Linux 中启动任务进程")
        settings = TaskSettings(redis_port=args.redis_port, rag_root=args.rag_root,
                                observations=args.observations or DEFAULT_OBSERVATIONS, cache=not args.no_query_cache)
        serve_worker(settings)


def main() -> None:
    from .contracts import FAMILIES

    parser = argparse.ArgumentParser(description="Run and prepare the local acceptance fixture.")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="Start the fixture on this machine only")
    serve.add_argument("--port", type=port_number, default=8072, metavar="PORT")
    serve.add_argument("--observations", type=Path, help="Append private paired-submit observations")
    seed = commands.add_parser("prepare", help="Create a synthetic run or reset the specified one")
    seed.add_argument("--run-id", help="Existing run UUID to reset; omit for a new run")
    seed.add_argument("--fault", type=Fault, choices=list(Fault), help="Fault for a new run")
    seed.add_argument("--observe-pair", action="store_true", default=None,
                      help="Enable the bounded duplicate-submission observation")
    read = commands.add_parser("snapshot", help="Read a run's facts independently")
    read.add_argument("run_id")
    creation = commands.add_parser("run-create", help="Run the fixed create flow in a fresh local session")
    creation.add_argument("--port", type=port_number, default=8072, metavar="PORT")
    case = commands.add_parser("run-case", help="Run and independently assess one frozen development case")
    case.add_argument("case_id", choices=tuple(FAMILIES))
    case.add_argument("--port", type=port_number, default=8072)
    case.add_argument("--variant", choices=("normal", "fault"), default="normal")
    case.add_argument("--exercise", choices=("full", "empty", "partial", "wrong-target"), default="full")
    case.add_argument("--root", type=Path, default=Path("artifacts/p26"))
    case.add_argument("--observations", type=Path, help="Same private paired observation file as the fixture")
    agent = commands.add_parser("run-agent", help="Use a configured model to execute and assess a local development case")
    agent.add_argument("case_id", choices=tuple(c for c in FAMILIES if c != "DEV-04"))
    agent.add_argument("--port", type=port_number, default=8072)
    agent.add_argument("--variant", choices=("normal", "fault"), default="normal")
    agent.add_argument("--root", type=Path, default=Path("artifacts/p3"))
    agent.add_argument("--max-calls", type=int, default=8)
    agent.add_argument("--max-actions", type=int, default=20)
    agent.add_argument("--seconds", type=float, default=120)
    agent.add_argument("--model-timeout", type=float, default=30)
    agent.add_argument("--cancel-file", type=Path, help="Stop at the next checkpoint when this local file exists")
    agent.add_argument("--rag", choices=("off", "baseline", "on"), default="off")
    agent.add_argument("--rag-root", type=Path)
    agent.add_argument("--rag-snapshot")
    agent.add_argument("--reference-question", default="", help="Optional public question to clarify before operating")
    agent.set_defaults(exercise="full", observations=None)
    replay = commands.add_parser("check-run", help="Read-only replay of one run's recorded facts")
    replay.add_argument("run_folder", type=Path)
    report = commands.add_parser("report", help="Rebuild a saved report and verify its evidence")
    report.add_argument("run_id")
    report.add_argument("--directory", type=Path, help="Verify and render a copy of this run's folder")
    again = commands.add_parser("rerun", help="Repeat a recorded case in a fresh namespace")
    again.add_argument("run_id")
    again.add_argument("--port", type=port_number)
    again.add_argument("--root", type=Path)
    again.add_argument("--variant", choices=("normal", "fault"), help="Default: repeat the original setting")
    again.add_argument("--observations", type=Path)
    again.add_argument("--cancel-file", type=Path, help="Cancellation checkpoint for a model rerun")
    again.add_argument("--rag-root", type=Path)
    builder = commands.add_parser("rag-build", help="Index and publish reviewed runtime documentation")
    builder.add_argument("--corpus", type=Path, default=Path("rag_corpus"))
    builder.add_argument("--rag-root", type=Path)
    catalog = commands.add_parser("rag-list", help="List current and historical documentation snapshots")
    catalog.add_argument("--rag-root", type=Path)
    withdraw = commands.add_parser("rag-withdraw", help="Block a documentation snapshot from future use")
    withdraw.add_argument("snapshot")
    withdraw.add_argument("--document", help="Withdraw this document version in every snapshot containing it")
    withdraw.add_argument("--rag-root", type=Path)
    for name, help_text in (("rag-search", "Return ranked evidence from the documentation"),
                            ("rag-answer", "Generate a cited extractive answer from applicable documentation")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("query")
        command.add_argument("--snapshot")
        command.add_argument("--site-version", default="fixture-p2.3")
        command.add_argument("--mode", choices=("dense", "lexical", "hybrid"), default="hybrid")
        command.add_argument("--rag-root", type=Path)
    reports = commands.add_parser("serve-reports", help="Serve verified reports on a separate loopback port")
    reports.add_argument("--port", type=port_number, default=8073)
    task_cli(commands, FAMILIES)
    args = parser.parse_args()

    if args.command == "serve":
        import uvicorn

        from .config import connect
        from .observations import DEFAULT_OBSERVATIONS
        from .storage import FixtureStore
        from .web import create_app

        engine = connect("fixture_app")
        try:
            observations = args.observations or DEFAULT_OBSERVATIONS
            observations.parent.mkdir(parents=True, exist_ok=True)
            uvicorn.run(
                create_app(FixtureStore(engine), observations=observations),
                host="127.0.0.1", port=args.port,
            )
        finally:
            engine.dispose()
    elif args.command == "prepare":
        from .control import prepare

        try:
            session = prepare(args.run_id, fault=args.fault, observe_pair=args.observe_pair)
        except ValueError as error:
            seed.error(str(error))
        print(json.dumps(asdict(session), ensure_ascii=False))
    elif args.command == "run-create":
        raise SystemExit(run_creation(args.port))
    elif args.command == "serve-reports":
        import uvicorn

        from .reporting import create_report_app

        uvicorn.run(create_report_app(), host="127.0.0.1", port=args.port)
    elif args.command == "report":
        from .records import RecordError, record_store
        from .reporting import build_report

        try:
            with record_store() as records:
                output = build_report(records, args.run_id, args.directory)
        except RecordError as error:
            report.error(str(error))
        print(json.dumps(output, ensure_ascii=False))
        raise SystemExit(0 if output["report_state"] == "ready" and not output["invalid_evidence"] else 2)
    elif args.command == "check-run":
        from .case_files import check_archive

        result = check_archive(args.run_folder)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(verdict_exit(result))
    elif args.command.startswith("rag-"):
        raise SystemExit(rag_command(args, commands.choices[args.command]))
    elif args.command in ("serve-tasks", "task-worker", "task"):
        task_command(args, commands.choices[args.command])
    elif args.command in ("run-case", "run-agent", "rerun"):
        raise SystemExit(run_case_command(args, commands.choices[args.command]))
    else:
        from .control import snapshot

        print(json.dumps(snapshot(args.run_id), ensure_ascii=False))


if __name__ == "__main__":
    main()
