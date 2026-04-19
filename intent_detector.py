"""
intent_detector.py — ML-backed intent detection wrapper
"""

from __future__ import annotations

from app_config import load_intent_priority_config
from intelligence import IntelligenceEngine


class IntentDetector:
    def __init__(self):
        self.intent_priorities = load_intent_priority_config()
        self.engine = IntelligenceEngine()
        self.last_analysis = self.engine.last_analysis

    def detect(self, snapshot):
        decision = self.engine.analyze(snapshot, self.intent_priorities)
        self.last_analysis = decision.analysis
        return (decision.intent, decision.confidence, decision.scores)
