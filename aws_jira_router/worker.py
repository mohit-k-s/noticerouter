from __future__ import annotations

import argparse
import json
import time
from typing import Any

from aws_jira_router.config import load_config
from aws_jira_router.db import RouterStore
from aws_jira_router.jira import DryRunJiraClient, JiraClient, JiraSettings
from aws_jira_router.processor import EventProcessor


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rules", required=True)
    parser.add_argument("--db", default="router.sqlite")
    parser.add_argument("--queue-url", required=True)
    parser.add_argument("--region")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--once", action="store_true", help="Process one receive batch and exit.")
    parser.add_argument("--wait-seconds", type=int, default=20)
    parser.add_argument("--max-messages", type=int, default=10)
    args = parser.parse_args()

    sqs = _sqs_client(args.region)
    config = load_config(args.rules)
    store = RouterStore(args.db)
    jira = DryRunJiraClient() if args.dry_run else JiraClient(JiraSettings.from_env())
    processor = EventProcessor(config, store, jira)

    while True:
        processed = _receive_and_process(
            sqs=sqs,
            queue_url=args.queue_url,
            processor=processor,
            wait_seconds=args.wait_seconds,
            max_messages=args.max_messages,
        )
        if args.once:
            break
        if processed == 0:
            time.sleep(1)


def _receive_and_process(
    sqs: Any,
    queue_url: str,
    processor: EventProcessor,
    wait_seconds: int,
    max_messages: int,
) -> int:
    response = sqs.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=max_messages,
        WaitTimeSeconds=wait_seconds,
    )
    messages = response.get("Messages", [])
    for message in messages:
        try:
            payload = parse_sqs_body(str(message.get("Body", "")))
            result = processor.process(payload)
        except Exception as exc:
            print(f"error: leaving message on queue: {exc}")
            continue
        print(f"{result.status}: {result.reason} {result.jira_issue_key or ''}".strip())
        sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=message["ReceiptHandle"])
    return len(messages)


def parse_sqs_body(body: str) -> dict[str, Any]:
    payload = json.loads(body)
    if _is_sns_envelope(payload):
        return json.loads(payload["Message"])
    return payload


def _is_sns_envelope(payload: dict[str, Any]) -> bool:
    return payload.get("Type") == "Notification" and isinstance(payload.get("Message"), str)


def _sqs_client(region: str | None) -> Any:
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError("SQS worker requires boto3. Install boto3 or run inside an AWS Python runtime that includes it.") from exc
    kwargs = {"region_name": region} if region else {}
    return boto3.client("sqs", **kwargs)


if __name__ == "__main__":
    main()
