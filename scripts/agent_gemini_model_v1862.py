"""Shared configuration for autonomous research lanes, not browser model selection."""
import os

MODELS = frozenset({"gemini-2.5-flash", "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-4-neon"})
LEGACY = {"SHADOW": "AGENT_SHADOW_MODEL", "TRADE": "CRO_TRADE_GEMINI_MODEL"}

def resolve_model(lane, env=None):
    if lane not in LEGACY:
        raise ValueError("MODEL_NOT_APPROVED")
    env = os.environ if env is None else env
    shared = env.get("AGENT_GEMINI_MODEL")
    # Actions exports an empty string for an unset repository variable.
    # A configured but invalid shared value must fail, never silently fall back.
    model = shared if shared not in (None, "") else env.get(LEGACY[lane])
    if not isinstance(model, str) or model not in MODELS:
        raise ValueError("MODEL_NOT_APPROVED")
    return model
