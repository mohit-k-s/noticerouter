from __future__ import annotations

import json
import unittest

from aws_jira_router.worker import parse_sqs_body


class WorkerTests(unittest.TestCase):
    def test_parses_eventbridge_event_from_sqs_body(self) -> None:
        payload = {"source": "aws.health", "detail": {"eventArn": "arn"}}

        self.assertEqual(payload, parse_sqs_body(json.dumps(payload)))

    def test_parses_sns_wrapped_event_from_sqs_body(self) -> None:
        payload = {"source": "aws.health", "detail": {"eventArn": "arn"}}
        body = {"Type": "Notification", "Message": json.dumps(payload)}

        self.assertEqual(payload, parse_sqs_body(json.dumps(body)))


if __name__ == "__main__":
    unittest.main()
