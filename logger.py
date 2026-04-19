"""
logger.py — NeuroSched Action Logger
Writes timestamped decisions to a log file and optionally prints to stdout.
"""

import time
import os

class NeuroLogger:
    def __init__(self, filepath='neurosched.log', verbose=False):
        self.filepath = filepath
        self.verbose  = verbose
        self._ensure_file()

    def _ensure_file(self):
        with open(self.filepath, 'a') as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"NeuroSched AI session started: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*60}\n")

    def log(self, message):
        ts = time.strftime('%H:%M:%S')
        line = f"[{ts}] {message}\n"
        with open(self.filepath, 'a') as f:
            f.write(line)
        if self.verbose:
            print(line, end='')

    def log_intent(self, intent, confidence, scores):
        self.log(f"INTENT: {intent} ({confidence}%) | scores: {scores}")

    def log_snapshot(self, snapshot):
        self.log(
            f"SYSTEM: cpu={snapshot['cpu_total']:.1f}% "
            f"ram={snapshot['ram_percent']:.1f}% "
            f"temp={snapshot['cpu_temp']}°C "
            f"window='{snapshot['active_window'][:40]}'"
        )

    def log_decision(self, process, score, priority, reason):
        process_name = str(process.get("name", "unknown"))
        pid = process.get("pid", "?")
        self.log(
            f"DECISION: process={process_name} pid={pid} score={float(score):.1f} "
            f"priority={priority} reason={reason}"
        )
