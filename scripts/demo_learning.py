"""Terminal demo: watch IncidentMind learn a new kind of incident.

1. A replica-lag alert fires. The team has never seen one, so memory has
   nothing useful and the agent gives generic advice.
2. The on-call engineer fixes it and logs the fix (Hindsight retain).
3. The same kind of alert fires a week later. The agent recalls the fix and
   tells the engineer exactly what worked last time.

Usage:  python scripts/demo_learning.py
"""

import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from incidentmind.agent import IncidentAgent  # noqa: E402

FIRST_ALERT = (
    "ledger-db read replica lag is 900 seconds and growing. Customers see stale "
    "balances in the app after payments. Primary is healthy."
)
SECOND_ALERT = (
    "Replica lag alert on ledger-db replica-2: 640s behind primary. Balance "
    "page shows old values. Started around 02:00."
)


def banner(text: str) -> None:
    print("\n" + "=" * 78 + f"\n{text}\n" + "=" * 78)


def show(result) -> None:
    print(f"[model: {result.model} | memories recalled: {len(result.memories)}]\n")
    print(textwrap.indent(result.answer, "  "))


def main() -> None:
    agent = IncidentAgent()

    banner("STEP 1  First replica-lag alert. The team has never seen one.")
    print(FIRST_ALERT)
    show(agent.triage(FIRST_ALERT, service="ledger-db"))

    banner("STEP 2  Engineer fixes it and logs the fix -> Hindsight retain()")
    agent.memory.retain_resolution(
        incident_id="INC-2178",
        service="ledger-db",
        alert=FIRST_ALERT,
        root_cause=(
            "The nightly analytics export ran a 40-minute SELECT on replica-2. With "
            "max_standby_streaming_delay = -1 the replica paused WAL replay until the "
            "query finished."
        ),
        fix=(
            "Found the long query with SELECT pid, now() - xact_start, query FROM "
            "pg_stat_activity ORDER BY 2 DESC; killed it with pg_terminate_backend(pid). "
            "Lag cleared in 3 minutes. Then set max_standby_streaming_delay = 30s and "
            "moved the analytics export to the dedicated replica-analytics node."
        ),
        resolved_by="Sneha Kulkarni",
        minutes=55,
    )
    print("Retained INC-2178 into Hindsight.")

    banner("STEP 3  A week later, a similar alert fires on another night")
    print(SECOND_ALERT)
    show(agent.triage(SECOND_ALERT, service="ledger-db"))


if __name__ == "__main__":
    main()
