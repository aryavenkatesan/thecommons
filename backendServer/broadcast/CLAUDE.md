# Broadcast rules

Sends events out to other calendars. Source of truth: [docs/broadcast.md](../../docs/broadcast.md).

- To add a calendar, use the `add-broadcast-site` skill. New adapters extend `ExtensionOnlyAdapter`: a list of fields and no browser code.
- Import nothing from the other apps. The town and category lists here are separate copies on purpose.
- An adapter only uses values from `CanonicalEvent` or constants in its own file. No invented text, no AI calls, no captcha solving.
- Never click Submit on a real calendar while testing. A person does that.
- Leave out hidden "leave this blank" fields. They are spam traps, and filling one gets us blocked.
- No database calls inside `sync_playwright`. Load the data first, then open the browser.
- The worker handles one job at a time, and crash recovery depends on it.

## One site, several files

`tests/test_site_contract_fast.py` checks that these agree and names the file to fix:

| File | Must contain |
|---|---|
| `adapters/<site>.py` and `adapters/__init__.py` | the adapter, registered |
| `broadcastExtension/manifest.json` | the site's host in `host_permissions` |
| `broadcastWeb/src/components/SitePicker.tsx` | the site in `COMING_SOON` only if it has no recipe |
| `broadcastExtension/content.js` | a handler for every field type used |
