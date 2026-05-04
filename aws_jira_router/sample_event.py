from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone


def main() -> None:
    start_time = datetime.now(timezone.utc) + timedelta(days=30)
    print(
        json.dumps(
            {
                "version": "0",
                "id": "example",
                "detail-type": "AWS Health Event",
                "source": "aws.health",
                "account": "111111111111",
                "region": "us-east-1",
                "detail": {
                    "eventArn": "arn:aws:health:us-east-1::event/EKS/AWS_EKS_PLANNED_LIFECYCLE_EVENT/example",
                    "service": "EKS",
                    "eventTypeCode": "AWS_EKS_PLANNED_LIFECYCLE_EVENT",
                    "eventTypeCategory": "scheduledChange",
                    "eventRegion": "us-east-1",
                    "actionability": "ACTION_REQUIRED",
                    "startTime": start_time.isoformat(),
                    "eventDescription": [
                        {
                            "language": "en_US",
                            "latestDescription": "Amazon EKS version support is ending. Upgrade required before the scheduled date.",
                        }
                    ],
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

