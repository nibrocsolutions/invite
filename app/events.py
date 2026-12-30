from __future__ import annotations

import re
import secrets
from datetime import date, datetime, time
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    RSVP_LABELS,
    RSVP_MAYBE,
    RSVP_NO,
    RSVP_PENDING,
    RSVP_YES,
    CandySignup,
    Event,
    Guest,
    utcnow,
)

SEED_SLUG = "gingerbread-house-decorating-party"
SEED_DATE = date(2026, 12, 13)
SEED_TIME = time(13, 30)


def clean_text(value: str | None) -> str:
    return " ".join((value or "").split()).strip()


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:60] or "event"


def unique_slug(db: Session, title: str, *, exclude_id: int | None = None) -> str:
    base = slugify(title)
    candidate = base
    suffix = 2
    while True:
        query = select(Event).where(Event.slug == candidate)
        existing = db.scalars(query).first()
        if existing is None or existing.id == exclude_id:
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1


def new_token() -> str:
    return secrets.token_urlsafe(18)


def format_date(value: date) -> str:
    return f"{value.strftime('%A, %B')} {value.day}, {value.year}"


def format_time(value: time) -> str:
    hour = value.hour % 12 or 12
    suffix = "AM" if value.hour < 12 else "PM"
    return f"{hour}:{value.minute:02d} {suffix}"


def date_label(event: Event) -> str:
    return format_date(event.event_date)


def time_label(event: Event) -> str:
    return format_time(event.event_time)


def when_label(event: Event) -> str:
    return f"{date_label(event)} at {time_label(event)}"


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def parse_time(value: str) -> time | None:
    try:
        return time.fromisoformat(value)
    except ValueError:
        return None


def digits_only(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def phone_for_links(phone: str) -> str:
    raw = (phone or "").strip()
    digits = digits_only(raw)
    if not digits:
        return ""
    if raw.startswith("+"):
        return f"+{digits}"
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    return digits


def whatsapp_number(phone: str) -> str:
    return digits_only(phone_for_links(phone))


def valid_email(email: str) -> bool:
    if not email:
        return True
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email))


def valid_phone(phone: str) -> bool:
    if not phone:
        return True
    return 7 <= len(digits_only(phone)) <= 15


def rsvp_label(status: str) -> str:
    return RSVP_LABELS.get(status, "No response")


def first_name(name: str) -> str:
    return (name or "there").split()[0]


def invite_url(base: str, guest: Guest) -> str:
    return f"{base.rstrip('/')}/i/{guest.token}"


def event_url(base: str, event: Event) -> str:
    return f"{base.rstrip('/')}/e/{event.slug}"


def signup_url(base: str, event: Event) -> str:
    return f"{base.rstrip('/')}/e/{event.slug}/bring"


def invite_message(event: Event, guest: Guest, url: str) -> str:
    place = f" at {event.location}" if event.location else ""
    if guest.rsvp_status == RSVP_PENDING:
        lead = (
            f"Hi {first_name(guest.name)}, you're invited to {event.title} "
            f"on {when_label(event)}{place}."
        )
        ask = "Please let us know if you can make it:"
    else:
        lead = (
            f"Hi {first_name(guest.name)}, a note about {event.title} "
            f"on {when_label(event)}{place}."
        )
        ask = "You can review or update your RSVP here:"
    return f"{lead} {ask} {url}"


def reminder_message(event: Event, guest: Guest, url: str) -> str:
    place = f" at {event.location}" if event.location else ""
    return (
        f"Hi {first_name(guest.name)}, just a reminder about {event.title} "
        f"on {when_label(event)}{place}. Could you RSVP when you have a moment? {url}"
    )


def message_for(event: Event, guest: Guest, url: str) -> str:
    if guest.rsvp_status == RSVP_PENDING and guest.contacted_at is not None:
        return reminder_message(event, guest, url)
    return invite_message(event, guest, url)


def sms_href(phone: str, body: str) -> str:
    target = phone_for_links(phone)
    if not target:
        return ""
    return f"sms:{target}?&body={quote(body)}"


def mailto_href(email: str, subject: str, body: str) -> str:
    if not email:
        return ""
    return f"mailto:{email}?subject={quote(subject)}&body={quote(body)}"


def whatsapp_href(phone: str, body: str) -> str:
    number = whatsapp_number(phone)
    if not number:
        return ""
    return f"https://wa.me/{number}?text={quote(body)}"


def guest_contact(event: Event, guest: Guest, base: str) -> dict:
    url = invite_url(base, guest)
    body = message_for(event, guest, url)
    subject = f"You're invited: {event.title}"
    if guest.rsvp_status == RSVP_PENDING and guest.contacted_at is not None:
        subject = f"Reminder: {event.title}"
    return {
        "invite_url": url,
        "message": body,
        "sms_href": sms_href(guest.phone, body),
        "mailto_href": mailto_href(guest.email, subject, body),
        "whatsapp_href": whatsapp_href(guest.phone, body),
        "status_label": rsvp_label(guest.rsvp_status),
    }


def summarize_guests(guests: list[Guest]) -> dict:
    counts = {
        RSVP_YES: 0,
        RSVP_MAYBE: 0,
        RSVP_NO: 0,
        RSVP_PENDING: 0,
    }
    headcount = 0
    for guest in guests:
        status = guest.rsvp_status if guest.rsvp_status in counts else RSVP_PENDING
        counts[status] += 1
        if status in (RSVP_YES, RSVP_MAYBE):
            headcount += max(guest.party_size, 1)
    return {
        "invited": len(guests),
        "yes": counts[RSVP_YES],
        "maybe": counts[RSVP_MAYBE],
        "no": counts[RSVP_NO],
        "pending": counts[RSVP_PENDING],
        "headcount": headcount,
    }


def migrate_schema(engine: Engine) -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "candy_signups" not in tables:
        return
    columns = {column["name"] for column in inspector.get_columns("candy_signups")}
    if "event_id" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE candy_signups ADD COLUMN event_id INTEGER"))


def seed_first_event(db: Session) -> Event:
    existing = db.scalars(select(Event).order_by(Event.id.asc())).first()
    if existing is not None:
        orphaned = list(
            db.scalars(select(CandySignup).where(CandySignup.event_id.is_(None))).all()
        )
        if orphaned:
            host = db.scalars(select(Event).where(Event.slug == SEED_SLUG)).first() or existing
            for signup in orphaned:
                signup.event_id = host.id
            db.commit()
        return existing

    event = Event(
        slug=SEED_SLUG,
        title=settings.event_title,
        event_date=SEED_DATE,
        event_time=SEED_TIME,
        location=settings.event_address,
        details=settings.event_tagline,
        theme="gingerbread",
        signup_enabled=True,
        signup_title="Candy sign-up",
        signup_prompt=(
            "Add your name and the candy you'll bring so the decorating table stays full."
        ),
        signup_item_label="Candy you'll bring",
    )
    db.add(event)
    db.flush()
    for signup in db.scalars(select(CandySignup).where(CandySignup.event_id.is_(None))).all():
        signup.event_id = event.id
    db.commit()
    db.refresh(event)
    return event


def apply_rsvp(
    guest: Guest,
    status: str,
    *,
    party_size: int = 1,
    note: str = "",
) -> None:
    guest.rsvp_status = status
    guest.party_size = party_size if status in (RSVP_YES, RSVP_MAYBE) else 1
    guest.note = note
    guest.responded_at = None if status == RSVP_PENDING else utcnow()


def parse_guest_line(line: str) -> dict | None:
    cleaned = clean_text(line)
    if not cleaned:
        return None

    email = ""
    email_match = re.search(r"<([^>]+)>", cleaned)
    if email_match:
        email = clean_text(email_match.group(1))
        cleaned = clean_text(cleaned[: email_match.start()] + cleaned[email_match.end() :])

    parts = [clean_text(part) for part in cleaned.split(",")]
    name = parts[0] if parts else ""
    phone = ""
    for part in parts[1:]:
        if "@" in part and not email:
            email = part
        elif not phone:
            phone = part
        elif "@" in part and not email:
            email = part
    if not name:
        return None
    return {"name": name, "phone": phone, "email": email}


def find_guest_by_name(guests: list[Guest], name: str) -> list[Guest]:
    needle = clean_text(name).lower()
    return [guest for guest in guests if guest.name.lower() == needle]


def event_is_past(event: Event, today: date | None = None) -> bool:
    if today is None:
        today = datetime.now(ZoneInfo(settings.tz)).date()
    return event.event_date < today
