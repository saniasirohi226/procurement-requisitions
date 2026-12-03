from datetime import date

from pydantic import BaseModel

from .requisitions import MoneyStr


class DashboardHeadlineResponse(BaseModel):
    awaiting_approval: int
    open_commitments_value: MoneyStr
    overdue: int
    received_this_week: int


class DashboardStatusCountResponse(BaseModel):
    status: str
    count: int


class DashboardDepartmentCountResponse(BaseModel):
    department: str
    count: int


class DashboardWeeklyReceivedResponse(BaseModel):
    week_start: date
    count: int


class DashboardResponse(BaseModel):
    as_of: date
    headline: DashboardHeadlineResponse
    by_status: list[DashboardStatusCountResponse]
    by_department: list[DashboardDepartmentCountResponse]
    received_per_week: list[DashboardWeeklyReceivedResponse]
