# Member 4: Deployment

Branch `member4-deploy` (built on `member2-compose`).
Files: `scripts/deploy.sh`, `scripts/rollback.sh`, `scripts/backup.sh`, `scripts/restore.sh`, `ansible/`, `deploy/Caddyfile`, the `caddy` service in `docker-compose.yml`.

## What was built

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | Deploy a given tag to any Linux host over SSH | `scripts/deploy.sh` | Copies config, pulls the tag, restarts, waits for healthy, puts the old tag back if it fails |
| 2 | Prepare a fresh host | `ansible/playbook.yml` | Docker, ufw firewall, `deploy` user, first `.env`, nightly backup cron |
| 3 | Return to the previous tag | `scripts/rollback.sh` | Reads the recorded previous tag and deploys it again |
| 4 | Nightly backup and tested restore | `scripts/backup.sh`, `scripts/restore.sh` | Online SQLite backup, integrity check, 14 days kept |
| 5 | HTTPS with automatic certificates | `deploy/Caddyfile`, profile `proxy` | Caddy gets and renews the certificate for `DOMAIN` |

## What was tested, and what was not

| Tested | How |
|--------|-----|
| Deploy v1, deploy v2, rollback to v1 | Over real SSH into a container running sshd, pulling from a local registry |
| Image that crashes on start, tag that does not exist | Both: exit 1, and the previous version was running again |
| Backup, delete all rows, restore | 5 debates backed up, 0 left, 5 restored |
| Restore from a damaged file, restore without `--yes` | Refused, database unchanged |
| Ansible playbook | Run twice in an Ubuntu 24.04 container with systemd: first 14 changes, second 0 |
| Caddy on `localhost` | HTTPS answers, HTTP redirects, `/metrics` is 404, tokens still stream one by one |

| **Not tested: you must do this** | Why |
|--------|-----|
| Deploy to a real server | No host was available |
| Ansible over SSH on a real VM, and the firewall seen from outside | Same; the container run used a local connection |
| A real Let's Encrypt certificate | Needs a public domain pointing at the host |
| The cron job actually firing at 03:15 | The entry was checked, the night was not waited for |

## Why each choice was made

- **SSH and compose, not Kubernetes.** One host and two containers. The script needs only `ssh`, `tar` and Docker.
- **Health-gated deploy with automatic revert.** "The container started" is not "it works". The script waits for the
  image's own healthcheck, and a bad release ends with the old version running.
- **The previous tag is recorded only after a healthy deploy.** A failed release can therefore never become the
  rollback target. Rollback goes through `deploy.sh`, so there is one code path to trust.
- **Rollback does not touch the database.** Schema changes are only `CREATE TABLE IF NOT EXISTS`, so old code can read
  new data. If that changes, take a backup before deploying.
- **SQLite's backup API, not `cp`.** The database runs in WAL mode: recent writes can sit in a second file, so copying
  only the `.db` can lose data or give a corrupt copy.
- **Restore keeps the replaced database** as `debates.db.before-restore`, and checks the backup before swapping.
- **Docker goes around ufw.** Docker writes its own iptables rules, so a published port is reachable even if ufw denies
  it. That is why the playbook sets `APP_BIND=127.0.0.1`: only Caddy's 80 and 443 face the internet.
- **`TRUST_PROXY=true` behind Caddy only.** Otherwise every visitor shares Caddy's IP in the rate limit. Without a
  proxy it must stay false, or anyone could fake the `X-Forwarded-For` header.
- **The `deploy` user has no sudo**, but membership of the `docker` group is close to root access. Protect its key.

## Commands to demonstrate

```bash
# prepare a host
cp ansible/inventory.example.ini ansible/inventory.ini      # edit the host and domain
ansible-galaxy collection install community.general ansible.posix
ansible-playbook -i ansible/inventory.ini ansible/playbook.yml

# deploy, then roll back. APP_IMAGE is needed the first time; the host remembers it.
APP_IMAGE=ghcr.io/OWNER/REPO scripts/deploy.sh deploy@HOST <git-sha>
scripts/deploy.sh deploy@HOST <another-sha>
scripts/rollback.sh deploy@HOST

# backup and restore (from the folder with docker-compose.yml)
scripts/backup.sh
scripts/restore.sh backups/debates-<time>.db.gz --yes

# HTTPS on your own machine
docker compose --profile proxy up -d
curl -k https://localhost/health
```

If the GHCR package is private, log in once on the host: `docker login ghcr.io`, with a token that has `read:packages`.

## Five questions a teacher might ask

1. **What happens if the new version is broken?**
   The script waits up to 120 s for healthy. If that fails it prints the app's logs, restores the previous tag in
   `.env`, starts it, and exits 1. There is a short outage during the attempt, because one container replaces another.
2. **How would you get zero downtime?**
   Run two app containers behind Caddy and replace them one at a time. SQLite and the in-memory rate limit assume one
   app process, so both would have to change first. For this project a few seconds of restart is acceptable.
3. **How does Caddy get a certificate without any configuration?**
   It speaks the ACME protocol with Let's Encrypt: it proves control of the domain by answering a challenge on port 80
   or 443, stores the certificate in the `caddy_data` volume and renews it before it expires.
4. **How do you know the backup works?**
   By restoring it: the test deleted every debate and brought them back. Also, each backup is integrity-checked when
   made. The remaining weakness is that backups sit on the same disk; copy them to another machine.
5. **Why Ansible and not a shell script?**
   Each task describes a desired state, so running it again is safe: the second run changed 0 things. A shell script
   would need a hand-written "is it already done?" check for every step.

## Checklist before merging (do these by hand)

- [ ] On a real fresh VM: the playbook finishes with `failed=0`; a second run shows `changed=0`.
- [ ] You can still log in over SSH after the firewall is on. Keep your first session open while you test this.
- [ ] From another machine, ports 8000 and 11434 on the host are closed; 80 and 443 are open.
- [ ] `deploy.sh` with a real tag ends with `OK: ... is healthy`.
- [ ] `deploy.sh` with a tag that does not exist exits 1 and the site still works.
- [ ] `rollback.sh` brings back the previous tag (`docker compose ps` on the host).
- [ ] With a real domain, the browser shows a valid Let's Encrypt certificate.
- [ ] The morning after, `backups/` on the host has a file from 03:15 UTC (or the host's time zone).
- [ ] Restore that file on a test copy and check the History page.
- [ ] Decide where a second copy of the backups is kept, off this host.
