from __future__ import annotations

from typing import Any

try:
    import pygetwindow as gw  # type: ignore
except ImportError:
    gw = None


ACTIVITY_PATTERNS = {
    "YouTube": ("youtube",),
    "Netflix": ("netflix",),
    "Coding": ("visual studio code", "vscode", "pycharm", "intellij", "cursor"),
    "Gaming": ("steam", "valorant", "fortnite", "riot client", "minecraft"),
    "Meeting": ("zoom", "google meet", "microsoft teams", "webex", "slack huddle"),
}


def scan_window_activity(active_window: str = "") -> dict[str, Any]:
    titles = []
    source = "active_window"

    if gw is not None:
        try:
            titles = [title.strip() for title in gw.getAllTitles() if title and title.strip()]
            source = "pygetwindow"
        except Exception:
            titles = []

    if active_window and active_window.strip():
        titles.insert(0, active_window.strip())

    normalized = []
    seen = set()
    for title in titles:
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(title)

    detected = []
    for title in normalized:
        lowered = title.lower()
        for label, needles in ACTIVITY_PATTERNS.items():
            if any(needle in lowered for needle in needles):
                detected.append({"label": label, "title": title})

    return {
        "available": gw is not None,
        "source": source,
        "window_count": len(normalized),
        "titles": normalized[:20],
        "detected": detected[:10],
    }
