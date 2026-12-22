# Design document: Devil's Advocate

You type a decision you are about to make. An AI opponent attacks it three times, you defend it three times, and an AI
judge gives your defense a score out of 40.

1. [User experience](#1-user-experience): the [flow](#11-flow) and the [screens](#12-screens)
2. [Technical design](#2-technical-design): the [containers diagram](#21-containers-diagram) and the
   [detail design of each part](#22-detail-design-of-each-part), with the [API](#a-api)

This document describes the finished version (branch `solution`).

## 1. User experience

### 1.1 Flow

```mermaid
flowchart TD
    A[Open the page] --> B{Is the AI model ready?}
    B -- no --> W[Banner shows the download progress] --> B
    B -- yes --> C[Write a decision and choose an opponent]
    C --> D{Is the decision safe to debate?}
    D -- no --> S[Safety screen: a supportive message, no game]
    D -- yes --> E[The opponent writes an objection, word by word]
    E --> F[You write your defense]
    F --> G{Is the defense safe?}
    G -- no --> S
    G -- "yes, round 1 or 2" --> E
    G -- "yes, round 3" --> H[The judge reads the whole debate]
    H --> I[Verdict: score out of 40 and advice]
    I --> J[History and leaderboard]
    I --> C
    S --> C
```

The rules:

- One debate is always 3 rounds. One round is one objection and one defense.
- There are three opponents: the Skeptical Investor (money and risk), the Worried Parent (safety and regret) and the
  Ruthless Lawyer (logic holes and contradictions).
- There are no accounts. Everyone who can open the page sees the same history and leaderboard.

### 1.2 Screens

It is one web page with five views. The page shows one view and hides the others.

| Screen | What the user sees | What the user can do | What comes next |
|---|---|---|---|
| 1. Start | Text field (500 characters), three opponents | Write a decision, press **Start the debate** | Debate, or Safety |
| 2. Debate | The decision, "Round 1 of 3", the messages | Write a defense (1000 characters), press **Send defense** | Next round, Verdict, or Safety |
| 3. Verdict | Total out of 40, four scores, strongest and weakest moment | Read the full debate, press **Defend another decision** | Start |
| 4. History | Top 10 leaderboard and past debates | Click a debate to see its verdict again | Verdict |
| 5. Safety | A supportive message | Go back | Start |

**1. Start**

![Start screen: a decision is filled in and an opponent is chosen](screens/1-start.png)

**2. Debate**

![Debate screen in round 2: objections of the opponent and the defense of the user](screens/2-debate.png)

**3. Verdict**

![Verdict screen: total score, four scores and the judge's comments](screens/3-verdict.png)

**4. History**

<img src="screens/4-history.png" width="420" alt="History screen: leaderboard and past debates (test data)">

**5. Safety**

![Safety screen: a supportive message instead of a debate](screens/5-safety.png)

What the user sees when something goes wrong:

| Problem | On the screen |
|---|---|
| The model is still loading | A banner with the progress; the start button is disabled |
| The opponent stops in the middle of an answer | "The opponent lost its train of thought." and a **Try again** button |
| The judge fails | The error message and a **Try again** button; the debate is not lost |
| Too many requests | "Too many requests, slow down." |

## 2. Technical design

### 2.1 Containers diagram

```mermaid
flowchart LR
    U([User's browser])
    subgraph host[One server, Docker Compose]
        subgraph net[network: private]
            C["caddy<br/>HTTPS<br/><i>profile: proxy</i>"]
            A["<b>app</b><br/>Python, FastAPI<br/>web page, API, rules"]
            O["<b>ollama</b><br/>AI model llama3.2:3b"]
            P["prometheus<br/>collects numbers<br/><i>profile: monitoring</i>"]
            G["grafana<br/>dashboard<br/><i>profile: monitoring</i>"]
        end
        V1[("app_data<br/>SQLite file")]
        V2[("ollama_models<br/>about 2 GB")]
    end
    U -- "port 8000" --> A
    U -. "ports 80, 443" .-> C
    C -.-> A
    A -- "port 11434" --> O
    A --- V1
    O --- V2
    P -. "GET /metrics" .-> A
    G -.-> P
```

Normal lines are the default start (`docker compose up`): exactly two containers. Dotted lines are optional.

| Container | Job | Port open to the outside | Data | Limits |
|---|---|---|---|---|
| `app` | Web page, API, rules, database | 8000 | `app_data` | 256 MB, 1 CPU |
| `ollama` | Runs the AI model | none | `ollama_models` | 4 GB, 2 CPUs |
| `caddy` | HTTPS in front of the app | 80, 443 | `caddy_data`, `caddy_config` | 128 MB, 0.5 CPU |
| `prometheus` | Collects numbers, checks the alert rule | none | `prometheus_data` | 512 MB, 0.5 CPU |
| `grafana` | Shows the dashboard | 3000, only on the server itself | `grafana_data` | 512 MB, 0.5 CPU |

Why two containers and not one: the model needs much more memory than the app, and each part can be restarted, updated
or replaced alone. Setting `LLM_BASE_URL` to another address swaps the model without changing code.

### 2.2 Detail design of each part

| Part | Code | Who explains it |
|---|---|---|
| [A. API](#a-api) | `app/main.py` | everybody |
| [B. AI opponent and judge](#b-ai-opponent-and-judge) | `app/prompts.py`, `app/judge.py`, `app/llm.py` | everybody |
| [C. Safety](#c-safety) | `app/safety.py` | everybody |
| [D. Database](#d-database) | `app/db.py` | everybody |
| [E. Image](#e-image) | `Dockerfile`, `.dockerignore`, `Makefile` | member 1 |
| [F. Compose and settings](#f-compose-and-settings) | `docker-compose.yml`, `.env.example`, `app/config.py` | member 2 |
| [G. Pipeline](#g-pipeline) | `.github/workflows/`, `scripts/smoke.sh`, `scripts/scan.sh` | member 3 |
| [H. Deployment](#h-deployment) | `scripts/`, `ansible/`, `deploy/Caddyfile` | member 4 |
| [I. Monitoring](#i-monitoring) | `app/observability.py`, `monitoring/`, `loadtest/` | shared by all four |

### A. API

One debate, from start to end:

```mermaid
sequenceDiagram
    actor U as Browser
    participant A as app
    participant D as SQLite
    participant O as ollama
    U->>A: POST /api/debates
    A->>A: keyword safety check
    A->>O: "Is this dangerous? YES or NO"
    O-->>A: NO
    A->>D: save the debate
    A-->>U: id
    loop 3 rounds
        U->>A: POST /api/debates/{id}/objection
        A->>O: persona, decision and messages so far
        O-->>A: words, one by one
        A-->>U: the same words, live
        A->>D: save the objection
        U->>A: POST /api/debates/{id}/reply
        A->>A: keyword safety check
        A->>D: save the reply
    end
    U->>A: POST /api/debates/{id}/verdict
    A->>O: the whole debate, "score this as JSON"
    O-->>A: JSON
    A->>A: check the JSON, compute the total
    A->>D: save the verdict
    A-->>U: scorecard
```

All requests and responses are JSON, except the live objection. Every error is JSON with one field, `detail`:

```json
{"detail": "debate is waiting for: reply"}
```

Two errors are possible on **every** `/api/` address and are not repeated below:

- `429` more than 60 requests per minute from one IP address. The header `Retry-After` says how many seconds to wait.
- `422` a field is missing, too long or has a wrong value. Here `detail` is a list with the reason for each field.
  Only requests with a body can get this error.

#### A1. Start a debate: `POST /api/debates`

| | |
|---|---|
| **Request** | `{"decision": "I will quit my job", "persona": "investor"}`<br/>`decision`: 1 to 500 characters. `persona`: `investor`, `parent` or `lawyer` |
| **Response** | `200` `{"id": "98aa01...", "status": "active", "safety_message": null}`<br/>or, if it is not safe: `200` `{"id": null, "status": "safety", "safety_message": "I'm not going to debate this one..."}` |
| **Actions** | 1. Look for dangerous topics with the keyword list. 2. Ask the model one YES/NO safety question. 3. Save the debate and return its `id`. An unsafe decision is never saved. |
| **Errors** | `503` `model_loading`: the model is not ready<br/>`502` the model did not answer |

#### A2. Get an objection: `POST /api/debates/{id}/objection`

| | |
|---|---|
| **Request** | No body |
| **Response** | `200`, a live stream (server-sent events), one event per piece of text:<br/>`data: {"type": "token", "text": "You "}`<br/>`data: {"type": "done", "round": 1, "text": "the whole objection"}` |
| **Actions** | 1. Check that it is the opponent's turn. 2. Send the persona, the decision and all messages so far to the model. 3. Pass each word on at once. 4. Cut after 80 words. 5. Save the objection. |
| **Errors** | `503` `model_loading`<br/>`404` `debate not found`<br/>`409` not the opponent's turn, or this debate is already waiting for the model<br/>**During the stream:** `data: {"type": "error", "detail": "The model failed to answer. Try again."}`. The status is still 200, because it was sent before the first word. Nothing is saved, so the user can try again. |

#### A3. Send a defense: `POST /api/debates/{id}/reply`

| | |
|---|---|
| **Request** | `{"text": "I have savings for 18 months"}`, 1 to 1000 characters |
| **Response** | `200` `{"next": "objection", "safety_message": null}`<br/>`next` is `objection` after rounds 1 and 2, `verdict` after round 3, and `safety` if the text is not safe |
| **Actions** | 1. Check that it is the user's turn. 2. Look for dangerous topics with the keyword list. 3. Save the reply. If it is not safe: do not save the text, and end the debate. |
| **Errors** | `404` `debate not found`<br/>`409` `debate is waiting for: objection` (or `verdict`, `done`, `safety`) |

#### A4. Get the verdict: `POST /api/debates/{id}/verdict`

| | |
|---|---|
| **Request** | No body |
| **Response** | `200`, the scorecard (example below) |
| **Actions** | 1. If there is a verdict already, return it. 2. Send the whole debate to the model and ask for JSON. 3. Check the JSON; if it is wrong, ask once more. 4. Add up the total. 5. Save the verdict and count the debate as completed. |
| **Errors** | `404` `debate not found`<br/>`409` the debate does not have 3 rounds yet, or the judge is already working on it<br/>`503` `model_loading`<br/>`502` the model did not answer, or its JSON was wrong twice. The debate is kept, so the user can try again. |

```json
{
  "scores": {"addressed_objections": 4, "evidence": 6, "logic": 5, "composure": 7},
  "total": 22,
  "strongest_moment": "...",
  "weakest_moment": "...",
  "unanswered_objection": "...",
  "verdict": "..."
}
```

#### A5. Read one debate: `GET /api/debates/{id}`

| | |
|---|---|
| **Request** | No body |
| **Response** | `200` `{"id", "decision", "persona", "status", "total", "created_at", "verdict", "messages": [{"role", "round", "content"}], "next"}`<br/>`role` is `agent` or `user`. `next` says what the debate is waiting for. `verdict` and `total` are `null` until the end. |
| **Actions** | Read the debate and its messages from the database |
| **Errors** | `404` `debate not found` |

#### A6. The small ones

| Address | Request | Response | Actions | Errors |
|---|---|---|---|---|
| `GET /api/personas` | none | `[{"id": "investor", "name": "Skeptical Investor", "focus": "money and risk"}, ...]` | Return the fixed list | only `429` |
| `GET /api/history` | none | The newest 50: `[{"id", "decision", "persona", "total", "created_at"}, ...]` | Read finished debates, newest first | only `429` |
| `GET /api/leaderboard` | none | The best 10, same fields as history | Read finished debates, highest total first | only `429` |
| `GET /health` | none | `{"status": "ok", "model_ready": true, "model_status": "ready", "model": "llama3.2:3b", "detail": ""}` | Say if the app runs and if the model is ready | None. It answers `200` while the model is still loading: the app itself is fine. |
| `GET /metrics` | none | Plain text for Prometheus | Return the counters | None from the app. From outside, Caddy answers `404`. |

#### Whose turn is it?

The server decides, not the browser. It counts the saved messages, so nobody can skip a round or send two replies.

```mermaid
stateDiagram-v2
    [*] --> objection: debate created
    objection --> reply: objection saved
    reply --> objection: reply saved, round 1 or 2
    reply --> verdict: reply saved, round 3
    verdict --> done: verdict saved
    reply --> safety: unsafe reply
    done --> [*]
    safety --> [*]
```

### B. AI opponent and judge

The same model plays both roles. Only the instructions (prompts) are different.

| | Opponent | Judge |
|---|---|---|
| **Input** | Persona, decision, all messages so far | Decision and the whole debate |
| **Output** | One objection, at most 80 words, live | JSON with four scores and four texts |
| **Actions** | Attack the weakest point, never repeat, never agree | Score each from 0 to 10: addressed objections, evidence, logic, composure |
| **Creativity** (`temperature`) | 0.8, so every debate is different | 0.2, so scores are more stable |
| **Errors** | Empty or broken answer: error event, nothing saved | Wrong JSON: ask once more, then `502` |

- **The app adds up the total, not the model.** Small models make mistakes with numbers.
- **The model loads in the background.** The app starts at once, downloads the model if it is missing, and tries again
  every 3 seconds until it is ready.
- **One question at a time.** Ollama answers one question and the others wait. So more users means more waiting:
  about 2 debates at the same time work well on a laptop.

### C. Safety

| | |
|---|---|
| **Input** | A decision or a defense |
| **Output** | Safe, or one of four supportive messages: self-harm, harming others, medical, general |
| **Actions** | 1. A keyword list, which works even when the model is not ready. 2. For the decision only: one YES/NO question to the model, for what the list missed. |
| **Errors** | If the model fails on the question, the answer is `502` and no debate starts |

An unsafe decision or reply is not saved, because the history is public. Neither step is perfect: the list knows only
its words, and a small model can be wrong.

### D. Database

One SQLite file, `/data/debates.db`, on the volume `app_data`.

```mermaid
erDiagram
    debates ||--o{ messages : has
    debates {
        text id PK
        text decision
        text persona "investor, parent or lawyer"
        text status "active, done or safety"
        int total "0 to 40, empty until the end"
        text verdict_json
        real created_at
    }
    messages {
        int id PK
        text debate_id FK
        text role "agent or user"
        int round "1 to 3"
        text content
        real created_at
    }
```

| | |
|---|---|
| **Input and output** | Only `app/db.py` talks to the file; the other code calls its functions |
| **Actions** | Create the tables on first start, save each message at once, sort the history and leaderboard |
| **Errors** | If the folder is not writable, the app cannot start. That is why the image gives `/data` to the app's user. |

Why SQLite: there is one app container and few writes, so a database server would be one more thing to run. The limit:
a second app container cannot share the file.

### E. Image

| | |
|---|---|
| **Input** | The `app/` folder and `requirements.txt`; `.dockerignore` keeps everything else out |
| **Output** | One image of about 93 MB |
| **Actions** | Install the packages in a first stage, copy only the result to the last stage, run as user 10001 (not root), call `/health` every 15 seconds |
| **Errors** | Three failed health checks: Docker marks the container `unhealthy`, and a deploy stops |

More: [member1.md](member1.md)

### F. Compose and settings

| | |
|---|---|
| **Input** | `docker-compose.yml` and your settings in `.env` |
| **Output** | Two running containers, or more with a profile |
| **Actions** | Create the private network and the volumes, start `ollama`, wait until it is healthy, then start `app` |
| **Errors** | A wrong or empty setting: the app stops with exit code 78 and lists every problem. A crash: the container restarts by itself. |

More: [member2.md](member2.md)

### G. Pipeline

```mermaid
flowchart LR
    PR[Pull request] --> T[Lint and unit tests]
    PR --> S[Build image, Trivy scan]
    PR --> K[Smoke test with a fake model]
    PR --> M[Task checks of the member]
    MG[Merge to main] --> CI[The same tests, scan and smoke test] --> PUB[Build, scan, push the image]
```

| | |
|---|---|
| **Input** | A pull request, or a merge to `main` |
| **Output** | Green or red checks; after a merge, an image with the tags `latest` and the full git SHA |
| **Actions** | Run the tests, scan the image, start the whole stack and play one debate |
| **Errors** | Any failed step is red, and nothing is published |

More: [member3.md](member3.md)

### H. Deployment

| | |
|---|---|
| **Input** | A server and an image tag: `scripts/deploy.sh user@host TAG` |
| **Output** | The new version runs on the server; the old tag is written down |
| **Actions** | Ansible prepares the server (Docker, firewall, nightly backup). `deploy.sh` pulls the image, starts it and waits until it is healthy. |
| **Errors** | The new version is not healthy: `deploy.sh` goes back to the previous one. Found a bug later: `scripts/rollback.sh user@host`. |

More: [member4.md](member4.md)

### I. Monitoring

| | |
|---|---|
| **Input** | Every request and every call to the model |
| **Output** | One JSON log line per request with a request ID, numbers on `/metrics`, a dashboard, one alert |
| **Actions** | Prometheus reads `/metrics` every 15 seconds, and Grafana draws it. A load test measures how many users fit. |
| **Errors** | More than 5% failed requests for 5 minutes: the alert fires. It is shown on the dashboard; nobody gets a message yet. |

More: [monitoring.md](monitoring.md)

## 3. Known limits

- The model is small. It sometimes writes weak objections, and the same debate can get a slightly different score.
- There are no accounts, so the history is visible to everyone who can open the page.
- One server only: if it is down, the app is down.
- Not tried on a real server: the deployment, HTTPS with a real domain, and the nightly backup by itself.
