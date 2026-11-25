"""Premium financing instalment and amortisation engine for AgriRisk AI.

Pure functions implementing standard loan amortisation at capped interest rates.
Unpaid instalments at claim time are deducted from settlement proceeds without
cancelling coverage.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterator, List, Union

from backend.pricing.config import pricing_config

# Map frequency identifiers to periods per annual cycle
FREQUENCY_PERIODS = {
    "monthly": 12,
    "quarterly": 4,
    "biannual": 2,
    "annual": 1,
    "single": 1,
}


@dataclass(frozen=True)
class InstalmentRow:
    """Single period in the amortisation schedule."""

    date_index: int  # Period index: 1, 2, ... N
    opening_balance: Decimal  # Balance at start of period in INR
    interest: Decimal  # Interest charged for the period in INR
    principal: Decimal  # Principal repaid in the period in INR
    instalment: Decimal  # Total payment (principal + interest) in INR
    closing_balance: Decimal  # Remaining balance at end of period in INR


@dataclass(frozen=True)
class AmortisationTotals:
    """Aggregate totals for the amortisation schedule."""

    total_interest: Decimal
    total_principal: Decimal
    total_instalments: Decimal


@dataclass(frozen=True)
class AmortisationSchedule:
    """Complete amortisation schedule with individual rows and summary totals."""

    rows: List[InstalmentRow]
    totals: AmortisationTotals

    def __iter__(self) -> Iterator[Union[List[InstalmentRow], AmortisationTotals]]:
        """Support tuple unpacking: rows, totals = amortise(...)."""
        return iter((self.rows, self.totals))

    def __getitem__(self, index: int):
        return (self.rows, self.totals)[index]


def amortise(
    principal: Union[Decimal, float, int],
    annual_rate: Union[Decimal, float, int] = pricing_config.instalment_rate_default_pct,
    n_instalments: int = 3,
    frequency: str = "monthly",
) -> AmortisationSchedule:
    """Compute amortisation schedule for premium financing.

    Rules:
      1. Annual interest rate is capped at statutory maximum (default 10.0%).
         Any rate strictly above this ceiling is rejected with ValueError.
      2. 0% interest rate case is handled cleanly (equal principal splits, zero interest).
      3. Monthly annuity payments use standard amortization formula.
      4. Schedule closes to zero closing balance down to the exact paisa.
    """
    if n_instalments < 1:
        raise ValueError(f"Number of instalments must be at least 1, got {n_instalments}")

    freq_clean = frequency.lower().strip()
    if freq_clean not in FREQUENCY_PERIODS:
        raise ValueError(
            f"Unsupported frequency '{frequency}'. Supported: {list(FREQUENCY_PERIODS.keys())}"
        )
    periods_per_year = FREQUENCY_PERIODS[freq_clean]

    # Normalize principal
    p_dec = Decimal(str(principal)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if p_dec < Decimal("0.00"):
        raise ValueError(f"Principal must be non-negative, got {principal}")

    # Normalize rate (percentage, e.g. 4.0 for 4.0% p.a.)
    rate_pct = Decimal(str(annual_rate))

    if rate_pct < Decimal("0.00"):
        raise ValueError(f"Annual rate cannot be negative, got {annual_rate}")

    max_rate = Decimal(str(pricing_config.instalment_rate_cap_pct))
    if rate_pct > max_rate:
        raise ValueError(f"Annual rate {rate_pct}% exceeds maximum statutory cap of {max_rate}%.")

    # Empty principal case
    if p_dec == Decimal("0.00"):
        zero = Decimal("0.00")
        row = InstalmentRow(
            date_index=1,
            opening_balance=zero,
            interest=zero,
            principal=zero,
            instalment=zero,
            closing_balance=zero,
        )
        return AmortisationSchedule(
            rows=[row],
            totals=AmortisationTotals(
                total_interest=zero,
                total_principal=zero,
                total_instalments=zero,
            ),
        )

    # Periodic rate
    periodic_r = (rate_pct / Decimal("100.00")) / Decimal(str(periods_per_year))

    rows: List[InstalmentRow] = []

    # ── Case A: Zero Interest Rate or Single Instalment ────────────────────────
    if periodic_r == Decimal("0.00") or n_instalments == 1:
        base_pmt = (p_dec / Decimal(str(n_instalments))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        bal = p_dec
        zero = Decimal("0.00")
        tot_prin = Decimal("0.00")
        tot_inst = Decimal("0.00")

        for idx in range(1, n_instalments + 1):
            opening = bal
            if idx == n_instalments:
                prin = opening  # absorb residual paisa
                closing = zero
            else:
                prin = base_pmt
                closing = opening - prin

            bal = closing
            tot_prin += prin
            tot_inst += prin

            rows.append(
                InstalmentRow(
                    date_index=idx,
                    opening_balance=opening,
                    interest=zero,
                    principal=prin,
                    instalment=prin,
                    closing_balance=closing,
                )
            )

        return AmortisationSchedule(
            rows=rows,
            totals=AmortisationTotals(
                total_interest=zero,
                total_principal=tot_prin,
                total_instalments=tot_inst,
            ),
        )

    # ── Case B: Standard Amortisation with Interest ───────────────────────────
    r_float = float(periodic_r)
    p_float = float(p_dec)
    annuity_factor = r_float / (1.0 - math.pow(1.0 + r_float, -n_instalments))
    scheduled_payment = Decimal(str(round(p_float * annuity_factor, 2))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    bal = p_dec
    tot_interest = Decimal("0.00")
    tot_principal = Decimal("0.00")
    tot_instalments = Decimal("0.00")

    for idx in range(1, n_instalments + 1):
        opening = bal
        interest = (opening * periodic_r).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if idx == n_instalments:
            # Final period clears exact residual balance
            prin = opening
            pmt = prin + interest
            closing = Decimal("0.00")
        else:
            prin = scheduled_payment - interest
            pmt = scheduled_payment
            closing = opening - prin

        bal = closing
        tot_interest += interest
        tot_principal += prin
        tot_instalments += pmt

        rows.append(
            InstalmentRow(
                date_index=idx,
                opening_balance=opening,
                interest=interest,
                principal=prin,
                instalment=pmt,
                closing_balance=closing,
            )
        )

    assert bal == Decimal("0.00"), "Schedule must close to zero balance!"
    assert tot_principal == p_dec, "Sum of principals must equal initial principal!"

    return AmortisationSchedule(
        rows=rows,
        totals=AmortisationTotals(
            total_interest=tot_interest,
            total_principal=tot_principal,
            total_instalments=tot_instalments,
        ),
    )
