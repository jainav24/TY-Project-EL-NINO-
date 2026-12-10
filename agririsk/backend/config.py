from pathlib import Path
from typing import List, Union

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    GEMINI_API_KEY: str | None = None
    CORS_ORIGINS: Union[str, List[str]] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    DATA_DIR: Path = Path(__file__).resolve().parent.parent / "data"
    DATABASE_URL: str | None = None
    RANDOM_SEED: int = 42

    # ── Funding split (must sum to 100%; farmer = remainder) ─────────────────
    # PROPOSED funding model — not PMFBY. CSR share is hypothetical.
    FUNDING_GOVT_PCT: float = 65.0  # government share of premium
    FUNDING_CSR_PCT: float = 30.0  # CSR / sponsor share (hypothetical)
    FARMER_NOMINAL_PCT: float = 5.0  # nominal farmer share (100 - govt - csr)

    # ── Premium computation (all labelled assumptions in every output) ───────
    LOSS_SEVERITY_PCT: float = 60.0  # avg loss as % of sum insured
    PREMIUM_LOADING_FACTOR: float = 0.25  # (1 + loading) = 1.25
    BACKTEST_MODE: bool = False  # If True, permits historical sowing dates for backtesting
    MAX_SOWING_WINDOW_DAYS: int = 120  # Max days ahead for prospective sowing date
    MAX_ONI_CACHE_STALENESS_MONTHS: int = 6  # Max allowed staleness of the ONI cache vs today

    # ── Farmer premium cap (per notified unit, in INR and lakh) ──────────────
    FARMER_CAP_ENABLED: bool = False  # Optional policy switch; when False, cap is not applied
    FARMER_CAP_PER_ACRE_INR: float = 200.0  # statutory cap per acre (INR)
    FARMER_PREMIUM_CAP_LAKH: float = 0.5  # portfolio unit cap in lakh INR

    # ── Instalment financing (not insurance interest) ────────────────────────
    INSTALMENT_N: int = 3
    INSTALMENT_RATE_DEFAULT_PCT: float = 4.0  # minimal annual rate for smallholders
    INSTALMENT_RATE_CAP_PCT: float = 10.0  # statutory ceiling annual rate

    # ── Relative Risk Tier thresholds (relative climate hazard multiplier M_i) ──
    TIER_MULTIPLIER_ELEVATED: float = 1.15
    TIER_MULTIPLIER_HIGH: float = 1.40

    # ── Legacy absolute risk tier thresholds (claim prob at inception, in %) ─
    TIER2_THRESHOLD_PCT: float = 10.0
    TIER3_THRESHOLD_PCT: float = 18.0

    # ── App & Underwriting Metadata / Validation Limits ─────────────────────
    APP_VERSION: str = "0.1.0"
    PILOT_STATE: str = "Maharashtra"
    QUOTE_VALIDITY_DAYS: int = 14
    SESSION_LIFETIME_DAYS: int = 7

    # ── Help Assistant & Emergency Helplines (Verify before production release) ─
    # Official PMFBY Krishi Rakshak Portal & Helpline (KRPH) toll-free: 14447 (PIB confirmed)
    PMFBY_HELPLINE: str = "14447"
    # General Kisan Call Centre (KCC) toll-free: 1800-180-1551 (TNAU / MoA confirmed)
    KISAN_CALL_CENTRE_HELPLINE: str = "1800-180-1551"
    # National Tele-MANAS Mental Health & Crisis Helpline toll-free: 14416 (MoHFW confirmed)
    CRISIS_DISTRESS_HELPLINE: str = "14416"
    # Assistant safety & rate limits
    ASSISTANT_RATE_LIMIT_PER_MINUTE: int = 10
    ASSISTANT_DAILY_GEMINI_LIMIT: int = 500
    TRUSTED_IP_HEADER: str | None = "x-forwarded-for"

    @field_validator("CORS_ORIGINS", mode="after")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                import json

                try:
                    return json.loads(v)
                except Exception:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
