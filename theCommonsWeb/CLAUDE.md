# Main website rules

Loaded automatically when you work in this folder. Full map: [AGENTS.md](AGENTS.md). For visual changes, use the `change-ui` skill.

## Look and feel

It is a printed newspaper: serif type, cream paper, ink rules. No gradients, soft shadows, rounded cards or pill buttons.

- Colours come from `var(--color-*)` in `src/app/globals.css`. Never write a hex value in a component.
- Changing a value in `globals.css` changes every page. Copy the same change to `broadcastWeb/src/styles/tokens.css`.
- Reuse `src/components/ui/` before building a new button, input or modal.

## Where code goes

- Pages in `src/app/` arrange components. They do not call `fetch`.
- Calls to the backend live in `src/services/`. Shared state and data loading live in `src/hooks/`.
- Convert backend data to frontend types in the service, not in a component.

## Do not touch for a UI change

`src/lib/auth.ts`, `auth-schema.ts`, `auth-client.ts`, `db.ts`, `redirect-allowlist.ts`, `src/hooks/useAuth.tsx` and `src/app/api/auth/`. These are sign-in for this site **and** the broadcast site. Components read the signed-in user with `useAuth()` and nothing else. To store something new about a user, use the `add-account-field` skill.

## Before you finish

```bash
pnpm lint && pnpm test && pnpm build
```

Use pnpm, never npm. `NEXT_PUBLIC_` variables are visible to everyone, so never put a secret in one.
