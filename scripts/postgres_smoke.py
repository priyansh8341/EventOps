"""Verify registration and idempotency against an isolated EventOps demo stack."""
from uuid import uuid4

import requests


def main():
    base = "http://127.0.0.1:8010/api"
    event = f"{base}/events/summit-demo"
    case_id = uuid4().hex
    visitor = {"name": "CI smoke test", "email": f"smoke-{case_id}@example.test"}
    headers = {"Idempotency-Key": case_id}

    with requests.Session() as client:
        login = client.post(
            f"{base}/login",
            json={"email": "admin@eventops.test", "password": "eventops-demo"},
            timeout=10,
        )
        login.raise_for_status()
        first = client.post(f"{event}/visitors", json=visitor, headers=headers, timeout=10)
        replay = client.post(f"{event}/visitors", json=visitor, headers=headers, timeout=10)
        first.raise_for_status()
        replay.raise_for_status()
        if first.status_code != 201 or first.json() != replay.json():
            raise AssertionError("Registration replay did not return the original visitor")

        workspace = client.get(f"{event}/workspace", timeout=10)
        workspace.raise_for_status()
        matches = [row for row in workspace.json()["visitors"] if row["email"] == visitor["email"]]
        if len(matches) != 1:
            raise AssertionError(f"Expected one persisted visitor, got {len(matches)}")

    print("Registration persisted once and replay returned the original response.")


if __name__ == "__main__":
    main()
