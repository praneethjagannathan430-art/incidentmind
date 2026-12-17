"""The IncidentMind triage agent.

triage(alert) runs in two modes so the value of memory is visible:

* use_memory=False - the LLM sees only the alert (a generic on-call bot)
* use_memory=True  - Hindsight recalls relevant past incidents, fixes and
  feedback first, and the LLM must ground its answer in them
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from . import llm
from .memory import IncidentMemory, Memory

SYSTEM_PROMPT = """You are IncidentMind, an on-call assistant for the SRE team at \
Ledgerly, a payments company. An alert just fired. Help the on-call engineer \
fix it fast.

Reply in Markdown with exactly these sections:
### Likely cause
### First actions
(numbered, concrete steps or commands, most important first)
### Seen before?
### Confidence
(High, Medium or Low, with one sentence why)

Rules:
- Be brief and specific. The engineer is reading this at 3 AM.
- Only cite incident IDs, people, numbers and fixes that appear in the \
TEAM MEMORY section. Never invent them.
- Describe each past incident accurately: do not give one incident the root \
cause of another.
- Prefer the most recent fix and lesson when past incidents disagree.
- If TEAM MEMORY contains feedback saying a suggestion did NOT work, do not \
suggest it again and say so.
- If there is no TEAM MEMORY, say under "Seen before?" that you have no \
history for this team, and give general best-practice guidance."""


@dataclass
class TriageResult:
    answer: str
    model: str
    used_memory: bool
    memories: list[dict] = field(default_factory=list)


class IncidentAgent:
    def __init__(self, memory: IncidentMemory | None = None) -> None:
        self.memory = memory or IncidentMemory()

    def triage(self, alert: str, service: str | None = None, use_memory: bool = True) -> TriageResult:
        memories: list[Memory] = []
        if use_memory:
            memories = self.memory.recall(alert, service=service)

        user = f"ALERT (service: {service or 'unknown'}):\n{alert.strip()}\n\n"
        if memories:
            user += "TEAM MEMORY (recalled from Hindsight, most relevant first):\n"
            for i, m in enumerate(memories, 1):
                when = f" [{m.occurred[:10]}]" if m.occurred else ""
                user += f"{i}.{when} {m.text}\n"
        else:
            user += "TEAM MEMORY: none available.\n"

        answer, model = llm.chat(SYSTEM_PROMPT, user)
        return TriageResult(
            answer=answer,
            model=model,
            used_memory=use_memory,
            memories=[asdict(m) for m in memories],
        )
