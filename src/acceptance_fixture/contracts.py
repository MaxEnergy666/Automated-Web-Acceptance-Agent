"""Frozen maintenance-side contracts transcribed from spec sections 3.3 and 3.4."""

from dataclasses import asdict, dataclass
from uuid import UUID

FAMILIES = {"DEV-01": "create", "DEV-02": "edit", "DEV-03": "filter",
            "DEV-04": "paired-fixture", "DEV-05": "edit", "DEV-06": "filter"}
FIELDS = ("title", "project", "status", "priority")
SEED = (
    (101, "撰写说明", "Alpha", "待办", "高"), (102, "核对截图", "Alpha", "已完成", "高"),
    (103, "整理资料", "Beta", "待办", "高"), (104, "修订报告", "Alpha", "待办", "低"),
    (105, "检查表单", "Alpha", "待办", "高"), (106, "补充用例", "Alpha", "进行中", "高"),
    (107, "梳理流程", "Alpha", "待办", "高"), (108, "保存录屏", "Alpha", "待办", "高"),
)
FILTERS = {"project": "Alpha", "status": "待办", "priority": "高"}
FILTER_PAGES = [[101, 105], [107, 108]]
CHECKER_VERSION = "p2.5-1"
SITE_VERSION = "fixture-p2.3"


def seed_rows():
    return [dict(zip(("item_no", *FIELDS), values, strict=True)) for values in SEED]


@dataclass(frozen=True)
class Contract:
    case_id: str
    run_id: str
    port: int
    case_version: str = "dev-1"
    dataset: str = "SEED-DEV-01"
    site: str = SITE_VERSION

    def __post_init__(self):
        if (self.case_id not in FAMILIES or str(UUID(self.run_id)) != self.run_id
            or type(self.port) is not int or not 1 <= self.port <= 65535
            or (self.case_version, self.dataset, self.site) != ("dev-1", "SEED-DEV-01", SITE_VERSION)):
            raise ValueError("Unknown or invalid frozen contract")

    @property
    def origin(self):
        return "http://127.0.0.1" + (f":{self.port}" if self.port != 80 else "")

    @property
    def family(self):
        return FAMILIES[self.case_id]

    @property
    def title(self):
        return f"验收样例-{self.run_id}"

    def manifest(self):
        return asdict(self)
