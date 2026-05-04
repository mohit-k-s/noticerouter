from __future__ import annotations

import tempfile
import unittest

from aws_jira_router.config import AppConfig, OwnerRoute, Rule
from aws_jira_router.db import RouterStore
from aws_jira_router.processor import EventProcessor


class FakeJira:
    def __init__(self) -> None:
        self.created = 0
        self.comments = 0
        self.project_keys: list[str] = []
        self.priorities: list[str] = []

    def create_issue(self, event, rule, triage=None) -> str:
        self.created += 1
        self.project_keys.append(rule.jira_project_key)
        if triage is not None:
            self.priorities.append(triage.impact.priority)
        return "DEVOPS-1"

    def add_comment(self, issue_key, event, triage=None) -> None:
        self.comments += 1


class ProcessorTests(unittest.TestCase):
    def test_creates_once_then_comments_on_duplicate(self) -> None:
        with tempfile.NamedTemporaryFile() as db_file:
            store = RouterStore(db_file.name)
            jira = FakeJira()
            processor = EventProcessor(
                AppConfig(
                    rules=[
                        Rule(
                            name="devops",
                            jira_project_key="DEVOPS",
                            jira_assignee_id="abc",
                            services=["EKS"],
                            keywords=["upgrade"],
                        )
                    ]
                ),
                store,
                jira,  # type: ignore[arg-type]
            )

            first = processor.process(_payload())
            second = processor.process(_payload())

            self.assertEqual("created", first.status)
            self.assertEqual("updated", second.status)
            self.assertEqual(1, jira.created)
            self.assertEqual(1, jira.comments)

    def test_owner_route_overrides_jira_project_and_scores_impact(self) -> None:
        with tempfile.NamedTemporaryFile() as db_file:
            store = RouterStore(db_file.name)
            jira = FakeJira()
            processor = EventProcessor(
                AppConfig(
                    rules=[
                        Rule(
                            name="devops",
                            jira_project_key="DEVOPS",
                            jira_assignee_id="abc",
                            services=["EKS"],
                            keywords=["upgrade"],
                        )
                    ],
                    owners=[
                        OwnerRoute(
                            name="platform",
                            jira_project_key="PLATFORM",
                            jira_assignee_id="platform-owner",
                            services=["EKS"],
                            account_ids=["111111111111"],
                            priority_boost=10,
                        )
                    ],
                ),
                store,
                jira,  # type: ignore[arg-type]
            )

            result = processor.process(_payload())

            self.assertEqual("created", result.status)
            self.assertEqual(["PLATFORM"], jira.project_keys)
            self.assertEqual(["P1"], jira.priorities)


def _payload() -> dict:
    return {
        "account": "111111111111",
        "region": "us-east-1",
        "detail": {
            "eventArn": "arn:aws:health:us-east-1::event/EKS/example",
            "service": "EKS",
            "eventTypeCode": "AWS_EKS_PLANNED_LIFECYCLE_EVENT",
            "eventTypeCategory": "scheduledChange",
            "eventRegion": "us-east-1",
            "actionability": "ACTION_REQUIRED",
            "eventDescription": [{"latestDescription": "Upgrade required."}],
        },
    }


if __name__ == "__main__":
    unittest.main()
