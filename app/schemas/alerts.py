from datetime import date

from pydantic import BaseModel

from .requisitions import MoneyStr


class AlertItemResponse(BaseModel):
    requisition_id: int
    title: str
    vendor_name: str
    department: str
    owner_email: str
    needed_by: date
    days_overdue: int
    total: MoneyStr
    assigned: bool
    dismissible: bool


class AlertListResponse(BaseModel):
    items: list[AlertItemResponse]
    count: int


class AlertCountResponse(BaseModel):
    count: int


class AlertDismissResponse(BaseModel):
    requisition_id: int
    dismissed: bool
