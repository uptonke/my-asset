import sys
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agent_gemini_model_v1862 import resolve_model, MODELS
import agent_shadow_v18 as shadow
import cro_trade_research_v1856 as trade

class ModelConfig(unittest.TestCase):
    def test_shared_precedence(self):
        for model in MODELS:
            env = {"AGENT_GEMINI_MODEL": model, "AGENT_SHADOW_MODEL": "gemini-2.5-flash", "CRO_TRADE_GEMINI_MODEL": "gemini-4-neon"}
            for lane in ("SHADOW", "TRADE"):
                self.assertEqual(resolve_model(lane, env), model)

    def test_legacy_only_transition(self):
        for shared in (None, ""):
            env = {"AGENT_SHADOW_MODEL": "gemini-2.5-flash", "CRO_TRADE_GEMINI_MODEL": "gemini-3.8-flash"}
            if shared is not None:
                env["AGENT_GEMINI_MODEL"] = shared
            self.assertEqual(resolve_model("SHADOW", env), "gemini-2.5-flash")
            self.assertEqual(resolve_model("TRADE", env), "gemini-3.8-flash")

    def test_no_silent_fallback_or_default(self):
        for lane in ("SHADOW", "TRADE"):
            for model in ("typo", " ", "gemini-3.8-flash "):
                with self.assertRaisesRegex(ValueError, "MODEL_NOT_APPROVED"):
                    resolve_model(lane, {"AGENT_GEMINI_MODEL": model, "AGENT_SHADOW_MODEL": "gemini-2.5-flash", "CRO_TRADE_GEMINI_MODEL": "gemini-2.5-flash"})
            with self.assertRaisesRegex(ValueError, "MODEL_NOT_APPROVED"):
                resolve_model(lane, {})
        with self.assertRaisesRegex(ValueError, "MODEL_NOT_APPROVED"):
            resolve_model("OTHER", {"AGENT_GEMINI_MODEL": "gemini-3.8-flash"})
        with self.assertRaises(ValueError):
            resolve_model("TRADE", {"AGENT_SHADOW_MODEL": "gemini-3.8-flash"})

    def test_workers_share_resolver_and_shadow_config(self):
        self.assertIs(shadow.resolve_model, resolve_model)
        self.assertIs(trade.resolve_model, resolve_model)
        self.assertEqual(shadow.MODELS, MODELS)
        env = {"AGENT_GEMINI_MODEL": "gemini-3.8-flash", "CRO_COUNTERFACTUAL_OWNER_UID": "00000000-0000-4000-8000-000000000001", "AGENT_SHADOW_COST_BPS": "28", "AGENT_SHADOW_CASH_ANNUAL_BPS": "0"}
        with patch.dict("os.environ", env, clear=True):
            self.assertEqual(shadow.config()[1], "gemini-3.8-flash")

    def test_workflow_wiring(self):
        for filename,legacy in (("private-agent-shadow-research.yml","AGENT_SHADOW_MODEL"),("cro-trade-research-v1856.yml","CRO_TRADE_GEMINI_MODEL")):
            src=(ROOT/".github/workflows"/filename).read_text(encoding="utf-8")
            self.assertIn("AGENT_GEMINI_MODEL: "+'$'+"{{ vars.AGENT_GEMINI_MODEL }}",src)
            self.assertIn(legacy+": "+'$'+"{{ vars."+legacy+" }}",src)
        src=(ROOT/"scripts/cro_trade_research_v1856.py").read_text(encoding="utf-8")
        self.assertIn('if os.environ.get("CRO_TRADE_GEMINI_ENABLED")=="true":\n        model=resolve_model("TRADE")',src)

if __name__ == "__main__":
    unittest.main()
