---
name: add-account-field
description: Add a field to user accounts or business listings, including the database migration. Use when the user wants to store something new about people or businesses, says "add a field to profiles", "collect phone number at signup", "add a column", "run a migration", or asks for an auth-related field.
---

# Add an account field

First decide where it goes, using the table in [`accounts/CLAUDE.md`](../../../backendServer/accounts/CLAUDE.md). If the answer is `neon_auth`, stop and explain.

Tell the user in one sentence what you will store, who can see it, and whether people can leave it empty. Existing accounts will start with it empty, so the field must allow that.

## A field on every account (`UserProfile`)

1. `backendServer/accounts/models.py`: add the field with **`db_default`**, not `default`.
   ```python
   phone = models.CharField(max_length=30, blank=True, db_default="")
   ```
2. `backendServer/accounts/serializers.py`: add the name to `EditableProfileSerializer.Meta.fields`. `/auth/me` now returns, validates and saves it. If changing the field should also trigger something else, handle it in `views.me` instead.
3. `theCommonsWeb/src/services/profileService.ts`: add it to `EditableProfileFields`.
4. `theCommonsWeb/src/app/profile/page.tsx`: show it. This page has separate layouts for business/venue accounts and for local accounts, so check whether both need it. Copy how `primary_city` is loaded, compared and saved.
5. `backendServer/accounts/tests/test_me_db.py`: add the field to the expected profile, plus one test that saves it.

Do not edit the sign-up code in `auth.ts`. `db_default` covers new accounts. If the user wants the question asked **during** sign-up, add the field as above first, then discuss it, because that does change sign-in code.

## A field on business listings (`BusinessProfile`)

Same idea: the model, `BusinessProfileSerializer.Meta.fields`, `theCommonsWeb/src/models/businessModels.ts`, the dashboard form, and a test in `test_business_api.py`. `default=` is fine here because only Django writes this table.

## Migrate

Check that `DATABASE_URL` in `backendServer/.env` is the development branch, not production ([docs/dev-db-isolation.md](../../../docs/dev-db-isolation.md)). If you cannot tell, ask. Never print the value.

```bash
cd backendServer
uv run python manage.py makemigrations accounts
uv run python manage.py migrate
```

Read the generated file. It should contain one `AddField` and nothing else. If it mentions `BetterAuth` or removes something, delete the new file and find out why.

Never run a migration against the live database. It happens by itself, after a backup, when the pull request is merged.

## Check it

```bash
DJANGO_SETTINGS_MODULE=backend.settings.test uv run python manage.py test accounts
cd ../theCommonsWeb && pnpm lint && pnpm test && pnpm build
```

Then have the user create a new account locally, set the field on their profile, and reload the page. Use `ship-change` when it looks right.
