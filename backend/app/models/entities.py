"""Relational domain entities; model output and expert corrections remain traceable."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(32), default="agent")
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    sessions: Mapped[list[AuthSession]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="sessions")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vehicle_uid: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    make: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    registration: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    inspections: Mapped[list[Inspection]] = relationship(back_populates="vehicle", cascade="all, delete-orphan")


class Inspection(Base):
    __tablename__ = "inspections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), index=True)
    inspection_type: Mapped[str] = mapped_column(String(20))
    inspected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(24), default="created")
    human_validation_status: Mapped[str] = mapped_column(String(32), default="pending")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    vehicle: Mapped[Vehicle] = relationship(back_populates="inspections")
    media: Mapped[list[Media]] = relationship(back_populates="inspection", cascade="all, delete-orphan")
    estimates: Mapped[list[RepairEstimate]] = relationship(back_populates="inspection", cascade="all, delete-orphan")
    reports: Mapped[list[Report]] = relationship(back_populates="inspection", cascade="all, delete-orphan")


class Media(Base):
    __tablename__ = "media"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id", ondelete="CASCADE"), index=True)
    stored_name: Mapped[str] = mapped_column(String(255), unique=True)
    media_type: Mapped[str] = mapped_column(String(16))
    angle: Mapped[str | None] = mapped_column(String(80), nullable=True)
    analysis_status: Mapped[str] = mapped_column(String(24), default="pending")
    annotated_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    inspection: Mapped[Inspection] = relationship(back_populates="media")
    damages: Mapped[list[Damage]] = relationship(back_populates="media", cascade="all, delete-orphan")


class Damage(Base):
    __tablename__ = "damages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_id: Mapped[int] = mapped_column(ForeignKey("media.id", ondelete="CASCADE"), index=True)
    predicted_class: Mapped[str] = mapped_column(String(80))
    predicted_severity: Mapped[str] = mapped_column(String(24), default="moderate")
    confidence: Mapped[float] = mapped_column(Float)
    corrected_class: Mapped[str | None] = mapped_column(String(80), nullable=True)
    corrected_severity: Mapped[str | None] = mapped_column(String(24), nullable=True)
    area_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    component: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zone: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bbox_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    mask_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    media: Mapped[Media] = relationship(back_populates="damages")


class DamageMatch(Base):
    __tablename__ = "damage_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    before_damage_id: Mapped[int | None] = mapped_column(ForeignKey("damages.id", ondelete="CASCADE"), nullable=True, index=True)
    after_damage_id: Mapped[int | None] = mapped_column(ForeignKey("damages.id", ondelete="SET NULL"), nullable=True, index=True)
    match_status: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    human_review_required: Mapped[bool] = mapped_column(Boolean, default=True)
    explanation: Mapped[str] = mapped_column(Text)


class RepairOperation(Base):
    __tablename__ = "repair_operations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    operation_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(120))
    default_part: Mapped[str] = mapped_column(String(100), default="pièce non identifiée")
    source: Mapped[str] = mapped_column(String(40), default="demo_catalog")
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    estimates: Mapped[list[RepairEstimate]] = relationship(back_populates="operation")


class RepairEstimate(Base):
    __tablename__ = "repair_estimates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id", ondelete="CASCADE"), index=True)
    batch_ref: Mapped[str] = mapped_column(String(40), index=True)
    operation_id: Mapped[int | None] = mapped_column(ForeignKey("repair_operations.id", ondelete="SET NULL"), nullable=True)
    damage_ids_json: Mapped[str] = mapped_column(Text)
    part: Mapped[str] = mapped_column(String(100))
    operation_name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(8), default="MAD")
    cost_min: Mapped[float] = mapped_column(Float)
    cost_max: Mapped[float] = mapped_column(Float)
    assumptions_json: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(40), default="demo_catalog")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    inspection: Mapped[Inspection] = relationship(back_populates="estimates")
    operation: Mapped[RepairOperation | None] = relationship(back_populates="estimates")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id", ondelete="CASCADE"), index=True)
    report_type: Mapped[str] = mapped_column(String(16), default="pdf")
    stored_name: Mapped[str] = mapped_column(String(255), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    inspection: Mapped[Inspection] = relationship(back_populates="reports")
