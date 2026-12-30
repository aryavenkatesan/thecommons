import logging
import os

import brevo_python
from brevo_python.rest import ApiException

logger = logging.getLogger(__name__)


def _get_brevo_client():
    configuration = brevo_python.Configuration()
    configuration.api_key["api-key"] = os.environ["BREVO_API_KEY"]
    return brevo_python.TransactionalEmailsApi(brevo_python.ApiClient(configuration))


def sender_address() -> str:
    return os.environ.get("DIGEST_FROM_EMAIL") or "digest@thecommons.town"


def _get_sender():
    return brevo_python.SendSmtpEmailSender(name="The Commons", email=sender_address())


def send_email(to: str, subject: str, html: str, text: str | None = None) -> bool:
    """Send one transactional email via Brevo.

    Low-level primitive used by every digest path. Returns True on success and
    False (after logging) on failure, so callers can tally results without
    each having to catch ApiException.

    True means Brevo *accepted* the message, not that it was delivered: an
    unvalidated sender or blocked recipient is rejected afterwards and only
    shows in Brevo's event log. Hence the logged messageId, and
    `manage.py email_status`, which reads that log.
    """
    if not os.environ.get("BREVO_API_KEY"):
        logger.error("BREVO_API_KEY is not set, so the email to %s was not sent.", to)
        return False

    email = brevo_python.SendSmtpEmail(
        to=[brevo_python.SendSmtpEmailTo(email=to)],
        sender=_get_sender(),
        subject=subject,
        html_content=html,
    )
    if text:
        email.text_content = text

    try:
        result = _get_brevo_client().send_transac_email(email)
        logger.info("Brevo accepted message %s", getattr(result, "message_id", None) or "(no id)")
        return True
    except ApiException as e:
        logger.error("Brevo send failed for %s: %s", to, e)
        return False
    except Exception as e:  # noqa: BLE001 — config/network errors shouldn't crash a batch
        logger.error("Unexpected error sending to %s: %s", to, e)
        return False
