"""Session-only cloud API keys, held in this process's memory and nowhere else.

Why memory: the app signs people in with stateless tokens, so there is no server
session table to hang a key on, and writing the key to the database would make
it a saved key, not a temporary one. Consequences, stated plainly in the UI:
  * a key lasts at most AI_SESSION_KEY_MINUTES, never past the user's sign-in token;
  * signing out, disconnecting, or switching provider deletes it;
  * restarting the API server forgets every key (users reconnect);
  * it needs one long-running API process, the same as the review worker.

A key is bound to (provider, base_url). If the user later points the same
provider at a different address, the old key is not sent there.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable


@dataclass(frozen=True)
class Connection:
    provider: str
    base_url: str | None
    expires_at: float
    key: str = field(repr=False)  # never in repr, so never in logs or tracebacks by accident

    def expires_iso(self) -> str:
        return datetime.fromtimestamp(self.expires_at, tz=timezone.utc).isoformat()

    def matches(self, provider: str, base_url: str | None) -> bool:
        return self.provider == provider and (self.base_url or None) == (base_url or None)

    def public(self) -> dict:
        """What the browser may see: never the key, not even a fragment of it."""
        return {"provider": self.provider, "base_url": self.base_url, "expires_at": self.expires_iso()}


class SessionKeyStore:
    def __init__(self, clock: Callable[[], float] = time.time):
        self._clock = clock
        self._lock = threading.Lock()
        self._items: dict[str, Connection] = {}

    def put(self, user_id, provider: str, key: str, ttl_seconds: float, base_url: str | None = None) -> Connection:
        conn = Connection(provider=provider, base_url=base_url, expires_at=self._clock() + max(0.0, ttl_seconds), key=key)
        with self._lock:
            self._items[str(user_id)] = conn
        return conn

    def get(self, user_id) -> Connection | None:
        uid = str(user_id)
        with self._lock:
            conn = self._items.get(uid)
            if conn is not None and conn.expires_at <= self._clock():
                del self._items[uid]
                return None
            return conn

    def key_for(self, user_id, provider: str, base_url: str | None) -> str | None:
        conn = self.get(user_id)
        return conn.key if conn is not None and conn.matches(provider, base_url) else None

    def clear(self, user_id) -> bool:
        with self._lock:
            return self._items.pop(str(user_id), None) is not None

    def purge_expired(self) -> int:
        now = self._clock()
        with self._lock:
            dead = [uid for uid, c in self._items.items() if c.expires_at <= now]
            for uid in dead:
                del self._items[uid]
        return len(dead)


keystore = SessionKeyStore()
