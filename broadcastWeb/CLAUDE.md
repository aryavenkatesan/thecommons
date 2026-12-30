# Broadcast website rules

Loaded automatically when you work in this folder. Full map: [AGENTS.md](AGENTS.md).

- This app has no sign-in form. It sends people to the shared sign-in page and back.
- The town, category and field-type lists in `src/models/broadcastModels.ts` are copies of the backend's. A backend test fails if they differ.
- `COMING_SOON` in `SitePicker.tsx` lists the calendars the extension cannot fill yet.
- Show a calendar as filled only after the extension confirms it, never just because the tab opened.
- `src/styles/tokens.css` is a copy of the main site's colours and fonts. Change both together.
- Before you finish: `pnpm test && pnpm build`.
