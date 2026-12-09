"""Independent constrained and integrated GARCH likelihood benchmarks.

No post-fit clipping or fallback. Finite-horizon IGARCH has no finite
unconditional variance. Fits normalized centered log innovations.
"""
import math
import numpy as np
from scipy.optimize import minimize
from scipy.signal import lfilter
from scipy.special import gammaln

MODELS=("GARCH_CONSTRAINED_NORMAL","GARCH_CONSTRAINED_T","GARCH_IGARCH_NORMAL")
CAP=.995
OMEGA_BOUNDS=(1e-8,10.)
NU_BOUNDS=(2.05,100.)


def conditional_variance(y,omega,alpha,beta):
    v0=float(np.mean(y[:min(26,len(y))]**2))
    if not math.isfinite(v0) or v0<=0:raise ValueError("INVALID_VARIANCE")
    v=np.r_[v0,lfilter([1.],[1.,-beta],omega+alpha*y[:-1]**2,zi=[beta*v0])[0]]
    next_v=float(omega+alpha*y[-1]**2+beta*v[-1])
    if not np.isfinite(v).all() or np.any(v<=0) or not math.isfinite(next_v) or next_v<=0:
        raise ValueError("INVALID_VARIANCE")
    return v,next_v


def decode(theta,name):
    omega=math.exp(theta[0])
    if name=="GARCH_IGARCH_NORMAL":
        alpha=float(theta[1]);beta=1.-alpha;nu=0.
    else:
        persistence=float(theta[1]);share=float(theta[2])
        alpha=persistence*share;beta=persistence*(1.-share)
        nu=float(theta[3]) if name=="GARCH_CONSTRAINED_T" else 0.
    return omega,alpha,beta,nu


def fit_marginal(y,name,*,persistence_cap=CAP):
    if name not in MODELS:raise ValueError("INVALID_BENCHMARK_MODEL")
    if not math.isfinite(persistence_cap) or not .95<=persistence_cap<1:
        raise ValueError("INVALID_PERSISTENCE_CAP")
    y=np.asarray(y,dtype=float)
    if y.ndim!=1 or len(y)<104 or not np.isfinite(y).all():
        raise ValueError("INVALID_BENCHMARK_SAMPLE")
    scale=float(np.sqrt(np.mean(y**2)))
    if not math.isfinite(scale) or scale<=0:raise ValueError("ZERO_TRAINING_MOMENT")
    x=y/scale
    t_model=name=="GARCH_CONSTRAINED_T"
    integrated=name=="GARCH_IGARCH_NORMAL"
    bounds=[tuple(map(math.log,OMEGA_BOUNDS))]
    bounds+= [(0.,1.)] if integrated else [(0.,persistence_cap),(0.,1.)]
    if t_model:bounds.append(NU_BOUNDS)
    starts=([math.log(.02),.08],[math.log(.05),.2]) if integrated else (
        [math.log(.05),.94,.08],[math.log(.2),.75,.25])
    if t_model:starts=[v+[8.] for v in starts]
    def objective(theta):
        try:
            omega,a,b,nu=decode(theta,name)
            v,_=conditional_variance(x,omega,a,b)
            with np.errstate(over="raise",invalid="raise",divide="raise"):
                z=x*x/v
                if t_model:
                    ll=gammaln((nu+1)/2)-gammaln(nu/2)-.5*np.log(np.pi*(nu-2)*v)-(nu+1)/2*np.log1p(z/(nu-2))
                else:ll=-.5*(np.log(2*np.pi*v)+z)
            result=-float(np.mean(ll))
            return result if math.isfinite(result) else 1e100
        except (ValueError,ArithmeticError):return 1e100
    good=[]
    for start in starts:
        fit=minimize(objective,start,method="L-BFGS-B",bounds=bounds,
                     options={"maxiter":180,"ftol":1e-10,"gtol":1e-6})
        if fit.success and np.isfinite(fit.x).all() and math.isfinite(fit.fun) and fit.fun<1e99:
            good.append(fit)
    if not good:raise ValueError("CONSTRAINED_NOT_CONVERGED")
    fit=min(good,key=lambda f:f.fun)
    o,a,b,nu=decode(fit.x,name)
    if (o<=0 or a<0 or b<0 or
        (integrated and not math.isclose(a+b,1.,abs_tol=1e-12)) or
        (not integrated and (a+b>=1 or a+b>persistence_cap+1e-12)) or (t_model and nu<=2)):
        raise ValueError("INVALID_BENCHMARK_PARAMETERS")
    _,v=conditional_variance(x,o,a,b)
    return (v*scale**2,o*scale**2,a,b,nu),{
        "persistence":float(a+b),"omega_normalized":float(o),"alpha":float(a),
        "beta":float(b),"nu":float(nu) if t_model else None,
        "objective_mean_nll":float(fit.fun),"successful_starts":len(good),
        "persistence_cap":None if integrated else persistence_cap,
        "at_cap":not integrated and abs(a+b-persistence_cap)<=1e-6,
        "unconditional_variance_defined":not integrated}
