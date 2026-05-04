from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aws_jira_router.config import AppConfig
from aws_jira_router.db import RouterStore
from aws_jira_router.events import parse_health_event
from aws_jira_router.jira import JiraClient
from aws_jira_router.matcher import find_matching_rule
from aws_jira_router.triage import build_triage_plan


@dataclass(frozen=True)
class ProcessResult:
    status: str
    reason: str
    jira_issue_key: str | None = None


class EventProcessor:
    def __init__(self, config: AppConfig, store: RouterStore, jira: JiraClient):
        self.config = config
        self.store = store
        self.jira = jira

    def process(self, payload: dict[str, Any]) -> ProcessResult:
        event = parse_health_event(payload)
        if not event.event_arn:
            return ProcessResult("ignored", "missing eventArn")

        match = find_matching_rule(event, self.config.rules)
        if not match.matched or match.rule is None:
            self.store.record_event(event, ignored=True, reason=match.reason)
            return ProcessResult("ignored", match.reason)

        triage = build_triage_plan(event, match.rule, self.config.owners, match.reason)
        self.store.record_event(event, ignored=False, reason=match.reason)
        mapping = self.store.get_mapping(event.dedupe_key)
        if mapping is not None:
            self.jira.add_comment(mapping.jira_issue_key, event, triage)
            return ProcessResult("updated", "existing Jira issue updated", mapping.jira_issue_key)

        issue_key = self.jira.create_issue(event, triage.effective_rule, triage)
        self.store.save_mapping(event.dedupe_key, issue_key)
        return ProcessResult("created", "created Jira issue", issue_key)
