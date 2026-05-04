from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from aws_jira_router.config import Rule
from aws_jira_router.events import HealthEvent


@dataclass(frozen=True)
class MatchResult:
    matched: bool
    rule: Rule | None
    reason: str


def find_matching_rule(event: HealthEvent, rules: list[Rule]) -> MatchResult:
    for rule in rules:
        result = match_rule(event, rule)
        if result.matched:
            return result
    return MatchResult(False, None, "no enabled rule matched")


def match_rule(event: HealthEvent, rule: Rule) -> MatchResult:
    if not rule.enabled:
        return MatchResult(False, None, f"rule disabled: {rule.name}")
    if rule.services and event.service not in rule.services:
        return MatchResult(False, None, f"service {event.service} not allowed")
    if rule.categories and event.category not in rule.categories:
        return MatchResult(False, None, f"category {event.category} not allowed")
    if rule.actionability and event.actionability not in rule.actionability:
        return MatchResult(False, None, f"actionability {event.actionability} not allowed")
    if rule.regions and event.region not in rule.regions:
        return MatchResult(False, None, f"region {event.region} not allowed")
    if rule.account_ids and event.account_id not in rule.account_ids:
        return MatchResult(False, None, f"account {event.account_id} not allowed")
    if rule.keywords and not any(keyword in event.searchable_text for keyword in rule.keywords):
        return MatchResult(False, None, "no keyword matched")
    if rule.max_days_until_start is not None and event.start_time is not None:
        now = datetime.now(timezone.utc)
        days = (event.start_time - now).days
        if days > rule.max_days_until_start:
            return MatchResult(False, None, f"start time is {days} days away")
    return MatchResult(True, rule, f"matched rule: {rule.name}")

