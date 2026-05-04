from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Rule:
    name: str
    jira_project_key: str
    jira_assignee_id: str
    enabled: bool = True
    jira_issue_type: str = "Task"
    labels: list[str] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    actionability: list[str] = field(default_factory=list)
    regions: list[str] = field(default_factory=list)
    account_ids: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    max_days_until_start: int | None = None


@dataclass(frozen=True)
class OwnerRoute:
    name: str
    jira_project_key: str | None = None
    jira_assignee_id: str | None = None
    labels: list[str] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    regions: list[str] = field(default_factory=list)
    account_ids: list[str] = field(default_factory=list)
    resource_keywords: list[str] = field(default_factory=list)
    priority_boost: int = 0


@dataclass(frozen=True)
class AppConfig:
    rules: list[Rule]
    owners: list[OwnerRoute] = field(default_factory=list)


def load_config(path: str | Path) -> AppConfig:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return AppConfig(
        rules=[_load_rule(item) for item in data.get("rules", [])],
        owners=[_load_owner(item) for item in data.get("owners", [])],
    )


def _load_rule(data: dict[str, Any]) -> Rule:
    return Rule(
        name=str(data["name"]),
        enabled=bool(data.get("enabled", True)),
        jira_project_key=str(data["jira_project_key"]),
        jira_issue_type=str(data.get("jira_issue_type", "Task")),
        jira_assignee_id=str(data["jira_assignee_id"]),
        labels=list(data.get("labels", [])),
        services=_upper_list(data.get("services", [])),
        categories=list(data.get("categories", [])),
        actionability=_upper_list(data.get("actionability", [])),
        regions=list(data.get("regions", [])),
        account_ids=[str(item) for item in data.get("account_ids", [])],
        keywords=[str(item).lower() for item in data.get("keywords", [])],
        max_days_until_start=data.get("max_days_until_start"),
    )


def _load_owner(data: dict[str, Any]) -> OwnerRoute:
    return OwnerRoute(
        name=str(data["name"]),
        jira_project_key=_optional_string(data.get("jira_project_key")),
        jira_assignee_id=_optional_string(data.get("jira_assignee_id")),
        labels=[str(item) for item in data.get("labels", [])],
        services=_upper_list(data.get("services", [])),
        regions=list(data.get("regions", [])),
        account_ids=[str(item) for item in data.get("account_ids", [])],
        resource_keywords=[str(item).lower() for item in data.get("resource_keywords", [])],
        priority_boost=int(data.get("priority_boost", 0)),
    )


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None


def _upper_list(items: list[Any]) -> list[str]:
    return [str(item).upper() for item in items]
