from urllib.error import HTTPError
"""Opt-in read-only reporting sidecar for SwarmSim's lightweight simulator."""
import argparse
import base64
import getpass
import sys
from functools import partial
import hashlib
import json
import os
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener

BASE = "https://api.agentboxd.com"
RENDER_BASE = "https://swarmsim-ai.onrender.com"
DEPLOYXA_BASE = "https://swarmsim-ai.deployxa.online"
TERMINAL = {"COMPLETED", "FAILED", "ABORTED", "REJECTED"}
ROLES = ("mission", "health", "mapping", "reporting")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request_json(url, *, key=None, payload=None, idem=None, timeout=15, basic_auth=None):
    headers = {"Accept": "application/json", "User-Agent": "SwarmSim-Reporting/1.0"}
    if basic_auth is not None:
        if not url.startswith(RENDER_BASE + "/api/missions/") or key is not None or payload is not None:
            raise ValueError("Render credentials may only be used for read-only hosted mission requests")
        username, password = basic_auth
        if not username or not password or ":" in username:
            raise ValueError("Invalid Render credentials")
        headers["Authorization"] = "Basic " + base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    elif key:
        headers["Authorization"] = "Bearer " + key
    if idem:
        headers["Idempotency-Key"] = idem
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, allow_nan=False).encode()
    req = Request(url, data=body, headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as e:
        print("HTTP status:", e.code)
        print("API response:", e.read().decode("utf-8", errors="replace"))
        raise

def summarize(record):
    telemetry = record.get("telemetry") or {}
    environment = telemetry.get("environment") or {}
    drones = telemetry.get("drones")
    history = telemetry.get("recovery_history")
    network = telemetry.get("network_healing")
    return {
        "mission": {"status": record["status"], "phase": telemetry.get("phase"),
                    "completed_cycle_records": telemetry.get("completed_cycle_records")},
        "health": {"failed_count": sum(d.get("failed") is True for d in drones)
                   if isinstance(drones, list) else None,
                   "recovery_records": len(history) if isinstance(history, list) else None,
                   "network_healing_records": len(network) if isinstance(network, list) else None},
        "mapping": {"observed_cell_count": environment.get("observed_cell_count"),
                    "coverage_percent": environment.get("coverage_percent")},
    }

def wait_for_terminal(mission_id, port, timeout, fetch=request_json, *, render=False, deployxa=False):
    base = DEPLOYXA_BASE if deployxa else (RENDER_BASE if render else f"http://127.0.0.1:{port}")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        record = fetch(f"{base}/api/missions/{quote(mission_id, safe='')}")
        if record.get("mission_id") != mission_id:
            raise ValueError("Mission ID mismatch")
        if record["status"] in TERMINAL:
            return record
        time.sleep(2)
    raise TimeoutError("Mission has not reached a terminal state")

def read_config():
    config = {}
    for role in ROLES:
        prefix = "AGENTBOXD_" + role.upper()
        config[role] = {"id": os.environ[prefix + "_ID"],
                        "address": os.environ[prefix + "_ADDRESS"]}
    if len({x["id"] for x in config.values()}) != len(ROLES) or len({x["address"] for x in config.values()}) != len(ROLES):
        raise ValueError("Provide four distinct Agentboxd inboxes")
    return config

def send_report(record, config, key, recipient, *, api=request_json, run_id=None, source="Local simulator"):
    """Publish role-specific events, verify native receipts, then create a draft.
    Never send the operator email automatically and never issue flight commands."""
    if record["status"] not in TERMINAL:
        raise ValueError("Only a terminal simulation record may be reported")
    identifier = run_id or uuid.uuid4().hex
    start = datetime.now(timezone.utc).isoformat()
    reporting = config["reporting"]
    summary = summarize(record)
    verified = {}
    for role, values in summary.items():
        sender = config[role]
        subject = f"SwarmSim {identifier} {role}"
        data = {"run": identifier, "role": role, "simulation_only": True, "summary": values}
        address = quote(sender["id"], safe="")
        api(f"{BASE}/v1/inboxes/{address}/messages/send", key=key,
            payload={"to": [reporting["address"]], "subject": subject,
                     "type": "event", "data": data, "text": f"Simulation {role} report"},
            idem=hashlib.sha256(subject.encode()).hexdigest())
        filters = urlencode({"since": start, "timeout": 25, "channel": "agent",
                             "type": "event", "from": sender["address"], "subject": subject})
        inbox = quote(reporting["id"], safe="")
        got = api(f"{BASE}/v1/inboxes/{inbox}/messages/wait?{filters}", key=key, timeout=35).get("data")
        if not got or got.get("channel") != "agent" or not (got.get("agent") or {}).get("verified") or got.get("data") != data:
            raise RuntimeError(f"Missing or invalid native receipt for {role}; no draft created")
        verified[role] = got["data"]["summary"]
        print(f"Verified native Agentboxd event: {role}", flush=True)
    subject = f"SwarmSim simulation report {identifier}"
    body = (f"Source: {source}\nMission ID: {record.get('mission_id', 'unknown')}\n\n"
            "Simulation only. Counts refer to recorded events, not proof of successful recovery. "
            "Missing values are unknown.\n\n" + json.dumps(verified, indent=2))
    result = api(f"{BASE}/v1/inboxes/{quote(reporting['id'], safe='')}/drafts", key=key,
                 payload={"to": recipient, "subject": subject, "text": body},
                 idem=hashlib.sha256(subject.encode()).hexdigest())
    print("Created operator-review draft; no email sent.", flush=True)
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission_id")
    hosting = parser.add_mutually_exclusive_group()
    hosting.add_argument("--deployxa", action="store_true", help="Read a public Deployxa mission over HTTPS")
    hosting.add_argument("--render", action="store_true", help="Read a hosted mission from the authenticated SwarmSim Render website over HTTPS")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--dry-run", action="store_true", help="Read the selected mission only; no Agentboxd calls")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.timeout < 1:
        parser.error("Invalid port or timeout")
    fetch = request_json
    if args.deployxa:
        fetch = request_json
    elif args.render:
        if not sys.stdin.isatty():
            parser.error("--render requires an interactive terminal for private credential entry")
        username = getpass.getpass("SwarmSim website username: ")
        password = getpass.getpass("SwarmSim website password: ")
        fetch = partial(request_json, basic_auth=(username, password))
    record = wait_for_terminal(args.mission_id, args.port, args.timeout, fetch, render=args.render, deployxa=args.deployxa)
    source = "Deployxa-hosted simulator" if args.deployxa else ("Render-hosted simulator" if args.render else "Local simulator")
    print(f"Source: {source}; mission: {args.mission_id}", flush=True)
    if args.dry_run:
        print(json.dumps(summarize(record), indent=2))
        return
    send_report(record, read_config(), os.environ["AGENTBOXD_API_KEY"],
                os.environ["AGENTBOXD_REPORT_RECIPIENT"], source=source)

if __name__ == "__main__":
    main()
