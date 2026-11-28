from pathlib import Path
from secrets import compare_digest

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import CandySignup

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def _public_base(request: Request) -> str:
    if settings.public_base_url:
        return settings.public_base_url.rstrip("/")
    return str(request.base_url).rstrip("/")


def _candy_signup_url(request: Request) -> str:
    return f"{_public_base(request)}/candy"


def _event_context(request: Request) -> dict:
    return {
        "app_name": settings.app_name,
        "event_title": settings.event_title,
        "event_date_label": settings.event_date_label,
        "event_time_label": settings.event_time_label,
        "event_address": settings.event_address,
        "event_tagline": settings.event_tagline,
        "candy_url": _candy_signup_url(request),
        "is_admin": bool(request.session.get("admin")),
    }


def _require_admin(request: Request) -> bool:
    return bool(request.session.get("admin"))


def _list_contributions(db: Session) -> list[CandySignup]:
    return list(
        db.scalars(select(CandySignup).order_by(CandySignup.created_at.asc())).all()
    )


def _candy_page_context(
    request: Request,
    db: Session,
    *,
    error: str | None = None,
    name: str = "",
    candy: str = "",
) -> dict:
    return {
        **_event_context(request),
        "title": "Candy Sign-Up",
        "error": error,
        "name": name,
        "candy": candy,
        "contributions": _list_contributions(db),
    }


@router.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "home.html",
        {
            **_event_context(request),
            "title": settings.event_title,
        },
    )


@router.get("/candy", response_class=HTMLResponse)
def candy_form(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "candy.html",
        _candy_page_context(request, db),
    )


@router.post("/candy", response_class=HTMLResponse)
def candy_submit(
    request: Request,
    name: str = Form(...),
    candy: str = Form(...),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    cleaned_name = " ".join(name.split()).strip()
    cleaned_candy = " ".join(candy.split()).strip()
    error = None

    if not cleaned_name:
        error = "Please add your name so we know who is bringing the sweets."
    elif len(cleaned_name) > 120:
        error = "That name is a bit long — try a shorter one."
    elif not cleaned_candy:
        error = "Tell us what candy you are bringing."
    elif len(cleaned_candy) > 500:
        error = "That candy description is a bit long — keep it under 500 characters."

    if error:
        return templates.TemplateResponse(
            request,
            "candy.html",
            _candy_page_context(
                request,
                db,
                error=error,
                name=cleaned_name,
                candy=cleaned_candy,
            ),
            status_code=400,
        )

    signup = CandySignup(name=cleaned_name, candy=cleaned_candy)
    db.add(signup)
    db.commit()
    return RedirectResponse(url="/candy/thanks", status_code=303)


@router.get("/candy/thanks", response_class=HTMLResponse)
def candy_thanks(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "thanks.html",
        {
            **_event_context(request),
            "title": "You're on the candy list",
        },
    )


@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    if not _require_admin(request):
        return templates.TemplateResponse(
            request,
            "admin_login.html",
            {
                **_event_context(request),
                "title": "Host sign-in",
                "error": None,
            },
        )

    signups = list(
        db.scalars(select(CandySignup).order_by(CandySignup.created_at.desc())).all()
    )
    grouped: dict[str, dict] = {}
    for signup in signups:
        key = signup.candy.strip().lower()
        row = grouped.setdefault(
            key,
            {"candy": signup.candy.strip(), "count": 0, "people": []},
        )
        row["count"] += 1
        row["people"].append(signup.name)
    summary = sorted(grouped.values(), key=lambda row: (-row["count"], row["candy"].lower()))

    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            **_event_context(request),
            "title": "Candy responses",
            "signups": signups,
            "summary": summary,
            "total": len(signups),
        },
    )


@router.post("/admin/login", response_model=None)
async def admin_login(
    request: Request,
    password: str = Form(...),
):
    if compare_digest(password, settings.admin_password):
        request.session["admin"] = True
        return RedirectResponse(url="/admin", status_code=303)

    return templates.TemplateResponse(
        request,
        "admin_login.html",
        {
            **_event_context(request),
            "title": "Host sign-in",
            "error": "That password did not match. Try again.",
        },
        status_code=401,
    )


@router.post("/admin/logout")
def admin_logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)


@router.post("/admin/candy/{signup_id}/delete")
def admin_delete_candy(
    signup_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin", status_code=303)

    signup = db.get(CandySignup, signup_id)
    if signup is not None:
        db.delete(signup)
        db.commit()
    return RedirectResponse(url="/admin", status_code=303)
