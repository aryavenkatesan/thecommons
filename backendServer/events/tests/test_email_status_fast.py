import os
from unittest import mock

import requests
from django.test import SimpleTestCase, tag

from events import email_status
from events.email_service import send_email
from events.management.commands.healthcheck import Command

SENDERS = {"senders": [{"email": "someone@example.com", "active": True}]}


def _http_error(code, body):
    response = requests.Response()
    response.status_code = code
    response._content = body
    return requests.HTTPError(response=response)


@tag("fast")
@mock.patch.dict(os.environ, {"BREVO_API_KEY": "k", "DIGEST_FROM_EMAIL": "digest@thecommons.town"})
class CheckEmailTests(SimpleTestCase):
    def _check(self, *answers):
        with mock.patch.object(email_status, "_get", side_effect=answers):
            return email_status.check_email()

    def test_authenticated_domain_is_ok(self):
        domains = {"domains": [{"domain_name": "thecommons.town", "authenticated": True}]}
        self.assertEqual(self._check(SENDERS, domains)[0], "OK")

    def test_unvalidated_sender_fails(self):
        domains = {"domains": [{"domain_name": "thecommons.town", "authenticated": False}]}
        status, detail = self._check(SENDERS, domains)
        self.assertEqual(status, "FAIL")
        self.assertIn("digest@thecommons.town", detail)

    def test_refused_key_or_ip_fails_with_brevo_message(self):
        status, detail = self._check(_http_error(401, b"unrecognised IP address"))
        self.assertEqual(status, "FAIL")
        self.assertIn("unrecognised IP address", detail)

    def test_brevo_outage_only_warns(self):
        self.assertEqual(self._check(requests.ConnectionError())[0], "WARN")

    def test_missing_key_fails_in_prod_but_not_in_dev(self):
        with mock.patch.dict(os.environ, {"BREVO_API_KEY": ""}):
            self.assertEqual(Command()._check_email(require_prod=True)[0], "FAIL")
            self.assertEqual(Command()._check_email(require_prod=False)[0], "OK")

    def test_recent_events_counts_failures_without_addresses(self):
        events = {
            "events": [
                {"event": "delivered", "email": "a@example.com"},
                {"event": "error", "reason": "sender not valid", "email": "b@example.com"},
            ]
        }
        with mock.patch.object(email_status, "_get", return_value=events):
            by_type, reasons = email_status.recent_events(30)
        self.assertEqual(by_type, {"delivered": 1, "error": 1})
        self.assertEqual(reasons, {"error: sender not valid": 1})

    def test_send_email_without_key_reports_failure(self):
        with (
            mock.patch.dict(os.environ, {"BREVO_API_KEY": ""}),
            self.assertLogs("events.email_service", "ERROR") as logs,
        ):
            self.assertFalse(send_email("a@example.com", "s", "<p>h</p>"))
        self.assertIn("BREVO_API_KEY is not set", logs.output[0])
