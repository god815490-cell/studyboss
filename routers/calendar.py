"""Router quản lý lịch học hàng tuần (0 raw SQL)."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from dependencies import get_active_acc_id, get_calendar_service
from schemas.requests import CalendarAddRequest, CalendarEventIdRequest

router = APIRouter(tags=["calendar"])


@router.post("/api/calendar/add")
def api_calendar_add(request: Request, payload: CalendarAddRequest):
    acc_id = get_active_acc_id(request)
    status, data = get_calendar_service().add_event(
        acc_id, payload.day_index, payload.time, payload.title, payload.sub, payload.type
    )
    return JSONResponse(data, status_code=status)


@router.post("/api/calendar/toggle")
def api_calendar_toggle(request: Request, payload: CalendarEventIdRequest):
    acc_id = get_active_acc_id(request)
    status, data = get_calendar_service().toggle_event(acc_id, payload.event_id)
    return JSONResponse(data, status_code=status)


@router.post("/api/calendar/delete")
def api_calendar_delete(request: Request, payload: CalendarEventIdRequest):
    acc_id = get_active_acc_id(request)
    status, data = get_calendar_service().delete_event(acc_id, payload.event_id)
    return JSONResponse(data, status_code=status)
