from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone

from aws_jira_router.config import OwnerRoute, Rule
from aws_jira_router.events import HealthEvent


@dataclass(frozen=True)
class ImpactAssessment:
    score: int
    priority: str
    jira_priority: str
    reasons: list[str]
    suggested_action: str


@dataclass(frozen=True)
class TriagePlan:
    rule: Rule
    effective_rule: Rule
    match_reason: str
    impact: ImpactAssessment
    owner: OwnerRoute | None = None


RISK_KEYWORDS = {
    "certificate": "certificate or trust material may expire",
    "tls": "TLS compatibility may change",
    "end of support": "supported version window is closing",
    "end of life": "supported version window is closing",
    "deprecated": "deprecated capability needs migration",
    "deprecation": "deprecated capability needs migration",
    "retirement": "resource or feature retirement is planned",
    "upgrade required": "upgrade is explicitly required",
}


def build_triage_plan(
    event: HealthEvent,
    rule: Rule,
    owners: list[OwnerRoute],
    match_reason: str,
) -> TriagePlan:
    owner = find_owner(event, owners)
    effective_rule = _apply_owner(rule, owner)
    impact = assess_impact(event, owner)
    return TriagePlan(
        rule=rule,
        effective_rule=effective_rule,
        match_reason=match_reason,
        owner=owner,
        impact=impact,
    )


def find_owner(event: HealthEvent, owners: list[OwnerRoute]) -> OwnerRoute | None:
    for owner in owners:
        if _owner_matches(event, owner):
            return owner
    return None


def assess_impact(event: HealthEvent, owner: OwnerRoute | None = None) -> ImpactAssessment:
    score = 0
    reasons: list[str] = []

    if event.actionability == "ACTION_REQUIRED":
        score += 35
        reasons.append("AWS marked this as action required")
    if event.category == "issue":
        score += 25
        reasons.append("event category is an active issue")
    elif event.category == "scheduledChange":
        score += 15
        reasons.append("event category is a scheduled change")
    elif event.category == "accountNotification":
        score += 10
        reasons.append("event category is an account notification")

    if event.start_time is not None:
        days = (event.start_time - datetime.now(timezone.utc)).days
        if days <= 7:
            score += 35
            reasons.append(f"deadline/start is within {max(days, 0)} days")
        elif days <= 30:
            score += 25
            reasons.append(f"deadline/start is within {days} days")
        elif days <= 90:
            score += 15
            reasons.append(f"deadline/start is within {days} days")
        elif days <= 180:
            score += 5
            reasons.append(f"deadline/start is within {days} days")

    for keyword, reason in RISK_KEYWORDS.items():
        if keyword in event.searchable_text:
            score += 20
            reasons.append(reason)
            break

    if event.affected_resource_count >= 10:
        score += 10
        reasons.append(f"{event.affected_resource_count} affected resources")
    if event.affected_account_count >= 2:
        score += 10
        reasons.append(f"{event.affected_account_count} affected accounts")
    if owner is not None and owner.priority_boost:
        score += owner.priority_boost
        reasons.append(f"owner route priority boost: {owner.priority_boost}")

    score = min(score, 100)
    priority, jira_priority = _priority(score)
    return ImpactAssessment(
        score=score,
        priority=priority,
        jira_priority=jira_priority,
        reasons=reasons or ["no elevated impact signals found"],
        suggested_action=_suggested_action(event),
    )


def _owner_matches(event: HealthEvent, owner: OwnerRoute) -> bool:
    if owner.services and event.service not in owner.services:
        return False
    if owner.regions and event.region not in owner.regions:
        return False
    if owner.account_ids and event.account_id not in owner.account_ids:
        return False
    if owner.resource_keywords:
        resource = (event.resource_id or "").lower()
        if not any(keyword in resource for keyword in owner.resource_keywords):
            return False
    return True


def _apply_owner(rule: Rule, owner: OwnerRoute | None) -> Rule:
    if owner is None:
        return rule
    return replace(
        rule,
        jira_project_key=owner.jira_project_key or rule.jira_project_key,
        jira_assignee_id=owner.jira_assignee_id or rule.jira_assignee_id,
        labels=_dedupe(rule.labels + owner.labels),
    )


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _priority(score: int) -> tuple[str, str]:
    if score >= 80:
        return "P1", "Highest"
    if score >= 60:
        return "P2", "High"
    if score >= 35:
        return "P3", "Medium"
    return "P4", "Low"


def _suggested_action(event: HealthEvent) -> str:
    text = event.searchable_text
    if "certificate" in text or "tls" in text:
        return "Find affected endpoints or clients, rotate certificates or update TLS settings, then confirm compatibility before the deadline."
    if "end of support" in text or "end of life" in text or "upgrade required" in text:
        return "Identify affected resources, schedule the version upgrade, and track completion before the support window closes."
    if "retirement" in text or "deprecated" in text or "deprecation" in text:
        return "Confirm replacement guidance from AWS, migrate affected resources, and close this ticket only after validation."
    if event.category == "issue":
        return "Assess customer or workload impact, follow AWS updates, and record mitigation or closure evidence here."
    return "Review the AWS Health notice, confirm whether the affected account or resource is in use, and record the decision here."
