"""DB 1.3.3c: two read-only MC acceptance suites, one verified ECON snapshot."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import os

SOURCE_KEYS = ("ledger_data", "history_data", "attribution_benchmark_policy",
               "performance_attribution")


# Only known fixed categories are emitted to public logs.
SAFE_MC_REASONS = frozenset({
    "SHORT_HISTORY_RESEARCH_ONLY", "SHORT_HISTORY_MODELS_INCOMPLETE",
    "INSUFFICIENT_COMMON_HISTORY", "MODEL_UNAVAILABLE",
    "UNCLIPPED_PATH_INVALID", "MODEL_AND_CLIPPING_INCOMPLETE",
    "PANEL_INPUT_FAILED", "SIMULATION_FAILED", "CLIPPING_AUDIT_FAILED",
    "COVARIANCE_RESEARCH_INCOMPLETE", "PANEL_VALIDATION_FAILED",
    "INVALID_RESEARCH_CONTRACT", "EXTENDED_PANEL_OVERLAP_CONFLICT",
    "PANEL_EXPOSURE_DATE_MISMATCH", "INVALID_HOLDINGS", "INVALID_WEIGHTS",
    "ACTIVE_ASSET_IDENTITY_OR_CURRENCY_UNVERIFIED", "UNKNOWN_FAILURE",
})


def classify_mc(result):
    if not isinstance(result, dict):
        return "BLOCKED", "UNKNOWN_FAILURE"
    if result.get("status") == "RESEARCH_ONLY":
        return "PASS", "FULL_RESEARCH"
    reason = result.get("reason")
    if not isinstance(reason, str) or reason not in SAFE_MC_REASONS:
        reason = "UNKNOWN_FAILURE"
    eligibility = result.get("sample_eligibility")
    simulation = result.get("simulation")
    clipping = result.get("clipping_audit")
    params = result.get("parameters")
    source = result.get("source")
    # A short sample is eligible only if the existing engine explicitly
    # reports successful short-history research, not a fit or clipping failure.
    if (result.get("status") == "PARTIAL_RESEARCH"
            and reason == "SHORT_HISTORY_RESEARCH_ONLY"
            and result.get("research_only") is True
            and result.get("execution_permission") is False
            and result.get("trade_signal_enabled") is False
            and all(isinstance(x, dict) for x in
                    (eligibility, simulation, clipping, params, source))
            and eligibility.get("full_gate_eligible") is False
            and simulation.get("status") == "RESEARCH_ONLY"
            and simulation.get("execution_permission") is False
            and clipping.get("unclipped_tail") is not None
            and all(type(x) is int for x in (source.get("weeks"),
                  params.get("short_minimum_weeks"), params.get("full_minimum_weeks")))
            and 0 < params["short_minimum_weeks"] <= source["weeks"] < params["full_minimum_weeks"]
            and simulation.get("sample_weeks") == source["weeks"]):
        return "PARTIAL_RESEARCH", reason
    return "BLOCKED", reason


def run_shared(client, row, *, read_detail, validate_parent, mc_build,
               cro_audit, read_current, mode="strict"):
    if mode not in ("strict", "source"):
        raise ValueError("SHARED_MODE_INVALID")
    # The existing CRO loader verifies parent fingerprint, raw bytes and
    # current source across the download. Also apply standalone MC freshness.
    expected = validate_parent(row)
    parent, detail = read_detail(row)
    if parent != expected or not isinstance(detail, dict):
        raise ValueError("SHARED_SOURCE_MISMATCH")
    # Separate mutable trees for the two consumers; no disk/network cache.
    # Preserve each original audit's numerical checks, not just its status.
    mc_status, mc_reason = "BLOCKED", "UNKNOWN_FAILURE"
    cro_ok = False
    with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
        try:
            result = mc_build(deepcopy(parent), deepcopy(detail),
                              n_sims=20000, backtesting=False)
            mc_status, mc_reason = classify_mc(result)
        except (Exception, SystemExit):
            pass
        try:
            cro_ok = cro_audit(client, deepcopy(parent), deepcopy(detail)) == 0
        except (Exception, SystemExit):
            pass
        current = read_current(client)
    # A single immutable source snapshot is valid only if it is still current.
    if not isinstance(current, dict) or any(
        k not in current or k not in row or current[k] != row[k] for k in SOURCE_KEYS
    ):
        raise ValueError("SHARED_SOURCE_CHANGED")
    print("DB_SHARED_SOURCE_STABLE")
    print("DB_SHARED_MC_ACCEPTANCE", mc_status, "reason="+mc_reason)
    print("DB_SHARED_CRO_SOURCE_AUDIT", "PASS" if cro_ok else "BLOCKED")
    if not cro_ok or mc_status == "BLOCKED":
        return 1
    print("DB_SHARED_READ_REUSE_ACCEPTANCE_PASS")
    if mc_status == "PASS":
        print("DB_SHARED_PRIVATE_SOURCE_ACCEPTANCE_PASS")
        return 0
    print("DB_SHARED_FULL_MC_GATE_NOT_MET")
    if mode == "source":
        print("DB_SHARED_SOURCE_ONLY_ACCEPTANCE_PASS")
        return 0
    return 1


def main():
    try:
        if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
            os.environ["SUPABASE_SECRET_KEY"] = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        from contextlib import redirect_stdout, redirect_stderr
        import update_stock_meta as q
        from build_performance_attribution import parse_inputs
        from monte_carlo_acceptance import validate_private_parent, build
        from cro_policy_mc_binding_v1869 import private_mc_detail
        from mc_optimizer_cro_source_audit import audit_loaded
        if q.SUPABASE_TABLE != "portfolio_db" or str(q.PORTFOLIO_ROW_ID) != "1":
            raise ValueError("SHARED_SCOPE_INVALID")
        with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
            client = q.connect_supabase()
            row = q.fetch_portfolio_row(client)
        # Suppress existing loader logs and exceptions; the public workflow
        # only emits fixed result markers.
        def load(row):
            with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
                return private_mc_detail(row)
        return run_shared(client, row, read_detail=load,
                          validate_parent=lambda r: validate_private_parent(r, parse_inputs),
                          mc_build=build, cro_audit=audit_loaded,
                          read_current=q.fetch_portfolio_row,
                          mode=os.getenv("DB_SHARED_ACCEPTANCE_MODE", "strict"))
    except (Exception, SystemExit):
        print("DB_SHARED_PRIVATE_SOURCE_ACCEPTANCE_BLOCKED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
