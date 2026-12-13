import time
from collections import OrderedDict, deque
from collections.abc import Callable
from hashlib import sha256
from math import ceil
from threading import Lock

WINDOW_SECONDS = 15 * 60
USER_LIMIT = 5
IP_LIMIT = 20
MAX_KEYS = 4096  # Par compteur


class _Failures:
    def __init__(self, limit: int, max_keys: int):
        self.limit = limit
        self.max_keys = max_keys
        self.entries: OrderedDict[bytes, deque[float]] = OrderedDict()

    def retry_after(self, key: bytes, now: float) -> int:
        # Ordre du dernier échec, donc les clés entièrement expirées sont en tête.
        cutoff = now - WINDOW_SECONDS
        while self.entries and next(iter(self.entries.values()))[-1] <= cutoff:
            self.entries.popitem(last=False)
        times = self.entries.get(key)
        if not times:
            return 0
        while times[0] <= cutoff:
            times.popleft()
        if len(times) < self.limit:
            return 0
        return max(1, ceil(times[0] + WINDOW_SECONDS - now))

    def record(self, key: bytes, now: float):
        times = self.entries.pop(key, None)
        if times is None:
            if len(self.entries) >= self.max_keys:
                self.entries.popitem(last=False)
            times = deque(maxlen=self.limit)
        times.append(now)
        self.entries[key] = times


class LoginLimiter:
    def __init__(self, clock=time.monotonic, max_keys=MAX_KEYS):
        self._clock = clock
        self._lock = Lock()
        self._users = _Failures(USER_LIMIT, max_keys)
        self._ips = _Failures(IP_LIMIT, max_keys)

    def check(self, ip: str, username: str, verify: Callable[[], bool]) -> int | None:
        """Retourne le délai en secondes, 0 en cas d'échec ou None en cas de succès."""
        # Taille fixe même si le nom fourni est très long.
        user_key = sha256(username.casefold().encode()).digest()
        ip_key = ip.encode()
        # Instance mono-administrateur : sérialiser aussi la vérification Argon2.
        with self._lock:
            now = self._clock()
            delay = max(
                self._users.retry_after(user_key, now),
                self._ips.retry_after(ip_key, now),
            )
            if delay:
                return delay
            if verify():
                self._users.entries.pop(user_key, None)
                return None
            now = self._clock()
            self._users.record(user_key, now)
            self._ips.record(ip_key, now)
            return 0

    def reset(self):
        with self._lock:
            self._users.entries.clear()
            self._ips.entries.clear()


limiter = LoginLimiter()


def reset():
    limiter.reset()
