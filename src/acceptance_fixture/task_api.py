"""Loopback task API. Requests cannot supply browser targets, model endpoints or file paths."""

from asyncio import to_thread
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from threading import Event, Thread
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .comparison import (
    P6_ARCHIVE,
    SOURCE_TYPES,
    ComparisonArchiveError,
    read_comparison,
    source_bytes,
)
from .contracts import FAMILIES, SITE_VERSION, Contract
from .records import TERMINAL, RecordError, record_store
from .reporting import LABELS, TITLES, create_report_app
from .task_queue import dispatch_loop
from .task_review import task_review
from .task_store import TaskJobs, TaskNotFound, task_id
from .task_worker import model_binding, rag_store


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    case_id: str
    variant: Literal["normal", "fault"] = "normal"
    executor: Literal["script", "agent"] = "script"
    rag: Literal["off", "baseline", "on"] = "off"
    rag_snapshot: str | None = Field(default=None, pattern=r"^rag-[0-9a-f]{24}$")
    reference_question: str = Field(default="", max_length=160)


def freeze_settings(config, request):
    if request.case_id not in FAMILIES or (request.executor == "agent" and request.case_id == "DEV-04"):
        raise ValueError("选择一个支持的开发用例与执行方式")
    if (request.executor == "script" and request.rag != "off"
        or request.rag != "on" and request.rag_snapshot
        or request.rag == "off" and request.reference_question):
        raise ValueError("资料快照与参考问题需要对应的模型检索模式")
    job = request.model_dump(exclude={"case_id"})
    if request.executor == "agent":
        from .agent import AgentLimits
        from .model import ModelConfig

        model = ModelConfig.from_environment()
        job.update(model=model.model, model_binding=model_binding(model), limits=asdict(AgentLimits()))
        if request.rag == "on":
            job["rag_snapshot"] = rag_store(config).session(request.rag_snapshot).snapshot_id
    return job


def status(run, job):
    path = f"/tasks/{run['run_id']}"
    settings = job["settings"]
    return {**{key: run[key] for key in ("run_id", "rerun_of", "case_id", "case_version", "dataset", "site",
                                         "checker_version", "variant", "state", "verdict", "reason", "summary",
                                         "finished_at", "report_state")},
            "case_title": TITLES.get(run["case_id"], run["case_id"]),
            "terminal": run["state"] in TERMINAL,
            "executor": settings["executor"], "rag": settings["rag"], "rag_snapshot": settings["rag_snapshot"],
            "model": settings.get("model"), "created_at": run["started_at"], "started_at": job["claimed_at"],
            "cancel_requested_at": job["cancel_requested_at"],
            "delivery": {"attempts": job["delivery_attempts"], "last_sent_at": job["delivered_at"],
                         "last_error": job["delivery_error"]},
            "links": {"self": path, "evidence": path + "/evidence", "report": f"/runs/{run['run_id']}/"}}


def local_mutation(request: Request):
    origin = request.headers.get("origin")
    if origin is not None and origin != "http://" + request.headers["host"]:
        raise HTTPException(403, "请从本机任务服务发起操作")


def create_task_app(settings, *, comparison_root=None):
    @asynccontextmanager
    async def lifespan(_):
        stop = Event()
        monitor = Thread(target=dispatch_loop, args=(settings, stop), daemon=True)
        monitor.start()
        try:
            yield
        finally:
            stop.set()
            await to_thread(monitor.join)

    app = create_report_app(lifespan=lifespan, documentation=True)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    def database():
        try:
            with record_store() as records:
                yield TaskJobs(records, settings.redis_port)
        except TaskNotFound as error:
            raise HTTPException(404, str(error)) from error
        except RecordError as error:
            raise HTTPException(409, str(error)) from error
        except (OSError, RuntimeError, SQLAlchemyError) as error:
            raise HTTPException(503, "任务记录暂不可用") from error

    JobStore = Annotated[TaskJobs, Depends(database)]

    def register(jobs, contract, frozen, response, parent=None):
        jobs.enqueue(contract, settings.root / contract.run_id, frozen, parent=parent)
        payload = status(*jobs.get(contract.run_id))
        response.headers["Location"] = payload["links"]["self"]
        return payload

    @app.get("/healthz")
    def health(jobs: JobStore):
        with jobs.engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM task_jobs LIMIT 1"))
        return {"status": "ok"}

    @app.get("/tasks/catalog")
    def catalog():
        return {"site": {"id": SITE_VERSION, "title": "事项管理练习站"},
                "cases": [{"id": case_id, "title": TITLES.get(case_id, case_id)} for case_id in FAMILIES]}

    @app.get("/tasks")
    def history(response: Response, jobs: JobStore, limit: Annotated[int, Query(ge=1, le=100)] = 20,
                before: str | None = None):
        rows = jobs.history(limit=limit + 1, before=task_id(before) if before is not None else None)
        items = [status(run, job) for run, job in rows[:limit]]
        response.headers["Cache-Control"] = "no-store"
        return {"items": items, "next_before": items[-1]["run_id"] if len(rows) > limit else None}

    @app.post("/tasks", status_code=202, dependencies=[Depends(local_mutation)])
    def submit(request: Submission, response: Response, jobs: JobStore):
        try:
            frozen = freeze_settings(settings, request)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        contract = Contract(request.case_id, str(uuid4()), settings.fixture_port)
        return register(jobs, contract, frozen, response)

    @app.get("/tasks/{run_id}")
    def get(run_id: str, jobs: JobStore):
        return status(*jobs.get(task_id(run_id)))

    @app.get("/tasks/{run_id}/progress")
    def progress(run_id: str, response: Response, jobs: JobStore):
        run, job, steps = jobs.progress(task_id(run_id))
        for step in (steps["latest_step"], steps["pending_step"]):
            if step is not None:
                step["action_label"] = LABELS.get(step["action"], "网页操作")
        latest = steps["latest_step"]
        if latest is not None:
            latest["status_label"] = LABELS.get(latest["status"], "已记录")
        response.headers["Cache-Control"] = "no-store"
        return {"task": status(run, job), **steps}

    @app.get("/tasks/{run_id}/evidence")
    def evidence(run_id: str, jobs: JobStore):
        run, job = jobs.get(task_id(run_id))
        details = jobs.records.details(run_id)
        return {"run_id": run_id, "state": details["run"]["state"], "rerun_of": run["rerun_of"],
                "files": [{"name": item["relative_path"], "kind": item["kind"], "sha256": item["sha256"],
                           "url": f"/runs/{run_id}/files/{item['relative_path']}"} for item in details["files"]],
                "steps": details["steps"], "intents": jobs.intents(run_id), "checks": details["checks"],
                "report": status(run, job)["links"]["report"]}

    @app.get("/tasks/{run_id}/review")
    def review(run_id: str, response: Response, jobs: JobStore):
        jobs.get(task_id(run_id))
        response.headers["Cache-Control"] = "no-store"
        return task_review(jobs.records, run_id)

    archive = P6_ARCHIVE if comparison_root is None else comparison_root

    @app.get("/comparison")
    def comparison(response: Response):
        response.headers["Cache-Control"] = "no-store"
        try:
            return {"comparison": read_comparison(archive)}
        except ComparisonArchiveError as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/comparison/files/{name}")
    def comparison_file(name: str):
        if name not in SOURCE_TYPES:
            raise HTTPException(404, "没有登记这份比较记录")
        try:
            contents = source_bytes(archive, name)
        except FileNotFoundError as error:
            raise HTTPException(404, "没有找到这份比较记录") from error
        except OSError as error:
            raise HTTPException(503, "比较记录暂不可用") from error
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if name == "runs.csv":
            headers["Content-Disposition"] = 'attachment; filename="p6-runs.csv"'
        return Response(contents, media_type=SOURCE_TYPES[name], headers=headers)

    @app.post("/tasks/{run_id}/cancel", dependencies=[Depends(local_mutation)])
    def cancel(run_id: str, response: Response, jobs: JobStore):
        action = jobs.request_cancel(task_id(run_id))
        if action in ("requested", "already_requested"):
            response.status_code = 202
        return {**status(*jobs.get(run_id)), "cancellation": action}

    @app.post("/tasks/{run_id}/rerun", status_code=202, dependencies=[Depends(local_mutation)])
    def rerun(run_id: str, response: Response, jobs: JobStore):
        old, job = jobs.get(task_id(run_id))
        if old["state"] not in TERMINAL:
            raise HTTPException(409, "只能复跑已经结束的任务")
        frozen = job["settings"]
        try:
            if frozen["rag"] == "on":
                rag_store(settings).session(frozen["rag_snapshot"])
            if frozen["executor"] == "agent":
                from .model import ModelConfig

                if model_binding(ModelConfig.from_environment()) != frozen["model_binding"]:
                    raise ValueError("复跑需要原运行的模型设置")
            contract = Contract(old["case_id"], str(uuid4()), old["fixture_port"],
                                old["case_version"], old["dataset"], old["site"])
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        return register(jobs, contract, frozen, response, parent=run_id)

    frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    assets = frontend / "assets"
    frontend_built = assets.is_dir()
    if frontend_built:
        app.mount("/assets", StaticFiles(directory=assets), name="task-frontend-assets")

    @app.get("/", include_in_schema=False)
    def home():
        index = frontend / "index.html"
        if not frontend_built or not index.is_file():
            return PlainTextResponse("验收工作台尚未构建。请在项目目录执行 pnpm --dir frontend build 后重启任务服务。",
                                     status_code=503)
        return FileResponse(index, headers={"Cache-Control": "no-store"})

    return app
