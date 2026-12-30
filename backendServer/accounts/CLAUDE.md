# Accounts and sign-in rules

Sign-in is split across two codebases:

- **Better Auth**, in `theCommonsWeb/src/lib/auth.ts`, owns passwords, sessions and the `neon_auth` tables.
- **Django**, here, owns `UserProfile` and `BusinessProfile`, and only verifies the token Better Auth issues.

## Where a new field goes

| The field is about | Put it on |
|---|---|
| Any person with an account | `UserProfile` |
| A business listing | `BusinessProfile` |
| Passwords, sessions or sign-in itself | Stop. This changes `neon_auth`, which Django cannot migrate. Explain that and ask first. |

Follow the `add-account-field` skill for the steps.

## The trap

Sign-up creates the `UserProfile` row from Next.js with raw SQL, so Django's `default=` never applies. A required field with only `default=` makes that insert fail. The error is logged and swallowed, and every new account ends up with no profile. Use `db_default=`:

```python
phone = models.CharField(max_length=30, blank=True, db_default="")
```

`tests/test_auth_contract_fast.py` catches this, and also checks that the `BetterAuth*` mirrors match `auth-schema.ts` and stay `managed = False`.
