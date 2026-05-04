# NoticeRouter

NoticeRouter turns AWS Health events into owned, prioritized, auditable Jira work.

AWS already provides Health events, sample notifiers, and automation templates.
The missing layer for many teams is accountability: who owns the notice, how
urgent is it, where is the work item, and can we prove it was handled before the
deadline?

```text
AWS Health
  -> EventBridge rule
  -> SQS queue
  -> EC2 worker
  -> policy match
  -> owner route
  -> impact score
  -> SQLite dedupe/audit
  -> Jira create/update
```

## What It Does

- Listens for AWS Health events through EventBridge and SQS
- Creates or updates Jira issues instead of sending one-off chat noise
- Routes notices by AWS account, service, region, and resource ownership
- Scores impact from actionability, event type, deadline proximity, risky
  keywords, and affected account/resource counts
- Deduplicates repeated AWS Health updates into the same Jira issue
- Records accepted and ignored events in SQLite for audit/debugging
- Includes a CloudFormation template for a running EC2 worker deployment
- Keeps a local HTTP webhook server for development and manual testing

## Why Not Just AWS Health Tools?

AWS Health Tools and related templates are useful starting points for alerts,
notifications, and sample remediation workflows. They answer:

```text
Did an AWS Health event happen?
```

NoticeRouter is aimed at the next operational question:

```text
Who owns this, how urgent is it, and where is the tracked work?
```

The goal is not another notifier. The goal is fewer dropped notices.

## Configuration

Install dependencies with uv:

```sh
uv sync
```

Create a local rules file:

```sh
cp rules.example.json rules.local.json
```

Rules decide which AWS Health events are relevant. Owner routes optionally
override the Jira project, assignee, labels, and priority boost after a rule
matches.

Example shape:

```json
{
  "owners": [
    {
      "name": "Platform production services",
      "jira_project_key": "PLATFORM",
      "jira_assignee_id": "replace-with-platform-owner-jira-account-id",
      "labels": ["owner-platform", "production"],
      "services": ["EKS", "RDS"],
      "account_ids": ["111111111111"],
      "priority_boost": 10
    }
  ],
  "rules": [
    {
      "name": "DevOps action-required lifecycle notices",
      "enabled": true,
      "jira_project_key": "DEVOPS",
      "jira_issue_type": "Task",
      "jira_assignee_id": "replace-with-devops-lead-jira-account-id",
      "labels": ["aws-health", "aws-action-required"],
      "services": ["EC2", "EKS", "RDS", "LAMBDA"],
      "categories": ["accountNotification", "scheduledChange"],
      "actionability": ["ACTION_REQUIRED"],
      "regions": ["us-east-1", "us-west-2"],
      "keywords": ["end of support", "deprecated", "certificate", "tls"],
      "max_days_until_start": 180
    }
  ]
}
```

## Preview Routing

Use the simulator before creating Jira issues:

```sh
uv run python -m aws_jira_router.sample_event | uv run python -m aws_jira_router.simulate \
  --rules rules.local.json
```

Example output:

```text
MATCHED: DevOps action-required lifecycle notices
Owner route: Platform production services
Jira: PLATFORM / Task / P1 (100/100) / replace-with-platform-owner-jira-account-id
Impact signals:
- AWS marked this as action required
- event category is a scheduled change
- deadline/start is within 29 days
- upgrade is explicitly required
- owner route priority boost: 10
```

## Local Development

Set Jira credentials:

```sh
export JIRA_BASE_URL="https://your-company.atlassian.net"
export JIRA_EMAIL="you@company.com"
export JIRA_API_TOKEN="your-token"
```

Run the local webhook server:

```sh
uv run python -m aws_jira_router.server \
  --rules rules.local.json \
  --db router.sqlite \
  --port 8080
```

Dry-run without Jira credentials:

```sh
uv run python -m aws_jira_router.server \
  --rules rules.local.json \
  --db router.sqlite \
  --port 8080 \
  --dry-run
```

Send a sample event:

```sh
uv run python -m aws_jira_router.sample_event | curl -sS \
  -X POST http://localhost:8080/events \
  -H 'content-type: application/json' \
  --data-binary @-
```

## AWS Deployment

The production path is EventBridge to SQS to an EC2 worker. The included
CloudFormation template creates the queue, EventBridge rule, EC2 instance, IAM
role, security group, Secrets Manager secret, uv environment, and systemd worker
service.

By default, the EC2 instance downloads the public GitHub repo:

```text
https://github.com/mohit-k-s/noticerouter/archive/refs/heads/main.zip
```

Override `SourceArchiveUrl` only when you want to deploy a fork, a private
archive, or a pinned commit zip.

Deploy the stack:

```sh
aws cloudformation deploy \
  --stack-name noticerouter-health-events \
  --template-file infra/aws-health-ec2.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    VpcId=vpc-xxxxxxxx \
    SubnetId=subnet-xxxxxxxx \
    RulesJson="$(cat rules.local.json)" \
    JiraBaseUrl="$JIRA_BASE_URL" \
    JiraEmail="$JIRA_EMAIL" \
    JiraApiToken="$JIRA_API_TOKEN"
```

At boot, the instance installs Python 3.11 with `dnf`, installs `uv` with
`pip`, downloads the repo from GitHub, and runs `uv sync --locked`. The subnet
must allow outbound access to AWS APIs, Jira, GitHub, Amazon Linux package
repositories, and PyPI.
The EC2 security group has no inbound rules. Use SSM Session Manager for access.

Check the worker:

```sh
sudo systemctl status noticerouter-worker
sudo journalctl -u noticerouter-worker -f
```

## Manual SQS Worker

If you already have an SQS queue receiving AWS Health events, run:

```sh
uv run python -m aws_jira_router.worker \
  --rules rules.local.json \
  --db router.sqlite \
  --queue-url "https://sqs.us-east-1.amazonaws.com/123456789012/noticerouter-aws-health-events"
```

Use `--dry-run` to exercise routing without creating Jira issues.

## Jira Output

Created Jira issues include:

- Priority and impact score
- Matched rule and owner route
- Impact signals explaining urgency
- Suggested next action
- AWS service, region, account, resource, category, actionability, event type
- AWS Health event ARN and original description

Repeated AWS Health events update the existing Jira issue with a comment instead
of creating duplicates.

## Tests

```sh
uv run python -m unittest discover -s tests
```
