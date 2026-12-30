from datetime import date, datetime, time, timezone

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

RSVP_PENDING = "pending"
RSVP_YES = "yes"
RSVP_NO = "no"
RSVP_MAYBE = "maybe"
RSVP_STATUSES = (RSVP_PENDING, RSVP_YES, RSVP_NO, RSVP_MAYBE)
RSVP_CHOICES = (RSVP_YES, RSVP_NO, RSVP_MAYBE)

RSVP_LABELS = {
    RSVP_PENDING: "No response",
    RSVP_YES: "Yes",
    RSVP_NO: "No",
    RSVP_MAYBE: "Maybe",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    event_time: Mapped[time] = mapped_column(Time, nullable=False)
    location: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    theme: Mapped[str] = mapped_column(String(40), nullable=False, default="classic")
    signup_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    signup_title: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    signup_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    signup_item_label: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    guests: Mapped[list["Guest"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="Guest.name",
    )
    signups: Mapped[list["CandySignup"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )


class Guest(Base):
    __tablename__ = "guests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    rsvp_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=RSVP_PENDING,
        index=True,
    )
    party_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )

    event: Mapped[Event] = relationship(back_populates="guests")


class CandySignup(Base):
    __tablename__ = "candy_signups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int | None] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    candy: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )

    event: Mapped[Event | None] = relationship(back_populates="signups")
