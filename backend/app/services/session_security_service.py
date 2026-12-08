"""Session-context checks and account confirmation helpers."""
from app.services.telemetry_service import parse_telemetry


def session_context_change_reason(event, user_agent, device_fingerprint, device_category, country):
    current = parse_telemetry(user_agent, device_fingerprint, device_category)
    if event.fingerprint_hash and current.fingerprint_hash != event.fingerprint_hash:
        return "device_changed"
    if event.country and country and event.country.casefold() != country.casefold():
        return "country_changed"
    return None
