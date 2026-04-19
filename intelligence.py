from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass
from typing import Any

from ml_behavior import predict_behavior_scores
from ml_intent import predict_intent_scores


INTENTS = ("Coding", "Gaming", "Meeting", "Media", "Productivity", "Browsing")
LABEL_TO_INTENT = {
    "coding": "Coding",
    "gaming": "Gaming",
    "meeting": "Meeting",
    "entertainment": "Media",
    "productivity": "Productivity",
    "browsing": "Browsing",
}
ML_CONFIDENCE_FALLBACK_THRESHOLD = 0.55
EXPLICIT_INTENT_GUARDRAILS = ("Meeting", "Gaming", "Media", "Productivity")

INTENT_KEYWORDS = {
    "Coding": {
        "vscode": 24,
        "code": 22,
        "cursor": 22,
        "terminal": 18,
        "github": 18,
        "git": 16,
        "python": 18,
        "node": 16,
        "docker": 15,
        "localhost": 12,
    },
    "Gaming": {
        "valorant": 28,
        "steam": 20,
        "riot": 20,
        "fortnite": 24,
        "minecraft": 24,
        "game": 16,
        "fps": 14,
        "launcher": 12,
    },
    "Meeting": {
        "zoom": 28,
        "teams": 26,
        "meet": 26,
        "webex": 24,
        "skype": 20,
        "meeting": 18,
        "calendar": 12,
        "camera": 12,
        "microphone": 12,
        "presentation": 14,
    },
    "Media": {
        "youtube": 28,
        "netflix": 28,
        "spotify": 28,
        "vlc": 20,
        "music": 14,
        "movie": 14,
        "stream": 14,
        "playlist": 12,
    },
    "Productivity": {
        "notion": 22,
        "figma": 20,
        "obsidian": 20,
        "docs": 16,
        "sheets": 16,
        "word": 16,
        "excel": 16,
        "powerpoint": 16,
        "trello": 14,
        "jira": 14,
    },
    "Browsing": {
        "chrome": 10,
        "firefox": 10,
        "safari": 10,
        "edge": 10,
        "browser": 12,
        "research": 14,
        "article": 12,
        "search": 12,
    },
}


@dataclass
class IntelligenceDecision:
    intent: str
    confidence: int
    scores: dict[str, int]
    analysis: dict[str, Any]


class IntelligenceEngine:
    def __init__(self, history_size: int = 8):
        self.intent_history: deque[str] = deque(maxlen=history_size)
        self.last_analysis: dict[str, Any] = {
            "intent": "Browsing",
            "confidence": 0,
            "scores": {"Browsing": 100},
            "recommendations": {},
            "signals": {},
        }

    def analyze(self, snapshot: dict[str, Any], intent_priorities: dict[str, str] | None = None) -> IntelligenceDecision:
        tokens = self._extract_tokens(snapshot)
        if not tokens:
            empty = IntelligenceDecision(
                intent="Idle",
                confidence=100,
                scores={"Idle": 100},
                analysis={
                    "intent": "Idle",
                    "confidence": 100,
                    "scores": {"Idle": 100},
                    "tokens": [],
                    "signals": {"resource_pressure": "low", "recent_intents": list(self.intent_history)},
                    "recommendations": {
                        "focus_mode": False,
                        "zero_lag": False,
                        "adaptive_aggression": 0,
                    },
                },
            )
            self.last_analysis = empty.analysis
            return empty

        counts = Counter(tokens)
        ml_scores = self._normalize_ml_scores(predict_intent_scores(tokens))
        behavior_scores = self._normalize_ml_scores(predict_behavior_scores(snapshot, counts))
        heuristic_scores = self._compute_heuristic_scores(snapshot, counts)
        bias_scores = self._priority_bias(intent_priorities or {})
        temporal_scores = self._temporal_scores()
        behavior_scores = self._temper_behavior_scores(behavior_scores, temporal_scores, heuristic_scores)
        ml_top_probability = max(ml_scores.values(), default=0) / 100.0
        used_rule_fallback = ml_top_probability < ML_CONFIDENCE_FALLBACK_THRESHOLD
        if used_rule_fallback:
            fused_scores = self._rule_only_scores(heuristic_scores, bias_scores, temporal_scores)
        else:
            fused_scores = self._fuse_scores(
                ml_scores, heuristic_scores, bias_scores, temporal_scores, behavior_scores
            )

        best_intent = max(fused_scores, key=fused_scores.get)
        confidence = fused_scores[best_intent]
        self.intent_history.append(best_intent)

        resource_pressure = self._resource_pressure(snapshot)
        recommendations = self._recommend_controls(
            snapshot=snapshot,
            intent=best_intent,
            confidence=confidence,
            resource_pressure=resource_pressure,
        )

        analysis = {
            "intent": best_intent,
            "confidence": confidence,
            "scores": fused_scores,
            "tokens": tokens[:40],
            "signals": {
                "ml_scores": ml_scores,
                "behavior_scores": behavior_scores,
                "heuristic_scores": heuristic_scores,
                "priority_bias": bias_scores,
                "temporal_scores": temporal_scores,
                "resource_pressure": resource_pressure,
                "recent_intents": list(self.intent_history),
                "used_rule_fallback": used_rule_fallback,
                "ml_top_probability": round(ml_top_probability, 3),
                "ml_confidence_threshold": ML_CONFIDENCE_FALLBACK_THRESHOLD,
            },
            "recommendations": recommendations,
        }
        self.last_analysis = analysis
        return IntelligenceDecision(best_intent, confidence, fused_scores, analysis)

    def _extract_tokens(self, snapshot: dict[str, Any]) -> list[str]:
        tokens: list[str] = []

        for info in snapshot.get("all_procs", {}).values():
            self._extend_name_tokens(tokens, info.get("name"))

        for proc in snapshot.get("top_procs", []):
            self._extend_name_tokens(tokens, proc.get("name"))

        self._extend_name_tokens(tokens, snapshot.get("active_window"), emphasis=2)

        for item in snapshot.get("window_activity", {}).get("detected", []):
            self._extend_name_tokens(tokens, item.get("label"), emphasis=3)
            self._extend_name_tokens(tokens, item.get("title"), emphasis=2)

        return tokens

    def _extend_name_tokens(self, tokens: list[str], raw_value: Any, emphasis: int = 1) -> None:
        value = str(raw_value or "").strip().lower()
        if not value:
            return
        cleaned = (
            value.replace("|", " ")
            .replace("-", " ")
            .replace("—", " ")
            .replace(".", " ")
            .replace("/", " ")
        )
        parts = [piece.strip("()[]{}.,:;'\"") for piece in cleaned.split() if len(piece.strip("()[]{}.,:;'\"")) >= 3]
        for _ in range(max(1, emphasis)):
            tokens.extend(parts)

    def _normalize_ml_scores(self, ml_scores: dict[str, float]) -> dict[str, int]:
        normalized = {intent: 1 for intent in INTENTS}
        for label, probability in ml_scores.items():
            intent = LABEL_TO_INTENT.get(label)
            if intent:
                normalized[intent] = max(1, int(round(probability * 100)))
        return normalized

    def _compute_heuristic_scores(self, snapshot: dict[str, Any], counts: Counter[str]) -> dict[str, int]:
        scores = {intent: 0 for intent in INTENTS}

        for intent, keywords in INTENT_KEYWORDS.items():
            weighted = sum(counts[token] * weight for token, weight in keywords.items())
            scores[intent] += weighted

        active_window = str(snapshot.get("active_window", "")).lower()
        if "youtube" in active_window or "netflix" in active_window:
            scores["Media"] += 18
        if "meeting" in active_window or "standup" in active_window:
            scores["Meeting"] += 18
        if "visual studio code" in active_window or "pycharm" in active_window:
            scores["Coding"] += 18

        cpu_total = float(snapshot.get("cpu_total", 0.0) or 0.0)
        if cpu_total >= 75.0 and counts.get("steam"):
            scores["Gaming"] += 8
        if cpu_total >= 45.0 and (counts.get("python") or counts.get("node")):
            scores["Coding"] += 6

        media_streaming_hit = False
        for item in snapshot.get("window_activity", {}).get("detected", []):
            label = str(item.get("label") or "").lower()
            title = str(item.get("title") or "").lower()
            blob = f"{label} {title}"
            if any(x in blob for x in ("youtube", "netflix", "twitch", "hulu", "disney+", "prime video", "streaming")):
                scores["Media"] += 58
                media_streaming_hit = True
            if "spotify" in blob or "apple music" in blob or ("music" in blob and "chrome" in blob):
                scores["Media"] += 36
                media_streaming_hit = True
        if media_streaming_hit:
            # Browser chrome tokens are loud; avoid treating an obvious stream as "generic browsing".
            scores["Browsing"] = min(scores["Browsing"], 26)

        return {intent: min(100, max(1, score)) for intent, score in scores.items()}

    def _priority_bias(self, intent_priorities: dict[str, str]) -> dict[str, int]:
        bias = {intent: 0 for intent in INTENTS}
        for intent, priority in intent_priorities.items():
            if intent not in bias:
                continue
            if priority == "high":
                bias[intent] += 8
            elif priority == "medium":
                bias[intent] += 3
            elif priority == "low":
                bias[intent] -= 4
        return bias

    def _temporal_scores(self) -> dict[str, int]:
        scores = {intent: 0 for intent in INTENTS}
        if not self.intent_history:
            return scores

        recent = list(self.intent_history)[-3:]
        for index, intent in enumerate(recent, start=1):
            scores[intent] += index * 10
        return scores

    def _temper_behavior_scores(
        self,
        behavior_scores: dict[str, int],
        temporal_scores: dict[str, int],
        heuristic_scores: dict[str, int],
    ) -> dict[str, int]:
        """
        When heuristics or recent history strongly favor one intent, soften contradicting
        time/usage model peaks (e.g. YouTube in Chrome ≠ generic browsing).
        """
        tempered = dict(behavior_scores)
        h_media = heuristic_scores.get("Media", 0)
        h_browse = heuristic_scores.get("Browsing", 0)
        if h_media >= 70 and h_media >= h_browse + 30:
            tempered["Browsing"] = min(tempered.get("Browsing", 0), 40)
            tempered["Media"] = max(tempered.get("Media", 0), 32)

        tmax = max(temporal_scores.values(), default=0)
        if tmax < 22:
            return tempered
        anchor = max(temporal_scores, key=temporal_scores.get)
        out: dict[str, int] = {}
        for intent, value in tempered.items():
            if intent == anchor:
                out[intent] = max(value, 24)
            else:
                out[intent] = min(value, 50)
        return out

    def _fuse_scores(
        self,
        ml_scores: dict[str, int],
        heuristic_scores: dict[str, int],
        bias_scores: dict[str, int],
        temporal_scores: dict[str, int],
        behavior_scores: dict[str, int],
    ) -> dict[str, int]:
        ml_top_intent = max(ml_scores, key=ml_scores.get)
        ordered_ml = sorted(ml_scores.values(), reverse=True)
        ml_top_score = ordered_ml[0] if ordered_ml else 0.0
        ml_second_score = ordered_ml[1] if len(ordered_ml) > 1 else 0.0
        ml_margin = max(0.0, ml_top_score - ml_second_score)
        dominant_ml = ml_top_score >= 45 and ml_margin >= 12

        raw_scores = {}
        explicit_top = max(EXPLICIT_INTENT_GUARDRAILS, key=lambda intent: heuristic_scores.get(intent, 0))
        explicit_strength = heuristic_scores.get(explicit_top, 0)
        generic_strength = max(
            heuristic_scores.get("Coding", 0),
            heuristic_scores.get("Browsing", 0),
        )
        explicit_guard_active = (
            explicit_strength >= 70
            and explicit_strength >= generic_strength + 20
            and ml_top_intent in {"Coding", "Browsing"}
        )
        for intent in INTENTS:
            # behavior_scores: learned time + CPU + app-mass signal (boosted from feedback history)
            score = (
                ml_scores.get(intent, 1) * 0.54
                + behavior_scores.get(intent, 1) * 0.12
                + heuristic_scores.get(intent, 1) * 0.16
                + bias_scores.get(intent, 0) * 0.06
                + temporal_scores.get(intent, 0) * 0.12
            )
            if dominant_ml:
                if intent == ml_top_intent:
                    score += ml_margin * 0.9
                else:
                    score -= ml_margin * 0.35
            if explicit_guard_active:
                if intent == explicit_top:
                    score += 26.0
                elif intent == ml_top_intent:
                    score -= 12.0
            raw_scores[intent] = float(score)

        top_intent = max(raw_scores, key=raw_scores.get)
        ordered = sorted(raw_scores.values(), reverse=True)
        top_score = ordered[0]
        second_score = ordered[1] if len(ordered) > 1 else 0.0
        margin = max(0.0, top_score - second_score)

        fused = {}
        for intent, raw_score in raw_scores.items():
            relative = (raw_score / top_score) if top_score else 0.0
            base_score = relative * 70.0
            if intent == top_intent:
                calibrated = base_score + 20.0 + min(20.0, margin * 0.8)
                if dominant_ml and intent == ml_top_intent:
                    calibrated += min(8.0, ml_margin * 0.35)
                fused[intent] = int(round(min(99.0, max(55.0, calibrated))))
            else:
                penalty = min(35.0, max(0.0, top_score - raw_score) * 0.9)
                calibrated = base_score - penalty
                fused[intent] = int(round(max(1.0, min(90.0, calibrated))))
        if explicit_guard_active and heuristic_scores.get(explicit_top, 0) >= 85:
            current_top_intent = max(fused, key=fused.get)
            current_top_score = fused[current_top_intent]
            promoted = max(84, current_top_score + (6 if current_top_intent != explicit_top else 0))
            fused[explicit_top] = min(99, promoted)
            if current_top_intent != explicit_top:
                fused[current_top_intent] = max(1, min(fused[current_top_intent], promoted - 8))
        return dict(sorted(fused.items(), key=lambda item: item[1], reverse=True))

    def _rule_only_scores(
        self,
        heuristic_scores: dict[str, int],
        bias_scores: dict[str, int],
        temporal_scores: dict[str, int],
    ) -> dict[str, int]:
        raw_scores: dict[str, float] = {}
        for intent in INTENTS:
            raw_scores[intent] = (
                heuristic_scores.get(intent, 1) * 0.72
                + bias_scores.get(intent, 0) * 0.16
                + temporal_scores.get(intent, 0) * 0.12
            )

        top_score = max(raw_scores.values(), default=1.0) or 1.0
        calibrated: dict[str, int] = {}
        for intent, raw_score in raw_scores.items():
            relative = raw_score / top_score if top_score else 0.0
            if raw_score == top_score:
                calibrated[intent] = int(round(min(92.0, max(55.0, 58.0 + relative * 34.0))))
            else:
                calibrated[intent] = int(round(max(1.0, min(88.0, relative * 62.0))))
        return dict(sorted(calibrated.items(), key=lambda item: item[1], reverse=True))

    def _resource_pressure(self, snapshot: dict[str, Any]) -> str:
        cpu_total = float(snapshot.get("cpu_total", 0.0) or 0.0)
        ram_percent = float(snapshot.get("ram_percent", 0.0) or 0.0)
        gpu_percent = float(snapshot.get("gpu_percent", 0.0) or 0.0)

        pressure_score = max(cpu_total, ram_percent, gpu_percent)
        if pressure_score >= 80.0:
            return "high"
        if pressure_score >= 55.0:
            return "medium"
        return "low"

    def _recommend_controls(
        self,
        snapshot: dict[str, Any],
        intent: str,
        confidence: int,
        resource_pressure: str,
    ) -> dict[str, Any]:
        active_window = str(snapshot.get("active_window", "")).lower()
        focus_mode = confidence >= 55 and intent in {"Coding", "Meeting", "Productivity", "Gaming"}
        zero_lag = intent == "Gaming" and confidence >= 65
        if intent == "Meeting" and confidence >= 80 and resource_pressure != "low":
            zero_lag = True

        aggression = 0
        if resource_pressure == "medium":
            aggression = 1
        if resource_pressure == "high" or confidence < 45:
            aggression = 2
        if intent in {"Meeting", "Gaming"} and confidence >= 80:
            aggression = max(aggression, 1)

        return {
            "focus_mode": focus_mode,
            "zero_lag": zero_lag,
            "adaptive_aggression": aggression,
            "active_window_hint": active_window[:120],
        }
