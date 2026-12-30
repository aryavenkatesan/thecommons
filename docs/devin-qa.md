# QA with Devin

Devin tests a change in a real browser and reports back. Claude writes the test steps
and fixes what Devin finds. A person reviews the screenshots and merges.

In Claude, say "get Devin to QA this" or run `/devin-qa`.

## Paste-in prompts

These work without connecting GitHub, because the repo is public. Change `main` to the
branch you want tested. When Devin finishes, give its report and `broadcast-qa.html` to
Claude, which turns the screenshots into a page you can review.

**Broadcast extension**

```
Clone https://github.com/gatherstead/thecommons and check out the branch main.
Follow .agents/skills/commons-qa/SKILL.md exactly.
Run only the broadcast extension check, on every supported site.
Never submit a form on a third-party site.
Finish with the report in the skill's format, and attach broadcast-qa.html.
Don't change any code or open a pull request.
```

**Main site**

```
Clone https://github.com/gatherstead/thecommons and check out the branch main.
Follow .agents/skills/commons-qa/SKILL.md exactly.
Test the main site:
1. <step> — expect <result>
Finish with the report in the skill's format, and attach a screenshot for every check.
Don't change any code or open a pull request.
```

## From a pull request

Once Devin's GitHub app is installed on the repo, a comment on an open pull request that
starts with `/devin` starts a session, and Devin replies there. The commenter needs write
access to the repo and a GitHub login linked to their Devin account.
See [Devin's GitHub docs](https://docs.devin.ai/integrations/gh).

## What makes it safe

| Risk | What prevents it |
|---|---|
| A test event lands on a real calendar | `backendServer/broadcast/qa_guard/` blocks every POST, PUT, PATCH and DELETE in the test browser, and cancels form submits. Each run proves that on a local mock form first, and stops if anything gets through |
| Tests touch real data | `scripts/qa-stack.sh` always uses a local database with made-up data and overrides any `.env` values |
| Real emails go out | The email key is blanked |
| An untested change ships | A person merges. Devin and Claude don't |

The guard also blocks a site that loads its choices with POST. The report lists every
blocked request, so an empty field next to a blocked request may be the guard and not a bug.

## What it covers

Every site with an extension recipe: `uv run python manage.py check_recipes` lists them.
A newly added site is covered automatically once its adapter has `recipe_fields`.
Captchas and the final submit are always left to a person.

Files: `scripts/qa-setup.sh`, `scripts/qa-stack.sh`, `.devin/blueprint.yaml`,
`.agents/skills/commons-qa/SKILL.md`, `broadcast/management/commands/qa_broadcast_fill.py`.
