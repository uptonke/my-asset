"""DB 1.3.3c: two read-only MC acceptance suites, one verified ECON snapshot."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import os

SOURCE_KEYS = ("ledger_data", "history_data", "attribution_benchmark_policy",
               "performance_attribution")


def run_shared(client, row, *, read_detail, validate_parent, mc_build,
               cro_audit, read_current):
    # The existing CRO loader verifies parent fingerprint, raw bytes and
    # current source across the download. Also apply standalone MC freshness.
    expected = validate_parent(row)
    parent, detail = read_detail(row)
    if parent != expected or not isinstance(detail, dict):
        raise ValueError("SHARED_SOURCE_MISMATCH")
    # Separate mutable trees for the two consumers; no disk/network cache.
    # Preserve each original audit's numerical checks, not just its status.
    mc_ok = cro_ok = False
    with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
        try:
            result = mc_build(deepcopy(parent), deepcopy(detail),
                              n_sims=20000, backtesting=False)
            mc_ok = result.get("status") == "RESEARCH_ONLY"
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
    print("DB_SHARED_MC_ACCEPTANCE", "PASS" if mc_ok else "BLOCKED")
    print("DB_SHARED_CRO_SOURCE_AUDIT", "PASS" if cro_ok else "BLOCKED")
    if not (mc_ok and cro_ok):
        return 1
    print("DB_SHARED_PRIVATE_SOURCE_ACCEPTANCE_PASS")
    return 0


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
                          read_current=q.fetch_portfolio_row)
    except (Exception, SystemExit):
        print("DB_SHARED_PRIVATE_SOURCE_ACCEPTANCE_BLOCKED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
