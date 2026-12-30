# Live server rules

This folder configures production. Source of truth: [DEPLOY.md](../DEPLOY.md).

- Merging to `main` deploys by itself: it builds, backs up the database, runs migrations, restarts and checks the site.
- Change something here only when the person asked for a server change. No feature, UI or account-field work needs it.
- Never delete the `auth.thecommons.town` block in the nginx config. Sign-in on every site depends on it.
- On the server, always use `docker compose -f docker-compose.yml`. Without `-f` it loads the local development settings.
- If a deploy fails, read the failing step in GitHub Actions and report it before trying a fix.
