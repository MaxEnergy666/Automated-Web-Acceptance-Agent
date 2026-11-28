from enum import StrEnum


class Fault(StrEnum):
    NORMAL = "normal"
    CREATE_NOT_SAVED = "BUG-01"
    DOUBLE_CREATE = "BUG-02"
    EDIT_NOT_SAVED = "BUG-03"
    EDIT_WRONG_ITEM = "BUG-04"
    IGNORE_STATUS = "BUG-05"
    REPEAT_PAGE_ITEM = "BUG-06"
    CLEAR_RETAINS_PROJECT = "P6-01"
    PREVIOUS_DROPS_FILTERS = "P6-02"
    TRUNCATE_TITLE = "P6-03"
    TITLE_WILDCARD = "P6-04"
    PROJECT_IGNORES_TITLE = "P6-05"
    EMPTY_WRONG_TOTAL = "P6-06"
    CREATE_WRONG_PRIORITY = "P6-07"
    REUSE_SAME_TITLE = "P6-08"
    PRIORITY_RESETS_STATUS = "P6-09"


def validate_conditions(fault: Fault, observe_pair: bool) -> None:
    if observe_pair and fault not in (Fault.NORMAL, Fault.DOUBLE_CREATE):
        raise ValueError("Paired submits are supported only for the duplicate-submission case")
    if fault == Fault.DOUBLE_CREATE and not observe_pair:
        raise ValueError("Duplicate-submission fault requires paired observation")
