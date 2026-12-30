# Browser extension rules

Plain JavaScript with no build step. Setup and store upload: [README.md](README.md).

- It never clicks Submit and never solves a captcha.
- It stays asleep until the broadcast site messages it. Never add `content_scripts` or `<all_urls>`.
- Adding a calendar needs one line in `host_permissions` and usually no other change here. Use the `add-broadcast-site` skill.
- A new field type needs three edits: `HANDLERS` in `content.js`, `RECIPE_FIELD_TYPES` in `backendServer/broadcast/adapters/base.py`, and `RecipeFieldType` in `broadcastWeb/src/models/broadcastModels.ts`.
- `ALLOWED_ORIGINS` in `background.js` and `externally_connectable` in `manifest.json` must match.
- Do not remove the `localhost` hosts. `extensionzipper.sh` strips them when it packages the extension.

**Merging does not release the extension.** After any change here, raise `version` in `manifest.json` and tell the person that someone must run `./extensionzipper.sh` and upload the zip to the Chrome Web Store. If `host_permissions` changed, Google reviews it again and each user has to accept the new permission.
