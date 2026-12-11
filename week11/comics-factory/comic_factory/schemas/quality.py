"""Comic QA Editor output: an actionable report, never a silent restart."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from .common import Contract, IdStr, utcnow

CheckStatus = Literal["pass", "warn", "fail", "skipped"]


class QualityCheck(Contract):
    name: str = Field(min_length=1, max_length=80)
    status: CheckStatus
    detail: str = ""
    affected_ids: list[str] = Field(default_factory=list)


class ReworkItem(Contract):
    """The smallest correction that resolves one finding."""

    id: IdStr
    kind: Literal[
        "panel_image",
        "lettering",
        "layout",
        "script",
        "reference",
        "none",
    ]
    target_id: str = ""
    reason: str = Field(min_length=1)
    minimal_action: str = Field(min_length=1)


class LetteringIssue(Contract):
    code: str = Field(min_length=1, max_length=40)
    panel_id: IdStr
    line_id: str = ""


class PageLettering(Contract):
    page_id: IdStr
    page_number: int = Field(ge=1)
    bubble_count: int = Field(default=0, ge=0)
    smallest_font: int = Field(default=0, ge=0)
    issues: list[LetteringIssue] = Field(default_factory=list)


class LetteringReport(Contract):
    """What the deterministic renderer actually placed, per page."""

    id: IdStr
    pages: list[PageLettering] = Field(default_factory=list)

    @property
    def overflow_issues(self) -> list[LetteringIssue]:
        return [
            issue
            for page in self.pages
            for issue in page.issues
            if issue.code == "text_overflow"
        ]


class QualityReport(Contract):
    id: IdStr
    overall: Literal["pass", "revise"] = "pass"
    checks: list[QualityCheck] = Field(default_factory=list)
    rework: list[ReworkItem] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utcnow)

    @property
    def failed(self) -> list[QualityCheck]:
        return [check for check in self.checks if check.status == "fail"]
