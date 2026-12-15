# Member 3: Pipeline

Branch `member3-pipeline` (built on `member2-compose`).
Files: `.github/workflows/ci.yml`, `.github/workflows/release.yml`, `scripts/smoke.sh`, `scripts/scan.sh`, `compose.smoke.yml`, `.trivyignore`.

## What was built

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | Lint and unit tests on every pull request | `ci.yml` job `test` | ruff, then pytest |
| 2 | Build and push to GHCR on merge to main | `release.yml` job `publish` | `ghcr.io/<owner>/<repo>` |
| 3 | Git SHA tag, and semantic version tags on release | `release.yml` step `meta` | `<full sha>` and `latest`; release `v1.2.3` adds `1.2.3`, `1.2`, `1` |
| 4 | Trivy, fail on critical | `scripts/scan.sh`, job `scan`, and again before the push | Exit 1 on any CRITICAL |
| 5 | Smoke test | `scripts/smoke.sh`, job `smoke` | Compose up, `/health`, one debate against a mocked LLM, tear down |

## What was tested, and what was not

Run on a laptop and passed: ruff, unit tests, the full smoke test, the Trivy scan (0 HIGH, 0 CRITICAL on the day it
ran), and the under-200 MB check.

**Not tested: the workflow files have never run on GitHub**, because the repository has no remote yet. That covers the
workflow syntax as GitHub reads it, the push to GHCR, and the tags. The first pull request is the real test.

## Why each choice was made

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

## Commands to demonstrate

```bash
ruff check . && pytest                      # what job "test" runs (pip install -r requirements-dev.txt first)
scripts/smoke.sh                            # what job "smoke" runs; own project name and port
docker build --target runtime -t devils-advocate:ci .
scripts/scan.sh devils-advocate:ci          # what job "scan" runs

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

## Checklist before merging (do these by hand)

- [ ] The pull request shows three green jobs: test, scan, smoke.
- [ ] Break a test on purpose in a scratch branch: the pull request turns red. Then do the same with a lint error.
- [ ] After the merge, the Release workflow is green and the package appears on GitHub under Packages.
- [ ] The package has a tag equal to the merge commit's full SHA.
- [ ] Publish release `v1.0.0`: tags `1.0.0`, `1.0` and `1` appear.
- [ ] `docker pull ghcr.io/<owner>/<repo>:<sha>` works from another machine (make the package public or log in).
- [ ] Settings, Branches: protect `main` and require the three jobs, so a red pull request cannot be merged.
- [ ] `scripts/smoke.sh` on your own machine ends with `SMOKE TEST PASSED` and leaves no `da-smoke` containers.
