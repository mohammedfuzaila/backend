"""Schemas for analytics tracking (/api/visit/, /api/track/) and admin dashboard stats."""

from pydantic import BaseModel, Field


class VisitCreateRequest(BaseModel):
    path: str = "/"
    referrer: str = ""


class TrackEventRequest(BaseModel):
    event_type: str = ""
    label: str = ""
    target_id: int | str | None = None


class TopProjectItem(BaseModel):
    label: str
    clicks: int


class DeviceBreakdown(BaseModel):
    desktop: int
    mobile: int


class MonthlyChartPoint(BaseModel):
    month: str
    views: int


class DashboardStatsResponse(BaseModel):
    total_projects: int
    total_skills: int
    total_messages: int
    unread_messages: int
    total_blogs: int
    published_blogs: int
    total_testimonials: int
    total_certificates: int
    total_visits: int
    resume_downloads: int
    project_clicks: int
    media_files_count: int
    media_storage_mb: float
    top_projects: list[TopProjectItem] = Field(default_factory=list)
    device_breakdown: DeviceBreakdown
    chartData: list[MonthlyChartPoint] = Field(default_factory=list)
