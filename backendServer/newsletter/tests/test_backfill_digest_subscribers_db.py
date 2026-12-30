from io import StringIO

from django.core.management import call_command
from django.test import TestCase, tag

from events.tests.factories import make_user
from newsletter.models import NewsletterSubscriber


@tag("db")
class BackfillDigestSubscribersTests(TestCase):
    def setUp(self):
        make_user(email="Weekly@example.com", email_preference="WEEKLY")
        make_user(email="monthly@example.com", email_preference="MONTHLY")
        make_user(email="never@example.com", email_preference="NEVER")
        make_user(email="left@example.com", email_preference="WEEKLY")
        NewsletterSubscriber.objects.create(email="left@example.com", is_active=False)

    def _run(self, *args):
        out = StringIO()
        call_command("backfill_digest_subscribers", *args, stdout=out)
        return out.getvalue()

    def test_default_run_changes_nothing(self):
        self.assertIn("WEEKLY accounts missing from the list: 1", self._run())
        self.assertEqual(NewsletterSubscriber.objects.count(), 1)

    def test_apply_adds_only_opted_in_accounts_without_a_row(self):
        self._run("--apply")
        rows = set(NewsletterSubscriber.objects.values_list("email", "frequency", "is_active"))
        self.assertEqual(
            rows,
            {
                ("weekly@example.com", "WEEKLY", True),
                ("monthly@example.com", "MONTHLY", True),
                ("left@example.com", "WEEKLY", False),
            },
        )
        self.assertIn("WEEKLY accounts missing from the list: 0", self._run())
