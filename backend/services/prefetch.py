"""Tiny background prefetch pool.

AI batches (10 MCQs, 5 riddles) take 10-20s to generate. We keep ONE ready-made batch per game
in memory: requests are answered instantly from the pool, then a background thread refills it
using all previously seen keys so consecutive batches never repeat.
Falls back transparently to normal live generation when the pool is empty / doesn't fit.
"""
import threading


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
        ex = {e.strip().lower() for e in exclude if e}
        with self._lock:
            for e in exclude:
                if e and e not in self._seen:
                    self._seen.append(e)
            if len(self._seen) > 250:
                self._seen = self._seen[-250:]
            batch, self._batch = self._batch, None
        self.refill()
        if not batch:
            return None
        # Filter out any overlapping item instead of throwing away the whole pre-warmed batch
        fresh = [i for i in batch if self._key(i).strip().lower() not in ex]
        min_usable = max(3, count - 2)
        if len(fresh) < min_usable:
            return None
        with self._lock:
            for item in fresh:
                k = self._key(item)
                if k and k not in self._seen:
                    self._seen.append(k)
            if len(self._seen) > 250:
                self._seen = self._seen[-250:]
        return fresh

    def refill(self):
        with self._lock:
            if self._batch is not None or self._filling:
                return
            self._filling = True
            exclude_snapshot = list(self._seen[-120:])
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
