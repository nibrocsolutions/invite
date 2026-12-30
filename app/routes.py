from pathlib import Path
from secrets import compare_digest

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.events import (
    apply_rsvp,
    clean_text,
    date_label,
    event_is_past,
    event_url,
    find_guest_by_name,
    guest_contact,
    new_token,
    parse_date,
    parse_guest_line,
    parse_time,
    signup_url,
    summarize_guests,
    time_label,
    unique_slug,
    valid_email,
    valid_phone,
    when_label,
)
from app.models import (
    RSVP_CHOICES,
    RSVP_PENDING,
    CandySignup,
    Event,
    Guest,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def _public_base(request: Request) -> str:
    if settings.public_base_url:
        return settings.public_base_url.rstrip("/")
    return str(request.base_url).rstrip("/")


def _require_admin(request: Request) -> bool:
    return bool(request.session.get("admin"))


def _page(request: Request, **extra) -> dict:
    context = {
        "app_name": settings.app_name,
        "is_admin": _require_admin(request),
        "footer_note": "Event invites and RSVPs",
    }
    context.update(extra)
    return context


def _event_page(request: Request, event: Event, **extra) -> dict:
    base = _public_base(request)
    return _page(
        request,
        event=event,
        event_title=event.title,
        event_date_label=date_label(event),
        event_time_label=time_label(event),
        event_when=when_label(event),
        event_address=event.location,
        event_details=event.details,
        event_url=event_url(base, event),
        signup_url=signup_url(base, event) if event.signup_enabled else "",
        footer_note=f"{event.title} · {when_label(event)}",
        **extra,
    )


def _get_event(db: Session, slug: str) -> Event | None:
    return db.scalars(
        select(Event)
        .options(selectinload(Event.guests), selectinload(Event.signups))
        .where(Event.slug == slug)
    ).first()


def _get_event_by_id(db: Session, event_id: int) -> Event | None:
    return db.scalars(
        select(Event)
        .options(selectinload(Event.guests), selectinload(Event.signups))
        .where(Event.id == event_id)
    ).first()


def _get_guest(db: Session, token: str) -> Guest | None:
    return db.scalars(
        select(Guest).options(selectinload(Guest.event)).where(Guest.token == token)
    ).first()


def _legacy_signup_event(db: Session) -> Event | None:
    event = db.scalars(
        select(Event).where(Event.slug == "gingerbread-house-decorating-party")
    ).first()
    if event and event.signup_enabled:
        return event
    return db.scalars(
        select(Event).where(Event.signup_enabled.is_(True)).order_by(Event.event_date.asc())
    ).first()


def _not_found(request: Request, message: str = "That page could not be found.") -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "error.html",
        _page(request, title="Page not found", message=message, status_code=404),
        status_code=404,
    )


def _admin_redirect(request: Request) -> RedirectResponse | None:
    if _require_admin(request):
        return None
    return RedirectResponse(url="/admin", status_code=303)


def _validate_event_form(
    title: str,
    event_date: str,
    event_time: str,
    location: str,
    details: str,
    signup_enabled: bool,
    signup_title: str,
    signup_prompt: str,
    signup_item_label: str,
) -> tuple[dict | None, str | None]:
    cleaned_title = clean_text(title)
    cleaned_location = clean_text(location)
    cleaned_details = clean_text(details)
    cleaned_signup_title = clean_text(signup_title)
    cleaned_signup_prompt = clean_text(signup_prompt)
    cleaned_item_label = clean_text(signup_item_label)
    parsed_date = parse_date(event_date)
    parsed_time = parse_time(event_time)

    if not cleaned_title:
        return None, "Add an event name."
    if len(cleaned_title) > 160:
        return None, "That event name is a bit long."
    if parsed_date is None:
        return None, "Choose a valid date."
    if parsed_time is None:
        return None, "Choose a valid time."
    if len(cleaned_location) > 240:
        return None, "That location is a bit long."
    if len(cleaned_details) > 2000:
        return None, "Keep the event details under 2000 characters."

    if signup_enabled:
        cleaned_signup_title = cleaned_signup_title or "Bring something"
        cleaned_item_label = cleaned_item_label or "What you'll bring"
        cleaned_signup_prompt = cleaned_signup_prompt or (
            "Add your name and what you can bring so the host can plan."
        )
    else:
        cleaned_signup_title = cleaned_signup_title or "Bring something"
        cleaned_item_label = cleaned_item_label or "What you'll bring"

    return {
        "title": cleaned_title,
        "event_date": parsed_date,
        "event_time": parsed_time,
        "location": cleaned_location,
        "details": cleaned_details,
        "signup_enabled": signup_enabled,
        "signup_title": cleaned_signup_title[:160],
        "signup_prompt": cleaned_signup_prompt[:500],
        "signup_item_label": cleaned_item_label[:160],
    }, None


def _guest_form_values(
    name: str,
    phone: str,
    email: str,
) -> tuple[dict | None, str | None]:
    cleaned_name = clean_text(name)
    cleaned_phone = clean_text(phone)
    cleaned_email = clean_text(email).lower()
    if not cleaned_name:
        return None, "Add the guest's name."
    if len(cleaned_name) > 120:
        return None, "That name is a bit long."
    if not valid_phone(cleaned_phone):
        return None, "That phone number does not look right."
    if not valid_email(cleaned_email):
        return None, "That email address does not look right."
    return {
        "name": cleaned_name,
        "phone": cleaned_phone,
        "email": cleaned_email,
    }, None


def _parse_party_size(value: str, status: str) -> int:
    if status not in ("yes", "maybe"):
        return 1
    try:
        size = int(value)
    except (TypeError, ValueError):
        return 1
    return min(max(size, 1), 20)


def _signup_context(
    request: Request,
    event: Event,
    db: Session,
    *,
    error: str | None = None,
    name: str = "",
    candy: str = "",
) -> dict:
    contributions = list(
        db.scalars(
            select(CandySignup)
            .where(CandySignup.event_id == event.id)
            .order_by(CandySignup.created_at.asc())
        ).all()
    )
    return _event_page(
        request,
        event,
        title=event.signup_title or "Bring something",
        error=error,
        name=name,
        candy=candy,
        contributions=contributions,
        form_action=f"/e/{event.slug}/bring",
    )


@router.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    events = list(db.scalars(select(Event).order_by(Event.event_date.asc(), Event.event_time.asc())).all())
    upcoming = [event for event in events if not event_is_past(event)]
    past = [event for event in events if event_is_past(event)]
    return templates.TemplateResponse(
        request,
        "home.html",
        _page(
            request,
            title="Invite",
            upcoming=upcoming,
            past=past,
            date_label=date_label,
            time_label=time_label,
        ),
    )


@router.get("/e/{slug}", response_class=HTMLResponse)
def event_page(request: Request, slug: str, db: Session = Depends(get_db)) -> HTMLResponse:
    event = _get_event(db, slug)
    if event is None:
        return _not_found(request, "That event could not be found.")
    return templates.TemplateResponse(
        request,
        "event.html",
        _event_page(
            request,
            event,
            title=event.title,
            error=None,
            name="",
            rsvp_status="",
            party_size=1,
            note="",
        ),
    )


@router.post("/e/{slug}/rsvp", response_class=HTMLResponse)
def event_rsvp(
    request: Request,
    slug: str,
    name: str = Form(...),
    rsvp_status: str = Form(...),
    party_size: str = Form("1"),
    note: str = Form(""),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    event = _get_event(db, slug)
    if event is None:
        return _not_found(request, "That event could not be found.")

    cleaned_name = clean_text(name)
    cleaned_note = clean_text(note)
    status = rsvp_status if rsvp_status in RSVP_CHOICES else ""
    error = None
    if not cleaned_name:
        error = "Add your name so the host knows who is responding."
    elif len(cleaned_name) > 120:
        error = "That name is a bit long."
    elif not status:
        error = "Choose yes, no, or maybe."
    elif len(cleaned_note) > 500:
        error = "Keep your note under 500 characters."

    matches = find_guest_by_name(list(event.guests), cleaned_name) if cleaned_name else []
    if error is None and len(matches) > 1:
        error = "More than one guest has that name. Please use the personal invite link you were sent."

    if error:
        return templates.TemplateResponse(
            request,
            "event.html",
            _event_page(
                request,
                event,
                title=event.title,
                error=error,
                name=cleaned_name,
                rsvp_status=status,
                party_size=_parse_party_size(party_size, status or "yes"),
                note=cleaned_note,
            ),
            status_code=400,
        )

    if matches:
        guest = matches[0]
    else:
        guest = Guest(event_id=event.id, name=cleaned_name, token=new_token())
        db.add(guest)

    apply_rsvp(
        guest,
        status,
        party_size=_parse_party_size(party_size, status),
        note=cleaned_note,
    )
    db.commit()
    return RedirectResponse(url=f"/i/{guest.token}?saved=1", status_code=303)


@router.get("/i/{token}", response_class=HTMLResponse)
def invite_page(
    request: Request,
    token: str,
    saved: str | None = None,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    guest = _get_guest(db, token)
    if guest is None:
        return _not_found(request, "That invite link could not be found.")
    event = guest.event
    return templates.TemplateResponse(
        request,
        "invite.html",
        _event_page(
            request,
            event,
            title=f"RSVP · {event.title}",
            guest=guest,
            saved=saved == "1",
            error=None,
            rsvp_status=guest.rsvp_status if guest.rsvp_status != RSVP_PENDING else "",
            party_size=guest.party_size,
            note=guest.note,
        ),
    )


@router.post("/i/{token}", response_class=HTMLResponse)
def invite_rsvp(
    request: Request,
    token: str,
    rsvp_status: str = Form(...),
    party_size: str = Form("1"),
    note: str = Form(""),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    guest = _get_guest(db, token)
    if guest is None:
        return _not_found(request, "That invite link could not be found.")
    event = guest.event
    status = rsvp_status if rsvp_status in RSVP_CHOICES else ""
    cleaned_note = clean_text(note)
    error = None
    if not status:
        error = "Choose yes, no, or maybe."
    elif len(cleaned_note) > 500:
        error = "Keep your note under 500 characters."

    if error:
        return templates.TemplateResponse(
            request,
            "invite.html",
            _event_page(
                request,
                event,
                title=f"RSVP · {event.title}",
                guest=guest,
                saved=False,
                error=error,
                rsvp_status=status,
                party_size=_parse_party_size(party_size, status or "yes"),
                note=cleaned_note,
            ),
            status_code=400,
        )

    apply_rsvp(
        guest,
        status,
        party_size=_parse_party_size(party_size, status),
        note=cleaned_note,
    )
    db.commit()
    return RedirectResponse(url=f"/i/{guest.token}?saved=1", status_code=303)


@router.get("/candy", response_class=HTMLResponse)
def legacy_candy(request: Request, db: Session = Depends(get_db)):
    event = _legacy_signup_event(db)
    if event is None:
        return _not_found(request, "There is no bring-something list open right now.")
    return RedirectResponse(url=f"/e/{event.slug}/bring", status_code=303)


@router.post("/candy")
def legacy_candy_submit(
    request: Request,
    name: str = Form(...),
    candy: str = Form(...),
    db: Session = Depends(get_db),
):
    event = _legacy_signup_event(db)
    if event is None:
        return _not_found(request, "There is no bring-something list open right now.")
    return _save_signup(request, event, db, name, candy, legacy=True)


@router.get("/candy/thanks", response_class=HTMLResponse)
def legacy_candy_thanks(request: Request, db: Session = Depends(get_db)):
    event = _legacy_signup_event(db)
    if event is None:
        return _not_found(request)
    return RedirectResponse(url=f"/e/{event.slug}/bring/thanks", status_code=303)


@router.get("/e/{slug}/bring", response_class=HTMLResponse)
def signup_form(request: Request, slug: str, db: Session = Depends(get_db)) -> HTMLResponse:
    event = _get_event(db, slug)
    if event is None or not event.signup_enabled:
        return _not_found(request, "That sign-up list is not open.")
    return templates.TemplateResponse(
        request,
        "candy.html",
        _signup_context(request, event, db),
    )


def _save_signup(
    request: Request,
    event: Event,
    db: Session,
    name: str,
    candy: str,
    *,
    legacy: bool = False,
):
    cleaned_name = clean_text(name)
    cleaned_candy = clean_text(candy)
    error = None
    if not cleaned_name:
        error = "Please add your name so we know who is bringing it."
    elif len(cleaned_name) > 120:
        error = "That name is a bit long — try a shorter one."
    elif not cleaned_candy:
        error = "Tell us what you are bringing."
    elif len(cleaned_candy) > 500:
        error = "That description is a bit long — keep it under 500 characters."

    if error:
        template = "candy.html"
        context = _signup_context(
            request,
            event,
            db,
            error=error,
            name=cleaned_name,
            candy=cleaned_candy,
        )
        if legacy:
            context["form_action"] = "/candy"
        return templates.TemplateResponse(request, template, context, status_code=400)

    db.add(CandySignup(event_id=event.id, name=cleaned_name, candy=cleaned_candy))
    db.commit()
    thanks = "/candy/thanks" if legacy else f"/e/{event.slug}/bring/thanks"
    return RedirectResponse(url=thanks, status_code=303)


@router.post("/e/{slug}/bring", response_class=HTMLResponse)
def signup_submit(
    request: Request,
    slug: str,
    name: str = Form(...),
    candy: str = Form(...),
    db: Session = Depends(get_db),
):
    event = _get_event(db, slug)
    if event is None or not event.signup_enabled:
        return _not_found(request, "That sign-up list is not open.")
    return _save_signup(request, event, db, name, candy)


@router.get("/e/{slug}/bring/thanks", response_class=HTMLResponse)
def signup_thanks(request: Request, slug: str, db: Session = Depends(get_db)) -> HTMLResponse:
    event = _get_event(db, slug)
    if event is None or not event.signup_enabled:
        return _not_found(request, "That sign-up list is not open.")
    return templates.TemplateResponse(
        request,
        "thanks.html",
        _event_page(request, event, title="You're on the list"),
    )


def _admin_login_page(request: Request, error: str | None, status_code: int = 200) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "admin_login.html",
        _page(request, title="Host sign-in", error=error),
        status_code=status_code,
    )


@router.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    if not _require_admin(request):
        return _admin_login_page(request, None)

    events = list(
        db.scalars(
            select(Event)
            .options(selectinload(Event.guests))
            .order_by(Event.event_date.asc(), Event.event_time.asc())
        ).all()
    )
    cards = []
    for event in events:
        cards.append(
            {
                "event": event,
                "when": when_label(event),
                "summary": summarize_guests(list(event.guests)),
                "past": event_is_past(event),
            }
        )
    return templates.TemplateResponse(
        request,
        "admin.html",
        _page(request, title="Host dashboard", cards=cards),
    )


@router.get("/admin/login")
def admin_login_get() -> RedirectResponse:
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/admin/login", response_model=None)
async def admin_login(request: Request, password: str = Form(...)):
    if compare_digest(password, settings.admin_password):
        request.session["admin"] = True
        return RedirectResponse(url="/admin", status_code=303)
    return _admin_login_page(request, "That password did not match. Try again.", 401)


@router.post("/admin/logout")
def admin_logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)


def _event_form_page(
    request: Request,
    *,
    title: str,
    action: str,
    event: Event | None,
    error: str | None,
    values: dict,
    status_code: int = 200,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "event_form.html",
        _page(
            request,
            title=title,
            action=action,
            event=event,
            error=error,
            values=values,
        ),
        status_code=status_code,
    )


def _blank_event_values() -> dict:
    return {
        "title": "",
        "event_date": "",
        "event_time": "",
        "location": "",
        "details": "",
        "signup_enabled": False,
        "signup_title": "Bring something",
        "signup_prompt": "",
        "signup_item_label": "What you'll bring",
    }


def _event_values(event: Event) -> dict:
    return {
        "title": event.title,
        "event_date": event.event_date.isoformat(),
        "event_time": event.event_time.strftime("%H:%M"),
        "location": event.location,
        "details": event.details,
        "signup_enabled": event.signup_enabled,
        "signup_title": event.signup_title,
        "signup_prompt": event.signup_prompt,
        "signup_item_label": event.signup_item_label,
    }


@router.get("/admin/events/new", response_class=HTMLResponse)
def admin_new_event(request: Request) -> HTMLResponse:
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    return _event_form_page(
        request,
        title="New event",
        action="/admin/events/new",
        event=None,
        error=None,
        values=_blank_event_values(),
    )


@router.post("/admin/events/new", response_class=HTMLResponse)
def admin_create_event(
    request: Request,
    title: str = Form(""),
    event_date: str = Form(""),
    event_time: str = Form(""),
    location: str = Form(""),
    details: str = Form(""),
    signup_enabled: str | None = Form(None),
    signup_title: str = Form(""),
    signup_prompt: str = Form(""),
    signup_item_label: str = Form(""),
    db: Session = Depends(get_db),
):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect

    values = {
        "title": title,
        "event_date": event_date,
        "event_time": event_time,
        "location": location,
        "details": details,
        "signup_enabled": signup_enabled == "on",
        "signup_title": signup_title,
        "signup_prompt": signup_prompt,
        "signup_item_label": signup_item_label,
    }
    parsed, error = _validate_event_form(
        title,
        event_date,
        event_time,
        location,
        details,
        signup_enabled == "on",
        signup_title,
        signup_prompt,
        signup_item_label,
    )
    if error or parsed is None:
        return _event_form_page(
            request,
            title="New event",
            action="/admin/events/new",
            event=None,
            error=error,
            values=values,
            status_code=400,
        )

    event = Event(slug=unique_slug(db, parsed["title"]), theme="classic", **parsed)
    db.add(event)
    db.commit()
    db.refresh(event)
    return RedirectResponse(url=f"/admin/events/{event.id}", status_code=303)


@router.get("/admin/events/{event_id}/edit", response_class=HTMLResponse)
def admin_edit_event(request: Request, event_id: int, db: Session = Depends(get_db)):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    event = _get_event_by_id(db, event_id)
    if event is None:
        return _not_found(request, "That event could not be found.")
    return _event_form_page(
        request,
        title="Edit event",
        action=f"/admin/events/{event.id}/edit",
        event=event,
        error=None,
        values=_event_values(event),
    )


@router.post("/admin/events/{event_id}/edit", response_class=HTMLResponse)
def admin_update_event(
    request: Request,
    event_id: int,
    title: str = Form(""),
    event_date: str = Form(""),
    event_time: str = Form(""),
    location: str = Form(""),
    details: str = Form(""),
    signup_enabled: str | None = Form(None),
    signup_title: str = Form(""),
    signup_prompt: str = Form(""),
    signup_item_label: str = Form(""),
    db: Session = Depends(get_db),
):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    event = _get_event_by_id(db, event_id)
    if event is None:
        return _not_found(request, "That event could not be found.")

    values = {
        "title": title,
        "event_date": event_date,
        "event_time": event_time,
        "location": location,
        "details": details,
        "signup_enabled": signup_enabled == "on",
        "signup_title": signup_title,
        "signup_prompt": signup_prompt,
        "signup_item_label": signup_item_label,
    }
    parsed, error = _validate_event_form(
        title,
        event_date,
        event_time,
        location,
        details,
        signup_enabled == "on",
        signup_title,
        signup_prompt,
        signup_item_label,
    )
    if error or parsed is None:
        return _event_form_page(
            request,
            title="Edit event",
            action=f"/admin/events/{event.id}/edit",
            event=event,
            error=error,
            values=values,
            status_code=400,
        )

    for key, value in parsed.items():
        setattr(event, key, value)
    db.commit()
    return RedirectResponse(url=f"/admin/events/{event.id}", status_code=303)


@router.post("/admin/events/{event_id}/delete")
def admin_delete_event(request: Request, event_id: int, db: Session = Depends(get_db)):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    event = db.get(Event, event_id)
    if event is not None:
        db.delete(event)
        db.commit()
    return RedirectResponse(url="/admin", status_code=303)


def _dashboard_context(
    request: Request,
    event: Event,
    db: Session,
    *,
    status_filter: str = "",
    error: str | None = None,
    guest_name: str = "",
    guest_phone: str = "",
    guest_email: str = "",
    bulk_text: str = "",
) -> dict:
    guests = list(
        db.scalars(
            select(Guest).where(Guest.event_id == event.id).order_by(Guest.name.asc())
        ).all()
    )
    base = _public_base(request)
    rows = []
    for guest in guests:
        if status_filter and guest.rsvp_status != status_filter:
            continue
        contact = guest_contact(event, guest, base)
        rows.append({"guest": guest, **contact})

    signups = list(
        db.scalars(
            select(CandySignup)
            .where(CandySignup.event_id == event.id)
            .order_by(CandySignup.created_at.desc())
        ).all()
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
    signup_summary = sorted(
        grouped.values(),
        key=lambda row: (-row["count"], row["candy"].lower()),
    )

    return _event_page(
        request,
        event,
        title=event.title,
        guests=rows,
        summary=summarize_guests(guests),
        status_filter=status_filter,
        error=error,
        guest_name=guest_name,
        guest_phone=guest_phone,
        guest_email=guest_email,
        bulk_text=bulk_text,
        signups=signups,
        signup_summary=signup_summary,
        pending_messages="\n\n".join(
            row["message"] for row in rows if row["guest"].rsvp_status == RSVP_PENDING
        )
        if not status_filter
        else "\n\n".join(
            guest_contact(event, guest, base)["message"]
            for guest in guests
            if guest.rsvp_status == RSVP_PENDING
        ),
    )


@router.get("/admin/events/{event_id}", response_class=HTMLResponse)
def admin_event(
    request: Request,
    event_id: int,
    status: str = "",
    db: Session = Depends(get_db),
):
    if not _require_admin(request):
        return _admin_login_page(request, None)
    event = _get_event_by_id(db, event_id)
    if event is None:
        return _not_found(request, "That event could not be found.")
    status_filter = status if status in (*RSVP_CHOICES, RSVP_PENDING) else ""
    context = _dashboard_context(request, event, db, status_filter=status_filter)
    saved = request.query_params.get("saved") or ""
    context["saved_guest_id"] = int(saved) if saved.isdigit() else None
    context["notice"] = request.query_params.get("notice") or ""
    return templates.TemplateResponse(request, "admin_event.html", context)


@router.post("/admin/events/{event_id}/guests", response_class=HTMLResponse)
def admin_add_guest(
    request: Request,
    event_id: int,
    name: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    db: Session = Depends(get_db),
):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    event = _get_event_by_id(db, event_id)
    if event is None:
        return _not_found(request, "That event could not be found.")

    parsed, error = _guest_form_values(name, phone, email)
    if error or parsed is None:
        return templates.TemplateResponse(
            request,
            "admin_event.html",
            _dashboard_context(
                request,
                event,
                db,
                error=error,
                guest_name=clean_text(name),
                guest_phone=clean_text(phone),
                guest_email=clean_text(email),
            ),
            status_code=400,
        )

    guest = Guest(event_id=event.id, token=new_token(), **parsed)
    db.add(guest)
    db.commit()
    db.refresh(guest)
    return RedirectResponse(
        url=f"/admin/events/{event.id}?saved={guest.id}#guest-{guest.id}",
        status_code=303,
    )


@router.post("/admin/events/{event_id}/guests/bulk", response_class=HTMLResponse)
def admin_add_guests_bulk(
    request: Request,
    event_id: int,
    guest_lines: str = Form(""),
    db: Session = Depends(get_db),
):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    event = _get_event_by_id(db, event_id)
    if event is None:
        return _not_found(request, "That event could not be found.")

    parsed_rows = []
    error = None
    for line in guest_lines.splitlines():
        row = parse_guest_line(line)
        if row is None:
            continue
        values, line_error = _guest_form_values(row["name"], row["phone"], row["email"])
        if line_error or values is None:
            error = f"{row['name']}: {line_error}"
            break
        parsed_rows.append(values)

    if not parsed_rows and error is None:
        error = "Add at least one guest name."
    if len(parsed_rows) > 200:
        error = "Add up to 200 guests at a time."

    if error:
        return templates.TemplateResponse(
            request,
            "admin_event.html",
            _dashboard_context(request, event, db, error=error, bulk_text=guest_lines),
            status_code=400,
        )

    for values in parsed_rows:
        db.add(Guest(event_id=event.id, token=new_token(), **values))
    db.commit()
    count = len(parsed_rows)
    noun = "guest" if count == 1 else "guests"
    return RedirectResponse(
        url=f"/admin/events/{event.id}?notice={count}+{noun}+added#guest-list",
        status_code=303,
    )


@router.post("/admin/events/{event_id}/guests/{guest_id}")
def admin_update_guest(
    request: Request,
    event_id: int,
    guest_id: int,
    name: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    rsvp_status: str = Form(RSVP_PENDING),
    party_size: str = Form("1"),
    note: str = Form(""),
    db: Session = Depends(get_db),
):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    guest = db.get(Guest, guest_id)
    if guest is None or guest.event_id != event_id:
        return RedirectResponse(url=f"/admin/events/{event_id}", status_code=303)

    parsed, error = _guest_form_values(name, phone, email)
    status = rsvp_status if rsvp_status in (*RSVP_CHOICES, RSVP_PENDING) else RSVP_PENDING
    if error or parsed is None:
        return RedirectResponse(
            url=f"/admin/events/{event_id}?guest_error={guest_id}",
            status_code=303,
        )

    guest.name = parsed["name"]
    guest.phone = parsed["phone"]
    guest.email = parsed["email"]
    apply_rsvp(
        guest,
        status,
        party_size=_parse_party_size(party_size, status),
        note=clean_text(note)[:500],
    )
    db.commit()
    return RedirectResponse(
        url=f"/admin/events/{event_id}?saved={guest.id}#guest-{guest.id}",
        status_code=303,
    )


@router.post("/admin/events/{event_id}/guests/{guest_id}/delete")
def admin_delete_guest(
    request: Request,
    event_id: int,
    guest_id: int,
    db: Session = Depends(get_db),
):
    redirect = _admin_redirect(request)
    if redirect:
        return redirect
    guest = db.get(Guest, guest_id)
    if guest is not None and guest.event_id == event_id:
        db.delete(guest)
        db.commit()
    return RedirectResponse(url=f"/admin/events/{event_id}#guest-list", status_code=303)


@router.post("/admin/events/{event_id}/guests/{guest_id}/contacted")
def admin_mark_contacted(
    request: Request,
    event_id: int,
    guest_id: int,
    db: Session = Depends(get_db),
):
    if not _require_admin(request):
        return Response(status_code=403)
    guest = db.get(Guest, guest_id)
    if guest is None or guest.event_id != event_id:
        return Response(status_code=404)
    from app.models import utcnow

    guest.contacted_at = utcnow()
    db.commit()
    return Response(status_code=204)


@router.post("/admin/candy/{signup_id}/delete")
def admin_delete_candy(
    signup_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    redirect = _admin_redirect(request)
    if redirect:
        return redirect

    signup = db.get(CandySignup, signup_id)
    event_id = signup.event_id if signup is not None else None
    if signup is not None:
        db.delete(signup)
        db.commit()
    if event_id:
        return RedirectResponse(url=f"/admin/events/{event_id}#bring-list", status_code=303)
    return RedirectResponse(url="/admin", status_code=303)
