from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from aws_jira_router.config import Rule
from aws_jira_router.events import parse_health_event
from aws_jira_router.matcher import match_rule


class MatcherTests(unittest.TestCase):
    def test_matches_relevant_action_required_event(self) -> None:
        event = parse_health_event(_payload("EKS", "Upgrade required for end of support"))
        rule = Rule(
            name="devops",
            jira_project_key="DEVOPS",
            jira_assignee_id="abc",
            services=["EKS"],
            categories=["scheduledChange"],
            actionability=["ACTION_REQUIRED"],
            keywords=["end of support"],
            max_days_until_start=180,
        )

        result = match_rule(event, rule)

        self.assertTrue(result.matched)

    def test_ignores_service_not_in_rule(self) -> None:
        event = parse_health_event(_payload("S3", "Upgrade required for end of support"))
        rule = Rule(
            name="devops",
            jira_project_key="DEVOPS",
            jira_assignee_id="abc",
            services=["EKS"],
        )

        result = match_rule(event, rule)

        self.assertFalse(result.matched)
        self.assertIn("service", result.reason)

    def test_ignores_event_without_keyword(self) -> None:
        event = parse_health_event(_payload("EKS", "Routine maintenance window"))
        rule = Rule(
            name="devops",
            jira_project_key="DEVOPS",
            jira_assignee_id="abc",
            services=["EKS"],
            keywords=["end of support"],
        )

        result = match_rule(event, rule)

        self.assertFalse(result.matched)
        self.assertEqual("no keyword matched", result.reason)


def _payload(service: str, description: str) -> dict:
    return {
        "account": "111111111111",
        "region": "us-east-1",
        "detail": {
            "eventArn": f"arn:aws:health:us-east-1::event/{service}/example",
            "service": service,
            "eventTypeCode": f"AWS_{service}_PLANNED_LIFECYCLE_EVENT",
            "eventTypeCategory": "scheduledChange",
            "eventRegion": "us-east-1",
            "actionability": "ACTION_REQUIRED",
            "startTime": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
            "eventDescription": [{"latestDescription": description}],
        },
    }


if __name__ == "__main__":
    unittest.main()

