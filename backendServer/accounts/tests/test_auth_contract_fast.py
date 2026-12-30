"""Sign-up lives in Next.js and writes one row into a table Django migrates.
These tests hold the two sides together, since nothing at runtime reports a
mismatch: the sign-up hook logs the error and carries on, leaving an account
with no profile.
"""

import pathlib
import re

from django.db import models
from django.test import SimpleTestCase, tag

from accounts.models import (
    BetterAuthAccount,
    BetterAuthJwks,
    BetterAuthSession,
    BetterAuthUser,
    BetterAuthVerification,
    UserProfile,
)
from accounts.serializers import EditableProfileSerializer

WEB = pathlib.Path(__file__).resolve().parents[3] / "theCommonsWeb" / "src"
MIRRORS = [
    BetterAuthUser,
    BetterAuthSession,
    BetterAuthAccount,
    BetterAuthVerification,
    BetterAuthJwks,
]


@tag("fast")
class SignupContractTest(SimpleTestCase):
    def test_signup_insert_covers_every_required_profile_column(self):
        source = (WEB / "lib" / "auth.ts").read_text()
        match = re.search(r"INSERT INTO public\.events_userprofile \(([^)]*)\)", source)
        assert match, "sign-up INSERT not found in auth.ts; update this test's parser"
        inserted = {c.strip() for c in match.group(1).split(",")}

        columns = {f.column: f for f in UserProfile._meta.local_concrete_fields}
        self.assertLessEqual(inserted, set(columns), "auth.ts inserts a column that doesn't exist")
        for name, field in columns.items():
            if field.primary_key or field.null or field.db_default is not models.NOT_PROVIDED:
                continue
            self.assertIn(
                name,
                inserted,
                f"UserProfile.{field.name} would break sign-up: Django's default= is not a "
                f"database default, and Next.js inserts this row directly. "
                f"Use db_default= on the field.",
            )


@tag("fast")
class BetterAuthMirrorTest(SimpleTestCase):
    def test_mirrors_are_never_managed_by_django(self):
        for model in MIRRORS:
            self.assertFalse(model._meta.managed, f"{model.__name__} must stay managed = False")

    def test_mirror_columns_match_the_better_auth_schema(self):
        source = (WEB / "lib" / "auth-schema.ts").read_text()
        for model in MIRRORS:
            table = model._meta.db_table.rpartition('"')[2]
            match = re.search(rf"neonAuth\.table\('{table}', \{{(.*?)\n\}}\)", source, re.S)
            assert match, f"table {table} not found in auth-schema.ts"
            theirs = set(re.findall(r"^    \w+: \w+\('(\w+)'\)", match.group(1), re.M))
            ours = {f.column for f in model._meta.local_concrete_fields}
            self.assertEqual(ours, theirs, f"{model.__name__} and auth-schema.ts disagree")


@tag("fast")
class EditableProfileContractTest(SimpleTestCase):
    def test_frontend_type_lists_the_same_fields(self):
        source = (WEB / "services" / "profileService.ts").read_text()
        match = re.search(r"interface EditableProfileFields \{(.*?)\n\}", source, re.S)
        assert match, "EditableProfileFields not found in profileService.ts"
        self.assertEqual(
            set(re.findall(r"^    (\w+)\??:", match.group(1), re.M)),
            set(EditableProfileSerializer.Meta.fields),
        )
