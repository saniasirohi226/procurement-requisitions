from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

# Always serialize money as a fixed 2-decimal string (never float)
MoneyStr = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v).quantize(Decimal('0.01'))}", return_type=str),
]


def _validate_non_blank(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank")
    return cleaned


def _validate_money(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("unit_price must be a finite number")
    if value < 0:
        raise ValueError("unit_price must be >= 0")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("unit_price cannot have more than 2 decimal places")
    return value.quantize(Decimal("0.01"))


class LineItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    ordered_qty: int = Field(gt=0)
    unit_price: Decimal

    @field_validator("description")
    @classmethod
    def check_description(cls, v: str) -> str:
        return _validate_non_blank(v, "description")

    @field_validator("unit_price")
    @classmethod
    def check_unit_price(cls, v: Decimal) -> Decimal:
        return _validate_money(v)


class LineItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = None
    ordered_qty: int | None = Field(default=None, gt=0)
    unit_price: Decimal | None = None

    @model_validator(mode="after")
    def check_non_empty(self) -> "LineItemUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self

    @field_validator("description")
    @classmethod
    def check_description(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("description must not be null")
        return _validate_non_blank(v, "description")

    @field_validator("ordered_qty")
    @classmethod
    def check_ordered_qty(cls, v: int | None) -> int | None:
        if v is None:
            raise ValueError("ordered_qty must not be null")
        return v

    @field_validator("unit_price")
    @classmethod
    def check_unit_price(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            raise ValueError("unit_price must not be null")
        return _validate_money(v)


class LineItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    requisition_id: int
    description: str
    ordered_qty: int
    unit_price: MoneyStr
    received_qty: int


class RequisitionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    vendor_name: str
    department: str
    needed_by: date

    @field_validator("title")
    @classmethod
    def check_title(cls, v: str) -> str:
        return _validate_non_blank(v, "title")

    @field_validator("vendor_name")
    @classmethod
    def check_vendor_name(cls, v: str) -> str:
        return _validate_non_blank(v, "vendor_name")

    @field_validator("department")
    @classmethod
    def check_department(cls, v: str) -> str:
        return _validate_non_blank(v, "department")


class RequisitionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    vendor_name: str | None = None
    department: str | None = None
    needed_by: date | None = None

    @model_validator(mode="after")
    def check_non_empty(self) -> "RequisitionUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self

    @field_validator("title")
    @classmethod
    def check_title(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("title must not be null")
        return _validate_non_blank(v, "title")

    @field_validator("vendor_name")
    @classmethod
    def check_vendor_name(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("vendor_name must not be null")
        return _validate_non_blank(v, "vendor_name")

    @field_validator("department")
    @classmethod
    def check_department(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("department must not be null")
        return _validate_non_blank(v, "department")

    @field_validator("needed_by")
    @classmethod
    def check_needed_by(cls, v: date | None) -> date | None:
        if v is None:
            raise ValueError("needed_by must not be null")
        return v


class RequisitionSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    owner_email: str
    title: str
    vendor_name: str
    department: str
    needed_by: date
    status: str
    archived_at: datetime | None
    received_at: datetime | None
    version: int
    total: MoneyStr
    is_overdue: bool
    created_at: datetime
    updated_at: datetime


class AssignedApproverResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str


class RequisitionDetailResponse(RequisitionSummaryResponse):
    line_items: list[LineItemResponse]
    assigned_approvers: list[AssignedApproverResponse] = []


class RequisitionListResponse(BaseModel):
    items: list[RequisitionSummaryResponse]
    total: int
    page: int
    page_size: int


class RejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: str) -> str:
        return _validate_non_blank(v, "reason")


class ReceiptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(ge=1)

    @field_validator("quantity", mode="before")
    @classmethod
    def reject_boolean(cls, v):
        if isinstance(v, bool):
            raise ValueError("quantity must be an integer")
        return v


class NeededByExtendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    needed_by: date


BulkApproveOutcome = Literal[
    "approved",
    "exceeds_limit",
    "not_eligible",
    "invalid_state",
    "not_found",
    "error",
]


class BulkApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[StrictInt] = Field(min_length=1, max_length=50)


class BulkApproveItemResult(BaseModel):
    id: int
    title: str | None = None
    outcome: BulkApproveOutcome
    message: str


class BulkApproveSummary(BaseModel):
    requested: int
    approved: int
    refused: int


class BulkApproveResponse(BaseModel):
    results: list[BulkApproveItemResult]
    summary: BulkApproveSummary


class CommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: StrictStr

    @field_validator("body")
    @classmethod
    def validate_body(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("Comment body must not be blank")
        if len(trimmed) > 2000:
            raise ValueError("Comment body must be at most 2000 characters")
        return trimmed


class RequisitionTimelineEntryResponse(BaseModel):
    id: int
    requisition_id: int
    actor_id: int
    actor_email: str
    actor_role: str
    event_type: str
    entity_type: str
    old_status: str | None
    new_status: str | None
    reason: str | None
    changes: dict[str, Any] | None
    created_at: datetime


class RequisitionTimelineResponse(BaseModel):
    items: list[RequisitionTimelineEntryResponse]
