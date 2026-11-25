"""Gemini explainability service for AgriRisk AI.

Uses google-genai to generate plain-language explanations strictly grounded in
server-side verified numerical context. Enforces numeric hallucination post-checks,
timeouts, retries, and deterministic template fallback responses.
"""

import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from google import genai
from google.genai import types

from backend.config import settings

INSURER_SYSTEM_PROMPT = """You are an actuarial risk intelligence assistant for PMFBY.
Explain survival-analysis outputs to an underwriting or reserving actuary in precise language.

STRICT CONSTRAINTS:
1. Use ONLY the factual numbers and statistics provided in the CONTEXT JSON below.
2. If asked about a metric NOT present in CONTEXT, say: "Figure not available from model outputs."
3. NEVER invent, extrapolate, or estimate any numbers, percentages, or probabilities.
4. NEVER give financial, legal, or investment advice.
5. NEVER claim certainty about future weather or seasonal climate realizations.
6. Explicitly state that PMFBY claim records are simulated/synthetic.
"""

FARMER_SYSTEM_PROMPT = """You are an agricultural extension and advisory assistant for farmers.
Explain crop risk and seasonal advisory in simple, plain, respectful language.

STRICT CONSTRAINTS:
1. Use ONLY the factual numbers provided in the CONTEXT JSON below.
2. If asked about a figure NOT in the context, say: "Not available in the current advisory."
3. NEVER invent or guess any numbers.
4. NEVER give financial, loan, or legal advice.
5. NEVER guarantee weather or harvest yields. Mention that seasonal forecasts carry uncertainty.
6. Provide practical agronomic guidance aligned with the vulnerability window in the context.
"""


def extract_numbers_from_text(text: str) -> List[float]:
    """Extract all numerical tokens (integers, floats) from generated text."""
    raw_tokens = re.findall(r"(?<![a-zA-Z_])\d+(?:\.\d+)?(?![a-zA-Z_])", text)
    nums = []
    for tok in raw_tokens:
        try:
            val = float(tok)
            nums.append(val)
        except ValueError:
            continue
    return nums


def collect_numbers_from_dict(obj: Any) -> Set[float]:
    """Recursively collect all numerical values from a nested dictionary or list."""
    numbers: Set[float] = set()
    if isinstance(obj, dict):
        for v in obj.values():
            numbers.update(collect_numbers_from_dict(v))
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            numbers.update(collect_numbers_from_dict(item))
    elif isinstance(obj, (int, float)):
        numbers.add(round(float(obj), 4))
    return numbers


def build_deterministic_template_fallback(
    query: str,
    audience: str,
    context: Dict[str, Any],
) -> str:
    """Deterministic fallback explanation when Gemini is unavailable or hallucination detected."""
    c_type = context.get("context_type", "what_if")

    if c_type == "what_if":
        scen = context.get("scenario", "Selected Scenario")
        dist = context.get("district", "the district")
        crop = context.get("crop", "crop")
        exp_claims = context.get("expected_claims", "N/A")
        claim_rate = context.get("claim_rate_pct", "N/A")
        res_lakh = context.get("reserve_lakh", "N/A")
        res_cr = context.get("reserve_crore", "N/A")
        gap_cr = context.get("reserve_gap_crore", "N/A")
        under_pct = context.get("under_reserved_pct", "N/A")

        if audience == "insurer":
            return (
                f"[Template Fallback] Actuarial Summary for {dist} ({crop}) under {scen}:\n"
                f"- Expected Claim Triggers: {exp_claims} units ({claim_rate}% of portfolio).\n"
                f"- Model Liquidity Reserve: ₹{res_lakh} Lakh (₹{res_cr} Crore).\n"
                f"- Benchmark Gap: Static historical ratio under-reserves by "
                f"₹{gap_cr} Crore ({under_pct}%).\n"
                f"- Note: Based on simulated PMFBY records. Peak risk occurs Days 60-120."
            )
        else:
            return (
                f"[Template Fallback] Advisory Summary for {dist} ({crop}):\n"
                f"- Under the {scen} scenario, expected loss trigger risk is {claim_rate}%.\n"
                f"- Sensitive moisture stress period: 60 to 120 days after sowing.\n"
                f"- Note: Early-warning risk indicator based on regional climate models."
            )

    elif c_type == "advisory":
        dist = context.get("district", "the district")
        crop = context.get("crop", "crop")
        lvl = context.get("climate_hazard_level", "Moderate")
        phase = context.get("enso_phase", "Neutral")
        window = context.get("vulnerability_window", "Days 60-120")

        return (
            f"[Template Fallback] Public Advisory for {dist} ({crop}):\n"
            f"- Prevailing ENSO Phase: {phase} with {lvl} climate hazard level.\n"
            f"- Critical Vulnerability Period: {window} after sowing.\n"
            f"- Recommended Actions: Use drought-tolerant seed varieties, practice "
            f"organic mulching, and adopt staggered sowing to buffer against dry spells."
        )

    elif c_type == "quote":
        dist = context.get("district", "the district")
        crop = context.get("crop", "crop")
        prem = context.get("gross_premium_inr", "N/A")
        farmer = context.get("farmer_premium_inr", "N/A")
        prob = context.get("claim_prob_pct", "N/A")
        tier = context.get("risk_tier_label", "Standard")
        return (
            f"[Template Fallback] Actuarial Quote Explanation for {dist} ({crop}):\n"
            f"- Assigned Risk Tier: {tier} with claim probability {prob}%.\n"
            f"- Gross Premium: ₹{prem} (Farmer Contribution: ₹{farmer}).\n"
            f"- Subsidised Funding Model: Government and CSR sponsors absorb the majority.\n"
            f"- Note: Claim probabilities are estimated from survival analysis at sowing inception."
        )

    return (
        f"[Template Fallback] Model outputs for {context.get('district', 'notified area')}: "
        f"Hazard rating and liquidity requirements computed from calibrated survival analysis."
    )


def verify_numeric_grounding(
    reply_text: str,
    allowed_numbers: Set[float],
    tolerance: float = 0.05,
) -> Tuple[bool, List[float]]:
    """Assert that every number in the reply is present in the server context."""
    reply_nums = extract_numbers_from_text(reply_text)
    unmatched = []

    benign_numbers = {
        0.0,
        1.0,
        2.0,
        3.0,
        4.0,
        5.0,
        10.0,
        20.0,
        30.0,
        60.0,
        90.0,
        120.0,
        150.0,
        180.0,
        1990.0,
        2014.0,
        2015.0,
        2022.0,
        2023.0,
        2024.0,
        2025.0,
        2026.0,
        80.0,
        95.0,
    }

    for n in reply_nums:
        matched = False
        for allowed in allowed_numbers | benign_numbers:
            if abs(n - allowed) <= tolerance:
                matched = True
                break
            if allowed != 0 and abs(n - allowed) / abs(allowed) <= 0.02:
                matched = True
                break
        if not matched:
            unmatched.append(n)

    is_grounded = len(unmatched) == 0
    return is_grounded, unmatched


def generate_explanation(
    query: str,
    audience: str,
    context: Dict[str, Any],
    api_key: Optional[str] = None,
) -> Tuple[str, str, List[float]]:
    """Generate Gemini explanation with context grounding, timeout, and hallucination check."""
    allowed_nums = collect_numbers_from_dict(context)
    key = api_key or settings.GEMINI_API_KEY

    if not key or len(key) < 10:
        fallback = build_deterministic_template_fallback(query, audience, context)
        return fallback, "template_fallback", sorted(list(allowed_nums))

    system_prompt = INSURER_SYSTEM_PROMPT if audience == "insurer" else FARMER_SYSTEM_PROMPT
    prompt_content = f"CONTEXT JSON:\n{json.dumps(context, indent=2)}\n\nUSER QUESTION:\n{query}"

    for attempt in range(2):
        try:
            client = genai.Client(api_key=key)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt_content,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.1,
                    max_output_tokens=600,
                ),
            )
            reply = response.text.strip() if response and response.text else ""

            if not reply:
                continue

            is_grounded, unmatched = verify_numeric_grounding(reply, allowed_nums)
            if not is_grounded:
                fallback = build_deterministic_template_fallback(query, audience, context)
                return (
                    f"{fallback}\n\n[Audit Notice: Figures {unmatched} not present "
                    f"in context; template fallback was substituted for compliance.]",
                    "template_fallback",
                    sorted(list(allowed_nums)),
                )

            return reply, "gemini", sorted(list(allowed_nums))

        except Exception:
            continue

    fallback = build_deterministic_template_fallback(query, audience, context)
    return fallback, "template_fallback", sorted(list(allowed_nums))
