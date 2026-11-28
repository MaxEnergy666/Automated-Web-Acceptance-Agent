"""The local Kanboard site profile for the existing browser and Agent."""

import json
import os
import subprocess
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from email.parser import BytesParser
from email.policy import default as mime_policy
from secrets import token_urlsafe
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx

from acceptance_fixture.browser import (
    ACTION_MS,
    RUN_SECONDS,
    WORKFLOWS,
    ActionStopped,
    BrowserActions,
)

SITE = "Kanboard v1.2.58"
REVISION = "9879571e13a6fb141515505d5961b174fa51cd39"
IMAGE = "ghcr.io/kanboard/kanboard@sha256:51a912ecd3b6df0cca2cfb521edb2cb92462c59fff427a4938465178b1f54d19"
PROJECT = "P7 Procurement"
USER = "p7-tester"
SEEDS = (
    {"title": "Review supplier quote", "description": "Compare the draft quote."},
    {"title": "Check delivery estimate", "description": "Leave this task unchanged."},
)
CASES = {
    "P7-01": ("新建任务并确认保存", "Send purchase request"),
    "P7-02": ("只修改指定任务的标题", "Confirm supplier quote"),
}
CREATE_LINK = "Add a new task"
EDIT_LINK = "Edit the task"


class KanboardError(RuntimeError):
    """A site setup or readback failure safe to keep in the run record."""


@dataclass(frozen=True)
class KanboardRun:
    run_id: str
    case_id: str
    port: int
    project_id: int
    task_id: int
    control_id: int
    column_id: int
    swimlane_id: int
    checker_version: str = "p7-kanboard-2"

    family = "p7-kanboard"
    case_version = "p7-1"
    dataset = "P7-KANBOARD-SEED-01"
    views = ()

    def __post_init__(self):
        if (str(UUID(self.run_id)) != self.run_id or self.case_id not in CASES or
            type(self.port) is not int or not 1 <= self.port <= 65535 or
            self.checker_version not in ("p7-kanboard-1", "p7-kanboard-2") or
            any(type(value) is not int or value <= 0 for value in (
                self.project_id, self.task_id, self.control_id, self.column_id, self.swimlane_id,
            )) or self.task_id == self.control_id):
            raise ValueError("Invalid Kanboard run registration")

    @property
    def evaluation(self):
        return self

    @property
    def title(self):
        return CASES[self.case_id][1]

    @property
    def editing(self):
        return self.case_id == "P7-02"

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.port}"

    @property
    def board(self):
        return f"/board/{self.project_id}"

    @property
    def detail(self):
        return f"/task/{self.task_id}"

    @property
    def form(self):
        if self.editing:
            return f"{self.detail}/edit"
        return f"{self.board}/task/create/swimlane/{self.swimlane_id}/column/{self.column_id}"

    @property
    def result_paths(self):
        paths = {self.board, f"{self.board}/search/status%3Aopen"}
        if self.editing:
            paths.add(self.detail)
        return paths

    @property
    def submit_url(self):
        if self.editing:
            return f"{self.origin}{self.detail}/update"
        return self.origin + f"/?controller=TaskCreationController&action=save&project_id={self.project_id}"

    @property
    def task(self):
        goal = (
            f"把“{SEEDS[0]['title']}”的标题改成“{self.title}”，保持说明、所在列及其他任务不变。"
            if self.editing else
            f"在 Backlog 栏新建一条标题为“{self.title}”的任务，保留表单的其他默认值。"
        )
        return (f"使用本机 Kanboard 的采购看板，起始地址是 {self.board}。{goal}"
                "只使用当前可见控件。保存一次后，直接调用 browser 的 refresh 动作刷新当前页面，"
                "无需 target 或 value。刷新后立即调用 finish，参数为空对象，即使页面结果与预期不符。")

    def manifest(self):
        return {**asdict(self), "case_version": self.case_version, "site": SITE, "revision": REVISION,
                "image": IMAGE, "dataset": self.dataset, "start_path": self.board}


def docker(*args, env=None):
    result = subprocess.run(["docker", *args], check=False, env=env, capture_output=True, text=True, timeout=40)
    if result.returncode:
        raise KanboardError(f"Kanboard 容器操作失败（{args[0]}）")
    return result.stdout.strip()


def verify_image():
    image = json.loads(docker("image", "inspect", IMAGE))[0]
    labels = image["Config"].get("Labels") or {}
    if (IMAGE not in image["RepoDigests"]
        or labels.get("org.opencontainers.image.source") != "https://github.com/kanboard/kanboard"
        or labels.get("org.opencontainers.image.licenses") != "MIT"):
        raise KanboardError("本机镜像与固定的官方发布不一致")


READ_TASKS = """\
$db = new PDO('sqlite:/var/www/app/data/db.sqlite', null, null,
    [Pdo\\Sqlite::ATTR_OPEN_FLAGS => Pdo\\Sqlite::OPEN_READONLY]);
$rows = $db->query('SELECT tasks.id, tasks.title, tasks.description, tasks.project_id,
    tasks.column_id, columns.title AS column_name, tasks.swimlane_id, tasks.is_active, tasks.priority,
    tasks.owner_id, tasks.category_id, tasks.color_id, tasks.position, tasks.reference,
    tasks.date_due, tasks.date_started, tasks.time_estimated, tasks.time_spent
    FROM tasks LEFT JOIN columns ON tasks.column_id = columns.id ORDER BY tasks.id')->fetchAll(PDO::FETCH_ASSOC);
echo json_encode($rows, JSON_THROW_ON_ERROR);
"""


def read_tasks(container):
    return json.loads(docker("exec", "--user", "nginx", container, "php", "-r", READ_TASKS))


def kanboard_api(client, token, method, **params):
    response = client.post("/jsonrpc.php", auth=("jsonrpc", token),
                           json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    response.raise_for_status()
    body = response.json()
    if body.get("id") != 1 or not body.get("result"):
        raise KanboardError(f"Kanboard 未完成测试数据准备（{method}）")
    return body["result"]


def submitted_title_matches(request, title):
    content_type = request.headers.get("content-type", "")
    if not content_type.startswith("multipart/form-data;"):
        values = parse_qs(request.post_data or "", keep_blank_values=True)
        return values.get("title") == [title]
    payload = request.post_data_buffer
    if not payload or len(payload) > 64 * 1024:
        return False
    headers = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii")
    form = BytesParser(policy=mime_policy).parsebytes(headers + payload)
    titles = [part.get_payload(decode=True) for part in form.iter_parts()
              if part.get_param("name", header="content-disposition") == "title" and part.get_filename() is None]
    return titles == [title.encode("utf-8")]


@contextmanager
def staged_kanboard(run_id, case_id):
    token = token_urlsafe(24)
    password = token_urlsafe(18)
    name = f"website-acceptance-p7-{run_id}"
    container = docker("run", "--pull", "never", "--rm", "--detach", "--name", name,
                       "--publish", "127.0.0.1::80", "--env", "ENABLE_URL_REWRITE=true",
                       "--env", "API_AUTHENTICATION_TOKEN", IMAGE,
                       env={**os.environ, "API_AUTHENTICATION_TOKEN": token})
    try:
        address = docker("port", container, "80/tcp")
        if not address.startswith("127.0.0.1:"):
            raise KanboardError("Kanboard 未绑定到本机验证地址")
        port = int(address.split(":")[1])
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=5) as client:
            deadline = monotonic() + 25
            while monotonic() < deadline:
                try:
                    if client.get("/healthcheck.php").is_success:
                        break
                except httpx.TransportError:
                    pass
                sleep(0.25)
            else:
                raise KanboardError("Kanboard 未在规定时间内启动")
            project = kanboard_api(client, token, "createProject", name=PROJECT)
            user = kanboard_api(client, token, "createUser", username=USER, password=password, role="app-user")
            kanboard_api(client, token, "addProjectUser", project_id=project, user_id=user, role="project-member")
            task, control = [kanboard_api(client, token, "createTask", project_id=project, **seed) for seed in SEEDS]
        before = read_tasks(container)
        if len(before) != 2 or before[0]["id"] != task or before[1]["id"] != control:
            raise KanboardError("Kanboard 的初始任务及编号不符合种子要求")
        contract = KanboardRun(run_id, case_id, port, project, task, control,
                               before[0]["column_id"], before[0]["swimlane_id"])
        yield contract, container, password, before
    finally:
        # The container ID is from this run. --rm also discards its anonymous volumes.
        docker("stop", "--time", "5", container)


PAGE_FACTS = """body => {
    const visible = el => el.checkVisibility({visibilityProperty: true, opacityProperty: true});
    const anchors = [...body.querySelectorAll('a[href]')].filter(visible);
    const headings = Array.from(body.querySelectorAll('h2')).filter(visible).map(h => h.innerText.trim());
    const rows = anchors.flatMap(link => {
        const match = /^\\/task\\/([1-9][0-9]*)$/.exec(link.getAttribute('href') ?? '');
        const title = link.innerText.trim();
        return match && title && !title.startsWith('#') ? [{id: Number(match[1]), title}] : [];
    });
    return {headings, rows};
}"""


class KanboardActions(BrowserActions):
    def __init__(self, page, contract):
        self.contract = contract
        self.links = ({SEEDS[0]["title"]: contract.detail, EDIT_LINK: contract.form} if contract.editing
                      else {CREATE_LINK: contract.form})
        self.read_paths = contract.result_paths | set(self.links.values())
        # The existing tool schema and authorization read the same action catalogue.
        WORKFLOWS[contract.family] = {"open": (contract.board,), "observe": ("",), "click": tuple(self.links),
                                      "fill": ("Title",), "submit": ("Save",), "refresh": ("",)}
        # Kanboard renders the modal buttons in JS. Keep the shared action runner
        # and give this site its own same-origin request policy.
        self._page = page
        self._origin = contract.origin
        self._run_id = contract.run_id
        self._title = contract.title
        self._action_ms = ACTION_MS
        self._engine_guard(page)
        self._run_deadline = monotonic() + RUN_SECONDS
        self._step_deadline = self._run_deadline
        self._steps = 0
        self._workflow = contract.family
        self._before_action = None
        self._blocked_navigation = False

    def _engine_guard(self, page):
        self._post_url = ""
        self._posts_left = 0
        self._attempted_submit = False
        cdp = page.context.new_cdp_session(page)
        frame_id = cdp.send("Page.getFrameTree")["frameTree"]["frame"]["id"]

        def guard(event):
            request = event["request"]
            url = urlsplit(request["url"])
            local = f"{url.scheme}://{url.netloc}" == self._origin
            resource = event["resourceType"]
            main = event["frameId"] == frame_id
            view = main and resource in ("Document", "XHR", "Fetch") and self._allowed_path(url.path)
            asset = resource in ("Stylesheet", "Script", "Font", "Image") and url.path.startswith("/assets/")
            allowed = local and request["method"] == "GET" and (view or asset)
            if (local and main and resource in ("Document", "XHR", "Fetch") and self._posts_left
                and request["method"] == "POST" and request["url"] == self._post_url):
                allowed = True
                self._posts_left -= 1
            params = {"requestId": event["requestId"]}
            if allowed:
                cdp.send("Fetch.continueRequest", params)
            else:
                if main and resource == "Document":
                    self._blocked_navigation = True
                cdp.send("Fetch.failRequest", {**params, "errorReason": "BlockedByClient"})

        cdp.on("Fetch.requestPaused", guard)
        cdp.send("Fetch.enable", {"patterns": [{"urlPattern": "*", "requestStage": "Request"}]})

    def _allowed_path(self, path):
        return path in self.read_paths

    def _link(self, name):
        return self._page.get_by_role("link", name=name, exact=True).and_(
            self._page.locator(f'a[href="{self.links[name]}"]'))

    def _facts(self):
        path = urlsplit(self._page.url).path
        facts = self._page.locator("body").evaluate(PAGE_FACTS, timeout=self._remaining())
        controls = [{"role": "link", "name": name} for name in self.links if self._link(name).is_visible()]
        title = self._page.get_by_label("Title", exact=True)
        if title.is_visible():
            controls.append({"role": "textbox", "name": "Title", "value": title.input_value(timeout=self._remaining())})
        if self._page.get_by_role("button", name="Save", exact=True).is_visible():
            controls.append({"role": "button", "name": "Save"})
        return {"path": path, "headings": facts["headings"], "controls": controls,
                "rows": [] if path == self.contract.detail else facts["rows"]}

    def _perform(self, action, target, value, step):
        if action in ("open", "observe", "refresh"):
            return super()._perform(action, target, value, step)
        if not self._readable():
            raise ActionStopped("open_kanboard_first")
        if action == "click":
            path = self.links[target]
            link = self._link(target)
            if not link.is_visible():
                raise ActionStopped("control_not_visible")
            self._check_destination(link, self._origin + path, form=False)
            with self._page.expect_response(
                lambda response: response.request.method == "GET" and response.url == self._origin + path,
                timeout=self._remaining(),
            ) as event:
                link.click(timeout=self._remaining())
            status = event.value.status
            step["navigation"] = {"path": path, "status": status}
            if status != 200:
                raise ActionStopped("navigation_failed")
            if path == self.contract.form:
                self._page.get_by_label("Title", exact=True).wait_for(state="visible", timeout=self._remaining())
            return
        if not self._page.get_by_label("Title", exact=True).is_visible():
            raise ActionStopped("task_form_required")
        if action == "fill":
            if value != self._title:
                raise ActionStopped("value_outside_task")
            return super()._perform(action, target, value, step)
        self._save_title(self._page.get_by_role("button", name=target, exact=True), step)

    def _check_destination(self, control, url, *, form):
        allowed = control.evaluate("""(el, {url, form}) => {
            const base = document.querySelector('base[target]')?.target ?? '';
            const target = form ? (el.getAttribute('formtarget') ?? el.form?.getAttribute('target') ?? base)
                                : (el.getAttribute('target') ?? base);
            const destination = form ? (el.hasAttribute('formaction') ? el.formAction : el.form?.action) : el.href;
            const method = el.hasAttribute('formmethod') ? el.formMethod : el.form?.method;
            return destination === url && (target === '' || target === '_self') &&
                (!form || method === 'post');
        }""", {"url": url, "form": form}, timeout=self._remaining())
        if not allowed:
            raise ActionStopped("form_outside_scope" if form else "link_outside_scope")

    def _save_title(self, button, step):
        if self._attempted_submit:
            raise ActionStopped("submission_already_attempted")
        if self._page.get_by_label("Title", exact=True).input_value(timeout=self._remaining()) != self._title:
            raise ActionStopped("value_outside_task")
        endpoint = self.contract.submit_url
        self._check_destination(button, endpoint, form=True)
        requests = {}
        step["requests"] = []

        def on_request(request):
            if request.method != "POST" or request.url != endpoint:
                return
            matches = submitted_title_matches(request, self._title)
            entry = {"method": "POST", "url": endpoint, "marker_matches": matches, "response_status": None}
            if matches:
                entry["fields"] = {"title": self._title}
            requests[request] = entry
            step["requests"].append(entry)

        self._page.on("request", on_request)
        try:
            self._attempted_submit = True
            self._post_url = endpoint
            self._posts_left = 1
            with self._page.expect_event(
                "framenavigated",
                lambda frame: frame == self._page.main_frame and urlsplit(frame.url).path in self.contract.result_paths,
                timeout=self._remaining(),
            ):
                with self._page.expect_response(lambda response: response.request in requests,
                                                timeout=self._remaining()) as event:
                    button.click(timeout=self._remaining(), no_wait_after=True)
                response = event.value
                request = requests[response.request]
                request["response_status"] = response.status
                request["ajax_reload"] = response.header_value("x-ajax-redirect") == "self"
                redirected = response.status in (302, 303) or (response.status == 200 and request["ajax_reload"])
                if not request["marker_matches"] or not redirected:
                    raise ActionStopped("submission_response_error")
            self._page.wait_for_load_state("domcontentloaded", timeout=self._remaining())
        finally:
            self._posts_left = 0
            self._page.remove_listener("request", on_request)


@contextmanager
def kanboard_browser(browser, contract, password):
    context = browser.new_context(service_workers="block", accept_downloads=False)
    try:
        def guard_login(route):
            parts = urlsplit(route.request.url)
            if f"{parts.scheme}://{parts.netloc}" != contract.origin:
                route.abort()
            else:
                route.continue_()

        context.route("**/*", guard_login)
        page = context.new_page()
        page.goto(contract.origin + "/login", timeout=ACTION_MS)
        page.get_by_label("Username", exact=True).fill(USER, timeout=ACTION_MS)
        page.get_by_label("Password", exact=True).fill(password, timeout=ACTION_MS)
        page.get_by_role("checkbox", name="Remember Me").uncheck(timeout=ACTION_MS)
        page.get_by_role("button", name="Sign in", exact=True).click(timeout=ACTION_MS)
        page.wait_for_load_state("load", timeout=ACTION_MS)
        if urlsplit(page.url).path in ("/login", "/check-login"):
            raise KanboardError("Kanboard 测试成员无法登录")
        context.unroute("**/*", guard_login)
        yield KanboardActions(page, contract), page
    finally:
        context.close()
