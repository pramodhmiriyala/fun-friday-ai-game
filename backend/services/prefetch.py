"""Tiny background prefetch pool.

AI batches (10 MCQs, 5 riddles, 5 twisters) take 5-15s to generate. We keep ONE ready-made batch
per game in memory: requests are answered instantly from the pool, then a background thread refills
it using ALL previously seen keys (including the batch just served!) so Set #2 NEVER repeats Set #1.
Falls back transparently to normal live generation when the pool is empty / doesn't fit.
"""
import re
import threading

_STOPWORDS = {
    "what", "which", "who", "where", "when", "why", "how", "is", "are", "was", "were",
    "the", "a", "an", "in", "on", "at", "of", "to", "for", "from", "with", "by", "as",
    "and", "or", "not", "do", "does", "did", "can", "you", "your", "most", "famous",
    "known", "called", "indian", "india", "this", "that", "these", "those", "its", "it",
}


def _tokens(s: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (s or "").lower())
    return {w for w in words if len(w) >= 3 and w not in _STOPWORDS}


def is_similar_text(a: str, b: str) -> bool:
    """True if two questions/answers are identical, substring-overlapping, or share >=55% keywords."""
    na = "".join(ch for ch in (a or "").lower() if ch.isalnum())
    nb = "".join(ch for ch in (b or "").lower() if ch.isalnum())
    if not na or not nb:
        return False
    if na == nb:
        return True
    # Short answer substring match (e.g. "wifi" vs "wifirouter", "dosa" vs "masaladosa")
    if min(len(na), len(nb)) >= 4 and (na in nb or nb in na):
        return True
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) >= 2 and len(tb) >= 2:
        overlap = len(ta & tb)
        if overlap / min(len(ta), len(tb)) >= 0.55:
            return True
    return False


class BatchPool:
    def __init__(self, name, generate, count, key):
        """generate(count, exclude) -> (items, source); key(item) -> str used for de-duplication."""
        self.name, self._generate, self.count, self._key = name, generate, count, key
        self._batch = None
        self._seen: list[str] = []
        self._lock = threading.Lock()
        self._filling = False

    def take(self, count, exclude):
        """Return a ready batch (list) or None. Never returns items the caller already played."""
        if count != self.count:
            return None
        with self._lock:
            for e in exclude:
                if e and e not in self._seen:
                    self._seen.append(e)
            if len(self._seen) > 300:
                self._seen = self._seen[-300:]
            batch, self._batch = self._batch, None

            if not batch:
                result = None
            else:
                # Filter out exact OR similar/rephrased overlaps against caller's exclude list
                fresh = [
                    item for item in batch
                    if not any(is_similar_text(self._key(item), e) for e in exclude)
                ]
                min_usable = max(3, count - 2)
                if len(fresh) < min_usable:
                    result = None
                else:
                    # CRITICAL: record served items into self._seen BEFORE calling self.refill()
                    # so Set #2 NEVER repeats Set #1!
                    for item in fresh:
                        k = self._key(item)
                        if k and k not in self._seen:
                            self._seen.append(k)
                    if len(self._seen) > 300:
                        self._seen = self._seen[-300:]
                    result = fresh

        self.refill()
        return result

    def refill(self):
        with self._lock:
            if self._batch is not None or self._filling:
                return
            self._filling = True
            exclude_snapshot = list(self._seen[-200:])
        threading.Thread(target=self._run, args=(exclude_snapshot,), daemon=True).start()

    def _run(self, exclude_snapshot):
        try:
            items, _ = self._generate(self.count, exclude_snapshot)
            with self._lock:
                self._batch = items
        except Exception:
            pass  # AI down / key missing: live path will surface a proper error
        finally:
            with self._lock:
                self._filling = False
