"""Recent measured charge levels shared from the background service to Settings."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def history_path():
    base = os.getenv("LOCALAPPDATA") or os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "HABatteryMonitor" / "recent-levels.json"


def valid_level(value):
    return type(value) in (int, float) and 0 <= value <= 100


class ChargeHistory:
    def __init__(self):
        self.points = []
        self.plugged = None

    def record(self, now, percent, plugged):
        if plugged is None or not valid_level(percent):
            return
        if self.points:
            last, level = self.points[-1]
            change = (percent - level) * (1 if plugged else -1)
            if plugged != self.plugged or not 0 <= now - last <= 180 or change < 0:
                self.points.clear()
        self.plugged = plugged
        self.points = [point for point in self.points if now - point[0] <= 900]
        self.points.append((now, percent))

    def rate(self, now, plugged):
        """Signed percentage points per second from real readings only."""
        if not self.points or plugged != self.plugged:
            return None
        start, first = self.points[0]
        end, last = self.points[-1]
        if not 0 <= now - end <= 120 or end - start < 300 or abs(last - first) < 2:
            return None
        if not any(value != last and end - t <= 300 for t, value in self.points):
            return None  # Charge limit or stalled reading.
        return (last - first) / (end - start)

    def project(self, now, plugged):
        rate = self.rate(now, plugged)
        if rate is None:
            return None
        end, level = self.points[-1]
        projected = round(level + rate * (now - end))
        return projected if 0 < projected < 100 else None

    def save(self, path):
        # The service is the only writer. Storage failures must not interrupt alerts.
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
                json.dump([self.plugged, self.points], tmp)
            try:
                os.replace(tmp.name, path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        except OSError:
            pass

    @classmethod
    def load(cls, path, now):
        history = cls()
        try:
            plugged, points = json.loads(path.read_text(encoding="utf-8"))
            if type(plugged) is not bool or not isinstance(points, list):
                return history
            for t, level in points:
                if 0 <= now - t <= 900:
                    history.record(t, level, plugged)
        except (OSError, ValueError, TypeError):
            return cls()
        return history
