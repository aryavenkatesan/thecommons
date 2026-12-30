---
name: change-ui
description: Change how the website looks or reads without affecting how it works. Use when the user wants to change text, colours, spacing, layout, a page, a button or a component on the main site or the broadcast site.
---

# Change the UI

1. **Find the page.** The routes table is in [`theCommonsWeb/AGENTS.md`](../../../theCommonsWeb/AGENTS.md). The broadcast site is `broadcastWeb/`.
2. **Run it** (`pnpm dev` in that folder) and look at the page before changing it.
3. **Choose the smallest change.**
   - Wording: edit the text in the page or component.
   - One place: edit that component.
   - Every button, input or modal: edit `src/components/ui/`, and list the pages it affects.
   - A colour or font everywhere: edit `globals.css` and copy the change to `broadcastWeb/src/styles/tokens.css`.
4. **Stay in the visual layer.** Edit pages, components and CSS. If the change seems to need `src/lib/`, `src/services/`, `useAuth` or the backend, it is not a UI change. Say so, and explain what else is involved.
5. **Keep the newspaper look.** If the request conflicts with [`CODING_STYLE.md`](../../../CODING_STYLE.md) (a gradient, a pill button), say so once and offer the closest version that fits. The user decides.
6. **Check it.** Look at it at phone width and desktop width. Buttons need a visible label or `aria-label`, and images need `alt`. Then run `pnpm test && pnpm build`, plus `pnpm lint` in `theCommonsWeb`.
7. Show the user a before and after, then use `ship-change`.

If a test fails because it looks for text you changed on purpose, update that text in the test. If it fails for any other reason, the change broke something: fix the change.
