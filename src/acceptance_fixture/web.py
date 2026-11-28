"""Small, session-scoped practice website; no administrative web endpoints."""

import hashlib
import hmac
import re
import secrets
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Annotated
from urllib.parse import urlencode

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.exc import SQLAlchemyError

from .conditions import Fault
from .contracts import SITE_VERSION
from .observations import PairedSubmissions
from .storage import (
    PAGE_SIZE,
    FixtureStore,
    RunScope,
    SessionExpired,
    SubmissionConflict,
    submission_digest,
)

PROJECTS = ("Alpha", "Beta")
STATUSES = ("待办", "进行中", "已完成")
PRIORITIES = ("高", "低")


def create_app(store: FixtureStore, *, observations: Path | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(
        env=Environment(
            loader=FileSystemLoader(Path(__file__).parent / "templates"),
            autoescape=select_autoescape(("html",)),
        )
    )
    csrf_secret = secrets.token_bytes(32)
    pairs = PairedSubmissions(observations)
    edit_previews: OrderedDict[str, tuple[int, dict[str, str]]] = OrderedDict()
    preview_lock = Lock()

    def csrf_token(request: Request) -> str:
        cookie = request.cookies.get("fixture_session", "")
        return hmac.new(
            csrf_secret, b"fixture-form\0" + cookie.encode("utf-8"), hashlib.sha256
        ).hexdigest()

    def session_scope(request: Request) -> RunScope:
        cookie = request.cookies.get("fixture_session", "")
        scope = store.resolve_run(cookie) if cookie else None
        if scope is None:
            raise HTTPException(status_code=401, detail="测试会话不可用")
        return scope

    def check_csrf(request: Request, supplied: str) -> None:
        if not hmac.compare_digest(
            csrf_token(request).encode("ascii"), supplied.encode("utf-8")
        ):
            raise HTTPException(status_code=403, detail="表单已失效，请重新打开页面后提交。")

    def form_signature(request: Request, form_id: str) -> str:
        message = f"fixture-submission\0{csrf_token(request)}\0{form_id}"
        return hmac.new(csrf_secret, message.encode("ascii"), hashlib.sha256).hexdigest()

    def verified_submission_id(request: Request, value: str) -> str:
        form_id, _, signature = value.partition(".")
        if not (
            re.fullmatch(r"[0-9a-f]{32}", form_id) and re.fullmatch(r"[0-9a-f]{64}", signature)
            and hmac.compare_digest(signature, form_signature(request, form_id))
        ):
            raise HTTPException(status_code=403, detail="创建表单已失效，请打开新的创建页面。")
        return form_id

    def render(request: Request, name: str, context: dict, status_code: int = 200):
        return templates.TemplateResponse(
            request=request,
            name=name,
            context={
                "projects": PROJECTS,
                "statuses": STATUSES,
                "priorities": PRIORITIES,
                **context,
            },
            status_code=status_code,
            headers={"Cache-Control": "no-store"},
        )

    def problem(request: Request, code: int, message: str):
        return render(
            request,
            "message.html",
            {"page_title": "测试会话不可用" if code == 401 else "暂时无法完成操作",
             "message": message, "code": code},
            code,
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        if exc.status_code == 401:
            return problem(request, 401, "当前测试会话不存在或已经失效，请使用重新准备的测试会话打开页面。")
        return problem(request, exc.status_code, str(exc.detail))

    @app.exception_handler(SessionExpired)
    async def expired_session(request: Request, exc: SessionExpired):
        return problem(request, 401, "当前测试会话不存在或已经失效，请使用重新准备的测试会话打开页面。")

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        return problem(request, 503, "暂时无法读取或保存事项，请稍后重新查看。若刚刚提交过修改，请先确认结果再操作。")

    @app.exception_handler(SubmissionConflict)
    async def conflicting_submission(request: Request, exc: SubmissionConflict):
        return problem(request, 409, "这张表单已提交过，请打开新的创建页面。")

    @app.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        return response

    @app.get("/healthz")
    def health():
        try:
            store.healthcheck()
        except SQLAlchemyError:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"}, headers={"X-Fixture-Version": SITE_VERSION})

    @app.get("/", response_class=HTMLResponse)
    def index(
        request: Request,
        title: str = "",
        project: str = "",
        status: str = "",
        priority: str = "",
        page: str = "1",
        notice: str = "",
    ):
        scope = session_scope(request)
        filters = {"title": title.strip(), "project": project,
                   "status": status, "priority": priority}
        errors = {}
        if len(filters["title"]) > 120:
            errors["title"] = "标题筛选最多填写 120 个字符。"
        for field, choices, label in (
            ("project", PROJECTS, "项目"),
            ("status", STATUSES, "状态"),
            ("priority", PRIORITIES, "优先级"),
        ):
            if filters[field] and filters[field] not in choices:
                errors[field] = f"请选择有效的{label}。"
        try:
            page_number = int(page)
        except ValueError:
            page_number = 0
        if page_number < 1 or page_number > 1_000_000:
            errors["page"] = "页码必须是 1 到 1000000 之间的整数。"
            page_number = 1
        items, total = ([], 0) if errors else store.list_items(
            scope, **filters, page=page_number
        )
        if not errors and notice == "updated" and scope.fault == Fault.EDIT_NOT_SAVED:
            with preview_lock:
                preview = edit_previews.pop(scope.token_hash, None)
            if preview is not None:
                number, display_values = preview
                for item in items:
                    if item["item_no"] == number:
                        item.update(display_values)
                        break
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        previous_url = None

        def page_url(number: int) -> str:
            return "/?" + urlencode({**filters, "page": number})

        if page_number > 1:
            previous_url = (f"/?page={page_number - 1}" if scope.fault == Fault.PREVIOUS_DROPS_FILTERS
                            else page_url(page_number - 1))

        return render(
            request,
            "list.html",
            {
                "page_title": "事项列表", "filters": filters, "errors": errors,
                "items": items, "total": 1 if total == 0 and scope.fault == Fault.EMPTY_WRONG_TOTAL else total,
                "page_number": page_number,
                "pages": pages,
                "previous_url": previous_url,
                "clear_url": "/?project=Beta" if scope.fault == Fault.CLEAR_RETAINS_PROJECT else "/",
                "next_url": page_url(page_number + 1) if page_number < pages else None,
                "notice": {"created": "事项已创建。", "updated": "修改已保存。"}.get(notice, ""),
            },
            422 if errors else 200,
        )

    def item_form(request: Request, values: dict, *, item_no=None, errors=None):
        form_id = secrets.token_hex(16) if item_no is None else None
        return render(
            request,
            "form.html",
            {
                "page_title": "创建事项" if item_no is None else f"修改事项 T{item_no}",
                "values": values, "item_no": item_no, "errors": errors or {},
                "csrf_token": csrf_token(request),
                "submission_id": (
                    f"{form_id}.{form_signature(request, form_id)}" if form_id is not None else None
                ),
            },
            422 if errors else 200,
        )

    def validate(title: str, project: str, status: str, priority: str):
        values = {"title": title.strip(), "project": project,
                  "status": status, "priority": priority}
        errors = {}
        if not values["title"] or len(values["title"]) > 120:
            errors["title"] = "标题须为 1 到 120 个字符，不能只填写空格。"
        for field, choices, label in (
            ("project", PROJECTS, "项目"),
            ("status", STATUSES, "状态"),
            ("priority", PRIORITIES, "优先级"),
        ):
            if values[field] not in choices:
                errors[field] = f"请选择有效的{label}。"
        return values, errors

    @app.get("/items/new", response_class=HTMLResponse)
    def new_item(request: Request):
        session_scope(request)
        return item_form(request, {"title": "", "project": "Alpha",
                                   "status": "待办", "priority": "高"})

    @app.post("/items", response_class=HTMLResponse)
    def create_item(
        request: Request,
        title: Annotated[str, Form()] = "",
        project: Annotated[str, Form()] = "",
        status: Annotated[str, Form()] = "",
        priority: Annotated[str, Form()] = "",
        csrf_token: Annotated[str, Form()] = "",
        submission_id: Annotated[str, Form()] = "",
    ):
        scope = session_scope(request)
        check_csrf(request, csrf_token)
        values, errors = validate(title, project, status, priority)
        if errors:
            return item_form(request, values, errors=errors)
        form_id = verified_submission_id(request, submission_id)
        payload_digest = submission_digest(values)
        with pairs.observe(scope, form_id, payload_digest):
            store.create_item(scope, submission_id=form_id, payload_digest=payload_digest, **values)
            _, total = store.list_items(scope, title=values["title"], project="",
                                        status="", priority="", page=1)
        return RedirectResponse(
            "/?" + urlencode({"title": values["title"], "notice": "created",
                              "page": max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)}),
            status_code=303,
        )

    @app.get("/items/{item_no}/edit", response_class=HTMLResponse)
    def edit_item(request: Request, item_no: int):
        scope = session_scope(request)
        item = store.get_item(scope, item_no)
        if item is None:
            raise HTTPException(status_code=404, detail="没有找到这条事项。")
        return item_form(request, item, item_no=item_no)

    @app.post("/items/{item_no}/edit", response_class=HTMLResponse)
    def update_item(
        request: Request,
        item_no: int,
        title: Annotated[str, Form()] = "",
        project: Annotated[str, Form()] = "",
        status: Annotated[str, Form()] = "",
        priority: Annotated[str, Form()] = "",
        csrf_token: Annotated[str, Form()] = "",
    ):
        scope = session_scope(request)
        check_csrf(request, csrf_token)
        item = store.get_item(scope, item_no)
        if item is None:
            raise HTTPException(status_code=404, detail="没有找到这条事项。")
        values, errors = validate(title, project, status, priority)
        if errors:
            return item_form(request, values, item_no=item_no, errors=errors)
        if not store.update_item(scope, item_no, **values):
            raise HTTPException(status_code=404, detail="没有找到这条事项。")
        title_after_redirect = values["title"]
        if scope.fault == Fault.EDIT_NOT_SAVED:
            with preview_lock:
                edit_previews[scope.token_hash] = (item_no, values)
                edit_previews.move_to_end(scope.token_hash)
                if len(edit_previews) > 128:
                    edit_previews.popitem(last=False)
            title_after_redirect = item["title"]
        return RedirectResponse(
            "/?" + urlencode({"title": title_after_redirect, "notice": "updated"}),
            status_code=303,
        )

    return app
