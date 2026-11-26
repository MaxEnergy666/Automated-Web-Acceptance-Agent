"""The DEV-01 fixed script uses only the same public actions as a future agent."""

from collections.abc import Iterator

from .browser import BrowserActions


def creation_title(run_id: str) -> str:
    return f"验收样例-{run_id}"


def create_form_actions(title: str) -> list[tuple]:
    return [
        ("open", "/"), ("observe",), ("click", "创建事项"), ("observe",),
        ("fill", "标题", title), ("select", "项目", "Alpha"), ("select", "状态", "待办"),
        ("select", "优先级", "高"), ("observe",),
    ]


def create_item_steps(actions: BrowserActions, title: str, *, submit: bool = True) -> Iterator[dict]:
    instructions = create_form_actions(title)
    if submit:
        instructions.extend([("submit", "创建"), ("observe",)])
    else:
        instructions.append(("open", "/"))
    instructions.append(("refresh",))

    for instruction in instructions:
        step = actions.act(*instruction)
        yield step
        if step["status"] != "ok":
            return
