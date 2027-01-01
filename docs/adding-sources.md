# Event sources: check them, turn dead ones off, add new ones

Event sources are the sites The Commons pulls events in from. Which ones are on is
stored in the production database, so someone with access to the server has to run the
commands below. Run them from the project folder on the server (`/home/ubuntu/thecommons`),
after this code is deployed.

The quickest check needs no server access: open **Ingestion Health** in the admin site.
It lists every source, whether it is really bringing in events, and what to do if not.

## 1. See what is live

```bash
docker compose -f docker-compose.yml exec backend python manage.py list_sources
```

This changes nothing. A line starting with `!` is a problem:

| It says | What to do |
|---|---|
| `its scraper '…' no longer exists in the code` | Step 2 turns it off |
| `same address as source N` | Turn one of the two off in the admin site, under Event sources |
| `last run failed` / `last run refused` | See [When a site blocks us](#when-a-site-blocks-us) |
| `nothing new since …` | Open the site. If it lists upcoming events, our scraper needs fixing. If it doesn't, nothing is wrong |

## 2. Turn off dead sources and add missing ones

Look at the plan first, then carry it out:

```bash
docker compose -f docker-compose.yml exec scrape-worker python manage.py sync_sources
docker compose -f docker-compose.yml exec scrape-worker python manage.py sync_sources --apply
```

Each run adds at most three sources. The command fetches each one from the server first
and adds it only if events come back. It never deletes a source, never edits one that
already exists, and never turns one back on. Running it again is safe.

Use `scrape-worker` as written: it is the only container with a browser.

**Wait three days before adding the next batch.** The server checks a third of the sources
each night. Then run `list_sources` again: each new source should show a last run of `ok`.
Look at a few of its events on the site for the right town, date and time, and for
duplicates of events we already had.

## 3. Add a site that isn't in the list

1. If the site has a calendar feed (an `.ics` or "subscribe" link), no code is needed for
   it. Otherwise it needs a scraper; the `/source-creation` skill builds one.
2. Add an entry to `CATALOG` in `backendServer/ingestion/source_catalog.py`. Set
   `default_town` only if the site covers a single town.
3. Deploy, then repeat step 2 above.

Don't use `seed_sources --force` on the server. It switches on every scraper at once,
including ones that are off for a reason.

## Events left out for having no town

Ingestion Health says when a source has several of these. If the source covers one town:

1. In the admin site, open the source under Event Sources and set its **Default town**.
2. Put the left-out events back in the queue. Events that still match no town stay out:

   ```bash
   docker compose -f docker-compose.yml exec backend python manage.py reopen_skipped_towns
   ```

3. In the admin site, open **Publish Approved** and press the button.

## When a site blocks us

Some sites check visitors for bots and refuse our server. We don't work around those
checks. Ask the site's owner for a calendar feed, or to allow our server. Until then, open
the source in the admin site and fill in **Blocked reason**, so that its failures aren't
mistaken for new ones, or turn it off.
