# How IncidentMind uses Hindsight memory

All of IncidentMind's knowledge lives in a single Hindsight memory bank. The agent itself is stateless: take away the bank and it becomes a generic chatbot (that is exactly what the "Without memory" column in the UI shows).

All Hindsight calls are in [`incidentmind/memory.py`](../incidentmind/memory.py).

## 1. A bank with an SRE mission

```python
c.create_bank(
    bank_id="incidentmind-ledgerly-sre",
    name="IncidentMind - Ledgerly SRE",
    mission=BANK_MISSION,          # "You are the long-term memory of an SRE on-call team..."
    retain_mission=RETAIN_MISSION, # "Extract services, error messages, root causes, fix commands..."
)
```

The `retain_mission` steers fact extraction toward what an on-call engineer needs: error strings, commands, root causes, timings, people and lessons, with incident IDs kept attached.

## 2. Retain: post-mortems, fixes and feedback

Three kinds of content are retained:

| Content | `context` | `timestamp` | `document_id` | `tags` |
|---|---|---|---|---|
| Past post-mortems (seed, `retain_batch`) | `incident post-mortem` | date the incident happened | incident ID | `service:<name>`, `severity:<SEV>` |
| A new resolution logged in the UI | `incident resolution logged by on-call engineer` | now | incident ID | `service:<name>` |
| Feedback on a suggestion | `on-call engineer feedback on an IncidentMind suggestion` | now | none | none |

Setting `timestamp` to when the incident really happened matters: Hindsight keeps the time of each fact, so recall can tell the June fix from the October fix, and the agent is told to prefer the most recent lesson.

From 10 post-mortems Hindsight extracted about 50 facts and, in the background, consolidated them into observations such as:

> INC-2151 was the second connection-exhaustion incident on ledger-db, following INC-2041.

> Lessons learned from INC-2151: Verify all pods route through PgBouncer and validate HPA max replicas against database connection limits.

## 3. Recall: memory before every answer

```python
c.recall(
    bank_id=self.bank_id,
    query=alert,                      # the raw alert text
    budget="mid",
    max_tokens=3000,
    tags=[f"service:{service}"],
    tags_match="any",
)
```

Recall runs Hindsight's combined retrieval (semantic, keyword, entity graph and time) and returns world facts, experiences and observations. `tags_match="any"` puts the affected service's memories first but still returns untagged memories such as feedback, because a lesson about Redis may be logged without a tag.

The recalled memories are passed to the LLM as a numbered TEAM MEMORY block. The system prompt says:

- only cite incident IDs, people, numbers and fixes that appear in TEAM MEMORY
- never re-suggest something that feedback in memory says did not work
- prefer the most recent fix when past incidents disagree
- if there is no memory, say so and fall back to general practice

## What changes because of memory

| Situation | Without memory | With Hindsight |
|---|---|---|
| Connection exhaustion on payments-api | "Raise max_connections or reduce the pool" | Cites INC-2151 and INC-2041; checks for pods bypassing PgBouncer and caps HPA at 24 |
| OOMKills at 01:05 | "Check for a memory leak or traffic spike" | "Lines up with the refund batch cron (INC-2139). Pause the cron first." |
| First-ever replica-lag alert | Generic | Still mostly generic, with Medium confidence: there is nothing to recall |
| Replica lag after the fix was logged | Generic | "Same as INC-2178: kill the long query on the replica, set max_standby_streaming_delay = 30s" |
| Redis evictions after "flush ff:* didn't work" feedback | Suggests flushing ff:* | Goes straight to the rec:* keys without a TTL |
