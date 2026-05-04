# AWS Health to Jira Router

Small workflow layer for AWS Health notifications:

```text
AWS Health / EventBridge-shaped event
  -> local router
  -> policy match
  -> SQLite dedupe
  -> Jira issue create/update
```

The first version uses:

- JSON rules for relevance filtering
- optional owner routes for account/service/resource ownership
- impact scoring to set Jira priority and explain urgency
- SQLite for dedupe, audit, and Jira mappings
- a stdlib HTTP webhook server
- Jira Cloud REST API

## Quick Start

Create a rules file:

```sh
cp rules.example.json rules.local.json
```

Set Jira environment variables:

```sh
export JIRA_BASE_URL="https://your-company.atlassian.net"
export JIRA_EMAIL="you@company.com"
export JIRA_API_TOKEN="your-token"
```

Run the webhook server:

```sh
python3 -m aws_jira_router.server --rules rules.local.json --db router.sqlite --port 8080
```

For local testing without Jira credentials:

```sh
python3 -m aws_jira_router.server --rules rules.local.json --db router.sqlite --port 8080 --dry-run
```

Send a test event:

```sh
python3 -m aws_jira_router.sample_event | curl -sS \
  -X POST http://localhost:8080/events \
  -H 'content-type: application/json' \
  --data-binary @-
```

## Rule Behavior

Rules are evaluated in order. A Jira ticket is created only when an event matches an enabled rule.

Current filters:

- AWS service allowlist
- event category allowlist
- actionability allowlist
- region allowlist
- account allowlist
- keyword matching against event text
- max days until start/deadline

Optional owner routes can override the Jira project, assignee, and labels after a
rule matches. This lets broad rules catch AWS Health notices while owner routes
send production RDS notices, EKS notices, or account-specific notices to the
right Jira queue.

Matched events also get an impact score. The Jira issue summary and priority are
derived from actionability, event category, deadline proximity, risky keywords,
affected account/resource counts, and owner route priority boost.

When the same AWS Health event comes in again, the router updates the existing Jira issue with a comment instead of creating a duplicate.

Preview routing before enabling Jira writes:

```sh
python3 -m aws_jira_router.sample_event | python3 -m aws_jira_router.simulate \
  --rules rules.local.json
```

## Production Notes

For the first deployment, keep this as a small service. Put it behind an authenticated ingress or API gateway and forward AWS Health EventBridge events to `POST /events`.

If you want polling instead of webhooks, add a worker that calls AWS Health `DescribeEventsForOrganization` and submits events into the same `EventProcessor`.
