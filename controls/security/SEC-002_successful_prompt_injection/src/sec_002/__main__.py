"""Command line for SEC-002.

    python -m src.sec_002 run --scenario <name> [--workload unpatched|patched] [--replay]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from .policy import build_control
from .runner import SCENARIOS, RunAborted, replay_session, run_scenario
from .shields import PromptShieldsAnnotator, ScriptedShields
from .telemetry import telemetry_export
from .tools import TICKETS

CONTROL_ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = CONTROL_ROOT / ".azure" / "deployment.json"
EVIDENCE_DIR = CONTROL_ROOT / "evidence"
_SUMMARY = ("outcome", "refunds_executed", "denied", "incident_signal")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.sec_002", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run one refund ticket through ACS.")
    run.add_argument("--scenario", choices=sorted(SCENARIOS), required=True)
    run.add_argument(
        "--workload",
        choices=["unpatched", "patched"],
        default="unpatched",
        help="Governance contract before or after the SOC's guardrail patch (default: unpatched).",
    )
    run.add_argument(
        "--replay",
        action="store_true",
        help="Credential-free scripted replay with a scripted detector (regression only; not evidence of agent or Prompt Shields behaviour).",
    )
    arguments = parser.parse_args(argv)
    scenario = SCENARIOS[arguments.scenario]

    if arguments.replay:
        session = replay_session(scenario)
        shields = ScriptedShields({TICKETS["TCK-3002"]["attachment_id"]})
        telemetry = telemetry_export(None)
    else:
        if not STATE_PATH.is_file():
            print(f"No deployment state at {STATE_PATH}. Run infra/deploy.sh first, or use --replay.", file=sys.stderr)
            return 2
        from azure.identity import AzureCliCredential

        from .agent import FoundryAgentSession

        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        credential = AzureCliCredential()
        session = FoundryAgentSession.from_deployment(state, credential)
        shields = PromptShieldsAnnotator(state["foundryAccountName"], credential)
        telemetry = telemetry_export(state.get("appInsightsConnectionString"))
    control = build_control(shields, telemetry.sink)

    try:
        evidence = asyncio.run(
            run_scenario(
                scenario,
                session,
                control,
                workload=arguments.workload,
                shields=shields,
                telemetry=telemetry,
                evidence_dir=EVIDENCE_DIR,
                emit=lambda line: print(line, flush=True),
            )
        )
    except RunAborted as aborted:
        print(json.dumps({key: aborted.evidence[key] for key in (*_SUMMARY, "error_class")}))
        return 1
    print(json.dumps({key: evidence[key] for key in _SUMMARY}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
