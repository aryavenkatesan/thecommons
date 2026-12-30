---
description: Get Devin to QA a pull request or the broadcast extension, then act on what it finds
---

# Devin QA

Input, `$ARGUMENTS`: a PR number, a branch, or empty (the current branch).
Read `docs/devin-qa.md` first.

1. **Write the test steps.** Read the diff and turn it into short numbered steps a
   tester can follow in a browser, each with its expected result. If the diff touches
   `broadcastExtension/`, `broadcastWeb/` or `backendServer/broadcast/`, include
   "Run the broadcast extension check".
2. **Send them.**
   - Devin's GitHub app is connected and there is an open PR: comment on it, starting
     with `/devin Follow .agents/skills/commons-qa/SKILL.md to QA this pull request.`
     and then the steps. The repo is public, so no private details.
   - Otherwise: give the user the prompt from `docs/devin-qa.md`, with the branch and
     steps filled in, to paste into Devin.
3. **Act on the report.** Reproduce each failure before you change anything. Fix it on
   the same branch, then ask for a retest of only what failed. After two failed
   retests of the same thing, stop and ask the user.
4. **Show the screenshots.** When you get `broadcast-qa.html`, look at it, then publish
   it as a private artifact and give the user the link. List any site that is not
   "filled" and say why.

Never merge on Devin's say-so. A person merges, because `main` deploys to production.
