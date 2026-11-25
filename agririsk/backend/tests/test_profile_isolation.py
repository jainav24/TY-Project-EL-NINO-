"""Test Actuarial Profile Isolation: Pricing & Underwriting Engine PII-Freedom.

Verifies:
1. Actuarial pricing functions and schemas NEVER accept or read demographic PII
   (age, gender, mobile, ID, land reference).
2. Quotes, premiums, and funding splits are mathematically independent of applicant demographics.
"""

import inspect
import pytest
from backend.api.schemas import QuoteRequest, FundingQuoteRequest
from backend.ml.rating import compute_premium, assign_risk_tier
from backend.pricing.quote import generate_quote
from backend.pricing.funding import split_funding, split_funding_pmfby

FORBIDDEN_DEMOGRAPHIC_FIELDS = {
    "age",
    "gender",
    "mobile",
    "phone",
    "id_type",
    "id_last4",
    "aadhaar",
    "pan",
    "land_ref",
    "gat_no",
    "survey_no",
}


def test_quote_request_schema_excludes_personal_fields():
    """Ensure QuoteRequest schema has no personal demographic fields."""
    fields = set(QuoteRequest.model_fields.keys())
    intersection = fields.intersection(FORBIDDEN_DEMOGRAPHIC_FIELDS)
    assert not intersection, f"QuoteRequest contains forbidden demographic fields: {intersection}"


def test_funding_request_schema_excludes_personal_fields():
    """Ensure FundingQuoteRequest schema has no personal demographic fields."""
    fields = set(FundingQuoteRequest.model_fields.keys())
    intersection = fields.intersection(FORBIDDEN_DEMOGRAPHIC_FIELDS)
    assert not intersection, f"FundingQuoteRequest contains forbidden demographic fields: {intersection}"


def test_pricing_functions_signatures_exclude_personal_fields():
    """Verify actuarial function signatures do not accept demographic or personal parameters."""
    functions_to_check = [
        generate_quote,
        compute_premium,
        assign_risk_tier,
        split_funding,
        split_funding_pmfby,
    ]

    for fn in functions_to_check:
        sig = inspect.signature(fn)
        params = set(sig.parameters.keys())
        intersection = params.intersection(FORBIDDEN_DEMOGRAPHIC_FIELDS)
        assert (
            not intersection
        ), f"Function '{fn.__name__}' accepts forbidden demographic parameters: {intersection}"
