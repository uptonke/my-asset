"""Read-only diagnostics for the existing fixed nine-candidate matrix."""
import numpy as np
from mc_optimizer_turnover_v210 import NAMES
import mc_optimizer_research as opt
import mc_optimizer_robust as robust

# One-way target distance of 0.01 bp of NAV; this is a research tolerance,
# not a trade threshold. Pairwise matches are not a transitive clustering.
NEAR = 1e-6
CAP_TOL = 1e-7

def build(rows, raw_targets, returns, current):
    current = np.asarray(current, float)
    sample = np.cov(np.asarray(returns, float), rowvar=False, ddof=1)
    vectors = {r["id"]: np.asarray(r["weights"], float) for r in rows}
    if (len(vectors)!=9 or "CURRENT" not in vectors or set(raw_targets)!=set(vectors)
        or any(v.shape!=current.shape or not np.isfinite(v).all() for v in vectors.values())):
        raise ValueError("INVALID_DIAGNOSTIC_INPUT")
    pairs=[]
    for i,a in enumerate(vectors):
        for b in list(vectors)[i+1:]:
            d=np.abs(vectors[a]-vectors[b])
            distance=float(d.sum()/2)
            pairs.append({"a":a,"b":b,"oneway_distance":distance,
                "max_weight_delta":float(d.max()),"exact":bool(np.array_equal(vectors[a],vectors[b])),
                "near":distance<=NEAR})
    diagnostics=[]
    for row in rows:
        key=row["id"];raw=np.asarray(raw_targets[key],float);post=vectors[key]
        if raw.shape!=current.shape or not np.isfinite(raw).all():
            raise ValueError("INVALID_RAW_TARGET")
        turn=float(np.abs(raw[:-1]-current[:-1]).sum()/2)
        out={"id":key,"raw_target_turnover":turn,
             "raw_cap_near":abs(turn-opt.CAP)<=CAP_TOL,
             "executed_cap_near":abs(row["turnover_oneway"]-opt.CAP)<=CAP_TOL,
             "execution_cap_adjusted":bool(row["cap_adjusted"]),
             "execution_target_distance":float(np.abs(raw-post).sum()/2),
             "normalized_variance":None,"penalty_component":None,"objective":None}
        if row["strategy"] in NAMES:
            covs=[robust.covariance(sample,s) for s in (robust.SHRINKAGES if row["strategy"]==NAMES[1] else (opt.SHRINK,))]
            scale=max(float(np.diag(c).max()) for c in covs)
            if not np.isfinite(scale) or scale<=0:raise ValueError("INVALID_DIAGNOSTIC_COVARIANCE")
            variance=max(float(raw[:-1]@c@raw[:-1])/scale for c in covs)
            penalty=float(row["penalty"])*turn
            out.update(normalized_variance=variance,penalty_component=penalty,objective=variance+penalty)
        diagnostics.append(out)
    return {"version":"MC OPT 2.1.4b","status":"DESCRIPTIVE_ONLY",
            "research_only":True,"promotion":"BLOCKED","execution_permission":False,
            "optimizer_permission":False,"trade_signal_enabled":False,
            "near_oneway_tolerance":NEAR,"cap_tolerance":CAP_TOL,
            "exact_unique_weight_count":len({tuple(v) for v in vectors.values()}),
            "near_pair_count":sum(p["near"] for p in pairs),
            "pairs":pairs,"rows":diagnostics}
