from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class HealthEvent:
    raw: dict[str, Any]
    event_arn: str
    service: str
    category: str
    actionability: str
    region: str
    account_id: str | None
    resource_id: str | None
    affected_account_count: int
    affected_resource_count: int
    event_type_code: str
    start_time: datetime | None
    end_time: datetime | None
    description: str

    @property
    def dedupe_key(self) -> str:
        parts = [self.event_arn, self.account_id or "", self.resource_id or ""]
        return "|".join(parts)

    @property
    def searchable_text(self) -> str:
        return " ".join(
            [
                self.service,
                self.category,
                self.actionability,
                self.event_type_code,
                self.description,
            ]
        ).lower()


def parse_health_event(payload: dict[str, Any]) -> HealthEvent:
    detail = payload.get("detail", payload)
    description = _extract_description(detail)
    return HealthEvent(
        raw=payload,
        event_arn=str(detail.get("eventArn") or payload.get("eventArn") or ""),
        service=str(detail.get("service") or "").upper(),
        category=str(detail.get("eventTypeCategory") or ""),
        actionability=str(detail.get("actionability") or "").upper(),
        region=str(detail.get("eventRegion") or detail.get("region") or payload.get("region") or ""),
        account_id=_first_string(detail.get("affectedAccountIds")) or _first_string(detail.get("accountIds")) or payload.get("account"),
        resource_id=_extract_resource_id(detail),
        affected_account_count=_count_strings(detail.get("affectedAccountIds") or detail.get("accountIds") or payload.get("account")),
        affected_resource_count=_count_resources(detail),
        event_type_code=str(detail.get("eventTypeCode") or ""),
        start_time=_parse_time(detail.get("startTime")),
        end_time=_parse_time(detail.get("endTime")),
        description=description,
    )


def _extract_description(detail: dict[str, Any]) -> str:
    descriptions = detail.get("eventDescription")
    if isinstance(descriptions, list) and descriptions:
        first = descriptions[0]
        if isinstance(first, dict):
            return str(first.get("latestDescription") or first.get("description") or "")
    if isinstance(descriptions, dict):
        return str(descriptions.get("latestDescription") or descriptions.get("description") or "")
    return str(detail.get("description") or "")


def _extract_resource_id(detail: dict[str, Any]) -> str | None:
    affected_entities = detail.get("affectedEntities")
    if isinstance(affected_entities, list) and affected_entities:
        first = affected_entities[0]
        if isinstance(first, dict):
            return str(first.get("entityValue") or first.get("entityArn") or "") or None
    return _first_string(detail.get("affectedEntityValues"))


def _first_string(value: Any) -> str | None:
    if isinstance(value, list) and value:
        return str(value[0])
    if isinstance(value, str) and value:
        return value
    return None


def _count_strings(value: Any) -> int:
    if isinstance(value, list):
        return len([item for item in value if str(item)])
    if isinstance(value, str) and value:
        return 1
    return 0


def _count_resources(detail: dict[str, Any]) -> int:
    affected_entities = detail.get("affectedEntities")
    if isinstance(affected_entities, list):
        return len(affected_entities)
    return _count_strings(detail.get("affectedEntityValues"))


def _parse_time(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if not isinstance(value, str):
        return None
    text = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed
