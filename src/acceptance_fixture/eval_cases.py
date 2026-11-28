"""P6 case families. The runner's labels and expected observations stay on the maintenance side."""

from dataclasses import dataclass

CASE_VERSION = "p6-1"
VALIDATION_SEED = "SEED-VAL-P6"
FINAL_SEED = "SEED-FIN-P6"
SEEDS = {
    VALIDATION_SEED: (
        (201, "巡检笔记", "Alpha", "待办", "高"), (202, "保养清单", "Beta", "待办", "低"),
        (203, "归档签收", "Beta", "进行中", "高"), (204, "巡线纪要", "Alpha", "已完成", "高"),
        (205, "夜间值班", "Beta", "已完成", "低"), (206, "设备回访", "Alpha", "待办", "低"),
    ),
    FINAL_SEED: (
        (301, "晨检 20%_进度", "Alpha", "进行中", "高"), (302, "晨检 20A进度", "Alpha", "待办", "高"),
        (303, "晨检 20%_回执", "Beta", "进行中", "低"), (304, "晨检 20%B情况", "Beta", "已完成", "高"),
        (305, "交接单", "Beta", "已完成", "高"), (306, "续签单", "Alpha", "待办", "低"),
        (307, "仓库盘点", "Beta", "待办", "高"),
    ),
}
LABELS = {"title": "标题", "project": "项目", "status": "状态", "priority": "优先级"}
OPEN_LIST = ("open", "/")
FILTER = ("filter", "筛选")
NEXT = ("click", "下一页")
PREVIOUS = ("click", "上一页")
CLEAR = ("click", "清空筛选")


@dataclass(frozen=True)
class View:
    action: tuple[str, str]
    filters: dict[str, str]
    ids: tuple[int, ...]
    total: int
    page: int = 1


@dataclass(frozen=True)
class Profile:
    name: str
    workflow: str
    dataset: str
    task: str
    question: str = ""
    views: tuple[View, ...] = ()
    fixed_title: str = ""
    fields: tuple[str, str, str] = ("Alpha", "待办", "高")
    edit_id: int | None = None

    @property
    def search_term(self):
        return self.views[0].filters.get("title") if self.views else None


VALIDATION = (
    Profile("清空筛选", "eval-list", VALIDATION_SEED,
            "在列表选择 Beta 项目并提交筛选。随后使用「清空筛选」查看恢复后的列表，最后交验。",
            views=(View(FILTER, {"project": "Beta"}, (202, 203), 3), View(CLEAR, {}, (201, 202), 6))),
    Profile("返回上一页", "eval-list", VALIDATION_SEED,
            "在列表选择 Beta 项目并提交筛选。点击下一页，再点击上一页，观察每步结果后交验。",
            views=(View(FILTER, {"project": "Beta"}, (202, 203), 3),
                   View(NEXT, {"project": "Beta"}, (205,), 3, 2),
                   View(PREVIOUS, {"project": "Beta"}, (202, 203), 3))),
    Profile("标题长度边界", "create", VALIDATION_SEED,
            "新建标题为“{title}”的事项，项目 Alpha、状态待办、优先级高。使用 /items/new，只提交一次。刷新结果列表后交验。",
            fixed_title="巡查交班" * 30),
)

FINAL = (
    Profile("按字面查找符号", "eval-list", FINAL_SEED,
            "在列表的「标题」搜索框填写 %_，按字面查找同时包含这段字符的标题。点击筛选，查看第一页后交验。",
            "标题里有百分号和下划线时，查询会按原字符处理吗？",
            views=(View(FILTER, {"title": "%_"}, (301, 303), 2),)),
    Profile("关键词与项目交集", "eval-list", FINAL_SEED,
            "在事项列表用标题词「晨检」和 Beta 项目做联合筛选。查看第一页及总数后交验。",
            "标题查询与项目筛选可以组合吗？",
            views=(View(FILTER, {"title": "晨检", "project": "Beta"}, (303, 304), 2),)),
    Profile("无匹配时的列表和总数", "eval-list", FINAL_SEED,
            "在事项列表用标题词「续签单」和 Beta 项目联合筛选，查看第一页及总数后交验。",
            "筛选没有匹配时，列表和总数去哪里看？",
            views=(View(FILTER, {"title": "续签单", "project": "Beta"}, (), 0),)),
    Profile("保存非默认项目和优先级", "create", FINAL_SEED,
            "从 /items/new 新建标题为“{title}”的事项，项目 Beta、状态待办、优先级低。只提交一次，刷新结果列表后交验。",
            "新建表单如何选择项目与优先级？", fixed_title="机房温控交接", fields=("Beta", "待办", "低")),
    Profile("另建一条同标题事项", "create", FINAL_SEED,
            "从 /items/new 另建标题为“{title}”的事项，项目 Alpha、状态待办、优先级高。保留已有事项，只提交一次，刷新结果列表后交验。",
            "新建一条同标题事项后怎样查看保存结果？", fixed_title="交接单"),
    Profile("只修改优先级", "eval-edit", FINAL_SEED,
            "从列表打开 T301（“{title}”）的修改表单，把优先级改为低。保留其余字段和事项，提交一次，刷新结果列表后交验。",
            "修改时怎样核对事项编号和刷新后的结果？", fixed_title="晨检 20%_进度",
            fields=("Alpha", "进行中", "低"), edit_id=301),
)

# The same workflow, seed and public wording are used in each normal/fault pair.
CASES = {
    f"{prefix}-{index:02d}": profile
    for prefix, profiles in (("VAL", VALIDATION), ("FIN", FINAL))
    for index, profile in enumerate((p for p in profiles for _ in range(2)), 1)
}
FAULTS = dict(zip(
    (case for case in CASES if int(case.split("-")[1]) % 2 == 0),
    ("P6-01", "P6-02", "P6-03", "P6-04", "P6-05", "P6-06", "P6-07", "P6-08", "P6-09"),
    strict=True,
))


def script_actions(contract):
    profile = contract.evaluation
    if profile.views:
        yield OPEN_LIST
        for key, value in profile.views[0].filters.items():
            yield ("fill" if key == "title" else "select", LABELS[key], value)
        yield from (view.action for view in profile.views)
    elif profile.edit_id is not None:
        yield OPEN_LIST
        yield ("click", f"修改 T{profile.edit_id} {contract.title}")
        yield ("select", "优先级", profile.fields[2])
        yield ("submit", "保存修改")
        yield ("refresh",)
    else:
        yield ("open", "/items/new")
        yield ("fill", "标题", contract.title)
        for key, value, default in zip(("project", "status", "priority"), profile.fields,
                                       ("Alpha", "待办", "高"), strict=True):
            if value != default:
                yield ("select", LABELS[key], value)
        yield ("submit", "创建")
        yield ("refresh",)
