"""Bounded browser actions for the registered local fixture. No database access."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from time import monotonic
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Browser, Error, Page, Request, Response, TimeoutError

if TYPE_CHECKING:
    from .control import Session


READ_PATHS = ("/", "/items/new")
CHOICES = {"项目": ("Alpha", "Beta"), "状态": ("待办", "进行中", "已完成"), "优先级": ("高", "低")}
TARGETS = {
    "open": READ_PATHS, "observe": ("",), "click": ("创建事项",),
    "fill": ("标题",), "select": tuple(CHOICES), "submit": ("创建",), "refresh": ("",),
}
EDIT_PATH = re.compile(r"/items/([1-9][0-9]{0,8})/edit")
EDIT_LINK = re.compile(r"修改 T([1-9][0-9]{0,8}) (.{1,120})")
WORKFLOWS = {
    "create": TARGETS,
    "edit": {"open": ("/",), "observe": ("",), "click": ("下一页", "上一页"),
             "select": ("状态",), "submit": ("保存修改",), "refresh": ("",)},
    "filter": {"open": ("/",), "observe": ("",), "click": ("下一页", "上一页"),
               "select": tuple(CHOICES), "filter": ("筛选",), "refresh": ("",)},
    "paired-fixture": {**TARGETS, "pair": ("创建",), "filter": ("筛选",)},
}
EDIT_WORKFLOWS = ("edit", "eval-edit")
WORKFLOWS["eval-edit"] = {**WORKFLOWS["edit"], "select": ("优先级",)}
WORKFLOWS["eval-list"] = {**WORKFLOWS["filter"], "click": ("下一页", "上一页", "清空筛选"), "fill": ("标题",)}
PUBLIC_FIELDS = ("title", "project", "status", "priority")
MAX_ACTIONS = 20
RUN_SECONDS = 120
ACTION_MS = 10_000
RETRYABLE_READS = ("open", "observe", "refresh")
READ_FAILURES = ("action_timeout", "browser_error", "navigation_response_missing")


def allowed_target(workflow, action, target):
    targets = WORKFLOWS[workflow]
    return isinstance(action, str) and action in targets and isinstance(target, str) and (
        target in targets[action] or
        (workflow in EDIT_WORKFLOWS and action == "click" and EDIT_LINK.fullmatch(target) is not None)
    )


def valid_value(action, target, value):
    if not isinstance(value, str):
        return False
    if action == "fill":
        return bool(value.strip()) and len(value) <= 120
    if action == "select":
        return value in CHOICES[target]
    return not value

# Read only rendered business information. In particular, never serialize form HTML,
# hidden inputs, links' URLs, headers, cookies or the raw body of a request.
PAGE_FACTS = """main => {
    const visible = el => el.checkVisibility({visibilityProperty: true, opacityProperty: true});
    const text = el => el && visible(el) ? el.innerText.trim() : null;
    const controls = Array.from(main.querySelectorAll(
        'a[href], button, input[name=title]:is(:not([type]),[type=text],[type=search]), ' +
        'select[name=project], select[name=status], select[name=priority]'
    )).filter(visible).map(el => {
        const name = el.getAttribute('aria-label') || el.labels?.[0]?.innerText || el.innerText;
        if (el.matches('select')) return {role: 'combobox', name, value: el.value,
            choices: Array.from(el.options, o => o.text)};
        if (el.matches('input')) return {role: el.type === 'search' ? 'searchbox' : 'textbox',
            name, value: el.value};
        return {role: el.matches('a') ? 'link' : 'button', name};
    });
    const rows = Array.from(main.querySelectorAll('tbody tr')).filter(visible).map(row => ({
        id: text(row.querySelector('th[scope=row]')),
        ...Object.fromEntries(['title','project','status','priority'].map(
            field => [field, text(row.querySelector('[data-field="' + field + '"]'))]))
    }));
    return {heading: text(main.querySelector('h1')), controls, rows,
        notice: text(main.querySelector('[role=status]')), alert: text(main.querySelector('[role=alert]')),
        count: text(main.querySelector('#result-count')), page: text(main.querySelector('#page-indicator'))};
}"""


class ActionStopped(Exception):
    """A safe reason to include in the action record."""


class BrowserActions:
    def __init__(self, page: Page, origin: str, run_id: str, title: str, action_ms: int, workflow: str,
                 edit_item: int | None = None, before_action=None):
        self._page = page
        self._origin = origin
        self._run_id = run_id
        self._title = title
        self._action_ms = action_ms
        self._run_deadline = monotonic() + RUN_SECONDS
        self._step_deadline = self._run_deadline
        self._attempted_submit = False
        self._workflow = workflow
        self._edit_item = edit_item
        self._before_action = before_action
        self._post_url = ""
        self._posts_left = 0
        self._pair_active = False
        self._steps = 0
        self._blocked_navigation = False

        # Chromium pauses each hop, including 307/308 redirects which can replay a POST.
        # The fixed actions use this one tab; page scripts and service workers are disabled.
        cdp = page.context.new_cdp_session(page)
        main_frame = cdp.send("Page.getFrameTree")["frameTree"]["frame"]["id"]

        def guard(event):
            req = event["request"]
            address = urlsplit(req["url"])
            local = f"{address.scheme}://{address.netloc}" == origin
            document = event["resourceType"] == "Document" and event["frameId"] == main_frame
            pair_fetch = (self._pair_active and event["frameId"] == main_frame
                          and event["resourceType"] in ("XHR", "Fetch"))
            allowed = local and req["method"] == "GET" and (
                (document and self._allowed_path(address.path)) or (pair_fetch and address.path == "/")
            )
            if (document or pair_fetch) and self._posts_left and req["method"] == "POST" and req["url"] == self._post_url:
                allowed = True
                self._posts_left -= 1
            params = {"requestId": event["requestId"]}
            if allowed:
                cdp.send("Fetch.continueRequest", params)
            else:
                if document:
                    self._blocked_navigation = True
                cdp.send("Fetch.failRequest", {**params, "errorReason": "BlockedByClient"})

        cdp.on("Fetch.requestPaused", guard)
        cdp.send("Fetch.enable", {"patterns": [{"urlPattern": "*", "requestStage": "Request"}]})

    def _remaining(self) -> int:
        ms = int((self._step_deadline - monotonic()) * 1000)
        if ms < 1:
            raise TimeoutError("Action deadline reached")
        return ms

    def _facts(self):
        facts = self._page.get_by_role("main").evaluate(PAGE_FACTS, timeout=self._remaining())
        return {"path": urlsplit(self._page.url).path, **facts}

    def _get_page(self, step, *, refresh=False):
        if refresh:
            if not self._readable():
                raise ActionStopped("refresh_requires_read_page")
            response = self._page.reload(wait_until="domcontentloaded", timeout=self._remaining())
        else:
            response = self._page.goto(self._origin + step["target"], wait_until="domcontentloaded",
                                       timeout=self._remaining())
        if response is None:
            raise ActionStopped("navigation_response_missing")
        step["http_status"] = response.status
        if not response.ok or not self._readable():
            raise ActionStopped("navigation_failed")
        if refresh:
            step["page"] = self._facts()

    def _readable(self):
        parts = urlsplit(self._page.url)
        return f"{parts.scheme}://{parts.netloc}" == self._origin and self._allowed_path(parts.path)

    def _allowed_path(self, path):
        if path in READ_PATHS:
            return True
        edit = EDIT_PATH.fullmatch(path)
        return bool(self._workflow in EDIT_WORKFLOWS and edit
                    and (self._edit_item is None or int(edit[1]) == self._edit_item))

    def _submit(self, button, step, *, paired=False):
        current = urlsplit(self._page.url).path
        editing = self._workflow in EDIT_WORKFLOWS
        if editing and not EDIT_PATH.fullmatch(current):
            raise ActionStopped("edit_form_required")
        endpoint = self._origin + (current if editing else "/items")
        allowed = button.evaluate("""(button, url) => {
            const form = button.form;
            if (!form) return false;
            const target = button.getAttribute('formtarget') ?? form.getAttribute('target')
                ?? document.querySelector('base[target]')?.target ?? '';
            const action = button.hasAttribute('formaction') ? button.formAction : form.action;
            const method = button.hasAttribute('formmethod') ? button.formMethod : form.method;
            return action === url && method === 'post' && (target === '' || target === '_self');
        }""", endpoint, timeout=self._remaining())
        if not allowed:
            raise ActionStopped("form_outside_scope")
        # Match responses to the actual Request object observed during this step.
        # Keep the observed request even if its response never arrives.
        requests = {}
        step["requests"] = []
        step["click_completed"] = False

        def on_request(req: Request):
            if req.method != "POST" or req.url != endpoint:
                return
            fields = parse_qs(req.post_data or "", keep_blank_values=True)
            matches = fields.get("title") == [self._title]
            item = {"method": req.method, "url": req.url, "marker_matches": matches,
                    "response_status": None}
            if matches:
                item["fields"] = {key: fields[key][0] for key in PUBLIC_FIELDS
                                  if len(fields.get(key, [])) == 1}
            if paired or (self._before_action is not None and not editing):
                from .observations import form_reference

                form_id = fields.get("submission_id", [""])[0].partition(".")[0]
                if re.fullmatch("[0-9a-f]{32}", form_id):
                    item["form_ref"] = form_reference(form_id)
            requests[req] = item
            step["requests"].append(item)

        def on_response(res: Response):
            if res.request in requests:
                requests[res.request]["response_status"] = res.status

        self._page.on("request", on_request)
        self._page.on("response", on_response)
        try:
            self._attempted_submit = True
            self._post_url = endpoint
            self._posts_left = 2 if paired else 1
            if paired:
                from .paired_fixture import submit_fixture_pair

                self._pair_active = True
                replies = submit_fixture_pair(self._page.locator("#item-form"), self._origin,
                                              timeout=self._remaining())
                step["completed_responses"] = replies
                if len(replies) != 2 or len(requests) != 2:
                    raise ActionStopped("pair_evidence_missing")
                return
            with self._page.expect_response(
                lambda res: requests.get(res.request, {}).get("marker_matches", False),
                timeout=self._remaining(),
            ) as event:
                button.click(timeout=self._remaining(), no_wait_after=True)
                step["click_completed"] = True
            response = event.value
            if response.status >= 400:
                raise ActionStopped("submission_response_error")
            if 300 <= response.status < 400:
                self._page.wait_for_url(
                    lambda url: url.partition("?")[0] == self._origin + "/",
                    wait_until="domcontentloaded", timeout=self._remaining(),
                )
        finally:
            self._posts_left = 0
            self._pair_active = False
            self._page.remove_listener("request", on_request)
            self._page.remove_listener("response", on_response)

    def _list_navigation(self, control, step):
        allowed = control.evaluate("""(el, origin) => {
            const link = el.tagName === 'A';
            if (!link && (!el.form || el.form.method !== 'get' || el.hasAttribute('formaction')
                || el.hasAttribute('formmethod'))) return false;
            const target = (link ? el.getAttribute('target') :
                el.getAttribute('formtarget') ?? el.form.getAttribute('target'))
                ?? document.querySelector('base[target]')?.target ?? '';
            const url = new URL(link ? el.href : el.form.action);
            return url.origin === origin && url.pathname === '/' && (target === '' || target === '_self');
        }""", self._origin, timeout=self._remaining())
        if not allowed:
            raise ActionStopped("navigation_outside_scope")
        with self._page.expect_response(
            lambda r: r.request.is_navigation_request() and r.request.frame == self._page.main_frame
            and r.request.method == "GET" and r.url.partition("?")[0] == self._origin + "/",
            timeout=self._remaining(),
        ) as event:
            control.click(timeout=self._remaining())
        response = event.value
        fields = parse_qs(urlsplit(response.url).query, keep_blank_values=True)
        step["query"] = {"method": "GET", "url": self._origin + "/", "response_status": response.status,
                         "fields": {k: fields[k][0] for k in (*PUBLIC_FIELDS, "page")
                                    if len(fields.get(k, [])) == 1}}
        if not response.ok:
            raise ActionStopped("navigation_failed")
        step["page"] = self._facts()

    def _perform(self, action, target, value, step):
        if action == "open" or action == "refresh":
            self._get_page(step, refresh=action == "refresh")
            return
        if action in ("submit", "pair") and self._attempted_submit:
            raise ActionStopped("submission_already_attempted")
        if not self._readable():
            raise ActionStopped("open_fixture_first")
        if action == "observe":
            step["page"] = self._facts()
            return
        role = {"click": "link", "submit": "button", "pair": "button", "filter": "button",
                "fill": "textbox", "select": "combobox"}[action]
        if (action == "fill" and self._workflow in ("paired-fixture", "eval-list")
            and urlsplit(self._page.url).path == "/"):
            role = "searchbox"
        control = self._page.get_by_role(role, name=target, exact=True)
        try:
            control.wait_for(state="visible", timeout=self._remaining())
        except TimeoutError:
            raise ActionStopped("control_not_visible") from None
        if action == "filter" or target in ("上一页", "下一页", "清空筛选"):
            self._list_navigation(control, step)
        elif action == "click":
            edit = EDIT_LINK.fullmatch(target)
            path = f"/items/{edit[1]}/edit" if edit else "/items/new"
            allowed = control.evaluate("""(link, url) => {
                const target = link.getAttribute('target') ?? document.querySelector('base[target]')?.target ?? '';
                return link.href === url && (target === '' || target === '_self');
            }""", self._origin + path, timeout=self._remaining())
            if not allowed:
                raise ActionStopped("link_outside_scope")
            control.click(timeout=self._remaining())
            if edit:
                self._title = edit[2]
        elif action == "fill":
            control.fill(value, timeout=self._remaining())
            step["value"] = control.input_value(timeout=self._remaining())
        elif action == "select":
            control.select_option(label=value, timeout=self._remaining())
            step["value"] = control.input_value(timeout=self._remaining())
        else:
            self._submit(control, step, paired=action == "pair")

    def act(self, action: str, target: str = "", value: str = "", *, capture=False, deadline=None) -> dict:
        """Execute one allowlisted action and return its credential-free observations."""
        started_at = datetime.now(UTC)
        start = monotonic()
        self._steps += 1
        self._step_deadline = min(self._run_deadline, start + self._action_ms / 1000,
                                  deadline if deadline is not None else self._run_deadline)
        targets = WORKFLOWS[self._workflow]
        known = isinstance(action, str) and action in targets
        valid_target = allowed_target(self._workflow, action, target)
        step = {"run_id": self._run_id, "step_id": self._steps,
                "action": action if known else None, "target": target if valid_target else None,
                "status": "ok"}
        self._blocked_navigation = False
        try:
            if self._steps > MAX_ACTIONS or self._step_deadline - start < 0.001:
                raise ActionStopped("budget_exhausted")
            if not valid_target:
                raise ActionStopped("action_or_target_not_allowed")
            if not valid_value(action, target, value):
                raise ActionStopped("invalid_value")
            if self._readable():
                step["page_path"] = urlsplit(self._page.url).path
            if self._before_action is not None:
                self._before_action(step)
            self._perform(action, target, value, step)
            if capture and "page" not in step and self._readable():
                step["page"] = self._facts()
            if self._blocked_navigation:
                raise ActionStopped("navigation_outside_scope")
        except (ActionStopped, Error) as exc:
            if self._blocked_navigation:
                reason = "navigation_outside_scope"
            elif isinstance(exc, ActionStopped):
                reason = str(exc)
            elif isinstance(exc, TimeoutError):
                reason = "action_timeout"
                if "requests" in step:
                    matched = [r for r in step["requests"] if r["marker_matches"]]
                    if not matched:
                        reason = "matching_request_missing"
                    elif all(r["response_status"] is None for r in matched):
                        reason = "matching_response_missing"
            else:
                reason = "browser_error"
            step.update(status="uncertain" if "requests" in step else "failed", reason=reason)
        step["elapsed_ms"] = round((monotonic() - start) * 1000)
        step["started_at"] = started_at.isoformat()
        step["finished_at"] = datetime.now(UTC).isoformat()
        return step


@contextmanager
def browser_session(browser: Browser, port: int, session: Session, title: str, *,
                    action_ms: int = ACTION_MS, workflow: str = "create",
                    edit_item: int | None = None, before_action=None) -> Iterator[BrowserActions]:
    """The controller binds a fresh tab to a synthetic session and a single registered port."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid fixture port")
    if type(action_ms) is not int or not 1 <= action_ms <= ACTION_MS:
        raise ValueError("Invalid action timeout")
    if workflow not in WORKFLOWS:
        raise ValueError("Unknown fixture workflow")
    origin = "http://127.0.0.1" + (f":{port}" if port != 80 else "")
    context = browser.new_context(java_script_enabled=False, service_workers="block",
                                  accept_downloads=False)
    try:
        context.add_cookies([{"name": "fixture_session", "value": session.token,
                              "url": origin + "/", "httpOnly": True, "sameSite": "Strict"}])
        yield BrowserActions(context.new_page(), origin, session.run_id, title, action_ms, workflow,
                             edit_item, before_action)
    finally:
        context.close()
