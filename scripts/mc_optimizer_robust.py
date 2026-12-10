"""MC OPT 2.0.6a–d: predeclared in-sample specification and friction diagnostics."""
import numpy as np
from scipy.optimize import minimize
import mc_optimizer_research as opt

SHRINKAGES=(.1,.2,.4)
MEANS=("SAMPLE","POOLED_50","RECENT_26")
CAPS=(0.,.05,.10,.15,.20)
COSTS=(0.,.0025,.005,.01)
ERRORS=(ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError)


def covariance(sample,shrink):
    return (1-shrink)*sample+shrink*np.diag(np.diag(sample))


def means(r):
    m=r.mean(axis=0)
    return {"SAMPLE":m,"POOLED_50":.5*m+.5*m.mean(),"RECENT_26":r[-26:].mean(axis=0)}


def spec_metrics(w,covs,mu):
    vols={k:float(np.sqrt(w@c@w)*np.sqrt(52)) for k,c in covs.items()}
    exp={k:float(v@w) for k,v in mu.items()}
    sharpes={k+":"+j:float(52*e/vol) for k,vol in vols.items() for j,e in exp.items()}
    return {"annualized_vol_by_shrinkage":vols,"mean_weekly_by_estimator":exp,
            "sharpe_by_specification":sharpes,"worst_annualized_vol":max(vols.values()),
            "lowest_model_mean_weekly":min(exp.values()),"worst_model_sharpe":min(sharpes.values())}


def minimax(r,w0,covs):
    """Epigraph of maximum variance over PSD covariance specifications.
    No mean forecast constraint. Fixed cash, same long-only turnover/caps.
    """
    n=len(w0);upper=np.maximum(.2,w0);budget=float(w0.sum())
    cs=list(covs.values())
    scale=max(float(np.diag(c).max()) for c in cs)
    cs=[c/scale for c in cs]
    a=np.vstack((np.c_[np.eye(n),-np.eye(n),np.zeros(n)],
                 np.c_[-np.eye(n),-np.eye(n),np.zeros(n)],
                 np.r_[np.zeros(n),np.ones(n),0.][None,:]))
    b=np.r_[w0,-w0,2*opt.CAP];eq=np.r_[np.ones(n),np.zeros(n+1)][None,:]
    x0=np.r_[w0,np.zeros(n),max(float(w0@c@w0) for c in cs)]
    def constraint(x):
        return np.array([x[-1]-x[:n]@c@x[:n] for c in cs])
    def jac(x):
        return np.array([np.r_[-2*c@x[:n],np.zeros(n),1.] for c in cs])
    res=minimize(lambda x:x[-1],x0,jac=lambda x:np.r_[np.zeros(2*n),1.],
         method="SLSQP",bounds=[(0,float(v)) for v in upper]+[(0,2*opt.CAP)]*n+[(0,None)],
         constraints=[{"type":"eq","fun":lambda x:eq@x-budget,"jac":lambda x:eq},
                      {"type":"ineq","fun":lambda x:b-a@x,"jac":lambda x:-a},
                      {"type":"ineq","fun":constraint,"jac":jac}],
         options={"ftol":1e-12,"maxiter":500})
    w=res.x[:n];v=max(float(w@c@w) for c in cs)
    if (not res.success or not np.isfinite(res.x).all() or abs(w.sum()-budget)>opt.TOL
        or np.any(w < -opt.TOL) or np.any(w>upper+opt.TOL)
        or np.abs(w-w0).sum()/2>opt.CAP+opt.TOL or np.any(a@res.x>b+opt.TOL)
        or abs(v-res.x[-1])>opt.TOL or v>x0[-1]+opt.TOL):
        return {"name":"ROBUST_MINIMAX_VARIANCE","status":"BLOCKED","reason":"MINIMAX_SOLVER_OR_CONSTRAINT_FAILED"}
    return {"name":"ROBUST_MINIMAX_VARIANCE","status":"RESEARCH_ONLY","weights":w.tolist(),
            "epigraph_residual_scaled":float(v-res.x[-1]),
            "worst_variance_weekly":v*scale,
            "worst_variance_current_weekly":float(x0[-1]*scale),
            **opt.metrics(r,w,w0,covs["0.2"])}


def build_diagnostics(r,w0,baseline):
    r=np.asarray(r,dtype=float);w0=np.asarray(w0,dtype=float)
    sample=np.asarray(baseline["sample_covariance_weekly"])
    covs={str(s):covariance(sample,s) for s in SHRINKAGES}
    if any(np.linalg.eigvalsh(c).min()<=0 for c in covs.values()):
        raise ValueError("NONPOSITIVE_SPECIFICATION_COVARIANCE")
    mu=means(r)
    by_name={v["name"]:v for v in baseline["candidates"]}
    cache={(opt.SHRINK,"SAMPLE",opt.CAP,opt.COST):baseline}
    failures=[]
    def fit(s=.2,m="SAMPLE",cap=.1,cost=.0025):
        key=(s,m,cap,cost)
        if key not in cache:
            try:cache[key]=opt.solve(r,w0,shrink=s,cap=cap,cost_per_side=cost,
                          expected_mean=None if m=="SAMPLE" else mu[m])
            except ERRORS:cache[key]={"candidates":[]}
        return cache[key]
    def extract(s,m,cap,cost,names):
        rows=[]
        for name in names:
            rec=next((x for x in fit(s,m,cap,cost)["candidates"] if x["name"]==name),None)
            row={"shrinkage":s,"mean_estimator":m,"turnover_cap":cap,"cost_per_side":cost,"name":name}
            if not rec or rec.get("status")!="RESEARCH_ONLY":
                row.update(status="BLOCKED",reason=(rec or {}).get("reason","SPECIFICATION_SOLVE_FAILED"))
                failures.append(row.copy())
            else:
                w=np.asarray(rec["weights"])
                # Identical realized sample and baseline covariance for cross-spec comparisons.
                # Separately report the metric under the fit's own covariance/mean.
                row.update(status="RESEARCH_ONLY",weights=w.tolist(),**opt.metrics(r,w,w0,covs["0.2"],cost_per_side=cost))
                row.update(fit_annualized_vol=float(np.sqrt(w@covs[str(s)]@w)*np.sqrt(52)),
                           fit_mean_weekly=float(mu[m]@w),
                           fit_sharpe=float(mu[m]@w/np.sqrt(w@covs[str(s)]@w)*np.sqrt(52)))
                if "weights" in by_name[name]:
                    row["weight_distance_from_baseline_oneway"]=float(np.abs(w-np.array(by_name[name]["weights"])).sum()/2)
            rows.append(row)
        return rows
    cov_rows=[v for s in SHRINKAGES for v in extract(s,"SAMPLE",opt.CAP,opt.COST,("MIN_VARIANCE","MAX_SHARPE_CANDIDATE"))]
    mean_rows=[v for m in MEANS for v in extract(opt.SHRINK,m,opt.CAP,opt.COST,("MAX_SHARPE_CANDIDATE",))]
    robust=minimax(r,w0,covs)
    if robust["status"]=="RESEARCH_ONLY":
        known=[max(float(np.asarray(c["weights"])@v@np.asarray(c["weights"])) for v in covs.values())
               for c in baseline["candidates"] if c["status"]=="RESEARCH_ONLY"]
        if robust["worst_variance_weekly"]>min(known)+1e-10:
            robust={"name":"ROBUST_MINIMAX_VARIANCE","status":"BLOCKED","reason":"WORSE_THAN_KNOWN_FEASIBLE_CANDIDATE"}
    if robust["status"]!="RESEARCH_ONLY":failures.append({"name":robust["name"],"reason":robust["reason"]})
    evaluation=[]
    for rec in list(baseline["candidates"])+[robust]:
        if rec["status"]=="RESEARCH_ONLY":
            evaluation.append({"name":rec["name"],**spec_metrics(np.asarray(rec["weights"]),covs,mu)})
    # One-factor-at-a-time cap and cost sensitivity; zero cap returns current.
    # ES objective includes cost; variance/Sharpe objectives do not.
    configs=list(dict.fromkeys([(c,opt.COST) for c in CAPS]+[(opt.CAP,c) for c in COSTS]))
    friction=[v for cap,cost in configs for v in extract(opt.SHRINK,"SAMPLE",cap,cost,
              ("MIN_VARIANCE","MAX_SHARPE_CANDIDATE","MIN_EMPIRICAL_ES95_PLUS_COST"))]
    c=covs["0.2"];vol=np.sqrt(np.diag(c))
    return {"status":"RESEARCH_ONLY" if not failures else "PARTIAL_RESEARCH",
            "basis":"SAME_IN_SAMPLE_COHORT_PREDECLARED_SPECS_NO_DCC_NO_SELECTION",
            "shrinkages":list(SHRINKAGES),"mean_estimators":list(MEANS),
            "covariance_sensitivity":cov_rows,"mean_sensitivity":mean_rows,"robust_candidate":robust,
            "cross_spec_evaluation":evaluation,"friction_sensitivity":friction,"failures":failures,
            "correlation":np.clip(c/np.outer(vol,vol),-1,1).tolist(),
            "covariance_diagnostics":[{"shrinkage":s,"min_eigenvalue":float(np.linalg.eigvalsh(covs[str(s)]).min()),
                "condition_number":float(np.linalg.cond(covs[str(s)]))} for s in SHRINKAGES]}
