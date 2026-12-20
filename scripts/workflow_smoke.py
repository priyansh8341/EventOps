"""Check concurrent QR scanning and delivery recovery in the demo stack."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from uuid import uuid4

import requests


def main():
    base = "http://127.0.0.1:8010/api"
    event = f"{base}/events/summit-demo"
    email = f"{uuid4().hex}@example.test"
    with requests.Session() as session:
        session.post(
            f"{base}/login",
            json={"email": "admin@eventops.test", "password": "eventops-demo"},
            timeout=10,
        ).raise_for_status()
        cookies = session.cookies.get_dict()

        def post(path, payload):
            response = requests.post(
                f"{event}/{path}", json=payload, cookies=cookies,
                headers={"Idempotency-Key": uuid4().hex}, timeout=10,
            )
            response.raise_for_status()
            return response.json()

        def workspace():
            response = session.get(f"{event}/workspace", timeout=10)
            response.raise_for_status()
            return response.json()

        def visitor():
            return next(row for row in workspace()["visitors"] if row["email"] == email)

        post("visitors", {"name": "Workflow validation", "email": email})
        record = visitor()
        scan = {"token": record["token"], "booth_id": "portrait"}
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(lambda _: post("checkins", scan), range(30)))
        assert sum(not row["duplicate"] for row in results) == 1
        assert len({row["id"] for row in results}) == 1
        assert visitor()["checked_booth_ids"].count("portrait") == 1
        print("30 successful scans, 29 duplicate responses, one saved check-in.")

        job_id = post("deliveries", {"visitor_id": record["id"], "fail_until": 1})["id"]
        deadline = monotonic() + 40
        while monotonic() < deadline:
            job = next(row for row in workspace()["jobs"] if row["id"] == job_id)
            if job["status"] == "delivered":
                assert job["attempts"] == 2
                print("One simulated timeout, then delivery on the second attempt.")
                return
            sleep(1)
        raise AssertionError(f"Delivery did not recover: {job}")


if __name__ == "__main__":
    main()
