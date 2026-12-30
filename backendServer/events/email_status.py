"""Read-only checks of whether Brevo can and does deliver our email.

`send_email` only learns that Brevo *accepted* a message. A wrong key, a blocked
server IP, or an unvalidated sender otherwise looks like "the digest just never
arrives", so the healthcheck and `manage.py email_status` ask Brevo directly.
Nothing here sends an email.
"""

import os
from collections import Counter

import requests

from events.email_service import sender_address

BREVO_API = "https://api.brevo.com/v3"
TIMEOUT_SECONDS = 10

# Event names Brevo uses for messages that did not reach the recipient.
FAILED_EVENTS = {"error", "invalid", "blocked", "hardBounces", "softBounces", "bounces", "spam"}


def _get(path: str, **params) -> dict:
    response = requests.get(
        f"{BREVO_API}{path}",
        params=params,
        headers={"api-key": os.environ.get("BREVO_API_KEY", ""), "accept": "application/json"},
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


def check_email() -> tuple[str, str]:
    """Return (OK|WARN|FAIL, detail) for the Brevo key and sender address."""
    if not os.environ.get("BREVO_API_KEY"):
        return ("FAIL", "BREVO_API_KEY is not set, so no email can be sent")

    sender = sender_address()
    domain = sender.rpartition("@")[2].lower()
    try:
        senders = _get("/senders").get("senders") or []
        domains = _get("/senders/domains").get("domains") or []
    except requests.HTTPError as exc:
        body = exc.response.text[:200]
        if exc.response.status_code in (401, 403):
            # Brevo uses 401 for a bad key and for a server IP it doesn't know;
            # the message in the body says which.
            return ("FAIL", f"Brevo refused the API key or this server's IP: {body}")
        return ("WARN", f"Brevo answered HTTP {exc.response.status_code}: {body}")
    except (requests.RequestException, ValueError) as exc:
        return ("WARN", f"could not reach Brevo: {type(exc).__name__}")

    sender_ok = any(
        s.get("email", "").lower() == sender.lower() and s.get("active") for s in senders
    )
    domain_ok = any(
        d.get("domain_name", "").lower() == domain and d.get("authenticated") for d in domains
    )
    if not (sender_ok or domain_ok):
        return ("FAIL", f"{sender} is not a validated Brevo sender, so its email is dropped")
    return ("OK", f"Brevo key accepted, sender {sender} validated")


def recent_events(days: int) -> tuple[Counter, Counter]:
    """Return (events by type, failure reasons) from Brevo's newest log entries."""
    events = _get("/smtp/statistics/events", days=days, limit=2500).get("events") or []
    by_type = Counter(e.get("event", "unknown") for e in events)
    reasons = Counter(
        f"{e['event']}: {e.get('reason') or 'no reason given'}"
        for e in events
        if e.get("event") in FAILED_EVENTS
    )
    return by_type, reasons
