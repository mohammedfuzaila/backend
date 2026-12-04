"""Collection CRUD endpoints matching Django DRF DefaultRouter paths and visibility rules."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.cache import clear_portfolio_cache
from app.core.dependencies import get_current_user_optional, require_authenticated_admin
from app.db.session import get_db
from app.models import (
    AdminUser,
    BlogPost,
    Certificate,
    Experience,
    Project,
    Service,
    Skill,
    SocialLink,
    Testimonial,
)
from app.schemas.portfolio import (
    serialize_blog,
    serialize_certificate,
    serialize_experience,
    serialize_project,
    serialize_service,
    serialize_skill,
    serialize_social_link,
    serialize_testimonial,
)
from app.services.uploads import (
    IMAGE_EXTS,
    parse_flexible_payload,
    validate_and_save_upload,
)
from app.storage.postgres import PostgresMediaStorage

EXPERIENCE_TYPES = {"work", "education"}


class RenameCategoryRequest(BaseModel):
    old_category: str = Field(..., min_length=1, max_length=100)
    new_category: str = Field(..., min_length=1, max_length=100)


@dataclass(slots=True)
class ResourceSpec:
    prefix: str
    model: type[Any]
    serializer: Callable[..., dict[str, Any]]
    serializer_needs_base_url: bool
    editable_fields: set[str]
    required_fields: set[str]
    order_by: tuple[Any, ...]
    visibility_field: str = "is_active"
    filter_fields: tuple[str, ...] = ()
    choice_validators: dict[str, set[str]] = field(default_factory=dict)
    max_lengths: dict[str, int] = field(default_factory=dict)
    supports_category_rename: bool = False
    file_specs: dict[str, tuple[str, set[str], int, str]] = field(default_factory=dict)


SPECS: dict[str, ResourceSpec] = {
    "skills": ResourceSpec(
        prefix="skills",
        model=Skill,
        serializer=serialize_skill,
        serializer_needs_base_url=False,
        editable_fields={"name", "category", "icon", "level", "color", "order", "is_active"},
        required_fields={"name", "category"},
        order_by=(Skill.order.asc(), Skill.name.asc()),
        filter_fields=("category", "is_active"),
        max_lengths={"category": 50},
        supports_category_rename=True,
    ),
    "projects": ResourceSpec(
        prefix="projects",
        model=Project,
        serializer=serialize_project,
        serializer_needs_base_url=True,
        editable_fields={
            "title",
            "role_label",
            "description",
            "long_description",
            "highlights",
            "live_url",
            "play_store_url",
            "github_url",
            "tech_tags",
            "category",
            "is_featured",
            "order",
            "is_active",
        },
        required_fields={"title", "description"},
        order_by=(Project.is_featured.desc(), Project.order.asc(), Project.created_at.desc()),
        filter_fields=("category", "is_featured", "is_active"),
        max_lengths={"category": 50},
        supports_category_rename=True,
        file_specs={"image": ("projects", IMAGE_EXTS, 5, "Project image")},
    ),
    "experience": ResourceSpec(
        prefix="experience",
        model=Experience,
        serializer=serialize_experience,
        serializer_needs_base_url=False,
        editable_fields={
            "type",
            "role",
            "company",
            "duration",
            "location",
            "description",
            "achievements",
            "order",
            "is_active",
        },
        required_fields={"role", "company", "duration", "description"},
        order_by=(Experience.order.asc(),),
        filter_fields=("type", "is_active"),
        choice_validators={"type": EXPERIENCE_TYPES},
    ),
    "certificates": ResourceSpec(
        prefix="certificates",
        model=Certificate,
        serializer=serialize_certificate,
        serializer_needs_base_url=True,
        editable_fields={"title", "issuer", "date", "verify_url", "order", "is_active"},
        required_fields={"title", "issuer", "date"},
        order_by=(Certificate.order.asc(), Certificate.date.desc()),
        file_specs={"image": ("certificates", IMAGE_EXTS, 5, "Certificate image")},
    ),
    "testimonials": ResourceSpec(
        prefix="testimonials",
        model=Testimonial,
        serializer=serialize_testimonial,
        serializer_needs_base_url=True,
        editable_fields={"name", "role", "company", "message", "rating", "order", "is_active"},
        required_fields={"name", "role", "message"},
        order_by=(Testimonial.order.asc(),),
        file_specs={"avatar": ("testimonials", IMAGE_EXTS, 5, "Avatar image")},
    ),
    "blogs": ResourceSpec(
        prefix="blogs",
        model=BlogPost,
        serializer=serialize_blog,
        serializer_needs_base_url=True,
        editable_fields={
            "title",
            "slug",
            "excerpt",
            "content",
            "tags",
            "category",
            "read_time",
            "is_published",
        },
        required_fields={"title", "slug", "content"},
        order_by=(BlogPost.created_at.desc(),),
        visibility_field="is_published",
        filter_fields=("is_published", "category"),
        max_lengths={"category": 100},
        supports_category_rename=True,
        file_specs={"cover_image": ("blogs", IMAGE_EXTS, 5, "Cover image")},
    ),
    "social-links": ResourceSpec(
        prefix="social-links",
        model=SocialLink,
        serializer=serialize_social_link,
        serializer_needs_base_url=False,
        editable_fields={"platform", "url", "icon", "order", "is_active"},
        required_fields={"platform", "url"},
        order_by=(SocialLink.order.asc(),),
    ),
    "services": ResourceSpec(
        prefix="services",
        model=Service,
        serializer=serialize_service,
        serializer_needs_base_url=False,
        editable_fields={"title", "description", "icon", "features", "order", "is_active"},
        required_fields={"title", "description"},
        order_by=(Service.order.asc(),),
    ),
}


def _serialize_item(spec: ResourceSpec, obj: Any, request: Request) -> dict[str, Any]:
    if spec.serializer_needs_base_url:
        base_url = str(request.base_url).rstrip("/")
        return spec.serializer(obj, base_url)
    return spec.serializer(obj)


def _is_staff_user(user: AdminUser | None) -> bool:
    return bool(user and user.is_active and user.is_staff)


def _parse_bool_query(raw: str) -> bool | None:
    low = raw.strip().lower()
    if low in {"true", "1", "yes"}:
        return True
    if low in {"false", "0", "no"}:
        return False
    return None


def _validate_data(spec: ResourceSpec, data: dict[str, Any], require_all: bool) -> None:
    errors: dict[str, list[str]] = {}
    if require_all:
        for req_field in spec.required_fields:
            val = data.get(req_field)
            if val is None or (isinstance(val, str) and not val.strip()):
                errors[req_field] = ["This field is required."]

    for field_name, allowed_choices in spec.choice_validators.items():
        if field_name in data and data[field_name] is not None:
            if data[field_name] not in allowed_choices:
                errors[field_name] = [f'"{data[field_name]}" is not a valid choice.']

    if "category" in data and data["category"] is not None:
        cleaned_cat = str(data["category"]).strip()
        if not cleaned_cat:
            errors["category"] = ["Category cannot be empty."]
        else:
            max_cat_len = spec.max_lengths.get("category", 50)
            if len(cleaned_cat) > max_cat_len:
                errors["category"] = [f"Category must be {max_cat_len} characters or fewer."]
            else:
                data["category"] = cleaned_cat

    if errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=errors)


async def _write_resource(
    *,
    spec: ResourceSpec,
    request: Request,
    db: Session,
    instance: Any | None,
    partial: bool,
) -> dict[str, Any]:
    data, uploads = await parse_flexible_payload(request, file_fields=set(spec.file_specs.keys()))
    _validate_data(spec, data, require_all=not partial)

    storage = PostgresMediaStorage(db)
    if instance is None:
        instance = spec.model()
        db.add(instance)
    elif not partial:
        # On PUT, reset omitted optional columns to model defaults?
        # SQLAlchemy defaults populate omitted columns on insert, while PUT replaces supplied ones cleanly.
        pass

    for field_name, value in data.items():
        if field_name in spec.file_specs and value is None:
            old_name = getattr(instance, field_name, None)
            if old_name:
                storage.delete(old_name)
            setattr(instance, field_name, None)
        elif field_name in spec.editable_fields:
            setattr(instance, field_name, value)

    for field_name, upload in uploads.items():
        prefix, exts, max_mb, label = spec.file_specs[field_name]
        old_name = getattr(instance, field_name, None)
        stored_name = await validate_and_save_upload(
            field_name=field_name,
            upload=upload,
            prefix=prefix,
            allowed_exts=exts,
            max_mb=max_mb,
            label=label,
            storage=storage,
            previous_name=old_name,
        )
        setattr(instance, field_name, stored_name)

    try:
        db.commit()
        db.refresh(instance)
    except IntegrityError as exc:
        db.rollback()
        if spec.prefix == "blogs":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"slug": ["Blog post with this slug already exists."]},
            ) from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    clear_portfolio_cache()
    return _serialize_item(spec, instance, request)


def build_resource_router(spec: ResourceSpec) -> APIRouter:
    r = APIRouter(prefix=f"/api/{spec.prefix}", tags=[spec.prefix])

    @r.get("/")
    def list_items(
        request: Request,
        db: Session = Depends(get_db),
        current_user: AdminUser | None = Depends(get_current_user_optional),
    ):
        try:
            stmt = select(spec.model)
            vis_col = getattr(spec.model, spec.visibility_field)
            if not _is_staff_user(current_user):
                stmt = stmt.where(vis_col.is_(True))

            for f_name in spec.filter_fields:
                q_val = request.query_params.get(f_name)
                if q_val in (None, ""):
                    continue
                col = getattr(spec.model, f_name)
                if f_name in {"is_active", "is_featured", "is_published"}:
                    parsed_bool = _parse_bool_query(q_val)
                    if parsed_bool is not None:
                        stmt = stmt.where(col.is_(parsed_bool))
                else:
                    stmt = stmt.where(col == q_val)

            stmt = stmt.order_by(*spec.order_by)
            rows = db.scalars(stmt).all()
            return [_serialize_item(spec, row, request) for row in rows]
        except SQLAlchemyError:
            return []

    @r.post("/", status_code=status.HTTP_201_CREATED)
    async def create_item(
        request: Request,
        _admin: AdminUser = Depends(require_authenticated_admin),
        db: Session = Depends(get_db),
    ):
        return await _write_resource(
            spec=spec, request=request, db=db, instance=None, partial=False
        )

    if spec.supports_category_rename:

        @r.post("/rename-category/")
        def rename_category(
            payload: RenameCategoryRequest,
            _admin: AdminUser = Depends(require_authenticated_admin),
            db: Session = Depends(get_db),
        ):
            old_cat = payload.old_category.strip()
            new_cat = payload.new_category.strip()
            max_cat_len = spec.max_lengths.get("category", 50)
            if not old_cat or not new_cat:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"category": ["Both existing and new category names are required."]},
                )
            if len(new_cat) > max_cat_len:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"category": [f"Category must be {max_cat_len} characters or fewer."]},
                )

            result = db.execute(
                update(spec.model)
                .where(spec.model.category == old_cat)
                .values(category=new_cat)
            )
            db.commit()
            clear_portfolio_cache()
            return {
                "old_category": old_cat,
                "new_category": new_cat,
                "updated_count": int(result.rowcount or 0),
            }

    @r.get("/{item_id}/")
    def get_item(
        item_id: int,
        request: Request,
        db: Session = Depends(get_db),
        current_user: AdminUser | None = Depends(get_current_user_optional),
    ):
        item = db.get(spec.model, item_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
        if not _is_staff_user(current_user) and not getattr(item, spec.visibility_field):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
        return _serialize_item(spec, item, request)

    @r.put("/{item_id}/")
    async def replace_item(
        item_id: int,
        request: Request,
        _admin: AdminUser = Depends(require_authenticated_admin),
        db: Session = Depends(get_db),
    ):
        item = db.get(spec.model, item_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
        return await _write_resource(
            spec=spec, request=request, db=db, instance=item, partial=False
        )

    @r.patch("/{item_id}/")
    async def patch_item(
        item_id: int,
        request: Request,
        _admin: AdminUser = Depends(require_authenticated_admin),
        db: Session = Depends(get_db),
    ):
        item = db.get(spec.model, item_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
        return await _write_resource(
            spec=spec, request=request, db=db, instance=item, partial=True
        )

    @r.delete("/{item_id}/", status_code=status.HTTP_204_NO_CONTENT)
    def delete_item(
        item_id: int,
        _admin: AdminUser = Depends(require_authenticated_admin),
        db: Session = Depends(get_db),
    ) -> Response:
        item = db.get(spec.model, item_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")

        storage = PostgresMediaStorage(db)
        for file_field in spec.file_specs:
            media_name = getattr(item, file_field, None)
            if media_name:
                storage.delete(media_name)

        db.delete(item)
        db.commit()
        clear_portfolio_cache()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return r


router = APIRouter()
for _spec in SPECS.values():
    router.include_router(build_resource_router(_spec))
