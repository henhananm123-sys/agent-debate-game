#!/usr/bin/env python3
"""Checks for the 25 team tasks. Prints one PASS or FAIL line per task, with the reason.

    make check-m2-t1     one task          python scripts/check.py m2-t1
    make check-m2        one member        python scripts/check.py m2
    make check-all       everybody         python scripts/check.py all

Exit code: 0 if everything asked for passes, 1 if not. Standard library only (Python 3.11+).
Some checks need Docker, because they run the real tool instead of guessing from the text.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE = "devils-advocate:check"


class Fail(Exception):
    """The task is not done; the message is the one-line reason."""


# ---------------------------------------------------------------- helpers

def need(condition, reason):
    if not condition:
        raise Fail(reason)


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def code(path):
    """File content without comment lines, so a commented-out answer does not count."""
    return "\n".join(line for line in read(path).splitlines() if not re.match(r"\s*(#|//)", line))


def run(args, timeout=600, cwd=ROOT, **kw):
    env = {**os.environ, "MSYS_NO_PATHCONV": "1", **kw.pop("env", {})}
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=timeout, **kw)


def last_line(result):
    lines = (result.stdout + b"\n" + result.stderr).decode("utf-8", "replace").strip().splitlines()
    return lines[-1].strip()[:200] if lines else "no output"


def docker_needed():
    need(shutil.which("docker"), "this check needs Docker, and the docker command was not found")
    need(run(["docker", "version"], timeout=60).returncode == 0, "this check needs Docker, and Docker is not running")


def build_image():
    docker_needed()
    r = run(["docker", "build", "-q", "--target", "runtime", "-t", IMAGE, "."], timeout=1200)
    need(r.returncode == 0, f"the image does not build: {last_line(r)}")


def compose():
    """The compose file as Docker understands it, all profiles on, ignoring any local .env."""
    docker_needed()
    with tempfile.TemporaryDirectory() as tmp:
        empty = Path(tmp, "empty.env")
        empty.touch()
        r = run(["docker", "compose", "--env-file", str(empty), "--profile", "*", "config", "--format", "json"], timeout=60)
    need(r.returncode == 0, f"docker-compose.yml is not valid: {last_line(r)}")
    return json.loads(r.stdout)


def yaml_ok(path):
    """Syntax check when PyYAML is installed (it is in requirements-dev.txt); skipped otherwise."""
    try:
        import yaml
    except ImportError:
        return
    try:
        yaml.safe_load(read(path))
    except yaml.YAMLError as exc:
        raise Fail(f"{path} is not valid YAML: {' '.join(str(exc).split())[:150]}") from exc


def steps(path, name):
    """The steps of one job in a workflow file, each as text, without comments."""
    yaml_ok(path)
    job = re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", code(path) + "\n", re.S | re.M)
    need(job, f"job '{name}' not found in {path}")
    body = job.group(1).split("    steps:\n", 1)[-1]
    return re.split(r"^      - ", body, flags=re.M)[1:]


def find_step(path, name, pattern, reason):
    found = [s for s in steps(path, name) if re.search(pattern, s)]
    need(found, reason)
    blocked = re.search(r"continue-on-error:\s*true|\|\|\s*true", found[0])
    need(not blocked, f"the step has '{blocked and blocked.group()}', so it can never fail the pipeline")
    return found[0]


def bash(script, args, stub_dir, cwd=ROOT, **env):
    """Run a bash script with the stubs in stub_dir found before the real programs."""
    git_bash = Path(r"C:\Program Files\Git\usr\bin\bash.exe")
    shell = shutil.which("bash")
    if not shell or "system32" in shell.lower() or "windowsapps" in shell.lower():  # that one is WSL
        shell = str(git_bash) if git_bash.exists() else None
    need(shell, "this check needs bash (on Windows: install Git for Windows)")
    path = os.pathsep.join([str(stub_dir), os.environ["PATH"], str(Path(shell).parent)])
    return run([shell, script, *args], cwd=cwd, env={"PATH": path, **env}, timeout=60)


def stub(path, text):
    path.write_text("#!/usr/bin/env bash\n" + text, encoding="utf-8", newline="\n")
    path.chmod(0o755)


def last_stage():
    """(instruction, rest) pairs of the last stage of the Dockerfile."""
    text = re.sub(r"\\\n", " ", code("Dockerfile"))
    pairs = [line.split(None, 1) for line in text.splitlines() if line.strip()]
    start = max(i for i, p in enumerate(pairs) if p[0].upper() == "FROM")
    return [(p[0].upper(), p[1] if len(p) > 1 else "") for p in pairs[start:]]


# ---------------------------------------------------------------- member 1: images

def m1_t1():
    """Non-root user"""
    users = [rest.strip() for name, rest in last_stage() if name == "USER"]
    need(users, "the last stage has no USER line, so the container runs as root")
    need(users[-1].split(":")[0] not in ("0", "root"), "USER is root")
    build_image()
    probe = "import os; print(os.getuid(), os.access('/data', os.W_OK))"
    r = run(["docker", "run", "--rm", IMAGE, "python", "-c", probe], timeout=120)
    need(r.returncode == 0, f"the container does not start: {last_line(r)}")
    uid, writable = r.stdout.decode().split()
    need(uid != "0", "the container still runs as root (uid 0)")
    need(writable == "True", f"uid {uid} cannot write to /data, so SQLite will fail: chown /data to the new user")
    return f"runs as uid {uid} and can write to /data"


def m1_t2():
    """.dockerignore"""
    secret = [".env", ".git/config", "backups/debates.db.gz", "data/debates.db"]
    wanted = ["app/main.py", "requirements.txt"]
    docker_needed()
    with tempfile.TemporaryDirectory() as tmp:
        for name in secret + wanted:
            f = Path(tmp, name)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x")
        shutil.copy(ROOT / ".dockerignore", tmp)
        Path(tmp, "Dockerfile").write_text("FROM scratch\nCOPY . /\n")
        r = run(["docker", "build", "-q", "-f", "Dockerfile", "-o", "type=tar,dest=-", "."], cwd=tmp, timeout=120)
        need(r.returncode == 0, f"the test build failed: {last_line(r)}")
        sent = set(tarfile.open(fileobj=io.BytesIO(r.stdout)).getnames())
    leaked = [n for n in secret if n in sent]
    need(not leaked, f"Docker still receives {', '.join(leaked)}")
    missing = [n for n in wanted if n not in sent]
    need(not missing, f"too much is ignored, the build needs {', '.join(missing)}")
    return ".env, .git, backups and data stay out, the app still gets in"


def m1_t3():
    """Pinned base image"""
    match = re.search(r"^ARG PYTHON_IMAGE=(\S+)", code("Dockerfile"), re.M)
    need(match, "the line ARG PYTHON_IMAGE=... is missing")
    image = match.group(1)
    exact = re.match(r"python:\d+\.\d+\.\d+-alpine\d+\.\d+(@sha256:[0-9a-f]{64})?$", image)
    need(exact, f"'{image}' is not an exact version, the tag must look like python:X.Y.Z-alpineA.B")
    if shutil.which("docker"):
        r = run(["docker", "manifest", "inspect", image], timeout=90)
        need(r.returncode == 0 or b"no such manifest" not in r.stderr, f"'{image}' does not exist on Docker Hub")
    return f"pinned to {image.split('@')[0]}"


def m1_t4():
    """HEALTHCHECK"""
    checks = [rest for name, rest in last_stage() if name == "HEALTHCHECK"]
    need(checks, "the last stage has no HEALTHCHECK line")
    need("/health" in checks[-1], "HEALTHCHECK does not call /health")
    build_image()
    # quick interval, so the result comes in seconds whatever interval was chosen
    r = run(["docker", "run", "-d", "--health-interval=2s", "--health-start-period=0s", "--health-retries=10",
             "-e", "LLM_MODEL=check", "-e", "LLM_BASE_URL=http://127.0.0.1:9/v1", IMAGE], timeout=120)
    need(r.returncode == 0, f"the container does not start: {last_line(r)}")
    cid = r.stdout.decode().strip()
    state, output = "starting", ""
    try:
        for _ in range(40):
            info = json.loads(run(["docker", "inspect", cid], timeout=30).stdout)[0]["State"]
            health = info.get("Health") or {}
            state = health.get("Status", "none") if info["Running"] else "stopped"
            output = " ".join((health.get("Log") or [{}])[-1].get("Output", "").split())[-120:]
            if state != "starting":
                break
            time.sleep(1)
    finally:
        run(["docker", "rm", "-f", "-v", cid], timeout=60)
    need(state == "healthy", f"the container is '{state}', not healthy: {output or 'no output from the check'}")
    return "the container reports healthy"


def m1_t5():
    """make image-size"""
    recipe = re.search(r"^image-size:[^\n]*\n((?:\t[^\n]*\n?)+)", code("Makefile"), re.M)
    need(recipe, "the Makefile has no image-size target with commands under it (each starts with a TAB)")
    need("docker" in recipe.group(1), "image-size does not ask Docker for the size")
    if not shutil.which("make"):
        return "target found (make is not installed here, so it was not run)"
    docker_needed()
    r = run(["make", "--no-print-directory", "image-size"], timeout=1200)
    need(r.returncode == 0, f"make image-size failed: {last_line(r)}")
    size = re.findall(r"\d+(?:\.\d+)?\s*MB", r.stdout.decode("utf-8", "replace"))
    need(size, "make image-size ran but printed no size in MB")
    return f"it prints {size[0]}"


# ---------------------------------------------------------------- member 2: compose

def m2_t1():
    """Private network"""
    services = compose()["services"]
    for name in ("frontend", "backend", "db", "gateway", "ollama"):
        nets = list(services[name].get("networks") or {})
        need(nets == ["private"], f"{name} is on network '{', '.join(nets)}', it must be on 'private'")
    for name in ("backend", "db", "gateway", "ollama"):
        need(not services[name].get("ports"), f"{name} publishes a port to the host, so people outside can reach it")
    need(services["frontend"].get("ports"), "frontend must keep its port, or nobody can open the page")
    return "all five services are on 'private', only frontend has a port"


def m2_t2():
    """Named volumes"""
    cfg = compose()
    for name, target, volume in (("db", "/var/lib/postgresql", "app_data"), ("ollama", "/root/.ollama", "ollama_models")):
        mounts = [v for v in cfg["services"][name].get("volumes", []) if v["target"] == target]
        need(mounts, f"{name} has no volume mounted at {target}")
        need(mounts[0]["type"] == "volume", f"{name}: {target} must be a named volume, not a folder")
        need(mounts[0].get("source") == volume, f"{name}: the volume at {target} must be called {volume}")
    return "app_data and ollama_models are declared and mounted"


def m2_t3():
    """.env.example"""
    used = sorted(set(re.findall(r"\$\{([A-Z_]+)", code("docker-compose.yml"))))
    lines = read(".env.example").splitlines()
    found = {}
    for i, line in enumerate(lines):
        match = re.match(r"([A-Z_]+)=(.*)$", line)
        if match:
            above = lines[i - 1] if i else ""
            described = above.startswith("#") and "TODO(" not in above and len(above.strip("# -")) >= 10
            found[match.group(1)] = (match.group(2).strip(), described)
    missing = [v for v in used if v not in found]
    need(not missing, f"{len(missing)} variables are missing: {', '.join(missing)}")
    bare = [v for v in used if not found[v][1]]
    need(not bare, f"no description on the line above {', '.join(bare)}")
    empty = [v for v in used if not found[v][0] and v != "LLM_API_KEY"]
    need(not empty, f"no value for {', '.join(empty)} (only LLM_API_KEY may be empty)")
    need(not found["LLM_API_KEY"][0], "LLM_API_KEY must stay empty here, because this file is public")
    return f"all {len(used)} variables are there with a description"


def m2_t4():
    """Restart policy and memory limits"""
    services = compose()["services"]
    for name in ("backend", "ollama"):
        policy = services[name].get("restart", "no")
        need(policy in ("unless-stopped", "always"), f"{name} has restart policy '{policy}', so it stays down after a reboot")
    for name in ("backend", "ollama"):
        need(int(services[name].get("mem_limit") or 0) > 0, f"{name} has no mem_limit")
    need(int(services["ollama"]["mem_limit"]) >= 3 * 2**30, "ollama needs at least 3g, or the default model does not fit")
    return "both services restart by themselves and have a memory limit"


def m2_t5():
    """Profiles"""
    services = compose()["services"]
    for name, profile in (("prometheus", "monitoring"), ("grafana", "monitoring")):
        got = services[name].get("profiles") or []
        need(got == [profile], f"{name} has profile '{', '.join(got) or 'none'}', it must be '{profile}'")
    default = sorted(n for n, s in services.items() if not s.get("profiles"))
    need(default == ["backend", "db", "frontend", "gateway", "ollama"],
         f"a normal start has {', '.join(default)}, it must be only frontend, backend, db, gateway and ollama")
    return "prometheus and grafana are in 'monitoring'"


# ---------------------------------------------------------------- member 3: pipeline

CI, RELEASE = ".github/workflows/ci.yml", ".github/workflows/release.yml"


def m3_t1():
    """Lint step"""
    find_step(CI, "test", r"run:[\s\S]*\bruff check\b", "job 'test' has no step that runs 'ruff check'")
    return "job 'test' runs ruff check"


def m3_t2():
    """Unit-test step"""
    find_step(CI, "test", r"run:[\s\S]*\bpytest\b", "job 'test' has no step that runs pytest")
    return "job 'test' runs pytest"


def m3_t3():
    """Image tagged with the git SHA"""
    meta = [s for s in steps(RELEASE, "publish") if "docker/metadata-action" in s]
    need(meta, "the docker/metadata-action step is gone from job 'publish'")
    sha = re.search(r"^\s+type=raw,value=\$\{\{\s*github\.sha\s*\}\}|^\s+type=sha\b.*format=long", meta[0], re.M)
    need(sha, "the tags list in step 'Work out tags' has no line for the full git SHA")
    return "the pushed image gets the full git SHA as a tag"


def m3_t4():
    """Trivy scan"""
    step = find_step(CI, "scan", r"scripts/scan\.sh|trivy", "job 'scan' builds the images but has no Trivy step")
    if "scripts/scan.sh" in step:
        for image in ("devils-advocate:ci", "devils-advocate-frontend:ci"):
            need(image in step, f"give scan.sh both images this job just built, {image} is missing")
        need("--severity CRITICAL --exit-code 1" in code("scripts/scan.sh"), "scan.sh no longer fails on CRITICAL")
    else:
        need("CRITICAL" in step and re.search(r"exit-code\W+1", step), "the step does not fail on CRITICAL (exit code 1)")
    return "job 'scan' fails on CRITICAL vulnerabilities"


def m3_t5():
    """Smoke test"""
    step = find_step(CI, "smoke", r"scripts/smoke\.sh|/health", "job 'smoke' has no step that starts the stack and calls /health")
    if "scripts/smoke.sh" in step:
        need("/health" in code("scripts/smoke.sh"), "smoke.sh no longer calls /health")
    return "job 'smoke' starts the stack and calls /health"


# ---------------------------------------------------------------- member 4: deployment

PLAYBOOK = "ansible/playbook.yml"


def playbook_tasks():
    yaml_ok(PLAYBOOK)
    return re.split(r"^    - name: ", code(PLAYBOOK), flags=re.M)[1:]


def m4_t1():
    """Host and tag in deploy.sh"""
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp, "ssh.log")
        # a fake ssh: writes down how it was called and swallows its input. Nothing leaves this computer.
        stub(Path(tmp, "ssh"), 'echo "$@" >> "$SSH_LOG"; cat > /dev/null\n')

        def deploy(*args):
            log.unlink(missing_ok=True)
            result = bash("scripts/deploy.sh", args, tmp, SSH_LOG=log.as_posix())
            return result, log.read_text() if log.exists() else ""

        r, calls = deploy("deploy@host.example", "tag-123")
        need("deploy@host.example" in calls, "TARGET is not the first argument, so there is no host to deploy to")
        need("'tag-123'" in calls, "TAG is not the second argument, so there is no image tag to deploy")
        need(r.returncode == 0, f"deploy.sh fails: {last_line(r)}")
        for args in ((), ("deploy@host.example",)):
            r, calls = deploy(*args)
            usage = r.returncode != 0 and not calls and b"unbound variable" not in r.stderr
            need(usage, f"with {len(args)} argument(s) it must stop with a message that says how to use it")
    return "host and tag come from the arguments, and it stops if one is missing"


def m4_t2():
    """Firewall task"""
    ufw = [t for t in playbook_tasks() if "community.general.ufw:" in t]
    on = [i for i, t in enumerate(ufw) if re.search(r"state:\s*enabled", t)]
    need(on, "no ufw task has 'state: enabled', so the firewall stays off")
    task = ufw[on[0]]
    need(re.search(r"(default|policy):\s*(deny|reject)", task), "the task that enables ufw does not deny by default")
    need(not re.search(r"direction:\s*(outgoing|routed)", task), "deny the incoming direction, not another one")
    allow = [i for i, t in enumerate(ufw) if re.search(r"rule:\s*allow", t) and "ssh_port" in t]
    need(allow and allow[0] < on[0], "the firewall is enabled before SSH is allowed, which locks you out")
    return "incoming traffic is denied by default, after SSH is allowed"


def m4_t3():
    """rollback.sh"""
    with tempfile.TemporaryDirectory() as tmp:
        scripts = Path(tmp, "scripts")
        scripts.mkdir()
        shutil.copy(ROOT / "scripts/rollback.sh", scripts)
        log = Path(tmp, "deploy.log")
        stub(scripts / "deploy.sh", 'echo "$@" > "$DEPLOY_LOG"\n')
        stub(Path(tmp, "ssh"), 'case "$*" in *previous_tag*) echo old-tag ;; esac\n')
        r = bash("scripts/rollback.sh", ["deploy@host.example"], tmp, cwd=tmp, DEPLOY_LOG=log.as_posix())
        need(log.exists(), "it reads the previous tag but never calls deploy.sh with it")
        args = log.read_text().split()
        need(args == ["deploy@host.example", "old-tag"], f"deploy.sh gets '{' '.join(args)}', it needs the host and the previous tag")
        need(r.returncode == 0, "rollback.sh ends with an error although deploy.sh worked")
    return "it calls deploy.sh with the host and the previous tag"


def m4_t4():
    """Nightly backup"""
    cron = [t for t in playbook_tasks() if "ansible.builtin.cron:" in t]
    need(cron and "backup.sh" in cron[0], "the cron task for backup.sh is gone")
    need(not re.search(r"state:\s*absent|disabled:\s*(true|yes)", cron[0]), "the cron job is switched off (state: absent)")
    times = {}
    for field, top in (("minute", 59), ("hour", 23)):
        match = re.search(rf"^\s+{field}:\s*[\"']?(\d+)[\"']?\s*$", cron[0], re.M)
        need(match and int(match.group(1)) <= top, f"set '{field}' to one number (without it the job runs every {field})")
        times[field] = int(match.group(1))
    need(times["hour"] <= 5, f"hour {times['hour']} is not at night, use 0 to 5")
    need(not re.search(r"^\s+(day|month|weekday):", cron[0], re.M), "it must run every night, so no day, month or weekday")
    return f"the backup runs every night at {times['hour']:02}:{times['minute']:02}"


def m4_t5():
    """Site address in the nginx config"""
    docker_needed()
    # Fill in the template the way the real container does, then let nginx read the result.
    script = ("cat > /tmp/t && envsubst '$DOMAIN' < /tmp/t > /etc/nginx/conf.d/default.conf"
              " && sed -i -e '/include/d' -e 's/listen 443 ssl/listen 443/' /etc/nginx/conf.d/default.conf"
              " && nginx -T")
    r = run(["docker", "run", "--rm", "-i", "-e", "DOMAIN=check.example.com", "--entrypoint", "sh",
             "nginx:1.31.11-alpine", "-c", script], input=read("frontend/nginx/site.conf.template").encode(), timeout=300)
    need(r.returncode == 0, f"nginx cannot read the file: {last_line(r)}")
    names = re.findall(r"^\s*server_name\s+([^;]*);", r.stdout.decode(), re.M)
    need("check.example.com" in names, "server_name does not use the DOMAIN variable, so nginx gets no certificate for your domain")
    return "nginx serves whatever DOMAIN is set to, with HTTPS"


# ---------------------------------------------------------------- monitoring: shared by all four members

# Loads app/observability.py with a tiny stand-in for prometheus_client, so nothing must be installed.
PROBE = r"""
import importlib.util, json, logging, sys, types
metrics = {}
class Metric:
    def __init__(self, name, *a, **k): self.n = 0; metrics[name.removesuffix("_total")] = self
    def labels(self, *a, **k): return self
    def inc(self, by=1): self.n += by
    def observe(self, v): pass
    def set(self, v): pass
fake = types.ModuleType("prometheus_client"); fake.Counter = fake.Gauge = fake.Histogram = Metric
sys.modules["prometheus_client"] = fake
spec = importlib.util.spec_from_file_location("obs", "app/observability.py")
obs = importlib.util.module_from_spec(spec); spec.loader.exec_module(obs)
obs.request_id.set("check-id-42")
line = json.loads(obs.JsonFormatter().format(logging.LogRecord("x", 20, "f", 1, "hello", (), None)))
obs.debate_completed()
m = metrics.get("da_debates_completed")
print(json.dumps({"line": line, "count": m.n if m else None}))
"""


def probe_observability():
    r = run([sys.executable, "-c", PROBE], timeout=60)
    need(r.returncode == 0, f"app/observability.py does not run: {last_line(r)}")
    return json.loads(r.stdout)


def m3_t6():
    """Request ID in the logs"""
    line = probe_observability()["line"]
    need("request_id" in line, f"a log line has only {', '.join(line)}, no request_id")
    need(line["request_id"] == "check-id-42", "request_id is there but is not the ID of the current request")
    return "every log line has request_id"


def m3_t7():
    """Debates-completed counter"""
    count = probe_observability()["count"]
    need(count is not None, "there is no Counter called da_debates_completed_total")
    need(count == 1, f"after one finished debate the counter is {count}, debate_completed() must increase it by 1")
    return "da_debates_completed_total goes up by 1 per debate"


def m2_t6():
    """Scrape target"""
    path = "monitoring/prometheus/prometheus.yml"
    yaml_ok(path)
    part = code(path).split("scrape_configs:", 1)[-1]
    targets = re.findall(r"[\w.-]+:\d+\b", part)
    need(targets, "the targets list is empty, so Prometheus collects nothing")
    need("backend:8000" in targets, f"the target is {', '.join(targets)}, use the compose service name and the container port")
    need(re.search(r"job_name:\s*[\"']?backend\b", part), "keep 'job_name: backend', the alert rule filters on it")
    return "Prometheus scrapes backend:8000"


def m1_t6():
    """Alert threshold"""
    text = code("monitoring/prometheus/alerts.yml")
    limit = re.findall(r">\s*([\d.]+)", text)
    need(limit, "the rule has no '> number' threshold")
    need(float(limit[-1]) == 0.05, f"the threshold is {limit[-1]}, write 5% as a fraction")
    wait = re.search(r"^\s+for:\s*(\S+)", text, re.M)
    need(wait and wait.group(1) in ("5m", "300s"), f"'for' is {wait.group(1) if wait else 'missing'}, it must be 5 minutes")
    docker_needed()
    folder = (ROOT / "monitoring/prometheus").as_posix()
    r = run(["docker", "run", "--rm", "--entrypoint", "promtool", "-v", f"{folder}:/p:ro", "-w", "/p",
             "prom/prometheus:v3.17.0", "test", "rules", "alerts_test.yml"], timeout=300)
    need(r.returncode == 0, "the numbers are right, but promtool's simulated outages fail (command in docs/monitoring.md)")
    return "above 5% for 5 minutes, and promtool's simulated outages pass"


def m4_t6():
    """k6 load test"""
    js = code("loadtest/debate.js")
    vus = re.search(r"const VUS = Number\(__ENV\.VUS \|\| (\d+)\)", js)
    need(vus, "the line 'const VUS = Number(__ENV.VUS || ...)' is gone")
    need(int(vus.group(1)) >= 1, "VUS is 0, so no users are simulated")
    duration = re.search(r"const DURATION = __ENV\.DURATION \|\| [\"'](\d+)(s|m)[\"']", js)
    need(duration, 'DURATION must be a number followed by s or m, for example "90s"')
    seconds = int(duration.group(1)) * (60 if duration.group(2) == "m" else 1)
    need(seconds >= 60, f"DURATION is {seconds} seconds, shorter than one debate, use at least 1 minute")
    run_notes = re.search(r"^## Member 4's run\n(.*?)(?=^## |\Z)", read("loadtest/RESULTS.md"), re.S | re.M)
    need(run_notes, "the section \"Member 4's run\" is gone from loadtest/RESULTS.md")
    cells = dict(re.findall(r"^\| *([^|]+?) *\| *([^|]*?) *\|$", run_notes.group(1), re.M))
    for name in ("Date", "Computer", "Users (VUS)", "Duration", "Debates completed", "Objection, p95", "Checks passed"):
        need(cells.get(name), f"loadtest/RESULTS.md has no value for '{name}', run k6 and write it down")
        need(name == "Computer" or re.search(r"\d", cells[name]), f"loadtest/RESULTS.md: '{name}' needs a number")
    return f"{vus.group(1)} users for {duration.group(1)}{duration.group(2)}, result recorded"


# ---------------------------------------------------------------- runner

FILES = {  # where the TODO marker of each task is
    "m1-t1": ["Dockerfile"],
    "m1-t2": [".dockerignore"],
    "m1-t3": ["Dockerfile"],
    "m1-t4": ["Dockerfile"],
    "m1-t5": ["Makefile"],
    "m1-t6": ["monitoring/prometheus/alerts.yml"],
    "m2-t1": ["docker-compose.yml"],
    "m2-t2": ["docker-compose.yml"],
    "m2-t3": [".env.example"],
    "m2-t4": ["docker-compose.yml"],
    "m2-t5": ["docker-compose.yml"],
    "m2-t6": ["monitoring/prometheus/prometheus.yml"],
    "m3-t1": [CI],
    "m3-t2": [CI],
    "m3-t3": [RELEASE],
    "m3-t4": [CI],
    "m3-t5": [CI],
    "m3-t6": ["app/observability.py"],
    "m3-t7": ["app/observability.py"],
    "m4-t1": ["scripts/deploy.sh"],
    "m4-t2": [PLAYBOOK],
    "m4-t3": ["scripts/rollback.sh"],
    "m4-t4": [PLAYBOOK],
    "m4-t5": ["frontend/nginx/site.conf.template"],
    "m4-t6": ["loadtest/debate.js", "loadtest/RESULTS.md"],
}


def check(task):
    """(passed, reason) for one task."""
    try:
        reason = globals()[task.replace("-", "_")]()
        marker = f"TODO(member{task[1]}-task{task[4]})"
        left = [f for f in FILES[task] if marker in read(f)]
        need(not left, f"it works, now delete the {marker} comment in {' and '.join(left)}")
        return True, reason
    except Fail as exc:
        return False, str(exc)
    except subprocess.TimeoutExpired as exc:
        return False, f"'{exc.cmd[0]} {exc.cmd[1]}' took longer than {exc.timeout:.0f} seconds"


def main(argv):
    if sys.version_info < (3, 11):  # noqa: UP036  (members run this with whatever Python they have)
        sys.exit("These checks need Python 3.11 or newer.")
    wanted = argv[0] if argv else ""
    tasks = [t for t in FILES if wanted in ("all", t, t[:2])]
    if not tasks:
        sys.exit("usage: python scripts/check.py m2-t1 | m2 | all      (members 1-4, tasks 1-6, member 3 also 7)")
    passed = 0
    for task in tasks:
        ok, reason = check(task)
        passed += ok
        title = globals()[task.replace("-", "_")].__doc__
        print(f"{'PASS' if ok else 'FAIL'}  {task}  {title}: {reason}", flush=True)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")  # set on GitHub: also show it on the run's page
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"**{'PASS' if ok else 'FAIL'}** `{task}` {title}: {reason}\n\n")
    if len(tasks) > 1:
        print(f"{passed} of {len(tasks)} tasks pass")
    return 0 if passed == len(tasks) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
