from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from aws_jira_router.config import Rule
from aws_jira_router.events import HealthEvent
from aws_jira_router.triage import TriagePlan


@dataclass(frozen=True)
class JiraSettings:
    base_url: str
    email: str
    api_token: str

    @classmethod
    def from_env(cls) -> "JiraSettings":
        return cls(
            base_url=os.environ["JIRA_BASE_URL"].rstrip("/"),
            email=os.environ["JIRA_EMAIL"],
            api_token=os.environ["JIRA_API_TOKEN"],
        )


class JiraClient:
    def __init__(self, settings: JiraSettings):
        self.settings = settings

    def create_issue(self, event: HealthEvent, rule: Rule, triage: TriagePlan | None = None) -> str:
        payload = {
            "fields": {
                "project": {"key": rule.jira_project_key},
                "summary": _summary(event, triage),
                "description": _adf(_description(event, "AWS Health event requires attention.", triage)),
                "issuetype": {"name": rule.jira_issue_type},
                "assignee": {"id": rule.jira_assignee_id},
                "labels": rule.labels,
            }
        }
        if triage is not None:
            payload["fields"]["priority"] = {"name": triage.impact.jira_priority}
        data = self._request("POST", "/rest/api/3/issue", payload)
        return str(data["key"])

    def add_comment(self, issue_key: str, event: HealthEvent, triage: TriagePlan | None = None) -> None:
        payload = {
            "body": _adf(_description(event, "AWS Health sent an update for this event.", triage))
        }
        self._request("POST", f"/rest/api/3/issue/{issue_key}/comment", payload)

    def _request(self, method: str, path: str, payload: dict) -> dict:
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.settings.base_url}{path}",
            data=body,
            method=method,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "Authorization": self._auth_header(),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                response_body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Jira API failed with HTTP {exc.code}: {error_body}") from exc
        return json.loads(response_body) if response_body else {}

    def _auth_header(self) -> str:
        token = f"{self.settings.email}:{self.settings.api_token}".encode("utf-8")
        return "Basic " + base64.b64encode(token).decode("ascii")


class DryRunJiraClient:
    def create_issue(self, event: HealthEvent, rule: Rule, triage: TriagePlan | None = None) -> str:
        digest = hashlib.sha1(event.dedupe_key.encode("utf-8")).hexdigest()[:8].upper()
        return f"{rule.jira_project_key}-{digest}"

    def add_comment(self, issue_key: str, event: HealthEvent, triage: TriagePlan | None = None) -> None:
        return None


def _summary(event: HealthEvent, triage: TriagePlan | None = None) -> str:
    prefix = f"{triage.impact.priority} " if triage is not None else ""
    return f"{prefix}AWS Health: {event.service} - {event.event_type_code}"[:255]


def _description(event: HealthEvent, heading: str, triage: TriagePlan | None = None) -> str:
    lines = [
        heading,
        "",
    ]
    if triage is not None:
        lines.extend(
            [
                "Triage:",
                f"Priority: {triage.impact.priority} ({triage.impact.score}/100, Jira {triage.impact.jira_priority})",
                f"Owner route: {triage.owner.name if triage.owner else 'none matched'}",
                f"Matched rule: {triage.rule.name}",
                f"Match reason: {triage.match_reason}",
                "Impact signals:",
            ]
        )
        lines.extend([f"- {reason}" for reason in triage.impact.reasons])
        lines.extend(
            [
                "",
                "Suggested next action:",
                triage.impact.suggested_action,
                "",
            ]
        )
    lines.extend(
        [
        f"Service: {event.service}",
        f"Region: {event.region}",
        f"Account: {event.account_id or 'unknown'}",
        f"Resource: {event.resource_id or 'not specified'}",
        f"Affected accounts: {event.affected_account_count or 'unknown'}",
        f"Affected resources: {event.affected_resource_count or 'unknown'}",
        f"Category: {event.category}",
        f"Actionability: {event.actionability}",
        f"Event type: {event.event_type_code}",
        f"Event ARN: {event.event_arn}",
        f"Start time: {event.start_time.isoformat() if event.start_time else 'not specified'}",
        f"End time: {event.end_time.isoformat() if event.end_time else 'not specified'}",
        "",
        "AWS message:",
        event.description or "No description provided.",
        ]
    )
    return "\n".join(lines)


def _adf(text: str) -> dict:
    content = []
    for line in text.splitlines():
        content.append(
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": line}] if line else [],
            }
        )
    return {"type": "doc", "version": 1, "content": content}
