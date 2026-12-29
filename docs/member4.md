# Member 4: Deployment

You own how the app gets onto a server, and how it gets back to yesterday if something breaks.

The project is finished except for 6 small pieces that you write yourself. Each one is marked in the code with
`TODO(member4-taskT)`. Work in your own branch `member4-tasks`; the exact git steps are in
[CONTRIBUTING.md](../CONTRIBUTING.md).

For each task: read it, change the file, **delete the TODO comment**, run the check, commit.

No server is needed for the checks: they use a fake `ssh` that only writes down what it was told, so nothing is
deployed. Tasks 5 and 6 need Docker running. Task 6 needs the real
model, so do it when your computer is not busy.

| Task | What | File and line | Time | Check |
|---|---|---|---|---|
| 1 | Host and tag in deploy.sh | `scripts/deploy.sh` 17 | 10 min | `python scripts/check.py m4-t1` |
| 2 | Switch the firewall on | `ansible/playbook.yml` 132 | 15 min | `python scripts/check.py m4-t2` |
| 3 | Finish rollback.sh | `scripts/rollback.sh` 24 | 10 min | `python scripts/check.py m4-t3` |
| 4 | Backup every night | `ansible/playbook.yml` 139 | 5 min | `python scripts/check.py m4-t4` |
| 5 | Site address for HTTPS | `frontend/nginx/site.conf.template` 6 | 5 min | `python scripts/check.py m4-t5` |
| 6 | Load test | `loadtest/debate.js` 12; `loadtest/RESULTS.md` 53 | 20 min | `python scripts/check.py m4-t6` |

All six at once: `python scripts/check.py m4`. Run it in the project folder. If `python` is not found, type `py`.
A check prints `PASS` or `FAIL` and one reason.

Line numbers are for `main` before anyone changed it. If they moved, search for the TODO text.

## Your 6 tasks

### Task 1: Host and tag in deploy.sh

**Where:** `scripts/deploy.sh`, line 17

**What to do:** The script is called as `scripts/deploy.sh user@host TAG`, but both variables are empty. Set `TARGET` to the first
argument and `TAG` to the second. If one is missing, the script must stop and say how to use it.

**Hint:** `$1` is the first argument. `"${1:?some message}"` means: use argument 1, or stop with this message. `rollback.sh`
does the same thing near the top.

**Check:** `python scripts/check.py m4-t1`

### Task 2: Switch the firewall on

**Where:** `ansible/playbook.yml`, line 132

**What to do:** The playbook allows SSH, HTTP and HTTPS, but the firewall itself is still off. Add a task at the TODO that enables
ufw and denies all other incoming traffic.

**Hint:** Copy the shape of the task above it: a `name:` and then `community.general.ufw:`. You need three options: `state`,
`default` and `direction`. They are explained at
https://docs.ansible.com/ansible/latest/collections/community/general/ufw_module.html. It must come after the
task that allows SSH. Why?

**Check:** `python scripts/check.py m4-t2`

### Task 3: Finish rollback.sh

**Where:** `scripts/rollback.sh`, line 24

**What to do:** The script already finds the previous tag, but does nothing with it. Replace the last two lines with one command
that deploys that tag again.

**Hint:** The host is in `$TARGET`, the tag in `$previous`. Call `deploy.sh` with both, in that order. Use
`"$(dirname "$0")/deploy.sh"`, so it works from any folder. Put every variable in double quotes.

**Check:** `python scripts/check.py m4-t3`

### Task 4: Backup every night

**Where:** `ansible/playbook.yml`, line 139

**What to do:** The cron job for the backup is switched off with `state: absent`. Replace that line with a time at night.

**Hint:** Two options, each a number in quotes: `minute:` and `hour:`. With `hour: "5"` alone it would run 60 times, once
for every minute of that hour. Choose an hour from 0 to 5.

**Check:** `python scripts/check.py m4-t4`

### Task 5: Site address for HTTPS

**Where:** `frontend/nginx/site.conf.template`, line 6

**What to do:** `server_name` is the name of our site, and it is still the placeholder `todo.invalid`. Replace it with the domain
from the settings. nginx asks Let's Encrypt for a certificate for exactly this name, so without it there is no valid HTTPS.

**Hint:** The file is a template: when the container starts, `${NAME}` is replaced by the environment variable `NAME`. The
variable is `DOMAIN`. Keep the `;` at the end of the line.

**Check:** `python scripts/check.py m4-t5`

### Task 6: Load test

**Where:** `loadtest/debate.js`, line 12; `loadtest/RESULTS.md`, line 53

**What to do:** Set the number of users and the duration in the k6 script. Run it against the real stack, then fill in the table
"Member 4's run" in `loadtest/RESULTS.md` with your own numbers.

**Hint:** Start with 2 users and 3 minutes. Start the app with `docker compose up -d` and wait until the page says the model
is ready. Then:
```bash
docker run --rm -i --network container:devils-advocate-frontend-1 \
  grafana/k6:2.4.0 run - < loadtest/debate.js
```
(In PowerShell: `Get-Content loadtest/debate.js | docker run --rm -i --network container:devils-advocate-frontend-1
grafana/k6:2.4.0 run -`.) The run takes longer than the duration, because started debates may finish. k6 prints
`debates_completed`, `objection_seconds` with `p(95)`, and `checks_succeeded`. A red cross at `p(95)<30` is a
result, not a mistake: it means your computer is too slow for that many users. Write down what you measured.

**Check:** `python scripts/check.py m4-t6`

## Why it is built this way

This covers your whole area, not only your tasks. Read it before you present. Monitoring is shared by all four
members: read [monitoring.md](monitoring.md) too. How the app itself works is in the [design document](DESIGN.md).

- **SSH and compose, not Kubernetes.** One host and two containers. The script needs only `ssh`, `tar` and Docker.
- **Health-gated deploy with automatic revert.** "The container started" is not "it works". The script waits for the
  image's own healthcheck, and a bad release ends with the old version running.
- **The previous tag is recorded only after a healthy deploy.** A failed release can therefore never become the
  rollback target. Rollback goes through `deploy.sh`, so there is one code path to trust.
- **Rollback does not touch the database.** Schema changes are only `CREATE TABLE IF NOT EXISTS`, so old code can read
  new data. If that changes, take a backup before deploying.
- **`pg_dump`, not a copy of the files.** The files of a running database change all the time, so a plain copy can be
  corrupt. `pg_dump` sees everything as it was at one moment, while people keep playing.
- **Restore saves the current data first**, as a normal backup, and checks the backup before it starts. It loads
  everything in one transaction: all of it, or nothing changes.
- **Docker goes around ufw.** Docker writes its own iptables rules, so a published port is reachable even if ufw denies
  it. That is why the playbook sets `APP_BIND=127.0.0.1`: only nginx's 80 and 443 face the internet.
- **nginx sends every word on at once** (`proxy_buffering off`). By default it collects an answer first, and the live
  objections would arrive in one block.
- **The backend believes the frontend about the visitor's address** (`TRUST_PROXY`). Otherwise every visitor shares
  nginx's address in the rate limit. That is safe only because nobody else can reach the backend: it has no port.
- **HTTPS is a second file, `compose.https.yml`.** It only opens the ports 80 and 443. On a laptop they are often in use,
  so they are off by default. On the server, `COMPOSE_FILE` in `.env` switches the file on for every command.
- **The `deploy` user has no sudo**, but membership of the `docker` group is close to root access. Protect its key.

## Everything in your area (finished version)

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | Deploy a given tag to any Linux host over SSH | `scripts/deploy.sh` | Copies config, pulls the tag, restarts, waits for healthy, puts the old tag back if it fails |
| 2 | Prepare a fresh host | `ansible/playbook.yml` | Docker, ufw firewall, `deploy` user, first `.env`, nightly backup cron |
| 3 | Return to the previous tag | `scripts/rollback.sh` | Reads the recorded previous tag and deploys it again |
| 4 | Nightly backup and tested restore | `scripts/backup.sh`, `scripts/restore.sh` | `pg_dump` while people play, completeness check, 14 days kept |
| 5 | HTTPS with automatic certificates | `frontend/nginx/`, `compose.https.yml` | nginx gets and renews the certificate for `DOMAIN` |

## Commands to demonstrate

These show the finished state, so some work only when your tasks are done.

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
scripts/restore.sh backups/debates-<time>.sql.gz --yes

# HTTPS on your own machine
docker compose -f docker-compose.yml -f compose.https.yml up -d
curl -k https://localhost/health
```

If the GHCR package is private, log in once on the host: `docker login ghcr.io`, with a token that has `read:packages`.

## Five questions a teacher might ask

1. **What happens if the new version is broken?**
   The script waits up to 120 s for healthy. If that fails it prints the logs, restores the previous tag in
   `.env`, starts it, and exits 1. There is a short outage during the attempt, because one container replaces another.
2. **How would you get zero downtime?**
   Run two backend containers behind the frontend and replace them one at a time. PostgreSQL is ready for that. The rate limit and
   the "this debate is busy" note are kept in the memory of one backend, so they would have to move first. For this project a few seconds of restart is acceptable.
3. **How does nginx get a certificate by itself?**
   Its ACME module talks to Let's Encrypt (`frontend/nginx/certificate.sh` switches it on): it proves control of the domain by answering a challenge on port 80,
   stores the certificate in the `nginx_certificates` volume and renews it before it expires. For `localhost` that is
   not possible, so the same script makes a self-signed certificate, and the browser warns.
4. **How do you know the backup works?**
   By restoring it: the test changed the data and brought the old state back. Also, each backup is checked for
   completeness when made. The remaining weakness is that backups sit on the same disk; copy them to another machine.
5. **Why Ansible and not a shell script?**
   Each task describes a desired state, so running it again is safe: the second run changed 0 things. A shell script
   would need a hand-written "is it already done?" check for every step.

## What was tested on the finished version, and what was not

| Tested | How |
|--------|-----|
| Deploy v1, deploy v2, rollback to v1 | Over real SSH into a container running sshd, pulling from a local registry |
| Image that crashes on start, tag that does not exist | Both: exit 1, and the previous version was running again |
| Backup, add debates, restore | 1 debate backed up, 3 in the database, 1 after the restore; the 3 were saved first |
| Restore from a damaged file, restore without `--yes` | Refused, database unchanged |
| Database stopped while people play | A clear error message; works again by itself after the database is back |
| Backend stopped, then replaced | The page still opens and says that the backend does not answer; works again by itself |
| Ansible playbook | Run twice in an Ubuntu 24.04 container with systemd: first 14 changes, second 0 |
| nginx on `localhost` | HTTPS answers, HTTP redirects, `/metrics` is 404, tokens still stream one by one |
| Automatic certificate | With Pebble, the test server of Let's Encrypt: nginx got the certificate by itself |

| **Not tested: you must do this** | Why |
|--------|-----|
| Deploy to a real server | No host was available |
| Ansible over SSH on a real VM, and the firewall seen from outside | Same; the container run used a local connection |
| A real Let's Encrypt certificate | Needs a public domain pointing at the host |
| The cron job actually firing at 03:15 | The entry was checked, the night was not waited for |

## Check by hand when all members are merged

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

Stuck for more than 20 minutes? Ask the team first. The finished version is in the branch `solution`:
`git diff origin/main origin/solution -- scripts/deploy.sh` shows the answer. You must be able to explain every line you hand in.
