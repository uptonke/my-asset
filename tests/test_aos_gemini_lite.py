from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from aos.gemini_lite import exchange, validate_packet
from aos.provider_contract import ContractError
from aos.safe_function_calling import digest


class GeminiLiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = Path(__file__).with_name("aos_gemini_lite_fixture.mjs")
        cls.check, cls.packet = json.loads(subprocess.check_output(["node", str(fixture), "emit"], timeout=15))

    def test_offline_preview_matches_edge(self):
        local = json.loads(subprocess.check_output([sys.executable, "-m", "aos.gemini_lite"], timeout=15))
        self.assertEqual({**local, "enabled": True}, self.check)
        self.assertFalse(local["provider_attempted"])

    def send(self, action, data):
        with patch("aos.gemini_lite.HTTPSConnection") as conn:
            http = conn.return_value
            reply = http.getresponse.return_value
            reply.status = 200
            reply.read.return_value = json.dumps(data).encode()
            result = exchange(action, "sb_publishable_fixture", "fixture.owner.jwt")
            conn.assert_called_once_with("yrccanqxzrcoknzabifz.supabase.co", timeout=50)
            http.request.assert_called_once()
            args, kwargs = http.request.call_args
            self.assertEqual(args, ("POST", "/functions/v1/aos-gemini-lite"))
            self.assertEqual(kwargs["headers"]["Authorization"], "Bearer fixture.owner.jwt")
            expected = {"action": action}
            if action == "generate":
                expected["payload_sha256"] = self.check["payload_sha256"]
            self.assertEqual(json.loads(kwargs["body"]), expected)
            http.close.assert_called_once()
            return result

    def test_admit_without_execution(self):
        self.assertIs(self.send("prepare", self.check)["enabled"], True)
        accepted = self.send("generate", self.packet)
        self.assertEqual(accepted["response"]["cost"]["basis"], "UNKNOWN")
        self.assertEqual(accepted["response"]["tool_calls"], [])
        self.assertIs(accepted["admission"]["execution_permission"], False)
        self.assertEqual(accepted["admission"]["status"], "PLAN_VALIDATED_OFFLINE")

    def test_reject_mismatch_and_rehashed_private_request(self):
        packet = self.packet
        forged = deepcopy(packet)
        forged["plan"]["steps"][0]["arguments"]["metric_ids"] = ["PRIVATE"]
        forged["plan_sha256"] = digest(forged["plan"])
        for invalid in [forged, dict(packet, plan_sha256="0"*64), dict(packet, execution_permission=True),
                        dict(packet, model="other"), dict(packet, usage=dict(packet["usage"], total_tokens=1)),
                        dict(packet, request_sha256="0"*64), dict(packet, raw="untrusted"), self.check]:
            with self.assertRaises(ContractError):
                validate_packet("generate", invalid)

    def test_no_retry_or_credential_fallback(self):
        with patch("aos.gemini_lite.HTTPSConnection") as conn:
            with self.assertRaises(ContractError):
                exchange("generate", "sb_secret_fixture", "fixture.owner.jwt")
            conn.assert_not_called()
            http = conn.return_value
            http.getresponse.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                exchange("generate", "sb_publishable_fixture", "fixture.owner.jwt")
            http.request.assert_called_once()
            http.close.assert_called_once()
