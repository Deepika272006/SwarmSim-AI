# Agentboxd mission reporting (optional)

This read-only sidecar reports a completed, failed, or aborted lightweight simulation mission. It does not change the simulator, use cloud services for flight control, or send a human-facing email automatically. It is a post-mission reporting workflow, not a real-time command channel or an LLM reasoning system.

## Setup

1. Create an Agentboxd workspace at https://agentboxd.com/ and four distinct inboxes: mission, health, mapping, and reporting.
2. Create an API key with the minimum permissions needed to send and read messages across these inboxes and create drafts. Restrict it to these inboxes if supported. Keep it local; never commit it.
3. In a separate Ubuntu terminal, from the repository root, load environment variables. Enter the key without displaying it:

```bash
read -rsp 'Agentboxd API key: ' AGENTBOXD_API_KEY; echo
export AGENTBOXD_API_KEY
export AGENTBOXD_MISSION_ID='your-inbox-id'
export AGENTBOXD_MISSION_ADDRESS='your-inbox-address'
export AGENTBOXD_HEALTH_ID='your-inbox-id'
export AGENTBOXD_HEALTH_ADDRESS='your-inbox-address'
export AGENTBOXD_MAPPING_ID='your-inbox-id'
export AGENTBOXD_MAPPING_ADDRESS='your-inbox-address'
export AGENTBOXD_REPORTING_ID='your-inbox-id'
export AGENTBOXD_REPORTING_ADDRESS='your-inbox-address'
export AGENTBOXD_REPORT_RECIPIENT='your-own-email-address'
```

## Run

Start SwarmSim normally using ./start.sh. Launch a lightweight mission from the dashboard. Find its mission ID from http://127.0.0.1:8000/api/missions. Use that exact ID, not an example identifier.

```bash
python integrations/agentboxd_reporting.py YOUR_MISSION_ID --dry-run
python integrations/agentboxd_reporting.py YOUR_MISSION_ID
```

The dry run waits for the selected mission to terminate and prints a redacted summary without contacting Agentboxd. The live command sends three structured simulation events to the reporting inbox, checks native verified agent receipts, then creates a human-review draft in that inbox. Do not approve the draft unless it is accurate and addressed to you. It does not transfer coordinates, raw telemetry, command strings, credentials, or media. Missing archived telemetry is reported as unknown. Counts are record counts, not guaranteed successful recoveries. Each invocation is a new reporting run; avoid repeating it unnecessarily. No outbound call is made from flight logic.

## Verification

```bash
python -m unittest discover -s tests -p test_agentboxd_reporting.py -v
```

Unit tests use mock HTTP responses; credentials and a working simulator are required for live testing. The inbox dashboard should show three verified native events from the three role inboxes and one editable draft. Capture that evidence only after actually running the integration. If a message is held, timing out, or unverified, the script stops without drafting a report. The simulator continues unaffected.

## Recorded live validation — 23 December 2026

The team ran the six mocked unit tests in Ubuntu (6 passed), then ran the dry-run and two live reporting invocations against the same completed lightweight mapping mission, SWARM-21b5f7a347. Both live invocations verified three native Agentboxd events (six total) and created a report draft (two total). The reporting inbox showed the native agent events. The operator confirmed manually approving and sending the two drafts.

| Recorded mission field | Value |
| --- | ---: |
| Status | COMPLETED |
| Completed cycle records | 15 |
| Failed drones | 1 |
| Recovery records | 1 |
| Network healing records | 14 |
| Observed cells | 23,391 |
| Coverage | 58.48% |

This validates the reporting workflow for one archived mission, not all mission modes or continuous real-time monitoring. Recovery and healing values are record counts, not proof of successful recovery or healing. The integration uses deterministic Python summaries and role-specific inboxes, not independent LLM reasoning. Its workspace key can send messages for inter-agent communication; operator approval is enforced by this workflow's choice to create drafts, not a separate report-only credential. Never expose credentials or personal identifiers in public screenshots.

API docs: https://agentboxd.com/docs/agent-messaging and https://agentboxd.com/docs/api.

## Render-hosted live validation — 23 December 2026

The hosted reporting sidecar successfully retrieved an authenticated
completed mission from the Render deployment.

Mission ID: SWARM-0f66f15e77

| Recorded mission field | Value |
| --- | ---: |
| Status | COMPLETED |
| Completed cycle records | 3 |
| Failed drones | 1 |
| Recovery records | 1 |
| Network healing records | 2 |
| Observed cells | 5,756 |
| Mapping coverage | 14.39% |
| Verified native agent events | 3 |
| Operator-review drafts created | 1 |

All three native Agentboxd events (mission, health and mapping)
were verified successfully. An operator-review draft was created.
No email was automatically sent.

These results represent a specific hosted simulation mission,
not a general performance guarantee.

### Hosted reporting commands

Run from the repository root with the required Agentboxd
environment variables configured.

```bash
python3 integrations/agentboxd_render_reporting.py YOUR_MISSION_ID --render --dry-run
python3 integrations/agentboxd_render_reporting.py YOUR_MISSION_ID --render
```

The script prompts for the hosted website credentials.

## Deployxa-hosted integration

SwarmSim AI supports read-only mission reporting from
its public Deployxa deployment.

Public demo:
https://swarmsim-ai.deployxa.online/home

### Usage

Dry-run without AgentBoxd API calls:

    python3 integrations/agentboxd_render_reporting.py \
      SWARM-3293123e27 --deployxa --dry-run

Publish verified native events and create a review draft:

    python3 integrations/agentboxd_render_reporting.py \
      SWARM-3293123e27 --deployxa

### Verified integration results

- Mission ID: SWARM-3293123e27
- Mission status: COMPLETED
- Fleet size: 10 drones
- Failed drones: 1
- Verified recovery records: 1
- Network healing attempts: 2
- Successful network reconnections: 0
- Observed mapping cells: 4944
- Final coverage: 12.36%
- Runtime safety checks approved: 207/207
- Minimum recorded separation: 7.71 m
- Native mission, health and mapping events verified.
- Operator-review draft successfully created.
- No email automatically sent.

The reporting sidecar runs locally and retrieves
terminal mission records from Deployxa over HTTPS.
AgentBoxd credentials remain outside the repository.
The integration does not issue drone flight commands.

