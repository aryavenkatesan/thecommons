---
name: add-broadcast-site
description: Add a calendar website that the broadcast extension can fill in. Use when the user wants the extension to work on a new site, says "add this calendar", "support this website in broadcast", or gives the URL of an event submission form. Not for sites we collect events from; that is source-creation.
---

# Add a calendar the extension can fill

You need the URL of the page with the event submission form. If the user gave a homepage, find the "submit an event" page.

## 1. Check that the site can work

Open the form. Stop and tell the user in plain words if it needs an account, or if it blocks automated visits. Those sites are listed as "coming soon": register an adapter with no `recipe_fields` and add its key to `COMING_SOON` in `broadcastWeb/src/components/SitePicker.tsx`. A captcha is fine, because a person solves it.

## 2. Capture the form

```bash
cd backendServer
uv run python manage.py scaffold_adapter --url <form url> --key <site_key>
```

This writes `schema.json`, `page.png` and `adapter.py.draft` to `broadcast/adapters/_scaffold/<site_key>/`. Look at the screenshot. If it cannot run here, ask the user to run it on their computer.

## 3. Write the adapter

Follow [`_scaffold/SKILL.md`](../../../backendServer/broadcast/adapters/_scaffold/SKILL.md) to turn the draft into `broadcast/adapters/<site_key>.py`.

Ask the user one question if it is not obvious from the site: which towns and which kinds of events does this calendar accept?

## 4. Connect it

1. Register it in `broadcast/adapters/__init__.py`.
2. Add its key to the expected set in `broadcast/tests/test_registry.py`.
3. Add `"https://<exact host>/*"` to `host_permissions` in `broadcastExtension/manifest.json`, and raise `version`.
4. Add it to the recipe-enabled list in `docs/broadcast.md`.

## 5. Check it

```bash
DJANGO_SETTINGS_MODULE=backend.settings.test uv run python manage.py test broadcast --tag=fast
uv run python manage.py check_recipes --live --site <site_key>
```

The second command opens the real form and confirms every field exists. It fills nothing in.

Then have the user try it: reload the extension at `chrome://extensions`, run the broadcast site locally, choose the new calendar, and look at the filled form. **They should not click Submit** unless it is a real event.

## 6. Hand over

Use `ship-change`. Tell the user that merging is not enough: the new extension version has to be uploaded to the Chrome Web Store, and each user has to accept the new site permission.
