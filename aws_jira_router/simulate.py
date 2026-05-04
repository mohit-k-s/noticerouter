from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from aws_jira_router.config import load_config
from aws_jira_router.events import parse_health_event
from aws_jira_router.matcher import find_matching_rule
from aws_jira_router.triage import build_triage_plan


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rules", required=True)
    parser.add_argument("--event", help="Event JSON file. Reads stdin when omitted.")
    args = parser.parse_args()

    config = load_config(args.rules)
    payload = _load_payload(args.event)
    event = parse_health_event(payload)
    match = find_matching_rule(event, config.rules)

    if not match.matched or match.rule is None:
        print(f"IGNORED: {match.reason}")
        return

    triage = build_triage_plan(event, match.rule, config.owners, match.reason)
    print(f"MATCHED: {triage.rule.name}")
    print(f"Reason: {triage.match_reason}")
    print(f"Owner route: {triage.owner.name if triage.owner else 'none matched'}")
    print(
        "Jira: "
        f"{triage.effective_rule.jira_project_key} / "
        f"{triage.effective_rule.jira_issue_type} / "
        f"{triage.impact.priority} ({triage.impact.score}/100) / "
        f"{triage.effective_rule.jira_assignee_id}"
    )
    print("Impact signals:")
    for reason in triage.impact.reasons:
        print(f"- {reason}")
    print("Suggested action:")
    print(triage.impact.suggested_action)


def _load_payload(path: str | None) -> dict[str, Any]:
    if path is None:
        return json.loads(sys.stdin.read())
    with open(path, encoding="utf-8") as file:
        return json.load(file)


if __name__ == "__main__":
    main()
