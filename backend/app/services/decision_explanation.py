"""Plain-language explanations for stored authentication decisions."""
from __future__ import annotations

from typing import Any, Iterable


_SIGNAL_TEXT = {
    "ml_anomaly_signal": "The sign-in behavior differed from the patterns learned for this account.",
    "new_device": "The request came from a device not previously seen on this account.",
    "new_ip_subnet": "The request came from a network range not previously seen on this account.",
    "failed_attempts_recent": "There were several failed sign-in attempts recently.",
    "failed_attempts_15min": "There were several failed sign-in attempts recently.",
    "unusual_hour": "The sign-in time was unusual compared with this account’s history.",
    "impossible_travel": "The reported location changed too far in too little time to be a typical trip.",
    "location_change": "The request came from a country that differs from recent account activity.",
    "geo_distance": "The request came from a location far from the account’s recent activity.",
    "tor_exit_node": "The network was identified as a Tor exit node.",
    "vpn_detected": "The network was identified as a possible VPN connection.",
    "proxy_detected": "The network was identified as a proxy.",
    "datacenter_hosting": "The network appears to be hosted in a cloud or data center.",
    "browser_os_change": "The browser or operating system differed from the account’s known pattern.",
    "deviation_baseline": "The request differed from the account’s usual sign-in pattern.",
    "new_device_country_combo": "Both the device and country were new for this account.",
    "trust_reduction": "Familiar device and sign-in patterns reduced the assessed risk.",
}


def _factor(reason: Any) -> str:
    if isinstance(reason, dict):
        return str(reason.get("factor") or "")
    return str(getattr(reason, "factor", "") or "")


def explain_decision(
    decision: str | None,
    reasons: Iterable[Any] | None = None,
    failure_reason: str | None = None,
) -> str:
    """Return an operator-readable explanation without exposing model jargon."""
    decision_key = (decision or "allow").strip().lower()
    if decision_key in {"require_mfa", "mfa_required"}:
        decision_key = "mfa"
    signals = []
    seen = set()
    for reason in reasons or []:
        key = _factor(reason)
        sentence = _SIGNAL_TEXT.get(key)
        if sentence and sentence not in seen:
            signals.append(sentence)
            seen.add(sentence)
        if len(signals) == 3:
            break

    if failure_reason and failure_reason not in {"MFA_PENDING", "RISK_BLOCK"}:
        if failure_reason in {"invalid_password", "invalid_credentials"}:
            return "The password check failed, so no session was granted."
        if failure_reason == "account_locked":
            return "The account is temporarily blocked, so no session was granted."

    if decision_key == "failed":
        return "This sign-in failed before a risk assessment was recorded, so no session was granted."
    if decision_key in {"not_assessed", "not assessed"}:
        return "No risk assessment was recorded for this sign-in event."

    if decision_key == "block":
        lead = "TrustLeaf blocked this sign-in because its risk was above the blocking threshold."
    elif decision_key == "mfa":
        lead = "TrustLeaf requested an additional verification step before granting access."
    else:
        lead = "TrustLeaf allowed this sign-in because its risk stayed within the access threshold."

    if signals:
        return f"{lead} " + " ".join(signals)
    if decision_key == "block":
        return f"{lead} No single risk signal was recorded for this event."
    if decision_key == "mfa":
        return f"{lead} The request matched a step-up security rule."
    return f"{lead} The device and sign-in context were consistent with the account’s known activity."
