# Deploying

Code moves from your Mac to GitHub to the server. Data stays on the server.

## Setup

Copy `.deploy.env.example` to `.deploy.env` in the main checkout and fill in the
server and SSH key. Save the server's verified host key in `.deploy.known_hosts`
beside it. Both files are git-ignored.

## Everyday flow

```bash
uv run pytest -q
uv run pyright
git push origin main
# wait for the commit's GitHub Actions checks to pass
./deploy.sh
```

GitHub Actions runs `pytest` and `pyright` on every push and pull request
(`.github/workflows/checks.yml`). `deploy.sh` asks GitHub, through `gh`, for the
commit's check runs and stops unless they all finished and passed. Nothing skips
this check, and a commit that fails it can still be merged into `main` but not
deployed. `gh` must be signed in to the repository.

`deploy.sh` then tests the exact commit, uploads it to its own release folder, installs
its locked dependencies, backs up the database, switches `current`, restarts the
app, and checks health. If the check fails, it switches back and exits non-zero.

| Command | What it does |
|---|---|
| `./deploy.sh` | Deploy `origin/main` |
| `./deploy.sh <commit>` | Deploy a commit already on `origin/main` |
| `./deploy.sh --dry-run` | Run the checks and show what would change |
| `./deploy.sh --status` | Show the running release and health |
| `./deploy.sh --rollback` | Switch back to the previous release |

The server keeps the last 5 releases, plus the current and previous ones, and the
last 10 pre-deploy database backups in `/var/backups/stock-ontology`.

## What a deploy does not do

- It does not restart the worker. Run `systemctl restart stock-ontology-worker`
  after each deploy and rollback. The first worker setup is in
  [worker.md](worker.md).
- It never writes to the database or notes. A rollback restores code only.
- It does not adopt registry changes. When it prints a registry notice, review the
  change. On a database that has applied no registry, run `registry-apply` on the
  server. On one that has applied an older registry, `registry-apply` refuses changed
  content with the same version: first raise the version in a copy of the new file,
  run `registry-publish` on that copy, then run `registry-apply`.
- Once a database has adopted a registry that rewords a facet definition, older code
  can't open it. Apply such a change only when no rollback is planned.
- It does not run ingest or `repair`.
- Its backups stay on the server, so they do not protect against losing the server.
