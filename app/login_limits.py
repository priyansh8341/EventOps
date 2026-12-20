from functools import lru_cache
import os

from redis import Redis


@lru_cache(maxsize=1)
def client(url):
    return Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1)


def shared_login_allowed(address):
    """Return None when the optional shared limiter is disabled."""
    url = os.getenv("EVENTOPS_REDIS_URL")
    if not url:
        return None
    redis = client(url)
    count = redis.eval(
        "local n = redis.call('INCR', KEYS[1]); "
        "if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]); end; return n",
        1, f"eventops:login:{address}", 60,
    )
    return count <= 12
