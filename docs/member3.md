# Member 3: Pipeline

You own what GitHub does by itself: test every pull request, then publish the two images.

The project is finished except for 7 small pieces that you write yourself. Each one is marked in the code with
`TODO(member3-taskT)`. Work in your own branch `member3-tasks`; the exact git steps are in
[CONTRIBUTING.md](../CONTRIBUTING.md).

For each task: read it, change the file, **delete the TODO comment**, run the check, commit.

The files of tasks 1 to 5 run on GitHub, not on your computer. The checks read the files; the real proof is your pull request,
where the new steps run for the first time. YAML cares about spaces: line your step up with the steps above it.

| Task | What | File and line | Time | Check |
|---|---|---|---|---|
| 1 | Lint step | `.github/workflows/ci.yml` 30 | 5 min | `python scripts/check.py m3-t1` |
| 2 | Unit-test step | `.github/workflows/ci.yml` 31 | 5 min | `python scripts/check.py m3-t2` |
| 3 | Tag the image with the git SHA | `.github/workflows/release.yml` 38 | 10 min | `python scripts/check.py m3-t3` |
| 4 | Trivy security scan | `.github/workflows/ci.yml` 49 | 10 min | `python scripts/check.py m3-t4` |
| 5 | Smoke test | `.github/workflows/ci.yml` 58 | 10 min | `python scripts/check.py m3-t5` |
| 6 | Request ID in the logs | `app/observability.py` 52 | 5 min | `python scripts/check.py m3-t6` |
| 7 | Count completed debates | `app/observability.py` 32 | 10 min | `python scripts/check.py m3-t7` |

All seven at once: `python scripts/check.py m3`. Run it in the project folder. If `python` is not found, type `py`.
A check prints `PASS` or `FAIL` and one reason.

Line numbers are for `main` before anyone changed it. If they moved, search for the TODO text.

## Your 7 tasks

### Task 1: Lint step

**Where:** `.github/workflows/ci.yml`, line 30

**What to do:** In the job `test`, add a step that runs the linter. It finds unused imports and likely bugs without running the
code.

**Hint:** A step with a name looks like this:
```yaml
      - name: Say hello
        run: echo hello
```
The command is in the TODO. Try it on your computer first: `pip install -r requirements-dev.txt`.

**Check:** `python scripts/check.py m3-t1`

### Task 2: Unit-test step

**Where:** `.github/workflows/ci.yml`, line 31

**What to do:** In the same job, after the lint step, add a step that runs the unit tests. If one test fails, the pull request
turns red.

**Hint:** Same shape as task 1. Run `pytest` on your computer first, so you know what a green run looks like.

**Check:** `python scripts/check.py m3-t2`

### Task 3: Tag the image with the git SHA

**Where:** `.github/workflows/release.yml`, line 38

**What to do:** When the team merges to main, the images are pushed as `latest` only. Add a line to the `tags:` list so they also get
the full git SHA (the frontend image copies the list by itself). Then you can always tell which code an image contains.

**Hint:** The line above it in the list, `type=raw,value=latest,...`, shows the form: `type=raw,value=` followed by the
value. GitHub has the SHA in `${{ github.sha }}`. Do not put a comment inside the list.

**Check:** `python scripts/check.py m3-t3`

### Task 4: Trivy security scan

**Where:** `.github/workflows/ci.yml`, line 49

**What to do:** The job `scan` builds two images, backend and frontend, and checks their size. Add a step that scans both with Trivy and fails if there is a
critical vulnerability.

**Hint:** The script `scripts/scan.sh` does the work; give it the names of the two images that the job builds two steps earlier, with a space between them.
Read the script to see which option makes it fail. On your computer:
`docker build --target runtime -t devils-advocate:ci . && scripts/scan.sh devils-advocate:ci` (the backend only).

**Check:** `python scripts/check.py m3-t4`

### Task 5: Smoke test

**Where:** `.github/workflows/ci.yml`, line 58

**What to do:** In the job `smoke`, add a step that runs `scripts/smoke.sh`. It starts the whole stack with a fake model, calls
`/health`, plays one debate and stops everything.

**Hint:** One `run:` line. Try the script on your computer first (on Windows, in Git Bash: `PYTHON=python scripts/smoke.sh`).
It must end with `SMOKE TEST PASSED`.

**Check:** `python scripts/check.py m3-t5`

### Task 6: Request ID in the logs

**Where:** `app/observability.py`, line 52

**What to do:** Add the request ID to the log line, so all lines of one request can be found together.

**Hint:** The dictionary `line` in `JsonFormatter.format` becomes the JSON. `request_id` is a `ContextVar`, defined near
the top of the file; `.get()` gives the value for the current request.

**Check:** `python scripts/check.py m3-t6`

### Task 7: Count completed debates

**Where:** `app/observability.py`, line 32

**What to do:** Two spots in the same file. At the TODO, create the counter `da_debates_completed_total`. Then increase it in the
function `debate_completed()` below; `main.py` already calls that function after each verdict.

**Hint:** The line below the TODO, `JUDGE_JSON_FAILURES`, is a counter with the same form. A counter goes up by one with
`.inc()`.

**Check:** `python scripts/check.py m3-t7`

## Why it is built this way

This covers your whole area, not only your tasks. Read it before you present. Monitoring is shared by all four
members: read [monitoring.md](monitoring.md) too. How the app itself works is in the [design document](DESIGN.md).

- **The logic lives in scripts; the workflows only call them.** You can run `scripts/smoke.sh` on a laptop and get the
  same result as CI. Debugging by pushing commits is slow.
- **A mocked LLM in the smoke test.** The real model is a 2 GB download, takes over a minute per debate on a CPU and
  gives a different answer each time. `tests/mock_llm/server.py` speaks the same API and always says the same thing.
  It does not test the quality of the model's arguments.
- **The mock misbehaves on purpose.** Its first verdict is not JSON, and its total is wrong (99). The smoke test passes
  only if the app retries once and recomputes the total.
- **Scan before push.** A vulnerable image never reaches the registry, so nobody can deploy it.
- **`release.yml` calls `ci.yml`.** Nothing is published without passing the same checks as a pull request.
- **Actions pinned to commit SHAs.** A tag such as `v4` can be moved to different code by whoever controls the
  action's repository. A SHA cannot.
- **Least privilege.** Workflows get `contents: read`. Only the publish job gets `packages: write`. Login uses the
  automatic `GITHUB_TOKEN`, so there is no secret to create or leak.
- **Deploy by SHA, not `latest`.** A SHA always names the same build, which is what makes a rollback meaningful.

## Everything in your area (finished version)

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | Lint and unit tests on every pull request | `ci.yml` job `test` | ruff, then pytest |
| 2 | Build and push to GHCR on merge to main | `release.yml` job `publish` | `ghcr.io/<owner>/<repo>` |
| 3 | Git SHA tag, and semantic version tags on release | `release.yml` step `meta` | `<full sha>` and `latest`; release `v1.2.3` adds `1.2.3`, `1.2`, `1` |
| 4 | Trivy, fail on critical | `scripts/scan.sh`, job `scan`, and again before the push | Exit 1 on any CRITICAL |
| 5 | Smoke test | `scripts/smoke.sh`, job `smoke` | Compose up, `/health`, one debate against a mocked LLM, tear down |

## Commands to demonstrate

These show the finished state, so some work only when your tasks are done.

```bash
ruff check . && pytest                      # what job "test" runs (pip install -r requirements-dev.txt first)
scripts/smoke.sh                            # what job "smoke" runs; own project name and port
docker build --target runtime -t devils-advocate:ci .
scripts/scan.sh devils-advocate:ci devils-advocate-frontend:ci   # what job "scan" runs

git tag v1.0.0 && git push origin v1.0.0    # then publish a GitHub release for that tag
```

On Windows Git Bash use `PYTHON=python scripts/smoke.sh`.

## Five questions a teacher might ask

1. **What is the difference between the unit tests and the smoke test?**
   Unit tests check the Python code with a fake LLM object, in about two seconds. The smoke test checks the parts
   together: the image builds, compose starts it, the network and volume work, and a debate runs over HTTP.
2. **What happens if Trivy finds a critical vulnerability with no fix?**
   The pipeline fails anyway. The team then changes the dependency or base image, or adds the CVE to `.trivyignore`
   with a reason. Accepting a risk is then a reviewed change, not a silent one.
3. **Why can the pipeline fail when nobody changed the code?**
   Trivy's database is updated daily. An image that was clean yesterday can have a known vulnerability today. It can
   also fail if the database download fails: that happened twice here on a slow connection.
4. **Why does a pull request not push an image?**
   Its code is not reviewed yet. The registry should only hold images built from merged code.
5. **How do you find which code is running in production?**
   The image tag is the git SHA. `docker compose ps` on the host shows it, and `git show <sha>` shows the code.

## What was tested on the finished version, and what was not

Run on a laptop and passed: ruff, unit tests, the full smoke test, the Trivy scan (0 HIGH, 0 CRITICAL on the day it
ran), and the under-200 MB check.

The workflow files themselves can only be proven on GitHub: look at the Actions tab for the latest runs.

## Check by hand when all members are merged

- [ ] The pull request shows three green jobs: test, scan, smoke.
- [ ] Break a test on purpose in a scratch branch: the pull request turns red. Then do the same with a lint error.
- [ ] After the merge, the Release workflow is green and the package appears on GitHub under Packages.
- [ ] The package has a tag equal to the merge commit's full SHA.
- [ ] Publish release `v1.0.0`: tags `1.0.0`, `1.0` and `1` appear.
- [ ] `docker pull ghcr.io/<owner>/<repo>:<sha>` works from another machine (make the package public or log in).
- [ ] Settings, Branches: protect `main` and require the three jobs, so a red pull request cannot be merged.
- [ ] `scripts/smoke.sh` on your own machine ends with `SMOKE TEST PASSED` and leaves no `da-smoke` containers.

Stuck for more than 20 minutes? Ask the team first. The finished version is in the branch `solution`:
`git diff origin/main origin/solution -- .github/workflows/ci.yml` shows the answer. You must be able to explain every line you hand in.
