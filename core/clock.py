from datetime import datetime, timedelta, timezone
_TR = timezone(timedelta(hours=3))


class Clock:
    def __init__(self): self._fake = None
    def now(self):
        if self._fake is not None: return self._fake
        # Sabit +03 (core.gun.YEREL_OFFSET): Windows saat dilimi degistirilse de damgalar ve 'bugun' kaymaz.
        return datetime.now(timezone.utc).astimezone(_TR)
    def now_iso(self): return self.now().isoformat()
    def set_fake(self, dt): self._fake = dt
    def advance(self, s):
        if self._fake is None: raise RuntimeError("no fake")
        self._fake = self._fake + timedelta(seconds=s)
