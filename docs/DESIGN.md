# Devil's Advocate: design document

**Tell the app a decision you want to make. An AI attacks it three times, you defend it three times, and an AI judge
gives your defense a score out of 40.**

<table>
<tr>
<th width="33%">1. Write your decision</th>
<th width="33%">2. Defend it, 3 rounds</th>
<th width="33%">3. Get your score</th>
</tr>
<tr>
<td valign="top"><img src="screens/1-start.png" alt="Start screen: a decision is filled in and an opponent is chosen"></td>
<td valign="top"><img src="screens/2-debate.png" alt="Debate screen in round 2: objections and defenses"></td>
<td valign="top"><img src="screens/3-verdict.png" alt="Verdict screen: 26 out of 40, four scores and comments"></td>
</tr>
</table>

## The project in one minute

| Question | Answer |
|---|---|
| What is it for? | To find the weak points of a decision before you make it |
| What runs? | Five containers: **frontend** (web page), **backend** (rules, database queries, AI prompts), **db** (the database), **gateway** (the queue for the AI) and **ollama** (the AI model) |
| Does it cost money? | No. The AI runs on our own computer, without an account or a key |
| Where is the data? | In a PostgreSQL database. It stays when the containers are replaced |
| How does new code get out? | GitHub tests it, builds an image, and a script puts it on the server |
| How do we know it works? | Health checks, logs, a dashboard and an alert |

**Where to find what**

| You have | Read |
|---|---|
| 1 minute | This page up to here |
| 5 minutes | [Part 1: User experience](#part-1-user-experience) and the [containers diagram](#containers-diagram) |
| 20 minutes | All of [Part 2: Technical design](#part-2-technical-design), with the [API](#b-the-api) |
| A word you do not know | [Words used here](#words-used-here) |

The colors mean the same in every picture:
🟨 the user 🟦 our app 🟪 the AI 🟩 saved data 🟥 safety ⬜ optional

This document describes the finished version (branch `solution`).

---

# Part 1: User experience

## Flow

![Flow: you write a decision, the AI attacks, you defend, for three rounds, then the AI judges](pictures/flow.svg)

The same flow with a real debate:

| Step | Who | What happened |
|---|---|---|
| 1 | You | "I want to quit my job and start my own web design company." Opponent: Skeptical Investor |
| 2 | AI | "This plan is woefully unprepared for the financial realities of self-employment..." |
| 3 | You | "I saved 18 months of living costs in a separate account, so one bad year does not put my rent at risk." |
| | | *Steps 2 and 3 happen two more times* |
| 4 | AI | **26 out of 40.** Strongest moment: the 18 months of savings. Weakest: only 3 customers |

**The rules**

- A debate always has 3 rounds. One round is one objection and one defense.
- You choose one of three opponents:

| Opponent | Attacks |
|---|---|
| Skeptical Investor | Money and risk |
| Worried Parent | Safety and regret |
| Ruthless Lawyer | Logic holes and contradictions |

- There are no accounts. Everyone who can open the page sees the same history and leaderboard.

## Screens

It is one web page with five screens. The page shows one and hides the others.

| Screen | You see | You can do | Next |
|---|---|---|---|
| **1. Start** | A text field and three opponents | Write a decision (500 characters), press **Start the debate** | 2 or 5 |
| **2. Debate** | The messages and "Round 1 of 3" | Write a defense (1000 characters), press **Send defense** | 2, 3 or 5 |
| **3. Verdict** | The total, four scores, strongest and weakest moment | Read the debate again, press **Defend another decision** | 1 |
| **4. History** | The top 10 and all past debates | Click a debate to see its verdict | 3 |
| **5. Safety** | A supportive message instead of a game | Go back | 1 |

Screens 1 to 3 are at the top of this page. These are the other two:

<table>
<tr>
<th width="50%">4. History</th>
<th width="50%">5. Safety</th>
</tr>
<tr>
<td valign="top"><img src="screens/4-history.png" alt="History screen: leaderboard and past debates (test data)"></td>
<td valign="top"><img src="screens/5-safety.png" alt="Safety screen: a supportive message instead of a debate"></td>
</tr>
</table>

**When something goes wrong, the user sees:**

| Problem | On the screen |
|---|---|
| The AI model is still loading | A banner with the progress. The start button is off until it is ready |
| The opponent stops in the middle | "The opponent lost its train of thought." and a **Try again** button |
| The judge fails | The reason and a **Try again** button. The debate is not lost |
| Too many requests | "Too many requests, slow down." |

---

# Part 2: Technical design

## Containers diagram

![Containers: the browser talks to the frontend, and the frontend to the backend. The backend saves in db and asks ollama through the gateway. Prometheus and grafana are optional](pictures/containers.svg)

**Read it like this:** the browser talks only to **frontend**. It shows the page itself and sends every `/api/` call on to
**backend**. From there, two lines start:

- **Data, down:** backend → **db** → `app_data`. The backend sends queries and never touches the files.
- **AI, right:** backend → **gateway** → **ollama**. The gateway lets the questions through one by one.

Nobody outside can reach backend, db, gateway or ollama directly. The two green boxes at the bottom stay when a container is replaced.

| Container | Its job | Open to the outside | Saved in | Limits |
|---|---|---|---|---|
| 🟦 **frontend** | nginx: the web page, HTTPS, and the way to the backend | Port 8000. With HTTPS also 80 and 443 | `nginx_certificates` | 128 MB, 0.5 CPU |
| 🟦 **backend** | API, rules, database queries, AI prompts | Nothing | Nothing | 256 MB, 1 CPU |
| 🟩 **db** | PostgreSQL: saves and finds the debates | Nothing | `app_data` | 256 MB, 0.5 CPU |
| 🟪 **gateway** | Queue in front of the AI, keeps the AI key | Nothing | Nothing | 128 MB, 0.5 CPU |
| 🟪 **ollama** | Runs the AI model | Nothing | `ollama_models` | 4 GB, 2 CPUs |
| ⬜ prometheus | Collects numbers, checks the alert | Nothing | `prometheus_data` | 512 MB, 0.5 CPU |
| ⬜ grafana | Shows the dashboard | Port 3000, only on the server itself | `grafana_data` | 512 MB, 0.5 CPU |

**Why five containers and not one?** Each has one job, its own memory limit, and can be restarted or replaced alone.

| Without it | With it |
|---|---|
| **No frontend:** the Python code also sends pictures, pages and HTTPS, and is open to everybody | One door to the outside. The page still opens when the backend is down |
| **No db:** the backend writes a file itself, so only one backend can use the data | Many backends could use the same data, and a backup is safe while people play |
| **No gateway:** every question goes to the AI at once, and the backend must know the AI key | One queue, one place for the key. For another AI we change `LLM_BASE_URL`, not the code |

## Detail design of each part

Every part is explained the same way: what goes in, what comes out, what it does, and what can go wrong.

| Part | In one sentence | Code | Who explains it |
|---|---|---|---|
| [A. Frontend](#a-frontend) | The page, and the only door to the outside | `frontend/` | Everybody |
| [B. The API](#b-the-api) | How the page talks to the backend | `app/main.py` | Everybody |
| [C. AI opponent, judge and gateway](#c-ai-opponent-judge-and-gateway) | One model, two roles, one queue | `app/prompts.py`, `app/judge.py`, `app/llm.py`, `app/gateway.py` | Everybody |
| [D. Safety](#d-safety) | Dangerous topics are not a game | `app/safety.py` | Everybody |
| [E. Database](#e-database) | Two tables in PostgreSQL | `app/db.py` | Everybody |
| [F. Image](#f-image) | The backend packed into a box | `Dockerfile`, `.dockerignore`, `Makefile` | Member 1 |
| [G. Compose and settings](#g-compose-and-settings) | Start everything with one command | `docker-compose.yml`, `.env.example`, `app/config.py` | Member 2 |
| [H. Pipeline](#h-pipeline) | GitHub tests every change | `.github/workflows/`, `scripts/smoke.sh`, `scripts/scan.sh` | Member 3 |
| [I. Deployment](#i-deployment) | Put it on a server, and go back if it breaks | `scripts/`, `ansible/`, `frontend/nginx/` | Member 4 |
| [J. Monitoring](#j-monitoring) | See if it works | `app/observability.py`, `monitoring/`, `loadtest/` | Shared by all four |

---

## A. Frontend

**The only container that people outside can reach.**

| | |
|---|---|
| **In** | Every call of the browser |
| **Out** | The page, or the answer of the backend |
| **What it does** | `/` and `/static/`: sends the page (HTML, CSS, JavaScript).<br>`/api/` and `/health`: asks the backend and passes the answer on, word by word.<br>HTTPS: gets the certificate and renews it by itself |
| **What can go wrong** | The backend is down: `503` and "The backend does not answer. Try again in a moment." The page itself still opens |

Everything else is `404`, also `/metrics`, so nobody outside can read our numbers.

## B. The API

A debate is only four calls. Calls 2 and 3 happen three times.

| | Call | The user does | The backend does |
|---|---|---|---|
| **1** | `POST /api/debates` | Presses "Start the debate" | Checks that the topic is safe, saves the debate |
| **2** | `POST /api/debates/{id}/objection` | Reads | Asks the AI for an attack and shows it word by word |
| **3** | `POST /api/debates/{id}/reply` | Presses "Send defense" | Checks and saves the defense |
| **4** | `POST /api/debates/{id}/verdict` | Waits for the score | Asks the AI for scores, checks them, adds them up |

Each call is explained below with its **request**, **response**, **actions** and **errors**.

### Call 1: start a debate

`POST /api/debates`

**Request**

```json
{
  "decision": "I want to quit my job and start my own web design company.",
  "persona": "investor"
}
```

`decision` has 1 to 500 characters. `persona` is `investor`, `parent` or `lawyer`.

**Response**

```json
{"id": "98aa01cb", "status": "active", "safety_message": null}
```

The page needs this `id` for the next calls. (Real ones are longer: 32 characters.) If the topic is dangerous, there
is no debate and no `id`:

```json
{"id": null, "status": "safety", "safety_message": "I'm not going to debate this one..."}
```

**Actions**

1. Look for dangerous topics with a list of keywords.
2. Ask the AI one YES or NO question: is this dangerous?
3. Save the debate and return its `id`. A dangerous decision is never saved.

**Errors**

| Code | Why |
|---|---|
| `503` | The AI model is not ready yet |
| `502` | The AI did not answer |

### Call 2: get an objection

`POST /api/debates/{id}/objection`

**Request:** no body. The `id` is in the address.

**Response:** a live stream, so the user sees the words appear. Each line is one piece:

```
data: {"type": "token", "text": "This "}
data: {"type": "token", "text": "plan "}
data: {"type": "done", "round": 1, "text": "This plan is woefully unprepared..."}
```

**Actions**

1. Check that it is the opponent's turn.
2. Send the opponent's role, the decision and all messages so far to the AI.
3. Pass every word to the page at once, and stop after 80 words.
4. Save the objection.

**Errors**

| Code | Why |
|---|---|
| `404` | There is no debate with this `id` |
| `409` | It is not the opponent's turn, or this debate is already waiting for the AI |
| `503` | The AI model is not ready yet |
| `{"type": "error"}` in the stream | The AI stopped in the middle. Nothing is saved, so the user can try again |

The last one has no error code of its own: the code `200` was already sent before the first word.

### Call 3: send your defense

`POST /api/debates/{id}/reply`

**Request**

```json
{"text": "I saved 18 months of living costs in a separate account..."}
```

`text` has 1 to 1000 characters.

**Response**

```json
{"next": "objection", "safety_message": null}
```

`next` tells the page what to do now:

| `next` | When |
|---|---|
| `objection` | After rounds 1 and 2 |
| `verdict` | After round 3 |
| `safety` | The text is about something dangerous. The debate ends |

**Actions**

1. Check that it is the user's turn.
2. Look for dangerous topics with the list of keywords.
3. Save the defense. If it is dangerous, do not save the text, and end the debate.

**Errors**

| Code | Why |
|---|---|
| `404` | There is no debate with this `id` |
| `409` | It is not the user's turn, for example `debate is waiting for: objection` |

### Call 4: get the verdict

`POST /api/debates/{id}/verdict`

**Request:** no body.

**Response**

```json
{
  "scores": {"addressed_objections": 6, "evidence": 7, "logic": 5, "composure": 8},
  "total": 26,
  "strongest_moment": "The user's defense about having a safety net of 18 months...",
  "weakest_moment": "The user's assertion that having 3 paying customers...",
  "unanswered_objection": "The lack of diversity in their client base...",
  "verdict": "The user's defense provided some relevant and practical evidence, but..."
}
```

**Actions**

1. If this debate has a verdict already, return it again.
2. Send the whole debate to the AI and ask for scores as JSON.
3. Check the answer. If it is wrong, ask one more time.
4. Add up the total: 6 + 7 + 5 + 8 = 26.
5. Save the verdict and count the debate as completed.

**Errors**

| Code | Why |
|---|---|
| `404` | There is no debate with this `id` |
| `409` | The 3 rounds are not finished, or the judge is already working on it |
| `503` | The AI model is not ready yet |
| `502` | The AI did not answer, or its answer was wrong twice. The debate is kept, so the user can try again |

### The other addresses

These only read. They have no request body.

| Address | Response | Action | Errors |
|---|---|---|---|
| `GET /api/debates/{id}` | One debate with all its messages | Read it from the database | `404` |
| `GET /api/history` | The newest 50 finished debates | Read, newest first | |
| `GET /api/leaderboard` | The best 10 debates | Read, highest total first | |
| `GET /api/personas` | The three opponents | Return the fixed list | |
| `GET /health` | Is the app running, is the AI ready? | Return the status | |
| `GET /metrics` | Numbers for Prometheus, as text | Return the counters | From outside, the frontend answers `404` |

<details>
<summary><b>Show example responses of these addresses</b></summary>

`GET /api/debates/{id}`: `role` is `agent` or `user`, `next` says what the debate is waiting for, and `verdict` and
`total` are `null` until the end.

```json
{
  "id": "98aa01cb",
  "decision": "I want to quit my job and start my own web design company.",
  "persona": "investor",
  "status": "active",
  "total": null,
  "created_at": 1797948777.7,
  "verdict": null,
  "messages": [{"role": "agent", "round": 1, "content": "This plan is woefully unprepared..."}],
  "next": "reply"
}
```

`GET /api/history` and `GET /api/leaderboard`:

```json
[{"id": "98aa01cb", "decision": "I want to quit my job...", "persona": "investor", "total": 26, "created_at": 1797948777.7}]
```

`GET /api/personas`:

```json
[{"id": "investor", "name": "Skeptical Investor", "focus": "money and risk"}]
```

`GET /health` answers `200` even while the AI model is loading, because the backend itself is fine:

```json
{"status": "ok", "model_ready": true, "model_status": "ready", "model": "llama3.2:3b", "detail": ""}
```

</details>

### All errors in one table

Every error has the same shape: `{"detail": "debate is waiting for: reply"}`

| Code | In simple words | Example |
|---|---|---|
| `404` | This does not exist | A wrong debate `id` |
| `409` | Not now | Sending a defense before the objection |
| `422` | Your input is wrong | An empty decision, or an opponent that does not exist. `detail` is a list of reasons |
| `429` | Too fast | More than 60 calls per minute from one address. `Retry-After` says how many seconds to wait |
| `502` | The AI failed | No answer, a wrong answer twice, or the queue is full |
| `503` | The AI is not ready yet | The model is still downloading, or the backend itself is down |

`429` can happen on every `/api/` address, and `422` on calls 1 and 3.

### Whose turn is it?

The backend decides, not the browser. It counts the saved messages, so nobody can skip a round or answer twice. That is
where error `409` comes from. After the verdict, the debate is `done` and cannot change.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> objection: start
    objection --> reply: AI attacked
    reply --> objection: round 1, 2
    reply --> verdict: round 3
    verdict --> done: scored
    reply --> safety: dangerous
```

<details>
<summary><b>Show every message of one debate, from start to end</b></summary>

```mermaid
sequenceDiagram
    actor U as Browser
    participant F as frontend
    participant A as backend
    participant D as db
    participant G as gateway
    participant O as ollama
    U->>F: 1. POST /api/debates
    F->>A: pass it on
    A->>A: keyword safety check
    A->>G: "Is this dangerous? YES or NO"
    G->>O: when it is its turn
    O-->>G: NO
    G-->>A: NO
    A->>D: save the debate
    A-->>F: id
    F-->>U: id
    loop 3 rounds
        U->>F: 2. POST /api/debates/{id}/objection
        F->>A: pass it on
        A->>G: role, decision and messages so far
        G->>O: when it is its turn
        O-->>G: words, one by one
        G-->>A: the same words, live
        A-->>F: the same words, live
        F-->>U: the same words, live
        A->>D: save the objection
        U->>F: 3. POST /api/debates/{id}/reply
        F->>A: pass it on
        A->>A: keyword safety check
        A->>D: save the defense
    end
    U->>F: 4. POST /api/debates/{id}/verdict
    F->>A: pass it on
    A->>G: the whole debate, "score this as JSON"
    G->>O: when it is its turn
    O-->>G: JSON
    G-->>A: JSON
    A->>A: check the JSON, add up the total
    A->>D: save the verdict
    A-->>F: scorecard
    F-->>U: scorecard
```

</details>

---

## C. AI opponent, judge and gateway

**It is the same AI model with two different instructions.**

| | 🗡️ Opponent | ⚖️ Judge |
|---|---|---|
| **In** | Its role, the decision, all messages so far | The decision and the whole debate |
| **Out** | One objection, at most 80 words, live | Four scores and four short texts, as JSON |
| **What it does** | Attacks the weakest point, never repeats, never agrees | Gives 0 to 10 for: addressed objections, evidence, logic, composure |
| **Creativity** (`temperature`) | High (0.8), so every debate is different | Low (0.2), so scores are more stable |
| **What can go wrong** | Empty or broken answer: error, nothing saved | Wrong JSON: ask once more, then `502` |

Three things worth knowing:

- **The backend adds up the total, not the AI.** Small models make mistakes with numbers.
- **The model loads in the background.** The backend starts at once, downloads the model if it is missing, and tries again
  every 3 seconds until it is ready.
- **The AI answers one question at a time.** More users means more waiting. On a laptop, about 2 debates at the same
  time work well.

**The gateway** stands between the backend and the AI, like one counter with one waiting line:

| | |
|---|---|
| **In** | A question from the backend: `POST /v1/chat/completions` |
| **Out** | The answer of the AI, passed on word by word |
| **What it does** | Lets one question through at a time, first come, first served. Up to 20 wait. Adds the AI key, if there is one |
| **What can go wrong** | The queue is full: `503` at once.<br>The AI is down: 3 tries to connect, then `502`.<br>In both cases the page says "The model failed to answer. Try again." |

## D. Safety

**Some topics need a person, not a game.**

| | |
|---|---|
| **In** | A decision or a defense |
| **Out** | "Safe", or a supportive message. There are four: self-harm, harming others, medical, general |
| **What it does** | 1. A list of keywords. It works even when the AI is not ready.<br>2. For the decision only: one YES or NO question to the AI, for what the list missed |
| **What can go wrong** | The AI does not answer the question: `502`, and no debate starts |

A dangerous text is not saved, because everybody can see the history. Neither check is perfect: the list knows only
its words, and a small model can be wrong.

## E. Database

**Two tables: one row per debate, one row per message.**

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
| **In and out** | Only `app/db.py` talks to the database. The other code calls its functions |
| **What it does** | Creates the tables on the first start, saves each message at once, sorts the history and the leaderboard |
| **What can go wrong** | The database is down: the user sees "The database did not answer. Try again." When it is back, the backend continues by itself |

**Why PostgreSQL?** It is a real database server: several programs can use it at the same time, it checks the data types, and
a backup is safe while people play. The price: one more container to run.

**What about SQLite?** For the unit tests and `make run`, the same code uses one SQLite file, so they need no server.

---

## F. Image

**The backend and everything it needs, packed into one file that runs the same everywhere.** The frontend has its own
small image, made from `frontend/Dockerfile`: nginx plus the page (104 MB).

| | |
|---|---|
| **In** | The folder `app/` and `requirements.txt`. `.dockerignore` keeps everything else out, also your secrets |
| **Out** | One image of about 108 MB |
| **What it does** | Installs the packages, keeps only the result, runs as a normal user (not root), asks `/health` every 15 seconds |
| **What can go wrong** | Three failed health checks: Docker marks the container `unhealthy`, and a deploy stops |

Member 1 explains this part: [member1.md](member1.md)

## G. Compose and settings

**One command, `docker compose up`, starts everything in the right order.**

| | |
|---|---|
| **In** | `docker-compose.yml` and your settings in `.env` |
| **Out** | Five running containers. HTTPS and monitoring can be switched on |
| **What it does** | Creates the network and the volumes, starts db and ollama, waits until they are healthy, then starts the gateway, the backend and the frontend |
| **What can go wrong** | A wrong setting: the backend stops (exit code 78) and lists every problem.<br>A crash: the container starts again by itself |

Member 2 explains this part: [member2.md](member2.md)

## H. Pipeline

**GitHub tests every change, so broken code does not reach the users.**

```mermaid
flowchart LR
    PR(["Pull request"]) --> T["Lint and unit tests"]
    PR --> S["Build and security scan"]
    PR --> K["Smoke test: play one debate"]
    PR --> M["Task checks of the member"]
    MG(["Merge to main"]) --> CI["The same tests again"] --> PUB["Publish the image"]
    classDef start fill:#FFF1D6,stroke:#E09B1A,color:#1B2430
    classDef work fill:#DCEBFF,stroke:#2F6FDB,color:#1B2430
    classDef out fill:#DDF5E4,stroke:#2E9B57,color:#1B2430
    class PR,MG start
    class T,S,K,M,CI work
    class PUB out
```

| | |
|---|---|
| **In** | A pull request, or a merge to `main` |
| **Out** | Green or red checks. After a merge: two images (backend, frontend) with the tags `latest` and the git SHA (the ID of the code) |
| **What it does** | Runs the tests, scans both images with Trivy, starts everything with a fake AI and plays one debate |
| **What can go wrong** | Any failed step turns red, and nothing is published |

Member 3 explains this part: [member3.md](member3.md)

## I. Deployment

**One command puts a version on the server. If it is broken, the old one comes back.**

| | |
|---|---|
| **In** | A server and a version: `scripts/deploy.sh user@host TAG` |
| **Out** | The new version runs, and the old version is written down |
| **What it does** | Ansible prepares the server: Docker, firewall, backup every night.<br>`deploy.sh` downloads both images, starts them and waits until they are healthy |
| **What can go wrong** | The new version is not healthy: `deploy.sh` goes back by itself.<br>You find a bug later: `scripts/rollback.sh user@host` |

Member 4 explains this part: [member4.md](member4.md)

## J. Monitoring

**Logs say what happened, numbers say how often, and the alert says when to look.**

| | |
|---|---|
| **In** | Every request and every question to the AI |
| **Out** | One log line per request with a request ID, numbers on `/metrics`, a dashboard, one alert |
| **What it does** | Prometheus reads the numbers every 15 seconds, and Grafana draws them. A load test measures how many users fit |
| **What can go wrong** | More than 5% of the requests fail for 5 minutes: the alert fires. It shows on the dashboard, but nobody gets a message yet |

All four members explain this part: [monitoring.md](monitoring.md)

---

# Known limits

- The AI model is small. Sometimes its objections are weak, and the same debate can get a slightly different score.
- There are no accounts, so everyone who can open the page sees the history.
- There is one server. If it is down, the app is down.
- Not tried on a real server yet: the deployment, HTTPS with a real domain, and the backup running by itself at night.

# Words used here

| Word | Meaning |
|---|---|
| **Frontend** | The part people see: the web page |
| **Backend** | The part behind it: rules, database queries, AI prompts |
| **Proxy** | A program in the middle that passes calls on |
| **API** | The addresses that the web page calls to talk to the backend |
| **Request, response** | What the page sends, and what it gets back |
| **JSON** | A simple text format for data: `{"name": "value"}` |
| **Stream** | An answer that arrives piece by piece instead of all at once |
| **Image** | The packed app. **Container**: an image that is running |
| **Docker Compose** | Starts several containers together from one file |
| **PostgreSQL** | A database: a program that saves data in tables and finds it again |
| **Gateway** | One door that all questions to the AI go through |
| **nginx** | A web server. Here it is our frontend: it sends the page, adds HTTPS and is the proxy to the backend |
| **Volume** | A folder that stays when its container is replaced |
| **Profile** | A group of optional containers that you switch on |
| **AI model** | The program that writes the text. Ours is `llama3.2:3b`, and **ollama** runs it |
| **Prompt** | The instructions we give the AI model |
| **Pipeline** | The steps that GitHub runs by itself for every change |
| **Smoke test** | A short test: does it start, and does the main thing work? |
| **Deploy, rollback** | Put a new version on the server, or go back to the old one |
