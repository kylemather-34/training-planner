import datetime as dt

from sqlalchemy import JSON, BigInteger, Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    strava_athlete_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(100), default="")
    last_name: Mapped[str] = mapped_column(String(100), default="")
    units: Mapped[str] = mapped_column(String(2), default="km")
    last_synced_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # epoch seconds
    # Unguessable id for the read-only calendar feed URL (app/routes_calendar.py) - not a
    # secret in the auth sense, just unguessable, so it's fine to live in a public-ish URL.
    calendar_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    token: Mapped["StravaToken | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    garmin: Mapped["GarminCredential | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    activities: Mapped[list["StoredActivity"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    plans: Mapped[list["Plan"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class StravaToken(Base):
    """OAuth tokens, encrypted at rest (see app/security.py)."""

    __tablename__ = "strava_tokens"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    access_token_enc: Mapped[str] = mapped_column(String(1000))
    refresh_token_enc: Mapped[str] = mapped_column(String(1000))
    expires_at: Mapped[int] = mapped_column(BigInteger)  # epoch seconds
    scope: Mapped[str] = mapped_column(String(200), default="")

    user: Mapped[User] = relationship(back_populates="token")


class GarminCredential(Base):
    """Garmin Connect session, encrypted at rest (see app/security.py).

    Unlike Strava, Garmin has no public OAuth program for third-party apps - this is a
    session established via the unofficial `garminconnect` library, which emulates
    Garmin's own mobile app using the user's actual Garmin username/password. See
    app/garmin_client.py.
    """

    __tablename__ = "garmin_credentials"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    session_enc: Mapped[str] = mapped_column(Text)  # encrypted client.dumps() token JSON
    connected_at: Mapped[dt.datetime] = mapped_column(default=lambda: dt.datetime.now(dt.UTC))

    user: Mapped[User] = relationship(back_populates="garmin")


class StoredActivity(Base):
    """A run imported from Strava. Only the fields the planner needs."""

    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    strava_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True)
    source: Mapped[str] = mapped_column(String(10), default="strava")  # strava | manual
    date: Mapped[dt.date] = mapped_column(index=True)  # athlete's local date
    name: Mapped[str] = mapped_column(String(300), default="")
    distance_m: Mapped[float] = mapped_column(Float)
    moving_time_s: Mapped[int] = mapped_column(Integer)
    sport_type: Mapped[str] = mapped_column(String(30), default="Run")
    is_race: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped[User] = relationship(back_populates="activities")


class Plan(Base):
    """A generated training plan. One row is "active" per user at a time."""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    goal: Mapped[str] = mapped_column(String(20))
    race_date: Mapped[dt.date] = mapped_column()
    start_date: Mapped[dt.date] = mapped_column()
    run_days: Mapped[list] = mapped_column(JSON)  # [0..6], Monday=0, 3-6 entries
    long_run_target_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    goal_time_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    recent_race: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    vdot: Mapped[float] = mapped_column(Float)
    vdot_source: Mapped[str] = mapped_column(String(20))
    paces: Mapped[dict] = mapped_column(JSON)
    predicted_race_time_s: Mapped[float] = mapped_column(Float)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(10), default="active")  # active | archived
    created_at: Mapped[dt.datetime] = mapped_column(
        default=lambda: dt.datetime.now(dt.UTC)
    )

    user: Mapped[User] = relationship(back_populates="plans")
    workouts: Mapped[list["PlannedWorkout"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="PlannedWorkout.date"
    )


class PlannedWorkout(Base):
    """One workout in a saved plan, as produced by the engine (app/engine/models.py)."""

    __tablename__ = "planned_workouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), index=True)
    date: Mapped[dt.date] = mapped_column(index=True)
    week_index: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(10))
    type: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(1000), default="")
    steps: Mapped[list] = mapped_column(JSON)
    distance_m: Mapped[float] = mapped_column(Float)
    duration_s: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(10), default="planned")  # planned|completed|missed
    matched_activity_id: Mapped[int | None] = mapped_column(
        ForeignKey("activities.id"), nullable=True
    )
    # Set once this workout has been pushed to Garmin Connect (see app/garmin_sync.py),
    # so a later push can update it in place and a deleted/regenerated workout can be
    # unscheduled there too, instead of leaving orphaned duplicates on the user's account.
    garmin_workout_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    garmin_schedule_id: Mapped[str | None] = mapped_column(String(50), nullable=True)

    plan: Mapped[Plan] = relationship(back_populates="workouts")
