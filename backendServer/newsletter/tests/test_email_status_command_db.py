from collections import Counter
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, tag

from newsletter.models import NewsletterSubscriber

COMMAND = "newsletter.management.commands.email_status"


@tag("db")
class EmailStatusCommandTests(TestCase):
    def test_reports_everything_without_printing_addresses(self):
        NewsletterSubscriber.objects.create(email="a@example.com", frequency="WEEKLY")
        out = StringIO()
        history = (Counter(error=2), Counter({"error: sender not valid": 2}))
        with (
            mock.patch(f"{COMMAND}.check_email", return_value=("FAIL", "bad sender")),
            mock.patch(f"{COMMAND}.recent_events", return_value=history),
        ):
            call_command("email_status", stdout=out)

        text = out.getvalue()
        self.assertIn("Brevo: FAIL - bad sender", text)
        self.assertIn("Active WEEKLY subscribers: 1", text)
        self.assertIn("weekly-digest-sunday", text)
        self.assertIn("monthly-digest-first", text)
        self.assertIn("2x error: sender not valid", text)
        self.assertNotIn("a@example.com", text)
