"""Run a read-only benchmark against the local seeded EventOps stack."""
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from math import ceil
from statistics import median
from time import perf_counter
from urllib.error import URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen
import json

BASE = "http://127.0.0.1:8010/api"
REQUESTS = 200
CONCURRENCY = 10


def main():
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    login = Request(
        f"{BASE}/login",
        data=json.dumps({"email": "admin@eventops.test", "password": "eventops-demo"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with opener.open(login, timeout=10):
        pass
    request = Request(
        f"{BASE}/events/summit-demo/workspace",
        headers={"Cookie": "; ".join(f"{cookie.name}={cookie.value}" for cookie in jar)},
    )

    def sample(_):
        started = perf_counter()
        try:
            with urlopen(request, timeout=10) as response:
                response.read()
            return (perf_counter() - started) * 1000
        except URLError:
            return None

    started = perf_counter()
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        samples = list(pool.map(sample, range(REQUESTS)))
    elapsed = perf_counter() - started
    successes = sorted(item for item in samples if item is not None)
    print(json.dumps({
        "requests": REQUESTS, "concurrency": CONCURRENCY,
        "errors": REQUESTS - len(successes),
        "successful_requests_per_second": round(len(successes) / elapsed, 2),
        "p50_ms": round(median(successes), 2) if successes else None,
        "p95_ms": round(successes[ceil(len(successes) * .95) - 1], 2) if successes else None,
    }))
    if len(successes) != REQUESTS:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
