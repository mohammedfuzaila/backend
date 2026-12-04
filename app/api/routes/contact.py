"""Contact form submission (honeypot + 5/hour rate limit + background email) and admin message management."""

import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import require_authenticated_admin
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import AdminUser, ContactMessage
from app.schemas.contact import ContactCreateRequest, ContactPatchRequest, serialize_contact
from app.services.email import send_contact_email

router = APIRouter(prefix="/api", tags=["contact"])


@router.get("/contact/")
def list_messages(
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(ContactMessage).order_by(ContactMessage.created_at.desc())).all()
    return [serialize_contact(row) for row in rows]


@router.post("/contact/", status_code=status.HTTP_201_CREATED)
@limiter.limit("5/hour")
async def create_contact_message(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    try:
        raw_data = json.loads(raw_body) if raw_body else {}
    except json.JSONDecodeError:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Invalid JSON payload."},
        )

    if not isinstance(raw_data, dict):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Expected a JSON object."},
        )

    # Honeypot spam trap: bots filling hidden "website" field get silent 201 without DB/email.
    if raw_data.get("website"):
        return JSONResponse(status_code=status.HTTP_201_CREATED, content={"status": "received"})

    try:
        payload = ContactCreateRequest.model_validate(raw_data)
    except ValidationError as exc:
        errors = {
            ".".join(str(p) for p in err["loc"]) or "detail": [err["msg"]]
            for err in exc.errors()
        }
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=errors)

    try:
        msg = ContactMessage(
            name=payload.name,
            email=str(payload.email),
            subject=payload.subject,
            message=payload.message,
        )
        db.add(msg)
        db.commit()
        db.refresh(msg)
    except SQLAlchemyError:
        db.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": "Database not ready. Please try again later."},
        )

    background_tasks.add_task(send_contact_email, msg.name, msg.email, msg.subject, msg.message)
    return serialize_contact(msg)


@router.get("/contact/{item_id}/")
def get_message(
    item_id: int,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    msg = db.get(ContactMessage, item_id)
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    return serialize_contact(msg)


@router.put("/contact/{item_id}/")
def replace_message(
    item_id: int,
    payload: ContactCreateRequest,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    msg = db.get(ContactMessage, item_id)
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    msg.name = payload.name
    msg.email = str(payload.email)
    msg.subject = payload.subject
    msg.message = payload.message
    db.commit()
    db.refresh(msg)
    return serialize_contact(msg)


@router.patch("/contact/{item_id}/")
def update_message(
    item_id: int,
    payload: ContactPatchRequest,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    msg = db.get(ContactMessage, item_id)
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(msg, field, str(value) if field == "email" and value is not None else value)
    db.commit()
    db.refresh(msg)
    return serialize_contact(msg)


@router.delete("/contact/{item_id}/", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(
    item_id: int,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
) -> Response:
    msg = db.get(ContactMessage, item_id)
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    db.delete(msg)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/admin/messages/{pk}/read/")
def mark_message_read(
    pk: int,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    try:
        msg = db.get(ContactMessage, pk)
        if not msg:
            return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"error": "Not found"})
        msg.is_read = True
        db.commit()
        return {"status": "marked as read"}
    except SQLAlchemyError as exc:
        db.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": str(exc)},
        )


class BulkMessageIdsRequest(BaseModel):
    ids: list[int]


@router.post("/admin/messages/mark-all-read/")
def mark_all_messages_read(
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    result = db.execute(
        update(ContactMessage)
        .where(ContactMessage.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
    return {"updated_count": int(result.rowcount or 0)}


@router.post("/admin/messages/bulk-delete/")
def bulk_delete_messages(
    payload: BulkMessageIdsRequest,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    clean_ids = [int(i) for i in payload.ids if isinstance(i, int)]
    if not clean_ids:
        return {"deleted_count": 0}
    result = db.execute(delete(ContactMessage).where(ContactMessage.id.in_(clean_ids)))
    db.commit()
    return {"deleted_count": int(result.rowcount or 0)}
