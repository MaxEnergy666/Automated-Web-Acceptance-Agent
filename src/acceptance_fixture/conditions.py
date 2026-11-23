from enum import StrEnum


class Fault(StrEnum):
    NORMAL = "normal"
    CREATE_NOT_SAVED = "BUG-01"
    DOUBLE_CREATE = "BUG-02"
    EDIT_NOT_SAVED = "BUG-03"
    EDIT_WRONG_ITEM = "BUG-04"
    IGNORE_STATUS = "BUG-05"
    REPEAT_PAGE_ITEM = "BUG-06"


def validate_conditions(fault: Fault, observe_pair: bool) -> None:
    if observe_pair and fault not in (Fault.NORMAL, Fault.DOUBLE_CREATE):
        raise ValueError("Paired submits are supported only for the duplicate-submission case")
    if fault == Fault.DOUBLE_CREATE and not observe_pair:
        raise ValueError("Duplicate-submission fault requires paired observation")
