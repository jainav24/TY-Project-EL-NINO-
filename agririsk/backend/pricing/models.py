"""SQLAlchemy ORM Data Models for AgriRisk AI.

Defines database schemas specified in docs/pricing_design.md:
- quotes: Locked inception insurance quotations with funding shares and risk tier.
- policies: Active/claimed insurance policies bound on the notified area ledger.
- instalments: Amortised premium financing instalment schedules.
- simulated_outcomes: Simulated harvest claim trigger outcomes from Weibull DGP.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from backend.pricing.db import Base


class UserModel(Base):
    """Registered applicant/farmer or insurer account."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(128), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="farmer")
    age = Column(Integer, nullable=True)
    gender = Column(String(32), nullable=True)
    mobile = Column(String(16), nullable=True)
    preferred_language = Column(String(16), nullable=False, default="en")
    land_reference = Column(String(64), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    consent_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    consent_text_version = Column(String(32), nullable=False, default="v1.0")

    sessions = relationship(
        "SessionModel",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    policies = relationship(
        "PolicyModel",
        back_populates="user",
    )


class SessionModel(Base):
    """Active user session identified by SHA-256 hash of random session token."""

    __tablename__ = "sessions"

    id = Column(String(64), primary_key=True)  # SHA-256 hex string of session token
    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    expires_at = Column(DateTime, nullable=False)
    ip_address = Column(String(64), nullable=True)

    user = relationship("UserModel", back_populates="sessions")



class QuoteModel(Base):
    """Immutable quote record locked at policy inception."""

    __tablename__ = "quotes"

    quote_id = Column(String(32), primary_key=True)
    district = Column(String(64), nullable=False, index=True)
    crop = Column(String(64), nullable=False, index=True)
    season = Column(String(32), nullable=False)
    year = Column(Integer, nullable=False)
    area_acres = Column(Float, nullable=False)
    sowing_date = Column(String(32), nullable=False)
    sum_insured_per_acre_inr = Column(Float, nullable=False)
    total_sum_insured_inr = Column(Float, nullable=False)
    observed_oni_at_inception = Column(Float, nullable=False)
    oni_period_source = Column(String(256), nullable=False)
    claim_prob_point_pct = Column(Float, nullable=False)
    claim_prob_ci_low_pct = Column(Float, nullable=False)
    claim_prob_ci_high_pct = Column(Float, nullable=False)
    risk_tier = Column(Integer, nullable=False)
    risk_tier_label = Column(String(64), nullable=False)
    mandatory_advisory = Column(Boolean, nullable=False, default=False)
    expected_loss_inr = Column(Float, nullable=False)
    gross_premium_inr = Column(Float, nullable=False)
    govt_share_inr = Column(Float, nullable=False)
    private_share_inr = Column(Float, nullable=False)
    farmer_share_inr = Column(Float, nullable=False)
    government_scheme_id = Column(String(32), nullable=True)
    private_scheme_id = Column(String(32), nullable=True)
    raw_total_percent = Column(Float, nullable=True)
    adjusted_subsidy = Column(Boolean, nullable=False, default=False)
    government_scheme_snapshot = Column(String(1024), nullable=True)
    private_scheme_snapshot = Column(String(1024), nullable=True)
    farmer_cap_bound = Column(Boolean, nullable=False, default=False)

    @property
    def csr_share_inr(self) -> float:
        return self.private_share_inr

    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    expires_at = Column(DateTime, nullable=True)
    status = Column(String(32), nullable=False, default="Locked")

    policy = relationship("PolicyModel", back_populates="quote", uselist=False)


class PolicyModel(Base):
    """Active policy record registered in the notified area ledger."""

    __tablename__ = "policies"

    policy_id = Column(String(32), primary_key=True)
    quote_id = Column(
        String(32),
        ForeignKey("quotes.quote_id"),
        nullable=False,
        unique=True,
    )
    district = Column(String(64), nullable=False, index=True)
    crop = Column(String(64), nullable=False, index=True)
    season = Column(String(32), nullable=False, index=True)
    year = Column(Integer, nullable=False)
    area_acres = Column(Float, nullable=False)
    total_sum_insured_inr = Column(Float, nullable=False)
    gross_premium_inr = Column(Float, nullable=False)
    farmer_premium_inr = Column(Float, nullable=False)
    govt_premium_inr = Column(Float, nullable=False)
    private_premium_inr = Column(Float, nullable=False)
    government_scheme_id = Column(String(32), nullable=True)
    private_scheme_id = Column(String(32), nullable=True)
    raw_total_percent = Column(Float, nullable=True)
    adjusted_subsidy = Column(Boolean, nullable=False, default=False)
    government_scheme_snapshot = Column(String(1024), nullable=True)
    private_scheme_snapshot = Column(String(1024), nullable=True)

    @property
    def csr_premium_inr(self) -> float:
        return self.private_premium_inr

    risk_tier = Column(Integer, nullable=False, index=True)
    risk_tier_label = Column(String(64), nullable=False)
    mandatory_advisory = Column(Boolean, nullable=False, default=False)
    status = Column(String(32), nullable=False, default="Active")
    issued_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    area_level_notice = Column(String(512), nullable=False)
    data_source = Column(String(32), nullable=False, default="synthetic")
    model_version = Column(String(32), nullable=False, default="0.2.0")

    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    public_policy_id = Column(
        String(32),
        nullable=True,
        unique=True,
        index=True,
    )

    user = relationship("UserModel", back_populates="policies")
    quote = relationship("QuoteModel", back_populates="policy")
    instalments = relationship(
        "InstalmentModel",
        back_populates="policy",
        cascade="all, delete-orphan",
        order_by="InstalmentModel.instalment_number",
    )
    outcomes = relationship(
        "SimulatedOutcomeModel",
        back_populates="policy",
        cascade="all, delete-orphan",
    )


class InstalmentModel(Base):
    """Single period in a policy's premium financing schedule."""

    __tablename__ = "instalments"

    instalment_id = Column(String(64), primary_key=True)
    policy_id = Column(
        String(32),
        ForeignKey("policies.policy_id"),
        nullable=False,
        index=True,
    )
    instalment_number = Column(Integer, nullable=False)
    due_date = Column(String(32), nullable=False)
    opening_balance_inr = Column(Float, nullable=False)
    payment_amount_inr = Column(Float, nullable=False)
    principal_amount_inr = Column(Float, nullable=False)
    interest_amount_inr = Column(Float, nullable=False)
    closing_balance_inr = Column(Float, nullable=False)
    payment_status = Column(String(32), nullable=False, default="Due")

    policy = relationship("PolicyModel", back_populates="instalments")


class SimulatedOutcomeModel(Base):
    """Simulated crop failure claim trigger outcome from Weibull DGP."""

    __tablename__ = "simulated_outcomes"

    outcome_id = Column(String(64), primary_key=True)
    policy_id = Column(
        String(32),
        ForeignKey("policies.policy_id"),
        nullable=False,
        index=True,
    )
    event_triggered = Column(Boolean, nullable=False)
    trigger_day_since_sowing = Column(Integer, nullable=True)
    failure_stage = Column(String(64), nullable=True)
    simulated_yield_loss_pct = Column(Float, nullable=False, default=0.0)
    simulated_claim_inr = Column(Float, nullable=False, default=0.0)
    recorded_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    data_source = Column(String(32), nullable=False, default="synthetic")
    dgp_version = Column(String(32), nullable=False, default="1.0.0")

    policy = relationship("PolicyModel", back_populates="outcomes")


class CustomSchemeModel(Base):
    """User-added co-financing scheme stored in SQLite."""

    __tablename__ = "custom_schemes"

    id = Column(String(32), primary_key=True)  # CG-XXXXXX or CP-XXXXXX
    name = Column(String(128), nullable=False)
    type = Column(String(32), nullable=False, index=True)  # "government" or "private"
    share_percent = Column(Float, nullable=False)
    description = Column(String(256), nullable=True, default="")
    eligible_crops = Column(String(512), nullable=True, default="[]")
    eligible_seasons = Column(String(256), nullable=True, default="[]")
    eligible_districts = Column(String(512), nullable=True, default="[]")
    verified = Column(Boolean, nullable=False, default=False)
    origin = Column(String(32), nullable=False, default="user_added")
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
