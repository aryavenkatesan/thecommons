---
name: ship-change
description: Take finished work live safely through a branch, checks and a pull request. Use when the user says "ship it", "publish this", "make it live", "push this", "deploy", or a change is finished and needs a pull request.
---

# Ship a change

Merging to `main` puts the change on the live site within minutes. There is no staging site, so the pull request is the last check.

1. **Branch.** If you are on `main`, create a branch. Never push to `main`.
2. **Review the diff.** Every changed file should belong to the request. Undo anything that doesn't. Make sure no `.env` file, password or key is included.
3. **Run the checks** with `/ready-for-main`. Never skip, delete or loosen a test to make it pass. If a test in `test_architecture_fast.py`, `test_site_contract_fast.py` or `test_auth_contract_fast.py` fails, its message names what to fix.
4. **Open a pull request.** In plain language: what changes for visitors, how you checked it, and what could go wrong. Point out any of these, because they deserve a second look:
   - a database migration
   - sign-in files, or anything in `deploy/`, `docker-compose.yml` or `.github/`
   - a change in `broadcastExtension/`, which also needs a Chrome Web Store upload
5. **Wait for the checks to turn green.** If one is red, fix the cause.
6. **Ask the user before merging.** Say that it will go live.
7. **After merging**, watch the deploy job in GitHub Actions, then open the live page and confirm the change.

## If something breaks after merging

Revert first, investigate second. Open a pull request that reverts the merge, and ask the user to merge it. If the change included a migration, do not undo the migration: reverting the code is normally enough, because an extra column is harmless. Tell the user what happened in plain language.
