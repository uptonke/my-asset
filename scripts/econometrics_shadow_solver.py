"""Convex shadow optimizer diagnostic certificate, identical feasible set."""
import math
import numpy as np
from scipy.optimize import minimize,linprog
CAP=.15
TURN=.10
COST=.0025
RISK_AVERSION=3.
TOL=1e-8
GAP_TOL=1e-7  # unscaled objective units, not a relaxed constraint

def solve_diagnostic(cov,mu,w0,risk_aversion=RISK_AVERSION):
    cov=np.asarray(cov,float);base=np.asarray(w0,float);n=len(base)
    mu=None if mu is None else np.asarray(mu,float)
    out={"status":"SOLVER_BLOCKED","reason":None,"condition_number":None,"min_eigenvalue":None,
         "attempts":[],"selected":None}
    if cov.shape!=(n,n) or not np.isfinite(cov).all() or not np.allclose(cov,cov.T,atol=1e-12,rtol=1e-12) or not np.isfinite(base).all() or (mu is not None and (mu.shape!=(n,) or not np.isfinite(mu).all())):
        out["reason"]="INVALID_INPUT";return None,out
    eig=np.linalg.eigvalsh(cov);out["min_eigenvalue"]=float(eig[0])
    if eig[0]<-1e-12:
        out["reason"]="NON_PSD";return None,out
    if eig[0]>1e-15:out["condition_number"]=float(eig[-1]/eig[0])
    if abs(base.sum()-1)>TOL or base.min()<0 or base.max()>CAP+TOL:
        out["reason"]="INVALID_REFERENCE";return None,out
    I=np.eye(n);zero=np.zeros(n);ones=np.ones(n)
    # x=(weights, absolute-change auxiliary); linear inequalities Ax<=b.
    A=np.vstack([np.c_[I,-I],np.c_[-I,-I],np.r_[zero,ones]])
    b=np.r_[base,-base,2*TURN];eq=np.r_[ones,zero][None,:];rhs=np.array([1.])
    bounds=[(0,CAP)]*n+[(0,2*TURN)]*n
    def obj(x):
        w=x[:n]
        return float(w@cov@w if mu is None else risk_aversion/2*w@cov@w-w@mu+COST*x[n:].sum())
    def grad(x):
        w=x[:n]
        return np.r_[2*cov@w if mu is None else risk_aversion*cov@w-mu,zero if mu is None else np.full(n,COST)]
    x0=np.r_[base,zero]
    def certificate(w,method,success,code,iterations):
        row={"method":method,"solver_success":bool(success),"solver_code":int(code),"iterations":int(iterations),
             "reason":None,"objective":None,"baseline_objective":obj(x0),"weight_sum_error":None,
             "bound_violation":None,"turnover_violation":None,"linearized_gap":None}
        if w.shape!=(n,) or not np.isfinite(w).all():
            row["reason"]="NONFINITE_SOLUTION";return row
        x=np.r_[w,np.abs(w-base)]
        row.update(objective=obj(x),weight_sum_error=float(abs(w.sum()-1)),
                   bound_violation=float(max(0,-w.min(),w.max()-CAP)),
                   turnover_violation=float(max(0,np.abs(w-base).sum()/2-TURN)))
        if row["weight_sum_error"]>TOL or w.min()<-1e-9 or w.max()>CAP+1e-9 or row["turnover_violation"]>TOL:
            row["reason"]="PRIMAL_CONSTRAINT_VIOLATION";return row
        if row["objective"]>row["baseline_objective"]+1e-9:
            row["reason"]="WORSE_THAN_FEASIBLE_REFERENCE";return row
        # Convex first-order certificate: max feasible directional improvement.
        # A successful LP provides an upper bound on the convex objective gap.
        g=grad(x)
        lp=linprog(g,A_ub=A,b_ub=b,A_eq=eq,b_eq=rhs,bounds=bounds,method="highs")
        if not lp.success or not math.isfinite(lp.fun):
            row["reason"]="CERTIFICATE_LP_FAILED";return row
        gap=float(g@x-lp.fun);row["linearized_gap"]=max(0.,gap)
        if gap < -GAP_TOL or gap>GAP_TOL:
            row["reason"]="OPTIMALITY_GAP";return row
        row["reason"]="CERTIFIED" if success else "CERTIFIED_DESPITE_SOLVER_FLAG"
        return row
    def run_abs():
        cons=[{"type":"eq","fun":lambda x:eq@x-rhs,"jac":lambda x:eq},
              {"type":"ineq","fun":lambda x:b-A@x,"jac":lambda x:-A}]
        r=minimize(lambda x:1000*obj(x),x0,jac=lambda x:1000*grad(x),bounds=bounds,
                   constraints=cons,method="SLSQP",options={"maxiter":300,"ftol":1e-10})
        return r,np.asarray(r.x[:n],float)
    def run_split():
        # y=(buy,sell), w=base+buy-sell; same long-only and turnover set.
        D=np.c_[I,-I];B=np.vstack([D,-D,np.ones(2*n)])
        d=np.r_[CAP-base,base,2*TURN];E=np.r_[ones,-ones][None,:]
        def fun(y):
            w=base+D@y
            return float(w@cov@w if mu is None else risk_aversion/2*w@cov@w-w@mu+COST*y.sum())
        def jac(y):
            w=base+D@y
            return D.T@(2*cov@w if mu is None else risk_aversion*cov@w-mu)+(0 if mu is None else COST)
        # Objective scaling does not change optimum or constraints.
        scale=100.
        cons=[{"type":"eq","fun":lambda y:E@y,"jac":lambda y:E},
              {"type":"ineq","fun":lambda y:d-B@y,"jac":lambda y:-B}]
        r=minimize(lambda y:scale*fun(y),np.zeros(2*n),jac=lambda y:scale*jac(y),
                   bounds=[(0,TURN)]*(2*n),constraints=cons,method="SLSQP",
                   options={"maxiter":500,"ftol":1e-12})
        return r,base+D@r.x
    for method,fn in (("ABSOLUTE_AUX_SLSQP",run_abs),("BUY_SELL_SPLIT_SLSQP",run_split)):
        try:
            r,w=fn()
            row=certificate(w,method,r.success,r.status,r.nit)
        except (ValueError,ArithmeticError,np.linalg.LinAlgError):
            row={"method":method,"solver_success":False,"solver_code":-1,"iterations":0,"reason":"NUMERICAL_EXCEPTION",
                 "objective":None,"baseline_objective":obj(x0),"weight_sum_error":None,"bound_violation":None,"turnover_violation":None,"linearized_gap":None}
        out["attempts"].append(row)
        if row["reason"] in ("CERTIFIED","CERTIFIED_DESPITE_SOLVER_FLAG"):
            out.update(status="CERTIFIED",reason=row["reason"],selected=method)
            return w,out
    out["reason"]="NO_CERTIFIED_SOLUTION"
    return None,out
