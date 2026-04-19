import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from permission_manager import CONSENT_VERSION, PermissionManager


class PermissionManagerTests(unittest.TestCase):
    def test_consent_required_by_default(self):
        with TemporaryDirectory() as tmp:
            os.environ.pop("NEUROSCHED_SKIP_CONSENT", None)
            pm = PermissionManager(Path(tmp))
            self.assertFalse(pm.has_valid_consent())

    def test_grant_and_revoke(self):
        with TemporaryDirectory() as tmp:
            os.environ.pop("NEUROSCHED_SKIP_CONSENT", None)
            pm = PermissionManager(Path(tmp))
            pm.grant_optimization_consent(True, app_build="test")
            self.assertTrue(pm.has_valid_consent())
            rec = pm.get_record()
            self.assertIsNotNone(rec)
            assert rec is not None
            self.assertEqual(rec.consent_version, CONSENT_VERSION)
            pm.revoke_optimization_consent()
            self.assertFalse(pm.has_valid_consent())

    def test_skip_consent_env(self):
        with TemporaryDirectory() as tmp:
            os.environ["NEUROSCHED_SKIP_CONSENT"] = "1"
            try:
                pm = PermissionManager(Path(tmp))
                self.assertTrue(pm.has_valid_consent())
            finally:
                os.environ.pop("NEUROSCHED_SKIP_CONSENT", None)

    def test_status_payload_exposes_security_posture(self):
        with TemporaryDirectory() as tmp:
            os.environ["NEUROSCHED_SIGNED_BUILD"] = "1"
            os.environ["NEUROSCHED_SECURE_HELPER"] = "1"
            try:
                pm = PermissionManager(Path(tmp))
                status = pm.status_payload(is_privileged=False)
                posture = status["security_posture"]
                self.assertTrue(posture["signed_build"])
                self.assertTrue(posture["secure_helper_available"])
                self.assertEqual(posture["secure_escalation_mode"], "signed_helper")
            finally:
                os.environ.pop("NEUROSCHED_SIGNED_BUILD", None)
                os.environ.pop("NEUROSCHED_SECURE_HELPER", None)


if __name__ == "__main__":
    unittest.main()
