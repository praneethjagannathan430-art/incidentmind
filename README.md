# IncidentMind

**The on-call agent that remembers every incident your team has ever fixed.**

When production breaks at 3 AM, the fix is usually already known. It is buried in a post-mortem from four months ago, or in the head of the engineer who is asleep. IncidentMind is an incident-response agent built on [Hindsight](https://github.com/vectorize-io/hindsight) agent memory. It recalls how similar incidents were resolved before, tells the on-call engineer what worked (and what didn't), and learns from every new resolution and every piece of feedback.

![IncidentMind: the same alert triaged without memory (left) and with Hindsight memory (right)](docs/screenshot.png)

## Without memory vs with memory

Same alert, same model (`openai/gpt-oss-120b` on Groq):

> `payments-api`: 502 errors on POST /v2/charges, p99 8s. `FATAL: remaining connection slots are reserved...` HPA scaled payments-api to 28 pods 10 minutes ago.

| Without memory | With Hindsight memory |
|---|---|
| "Postgres ran out of connections. Increase `max_connections` or reduce the pool size." Confidence: Medium. No history. | "Same pattern as **INC-2151** (Oct 30) and **INC-2041** (Jun 3). Check that every pod goes through PgBouncer: last time a stale ConfigMap made some pods bypass it. Cap HPA `maxReplicas` at 24, the limit the team settled on." Confidence: High. |

And it learns. The first replica-lag alert the team ever sees gets a generic answer. After the engineer logs the fix, the next replica-lag alert gets the exact fix, the person who found it and how long it took (see `scripts/demo_learning.py`).

## How Hindsight memory is used

Memory is the whole product, not a feature bolted on. IncidentMind uses one Hindsight memory bank per team (`incidentmind-ledgerly-sre`) and three memory operations:

| When | Hindsight call | What is stored or retrieved |
|---|---|---|
| Onboarding | `create_bank` with an SRE `mission` and `retain_mission` | Tells Hindsight to extract services, error messages, root causes, fix commands, people, timings and lessons, and to keep incident IDs attached. |
| Onboarding | `retain_batch` | The team's past post-mortems, each with its real date as `timestamp`, the incident ID as `document_id`, and `service:` / `severity:` tags. |
| Alert fires | `recall` (budget `mid`, tag-filtered by service, `tags_match="any"`) | Facts, experiences and observations relevant to the alert: past incidents, fixes, lessons, and feedback. These are given to the LLM as TEAM MEMORY, and the prompt forbids citing anything that is not in memory. |
| Incident resolved | `retain` | The engineer's root cause and fix, timestamped now, tagged with the service. The next similar alert recalls it. |
| Feedback | `retain` | "This suggestion worked / did NOT work, because ...". The agent is told never to repeat a suggestion that memory says failed. |

Hindsight does the hard parts: it extracts structured facts from free-text post-mortems, links entities (services, people, incidents) across documents, keeps the time each thing happened so recent fixes win, and consolidates repeated patterns into **observations** (for example, it learns that `payments-api` has had connection exhaustion on `ledger-db` twice). More detail: [docs/HINDSIGHT.md](docs/HINDSIGHT.md).

## Architecture

```mermaid
flowchart LR
    A[Alert / symptoms] --> B[FastAPI server]
    B -->|recall| H[(Hindsight memory bank)]
    H -->|past incidents, fixes, feedback| B
    B -->|alert + TEAM MEMORY| L[Groq LLM<br/>gpt-oss-120b, fallback qwen3-32b]
    L --> B --> U[Web UI: side-by-side<br/>with / without memory]
    U -->|log fix / feedback| B -->|retain| H
    P[Past post-mortems] -->|retain_batch| H
```

```
incidentmind/
  config.py      settings from env / .env
  memory.py      all Hindsight calls (create_bank, retain, retain_batch, recall)
  agent.py       triage: recall -> grounded prompt -> LLM
  llm.py         Groq client with model fallback and <think> stripping
  server.py      FastAPI API + static UI
static/          web UI (vanilla JS, no build step)
data/past_incidents.json   10 realistic post-mortems for "Ledgerly", a payments company
scripts/seed_memory.py     load post-mortems into Hindsight
scripts/demo_learning.py   terminal demo of the agent learning a new incident type
```

## Run it

Requirements: Python 3.10+, a [Hindsight Cloud](https://ui.hindsight.ai) API key (or a self-hosted Hindsight) and a free [Groq](https://console.groq.com/keys) API key.

```bash
git clone https://github.com/praneethjagannathan430-art/incidentmind.git && cd incidentmind
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then fill in HINDSIGHT_API_KEY and GROQ_API_KEY

python scripts/seed_memory.py --reset     # load the team's past post-mortems (about 10 s)
uvicorn incidentmind.server:app --port 8000
# open http://localhost:8000
```

Terminal demo of the learning loop:

```bash
python scripts/seed_memory.py --reset     # start from a clean bank
python scripts/demo_learning.py
```

## Demo script (2 minutes)

1. Click **DB connections maxed** and **Triage**. Left: generic advice. Right: cites INC-2151 and INC-2041 and gives the team's real fix.
2. Open **What it recalled from Hindsight** to show the memories behind the answer.
3. Paste a new kind of alert (for example replica lag). The agent has no good history and says so.
4. Fill in **Log how you fixed it** and save. This is a Hindsight `retain`.
5. Triage a similar replica-lag alert again. It now recalls the fix, who did it and how long it took.
6. Click **It didn't work** with a note. Triage again: the agent avoids that suggestion.

## API

| Method | Path | Body |
|---|---|---|
| GET | `/api/status` | |
| POST | `/api/triage` | `{alert, service?, use_memory}` |
| POST | `/api/resolve` | `{alert, service, root_cause, fix, resolved_by, minutes?, incident_id?}` |
| POST | `/api/feedback` | `{alert, suggestion, helpful, note?}` |

## Notes and limits

- The incident data is synthetic but modelled on real failure modes (connection-pool exhaustion, certificate rotation, cache eviction, OOMs in batch jobs, lock-holding migrations, stale CDN assets).
- The LLM answer is only as good as what is in memory. With an empty bank it falls back to general best practice and says so.
- Each Hindsight operation opens its own client, because the Python client's HTTP session is tied to one event loop and the web server uses a thread pool.

## Links

- Hindsight on GitHub: https://github.com/vectorize-io/hindsight
- Hindsight docs: https://hindsight.vectorize.io/
- What is agent memory: https://vectorize.io/what-is-agent-memory

MIT licensed.
