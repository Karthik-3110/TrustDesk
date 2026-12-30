"""Allowlisted exchange responses keep storage keys, scan contents and internal notes private."""

from datetime import datetime

from pydantic import BaseModel


class RequirementView(BaseModel):
    suggested_type: bool = False
    expected_type: str | None = None
    name: str
    description: str
    required: bool
    instructions: str
    formats: list[str]
    mb: int
    files: int


class RequestView(BaseModel):
    id: int
    code: str
    organization: str
    org: str
    verification: str
    logo: str | None
    status: str
    created: datetime
    updated: datetime
    title: str
    description: str
    instructions: str
    contact: str
    department: str
    category: str
    visibility: str
    start: datetime | None
    deadline: datetime | None
    capacity: int | None
    resubmit: bool
    attempts: int | None
    withdrawal: bool
    requirements: list[RequirementView]


class Listing(RequestView):
    count: int
    application: int | None
    progress: str | None


class RequestPage(BaseModel):
    total: int
    size: int
    items: list[Listing]


class FileView(BaseModel):
    refresh_type: bool = False
    validation: dict | None = None
    id: int
    requirement: int
    slot: int
    version: int
    filename: str
    size: int
    type: str
    security: str
    decision: str
    feedback: str
    current: bool
    locked: bool
    created: datetime


class ApplicantEvent(BaseModel):
    id: int
    reviewer: str | None
    confirmed_type: str | None
    action: str
    feedback: str
    status: str
    at: datetime
    file: int | None


class Summary(BaseModel):
    id: int
    code: str
    request: str
    organization: str
    name: str
    email: str
    user: str
    reviewer: str | None
    status: str
    revision: int
    version: int
    submitted: datetime | None
    updated: datetime
    due: datetime | None


class Row(Summary):
    security: list[str]


class SubmissionPage(BaseModel):
    total: int
    size: int
    items: list[Row]


class ApplicantDetail(Summary):
    eligibility: dict | None = None
    spec: RequestView
    phone: str
    message: str
    files: list[FileView]
    history: list[ApplicantEvent]


class ReviewerEvent(ApplicantEvent):
    actor: str
    notes: str


class ReviewedFile(FileView):
    report: dict | None = None
    risk: str | None
    model: str | None


class ReviewerDetail(ApplicantDetail):
    review: dict
    files: list[ReviewedFile]
    history: list[ReviewerEvent]
    reviewers: list[dict[str, str]] | None = None
