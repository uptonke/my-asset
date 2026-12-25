"""Fixed controller BASE contract; no production activation in V103."""
import re

FIXED = {
    "OPS_MODE": "BASE",
    "ATTRIBUTION_IF_STALE": "false",
    "ECON_PROFILE_MODE": "NORMAL",
    "ECON_WORKERS": "2",
    "ECON_FIT_CACHE": "true",
    "ECON_INCREMENTAL": "false",
    "PUB_V135_ENABLED": "true",
    "MC_ORIGIN_BUDGET": "104",
    "DB_CHUNK_DIGEST_READBACK_ENABLED": "false",
}
DISABLED = (
    "AGENT_MC_REFERENCE_ENABLED", "MC_PRIVATE_REPORT_ENABLED",
    "MC_OPTIMIZER_RESEARCH_ENABLED", "ECON_RESEARCH_GOVERNANCE_ENABLED",
    "ECON_RESEARCH_GOVERNANCE_V1745_ENABLED", "ECON_RESEARCH_EXTENDED_ENABLED",
    "ECON_RESEARCH_ROBUSTNESS_V177_ENABLED", "ECON_RESEARCH_PLACEBO_V178_ENABLED",
    "ECON_RESEARCH_DSR_V179_ENABLED", "ECON_RESEARCH_PBO_V1710_ENABLED",
    "ECON_RESEARCH_CALENDAR_V1712_ENABLED", "ECON_RESEARCH_REGISTRY_V1713_ENABLED",
    "ECON_RESEARCH_DASHBOARD_V1711_ENABLED", "MC_PROSPECTIVE_ENABLED",
    "MC_DCC_PROSPECTIVE_ENABLED", "MC_ALLOC_PROSPECTIVE_ENABLED",
    "MC_OPT_INDEPENDENT_ADJUSTED_ENABLED",
    "MC_INNOVATION_DIAGNOSTICS_ENABLED",
)
def validate_base(env):
    if any(env.get(k) != v for k, v in FIXED.items()):
        raise ValueError("PERF_BASE_CONTRACT")
    if any(env.get(k) != "false" for k in DISABLED):
        raise ValueError("PERF_OPTIONAL_LANE")
    if env.get("FINMIND_TOKEN"):
        raise ValueError("PERF_PROVIDER_TOKEN")
    if env.get("GITHUB_EVENT_NAME") != "workflow_dispatch" or env.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("PERF_EXECUTION_CONTEXT")
    if not re.fullmatch(r"[0-9a-f]{40}", env.get("GITHUB_SHA", "")):
        raise ValueError("PERF_HEAD")
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", env.get("PERF_CONTROL_REQUEST", "")):
        raise ValueError("PERF_REQUEST")
    return True

def guard_controller(env):
    """Nonempty correlation must never fall through to legacy publication."""
    if env.get("PERF_CONTROL_REQUEST", "") != "":
        validate_base(env)
        raise RuntimeError("PERF_CONTROLLER_DISABLED")
