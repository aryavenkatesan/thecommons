from unittest import mock

from django.test import TestCase, tag

from accounts.models import UserProfile
from events.tests.factories import make_user
from newsletter.models import NewsletterSubscriber


@tag("db")
class MeEndpointTest(TestCase):
    def setUp(self):
        self.user = make_user(primary_city="carrboro", address="1 Main St")
        patcher = mock.patch(
            "backend.jwt_auth.verify_better_auth_jwt", return_value={"sub": str(self.user.id)}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _patch(self, **body):
        return self.client.patch(
            "/auth/me", body, content_type="application/json", headers={"Authorization": "Bearer x"}
        )

    def test_get_returns_the_full_profile(self):
        NewsletterSubscriber.objects.create(email=self.user.email, frequency="WEEKLY")
        body = self.client.get("/auth/me", headers={"Authorization": "Bearer x"}).json()
        self.assertEqual(
            body,
            {
                "id": str(self.user.id),
                "email": self.user.email,
                "business_name": "Test",
                "user_type": "LOCAL",
                "primary_city": "carrboro",
                "address": "1 Main St",
                "email_preference": "WEEKLY",
                "personalize_digest": True,
                "tags": [],
            },
        )

    def test_patch_changes_only_what_was_sent(self):
        response = self._patch(primary_city="pittsboro")
        self.assertEqual(response.status_code, 200)
        profile = UserProfile.objects.get(user=self.user)
        self.assertEqual((profile.primary_city, profile.address), ("pittsboro", "1 Main St"))

    def test_patch_can_clear_a_field(self):
        self.assertEqual(self._patch(primary_city="").json()["primary_city"], "")

    def test_patch_syncs_newsletter_preference_and_tags(self):
        body = self._patch(email_preference="monthly", tags=["Music"]).json()
        self.assertEqual((body["email_preference"], body["tags"]), ("MONTHLY", ["music"]))
        self.assertEqual(
            NewsletterSubscriber.objects.get(email=self.user.email).frequency, "MONTHLY"
        )

    def test_invalid_value_is_rejected_and_saves_nothing(self):
        response = self._patch(primary_city="x" * 101, address="2 Oak St", tags=["music"])
        self.assertEqual(response.status_code, 400)
        profile = UserProfile.objects.get(user=self.user)
        self.assertEqual((profile.address, profile.tags.count()), ("1 Main St", 0))

    def test_read_only_identity_cannot_be_patched(self):
        self._patch(email="other@example.com", id="nope")
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.email, "other@example.com")
