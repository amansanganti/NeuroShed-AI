"""
Permission & consent state for NeuroSched AI.

Live OS changes (renice, taskpolicy, cgroups, etc.) require explicit user consent
stored on disk so the app does not silently take system-wide actions.

Release builds should be code-signed (Apple Developer ID + notarization on macOS)
so users can verify binary integrity. This module only tracks *user intent*;
signing is a packaging/distribution step outside this file.

Environment:
  NEUROSCHED_SKIP_CONSENT=1  — skip consent checks (automation / trusted dev only)
"""

from __future__ import annotations

import json
import os
import platform
import time
from datetime import datetime
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


CONSENT_VERSION = 2


class ConsentRequiredError(Exception):
    """Raised when live OS apply is requested without recorded user consent."""

# Policy text version: bump CONSENT_VERSION when risks/capabilities change materially.
RISK_SUMMARY = (
    "NeuroSched can change CPU priority, apply macOS taskpolicy background scheduling, "
    "adjust CPU affinity on Windows, use Linux cgroups for CPU/RAM limits, and suspend "
    "background processes when Zero-Lag is enabled. Incorrect use can affect system stability "
    "or other apps. Only continue if you trust this installation and run from source you verified."
)


@dataclass
class ConsentRecord:
    consent_version: int
    optimization_allowed: bool
    acknowledged_risks: bool
    granted_at_unix: float
    platform: str
    app_build: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConsentRecord | None:
        try:
            return cls(
                consent_version=int(data.get("consent_version", 0)),
                optimization_allowed=bool(data.get("optimization_allowed")),
                acknowledged_risks=bool(data.get("acknowledged_risks")),
                granted_at_unix=float(data.get("granted_at_unix", 0.0)),
                platform=str(data.get("platform", "")),
                app_build=str(data.get("app_build", "unknown")),
            )
        except (TypeError, ValueError):
            return None


class PermissionManager:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.state_path = self.base_dir / "consent_state.json"
        self._skip_consent = os.environ.get("NEUROSCHED_SKIP_CONSENT", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

    def _load_record(self) -> ConsentRecord | None:
        try:
            with self.state_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                return ConsentRecord.from_dict(payload)
        except (OSError, json.JSONDecodeError):
            pass
        return None

    def _save_record(self, record: ConsentRecord) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            with self.state_path.open("w", encoding="utf-8") as handle:
                json.dump(asdict(record), handle, indent=2)
        except OSError:
            pass

    def skip_consent_checks(self) -> bool:
        return self._skip_consent

    def has_valid_consent(self) -> bool:
        if self._skip_consent:
            return True
        rec = self._load_record()
        if rec is None:
            return False
        if not rec.optimization_allowed or not rec.acknowledged_risks:
            return False
        if rec.consent_version < CONSENT_VERSION:
            return False
        return True

    def get_record(self) -> ConsentRecord | None:
        return self._load_record()

    def grant_optimization_consent(self, acknowledge_risks: bool, app_build: str = "source") -> ConsentRecord:
        if not acknowledge_risks:
            raise ValueError("acknowledge_risks must be true to grant consent")
        record = ConsentRecord(
            consent_version=CONSENT_VERSION,
            optimization_allowed=True,
            acknowledged_risks=True,
            granted_at_unix=time.time(),
            platform=platform.system(),
            app_build=app_build[:120],
        )
        self._save_record(record)
        return record

    def revoke_optimization_consent(self) -> None:
        try:
            if self.state_path.is_file():
                self.state_path.unlink()
        except OSError:
            pass

    def status_payload(self, is_privileged: bool) -> dict[str, Any]:
        rec = self._load_record()
        valid = self.has_valid_consent()
        signed_build = os.environ.get("NEUROSCHED_SIGNED_BUILD", "").strip().lower() in {"1", "true", "yes", "on"}
        notarized_build = os.environ.get("NEUROSCHED_NOTARIZED_BUILD", "").strip().lower() in {"1", "true", "yes", "on"}
        secure_helper = os.environ.get("NEUROSCHED_SECURE_HELPER", "").strip().lower() in {"1", "true", "yes", "on"}
        secure_escalation_mode = "signed_helper" if secure_helper else ("admin_session" if is_privileged else "manual_admin")
        posture = "production_ready" if signed_build and (platform.system() != "Darwin" or notarized_build) else "advanced_prototype"
        granted_at_iso = (
            datetime.fromtimestamp(rec.granted_at_unix).isoformat(timespec="seconds")
            if rec and valid
            else None
        )
        return {
            "consent_version": CONSENT_VERSION,
            "optimization_consent": valid,
            "consent_record_present": rec is not None,
            "record_stale": rec is not None and rec.consent_version < CONSENT_VERSION,
            "consent_required": not self._skip_consent,
            "skip_consent_env_active": self._skip_consent,
            "risk_summary": RISK_SUMMARY,
            "is_privileged": is_privileged,
            "granted_at_iso": granted_at_iso,
            "security_posture": {
                "build_tier": posture,
                "signed_build": signed_build,
                "notarized_build": notarized_build if platform.system() == "Darwin" else None,
                "secure_helper_available": secure_helper,
                "secure_escalation_mode": secure_escalation_mode,
                "privilege_state": "elevated" if is_privileged else "standard_user",
            },
            "distribution_trust": {
                "code_signing": (
                    "Signed build: "
                    + ("yes" if signed_build else "no")
                    + ". For macOS release, use Developer ID codesign + notarization and verify with "
                    "`spctl --assess --verbose /path/to/App.app`."
                ),
                "privilege_escalation": (
                    "Escalation mode: "
                    + secure_escalation_mode
                    + ". Prefer a signed helper tool (SMJobBless / launchd) or explicit "
                    "admin sessions over embedding passwords. For local dev, `sudo python3 backend.py` "
                    "after consent is acceptable; distribute helpers for production."
                ),
                "prototype_level": (
                    "Current build tier: "
                    + posture.replace("_", " ")
                    + ". This app uses consent-gated live controls with safety guardrails and should be treated as an advanced prototype unless packaged and signed."
                ),
            },
            "granted_at_unix": rec.granted_at_unix if rec and valid else None,
            "platform": platform.system(),
        }
