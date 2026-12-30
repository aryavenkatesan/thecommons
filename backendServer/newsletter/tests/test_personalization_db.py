from datetime import timedelta
from unittest import mock

from django.db import connection
from django.test import TestCase, tag
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from events.models import Event, Tag
from events.tests.factories import make_event, make_town, make_user
from newsletter import tasks
from newsletter.models import InterestScore, NewsletterSubscriber
from newsletter.personalization import (
    event_interests,
    purge_stale_scores,
    record_activity,
    split_picks,
)

SEND = "newsletter.tasks.send_email"


def make_reader(subscribed=True, **profile_kwargs):
    user = make_user(**profile_kwargs)
    if subscribed:
        NewsletterSubscriber.objects.create(email=user.email, frequency="WEEKLY")
    return user


def open_event(profile, event, times=1):
    for _ in range(times):
        record_activity(profile, "open", event_interests(event))


@tag("db")
class SignupHookCompatibilityTests(TestCase):
    def test_raw_insert_without_the_new_column_defaults_to_on(self):
        """theCommonsWeb/src/lib/auth.ts creates profiles with this exact SQL and
        swallows failures, so a NOT NULL column with no DB default would silently
        leave every new account without a profile."""
        user = make_user()
        UserProfile.objects.filter(user=user).delete()
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO public.events_userprofile "
                "(uuid, user_id, user_type, primary_city, address, email_preference) "
                "VALUES (gen_random_uuid(), %s, 'LOCAL', '', '', 'NEVER')",
                [user.id],
            )
        self.assertTrue(UserProfile.objects.get(user=user).personalize_digest)


@tag("db")
class RecordActivityEndpointTests(TestCase):
    def setUp(self):
        self.event = make_event(venue="Cat's Cradle")
        self.event.tags.add(Tag.objects.get_or_create(name="nature")[0])

    def post(self, user, **body):
        with mock.patch(
            "backend.jwt_auth.verify_better_auth_jwt", return_value={"sub": str(user.id)}
        ):
            return self.client.post(
                reverse("newsletter-activity"),
                body,
                content_type="application/json",
                headers={"Authorization": "Bearer t"},
            )

    def scores(self, user):
        rows = InterestScore.objects.filter(profile=user.profile)
        return {(r.kind, r.key): round(r.score, 2) for r in rows}

    def test_signed_out_is_rejected(self):
        resp = self.client.post(
            reverse("newsletter-activity"),
            {"action": "open", "event": str(self.event.uuid)},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(InterestScore.objects.count(), 0)

    def test_open_then_ticket_accumulates(self):
        user = make_reader()
        for action in ("open", "ticket"):
            resp = self.post(user, action=action, event=str(self.event.uuid))
            self.assertEqual(resp.status_code, 204)
        self.assertEqual(
            self.scores(user),
            {
                ("TAG", "nature"): 5.0,
                ("TOWN", "carrboro"): 5.0,
                ("VENUE", "cat's cradle"): 5.0,
                ("OPENS", ""): 1.0,
            },
        )

    def test_filter_records_only_that_facet(self):
        user = make_reader()
        self.post(user, action="filter", town="carrboro")
        self.assertEqual(self.scores(user), {("TOWN", "carrboro"): 1.0})

    def test_unknown_activity_is_400(self):
        user = make_reader()
        for body in (
            {"action": "open", "event": "not-a-uuid"},
            {"action": "open", "event": "00000000-0000-0000-0000-000000000000"},
            {"action": "filter", "town": "atlantis"},
            {"action": "dance"},
        ):
            self.assertEqual(self.post(user, **body).status_code, 400, body)

    def test_nothing_recorded_when_switched_off_or_not_subscribed(self):
        for user in (make_reader(personalize_digest=False), make_reader(subscribed=False)):
            resp = self.post(user, action="open", event=str(self.event.uuid))
            self.assertEqual(resp.status_code, 204)
        self.assertEqual(InterestScore.objects.count(), 0)

    def test_switching_off_erases_scores(self):
        user = make_reader()
        open_event(user.profile, self.event)
        with mock.patch(
            "backend.jwt_auth.verify_better_auth_jwt", return_value={"sub": str(user.id)}
        ):
            resp = self.client.patch(
                reverse("auth-me"),
                {"personalize_digest": False},
                content_type="application/json",
                headers={"Authorization": "Bearer t"},
            )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()["personalize_digest"])
        self.assertEqual(InterestScore.objects.count(), 0)


@tag("db")
class SplitPicksTests(TestCase):
    def setUp(self):
        self.cary = make_town("cary", "Cary")
        self.nature = Tag.objects.get_or_create(name="nature")[0]
        for i in range(8):
            make_event(f"Carrboro {i}", days_offset=1, venue=f"Hall {i}")
        self.liked = make_event("Cary Hike", town=self.cary, days_offset=3, venue="Bond Park")
        self.liked.tags.add(self.nature)

    def events(self):
        return list(Event.objects.select_related("town").prefetch_related("tags").order_by("date"))

    def split(self, profile):
        events = self.events()
        picks, rest, reason = split_picks(events, profile)
        self.assertCountEqual(picks + rest, events)
        return [e.title for e in picks], reason

    def test_activity_picks_matching_events(self):
        profile = make_reader(primary_city="carrboro").profile
        open_event(profile, self.liked, times=3)
        self.assertEqual(self.split(profile), (["Cary Hike"], "activity"))

    def test_little_activity_falls_back_to_profile_town(self):
        profile = make_reader(primary_city="cary").profile
        open_event(profile, self.events()[0], times=2)
        self.assertEqual(self.split(profile), (["Cary Hike"], "town"))

    def test_no_activity_and_no_town_changes_nothing(self):
        self.assertEqual(self.split(make_reader().profile), ([], ""))

    def test_switched_off_changes_nothing(self):
        profile = make_reader(primary_city="cary", personalize_digest=False).profile
        self.assertEqual(self.split(profile), ([], ""))

    def test_no_account_changes_nothing(self):
        self.assertEqual(self.split(None), ([], ""))

    def test_recurring_event_takes_one_slot(self):
        for day in range(1, 5):
            make_event("Cary Hike", town=self.cary, days_offset=day, venue="Bond Park")
        profile = make_reader(primary_city="cary").profile
        self.assertEqual(self.split(profile)[0], ["Cary Hike"])

    def test_old_activity_fades_then_is_ignored_and_purged(self):
        profile = make_reader().profile
        open_event(profile, self.liked, times=3)
        InterestScore.objects.update(updated_at=timezone.now() - timedelta(days=30))
        record_activity(profile, "filter", [("TOWN", "cary")])
        self.assertAlmostEqual(
            InterestScore.objects.get(kind="TOWN", key="cary").score, 4.0, places=2
        )
        InterestScore.objects.update(updated_at=timezone.now() - timedelta(days=91))
        self.assertEqual(self.split(profile), ([], ""))
        purge_stale_scores()
        self.assertEqual(InterestScore.objects.count(), 0)


@tag("db")
class PersonalizedDigestEmailTests(TestCase):
    def setUp(self):
        cary = make_town("cary", "Cary")
        for i in range(4):
            make_event(f"Carrboro {i}")
        self.liked = make_event("Cary Hike", town=cary, days_offset=3, venue="Bond Park")

    def send(self):
        with mock.patch(SEND, return_value=True) as send:
            tasks.fan_out_weekly_digest()
        return {call.args[0]: call.args[2] for call in send.call_args_list}

    def test_picks_lead_the_email_and_every_event_appears_once(self):
        user = make_reader()
        open_event(user.profile, self.liked, times=3)
        html = self.send()[user.email]
        self.assertLess(html.index("Picked for you"), html.index("Cary Hike"))
        self.assertLess(html.index("Cary Hike"), html.index("More events this week"))
        self.assertIn("/profile#digest", html)
        for title in ["Cary Hike", *(f"Carrboro {i}" for i in range(4))]:
            self.assertEqual(html.count(title), 1, title)

    def test_email_only_subscriber_gets_the_plain_digest(self):
        NewsletterSubscriber.objects.create(email="anon@example.com", frequency="WEEKLY")
        html = self.send()["anon@example.com"]
        self.assertNotIn("Picked for you", html)
        self.assertIn("Events this week", html)

    def test_task_queued_before_deploy_still_sends(self):
        with mock.patch(SEND, return_value=True) as send:
            tasks.send_one_digest("old@example.com", [], "tok", "WEEKLY")
        send.assert_called_once()


@tag("db")
class DigestSettingAndSubscriptionTests(TestCase):
    def patch(self, user, body):
        with mock.patch(
            "backend.jwt_auth.verify_better_auth_jwt", return_value={"sub": str(user.id)}
        ):
            return self.client.patch(
                reverse("auth-me"),
                body,
                content_type="application/json",
                headers={"Authorization": "Bearer t"},
            )

    def test_saving_the_profile_keeps_an_unsubscribe_made_by_email(self):
        user = make_reader(email_preference="WEEKLY")
        NewsletterSubscriber.objects.filter(email=user.email).update(is_active=False)

        response = self.patch(user, {"personalize_digest": False})

        self.assertEqual(response.json()["email_preference"], "NEVER")
        self.assertFalse(NewsletterSubscriber.objects.get(email=user.email).is_active)

    def test_saving_the_profile_keeps_a_subscription_made_on_the_public_form(self):
        user = make_reader(email_preference="NEVER")

        response = self.patch(user, {"personalize_digest": False})

        self.assertEqual(response.json()["email_preference"], "WEEKLY")
        self.assertTrue(NewsletterSubscriber.objects.get(email=user.email).is_active)

    def test_changing_the_frequency_still_changes_the_subscription(self):
        user = make_reader()
        self.patch(user, {"email_preference": "NEVER"})
        self.assertFalse(NewsletterSubscriber.objects.get(email=user.email).is_active)
        self.patch(user, {"email_preference": "MONTHLY"})
        subscriber = NewsletterSubscriber.objects.get(email=user.email)
        self.assertEqual((subscriber.is_active, subscriber.frequency), (True, "MONTHLY"))
