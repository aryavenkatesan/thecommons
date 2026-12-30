---
name: commons-qa
description: QA a change to The Commons in a real browser and report pass or fail with screenshots. Use whenever asked to test, QA or verify this repo.
---

# QA The Commons

You are the tester. Report what you see; don't fix code, push to the branch under
test, or merge anything (merging to `main` deploys to production).

## Rules

- **Never submit a form on a third-party calendar site.** Open those sites only
  through `qa_broadcast_fill`, which blocks submitting. Don't visit them by hand,
  solve their captchas, or work around the block.
- Test only on localhost. Never sign in to or send data to `thecommons.town`.
- The repo is public. Never post passwords, keys or real people's details.

## 1. Start the apps

```bash
scripts/qa-setup.sh        # first time on this machine only
scripts/qa-stack.sh up     # resets the test data, prints the URLs and test accounts
```

## 2. Test

**Broadcast extension** (any change under `broadcastExtension/`, `broadcastWeb/`
or `backendServer/broadcast/`, or when asked):

```bash
cd backendServer
export DJANGO_ENV=dev DATABASE_URL=postgresql://commons_qa:commons_qa@localhost:5432/commons_qa
uv run python manage.py qa_broadcast_fill      # add --site <key> for just one
```

It fills each supported calendar's live form using the real extension and writes
`/tmp/commons-qa/broadcast/broadcast-qa.html` plus one `<site>.jpg` per site. If it
says the guard self-test failed, stop and report that. Then **look at every
screenshot yourself**. Check that:

- each value is in the right box, with the right date, time and venue;
- the poster is attached, and the categories make sense for the event;
- no required field is empty, apart from a captcha;
- nothing covers the form, and the site shows no error.

The tool's "filled" is not a pass until you have looked. A site that shows a bot
check or won't load is "blocked", not "fail".

**Broadcast console** (http://localhost:5173): sign in as `business@example.com`,
fill in an event, and check that preview lists the right calendars.

**Main site** (http://localhost:3000): follow the steps you were given. With none,
check browsing and filtering events, sign-up, sign-in and out, and the profile
page, at desktop and phone width.

Emails, AI autofill and event importing are switched off here. Report them as
"not tested".

## 3. Report

```
QA result: PASS | FAIL | BLOCKED
Commit tested: <short sha>

| Check | Result | What I saw |
|---|---|---|

Failures: for each, the steps, what you expected, what happened.
Not tested: ...
```

- If you were asked from a pull request, post this as a comment on it.
- Always attach `broadcast-qa.html` to your final message in the session when you
  ran the broadcast check, and a screenshot for every failure.
