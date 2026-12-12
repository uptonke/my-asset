"""Independent forward-only four-week allocation experiments; no live trades."""
from datetime import date,timedelta
import json
import re
import numpy as np
import pandas as pd
from monte_carlo_prospective import encode,digest,valid
from monte_carlo_dcc_prospective import checked_commit
from econometrics_panel import decision,validate_panel
import mc_optimizer_walkforward as wf
import mc_optimizer_research as opt
import mc_optimizer_governance as gov

TABLE="mc_alloc_prospective_v208"
PROTOCOL=gov.PROTOCOL
START=date(2026,12,12)
TRAIN=52
HORIZON=4
LEAD=1
NAMES=("CURRENT",)+gov.MODELS

def target_end(origin):return origin+timedelta(weeks=LEAD+HORIZON)

def capture(parent,detail,now,commit):
    from monte_carlo_acceptance import panel_inputs
    if detail.get("status")!="RESEARCH_ONLY":return None
    panel=detail["panel"];validate_panel(panel)
    origin=date.fromisoformat(panel["timestamps"][-1]);cut=decision(str(origin))
    obs=pd.Timestamp(panel["observed_at"])
    if origin<START or origin.weekday()!=5 or not cut<=obs<=now<cut+pd.Timedelta(days=1) or parent.get("nav_as_of")!=str(origin):return None
    eligible={a["asset_id"]:a for a in panel["assets"] if a.get("kind")=="asset" and a.get("identity_status")=="VERIFIED_PROVIDER_ID"}
    returns={}
    for raw in panel["rows"]:
        x=dict(zip(panel["columns"],raw));aid=x["asset_id"];v=x.get("twd_total_return_proxy")
        if x["timestamp"]==str(origin) and aid in eligible and valid(v) and v>-1:
            a=eligible[aid];returns[aid]={"return":v,"currency":a["currency"],"source":a.get("source")}
    out={"protocol":PROTOCOL,"origin":str(origin),"observed_at":panel["observed_at"],
         "code_sha":commit,"panel_sha256":digest(encode(panel)),"lead_weeks":LEAD,
         "horizon_weeks":HORIZON,"training_weeks":TRAIN,"research_only":True,
         "optimizer_permission":False,"execution_permission":False,"trade_signal_enabled":False,
         "target_anchor":str(origin+timedelta(weeks=LEAD)),"target_end":str(target_end(origin)),
         "returns":returns,"candidates":{},"status":"OBSERVATION_ONLY","reason":None}
    # Every week records outcomes; only fixed four-week phase creates experiments.
    if (origin-START).days%(7*HORIZON):return out
    try:
        dates,r,w,_,assets,ex=panel_inputs(parent,detail,minimum=TRAIN)
        if ex["basis"]!="VALID_AUTOMATED_CAPTURE":raise ValueError("EXPOSURE")
        ids=[a["asset_id"] for a in assets];train=np.asarray(r[-TRAIN:]);pre=wf.full_weights(w)
        b=opt.solve(train,np.asarray(w));c=np.asarray(b["covariance_weekly"])
        candidates={"CURRENT":{"target_weights":pre.tolist(),"fee":0.,"turnover":0.}}
        for name in gov.MODELS:
            desired=wf.targets(train,pre,name,pre)
            t,fee,turn,_,_=wf.execute(pre,desired)
            candidates[name]={"target_weights":t.tolist(),"fee":fee,"turnover":turn,
                              "risk_match":gov.match(pre,t,pre,c)}
        training={"dates":list(dates[-TRAIN:]),"assets":ids,"returns":train.tolist(),"weights":list(w)}
        out.update(status="RESEARCH_ONLY",candidates=candidates,training=training,
                   training_sha256=digest(encode(training)),exposure_sha256=digest(encode(ex)),
                   identities={a["asset_id"]:{"currency":a["currency"],"source":a.get("source")} for a in assets},
                   covariance=c.tolist(),cost_per_side=opt.COST,turnover_cap=opt.CAP)
        from mc_optimizer_penalty_prospective_v210 import capture as capture_penalty
        out["penalty_v210d"]=capture_penalty(training)
        from mc_optimizer_decision_v220 import capture as capture_decision
        out["decision_v220"]=capture_decision(training)
    except Exception:
        out.update(status="BLOCKED",reason="TRAINING_EXPOSURE_OR_SOLVE_UNAVAILABLE")
    return out

def validate_record(row):
    raw=row["payload"];v=json.loads(raw);origin=date.fromisoformat(row["origin"])
    cut=decision(str(origin));obs=pd.Timestamp(row["observed_at"]);stamp=pd.Timestamp(row["recorded_at"])
    if (digest(raw)!=row["payload_sha256"] or v["origin"]!=str(origin) or v["protocol"]!=PROTOCOL
        or origin<START or origin.weekday()!=5 or not cut<=obs<=stamp<cut+pd.Timedelta(days=1)
        or pd.Timestamp(v["observed_at"])!=obs or not re.fullmatch(r"[a-f0-9]{40}",v["code_sha"])
        or not re.fullmatch(r"[a-f0-9]{64}",v["panel_sha256"])
        or v["research_only"] is not True or any(v[k] is not False for k in ("optimizer_permission","execution_permission","trade_signal_enabled"))
        or (v["lead_weeks"],v["horizon_weeks"],v["training_weeks"])!=(LEAD,HORIZON,TRAIN)
        or v["target_anchor"]!=str(origin+timedelta(weeks=LEAD)) or v["target_end"]!=str(target_end(origin))
        or v["status"] not in ("RESEARCH_ONLY","BLOCKED","OBSERVATION_ONLY")):raise ValueError("ARCHIVE_INTEGRITY")
    if any(not valid(a["return"]) or a["return"]<=-1 for a in v["returns"].values()):raise ValueError("INVALID_RETURN")
    if v["status"]=="RESEARCH_ONLY":
        t=v["training"];ids=t["assets"];pre=wf.full_weights(t["weights"])
        if ((origin-START).days%(7*HORIZON) or digest(encode(t))!=v["training_sha256"]
            or len(t["dates"])!=TRAIN or t["dates"][-1]!=str(origin)
            or any(date.fromisoformat(b)-date.fromisoformat(a)!=timedelta(weeks=1) for a,b in zip(t["dates"],t["dates"][1:]))
            or len(set(ids))!=len(ids) or set(ids)!=set(v["identities"]) or len(pre)!=len(ids)+1
            or np.asarray(t["returns"]).shape!=(TRAIN,len(ids)) or not np.isfinite(t["returns"]).all() or np.any(np.asarray(t["returns"])<=-1)
            or set(v["candidates"])!=set(NAMES) or v["cost_per_side"]!=opt.COST or v["turnover_cap"]!=opt.CAP):
            raise ValueError("INVALID_TRAINING")
        sample=np.cov(np.asarray(t["returns"]),rowvar=False,ddof=1)
        cov=np.asarray(v["covariance"])
        if cov.shape!=(len(ids),len(ids)) or not np.allclose(cov,.8*sample+.2*np.diag(np.diag(sample)),rtol=1e-10,atol=1e-12) or np.linalg.eigvalsh(cov).min()<=0:
            raise ValueError("INVALID_COVARIANCE")
        if not re.fullmatch(r"[a-f0-9]{64}",v["exposure_sha256"]):raise ValueError("INVALID_EXPOSURE_HASH")
        def check(c):
            w=np.asarray(c["target_weights"],dtype=float);fee=c["fee"];turn=c["turnover"]
            if (w.shape!=pre.shape or not np.isfinite(w).all() or np.any(w<0) or abs(w.sum()-1)>1e-10
                or np.any(w[:-1]>np.maximum(.2,pre[:-1])+1e-7)
                or not 0<=turn<=opt.CAP+1e-10 or abs(fee-2*opt.COST*turn)>1e-10
                or abs(turn-np.abs((1-fee)*w[:-1]-pre[:-1]).sum()/2)>1e-10):
                raise ValueError("INVALID_FROZEN_TRADE")
        for name,c in v["candidates"].items():
            check(c)
            if name=="CURRENT" and (c["fee"]!=0 or not np.allclose(c["target_weights"],pre,atol=1e-12,rtol=0)):raise ValueError("INVALID_CURRENT")
            m=c.get("risk_match")
            if name!="CURRENT" and (not isinstance(m,dict) or m.get("status") not in ("MATCHED","UNMATCHED")):raise ValueError("MISSING_RISK_MATCH")
            if m and m["status"]=="MATCHED":
                check(m)
                cov=np.asarray(v["covariance"])
                gap=gov.risk(np.asarray(m["target_weights"]),cov)/gov.risk(np.asarray(c["target_weights"]),cov)-1
                if abs(gap)>gov.MATCH_TOL+1e-10:raise ValueError("INVALID_MATCH")
        if "penalty_v210d" in v:
            from mc_optimizer_penalty_prospective_v210 import validate as validate_penalty
            validate_penalty(v["penalty_v210d"],t,str(origin))
        if "decision_v220" in v:
            from mc_optimizer_decision_v220 import validate as validate_decision
            validate_decision(v["decision_v220"],t,str(origin))
    elif v["candidates"] or "penalty_v210d" in v or "decision_v220" in v:raise ValueError("BLOCKED_WITH_CANDIDATES")
    return v

def read_records(client):
    out=[];last=None
    while True:
        q=client.table(TABLE).select("origin,observed_at,recorded_at,payload_sha256,payload").order("origin")
        if last:q=q.gt("origin",last)
        page=q.limit(100).execute().data
        if not isinstance(page,list):raise ValueError("ARCHIVE_READ_FAILED")
        if not page:return out
        for row in page:
            v=validate_record(row)
            if last and v["origin"]<=last:raise ValueError("ARCHIVE_ORDER")
            last=v["origin"];out.append(v)

def settle(records,now):
    by={v["origin"]:v for v in records};origin=START;rows=[];pending=0
    while decision(str(origin))<=now:
        end=target_end(origin);v=by.get(str(origin))
        if str(end) not in by and now<decision(str(end))+pd.Timedelta(days=1):
            pending+=1;origin+=timedelta(weeks=HORIZON);continue
        row={"origin":str(origin),"end":str(end),"status":"MISSING_OR_BLOCKED_ORIGIN"}
        if v and v["status"]=="RESEARCH_ONLY":
            ids=v["training"]["assets"];gross=np.ones(len(ids));ok=True
            for i in range(LEAD+1,LEAD+HORIZON+1):
                obs=by.get(str(origin+timedelta(weeks=i)),{}).get("returns",{})
                if any(a not in obs or any(obs[a].get(k)!=v["identities"][a].get(k) for k in ("currency","source")) for a in ids):
                    ok=False;break
                gross*=np.array([1+obs[a]["return"] for a in ids])
            if ok:
                def net(c):
                    w=np.asarray(c["target_weights"]);return float((1-c["fee"])*(w[-1]+w[:-1]@gross)-1)
                outcomes={n:net(c) for n,c in v["candidates"].items()}
                pairs={n:{"candidate_net":outcomes[n],"benchmark_net":net(c["risk_match"]),
                          "excess":outcomes[n]-net(c["risk_match"])} for n,c in v["candidates"].items()
                       if c.get("risk_match",{}).get("status")=="MATCHED"}
                row.update(status="MATURED",outcomes=outcomes,risk_matches=pairs,settlement_gross=gross.tolist())
            else:row["status"]="MISSING_FIRST_VINTAGE_RETURN"
        rows.append(row);origin+=timedelta(weeks=HORIZON)
    mature=[x for x in rows if x["status"]=="MATURED"]
    summary={n:{"origins":len(mature),"mean_net":float(np.mean([x["outcomes"][n] for x in mature])) if mature else None,
                "mean_excess_current":float(np.mean([x["outcomes"][n]-x["outcomes"]["CURRENT"] for x in mature])) if mature else None,
                "risk_matched_origins":sum(n in x["risk_matches"] for x in mature)} for n in NAMES}
    for n,s in summary.items():
        vals=[x["risk_matches"][n]["excess"] for x in mature if n in x["risk_matches"]]
        s["mean_risk_matched_excess"]=float(np.mean(vals)) if vals else None
    from mc_optimizer_penalty_prospective_v210 import settle as settle_penalty
    penalty=settle_penalty(records,rows,pending)
    from mc_optimizer_decision_v220 import settle as settle_decision, blocked as blocked_decision
    try:decision_report=settle_decision(records,rows,pending,now)
    except Exception:decision_report=blocked_decision()
    for row in rows:row.pop("settlement_gross",None)
    return {"matched_origins":len(mature),"pending":pending,"matured_or_missing":len(rows),"outcomes":rows,"summary":summary,"penalty_v210d":penalty,"decision_v220":decision_report}

def capture_status(parent,detail,client,*,enabled,now=None):
    out={"version":gov.VERSION,"protocol":PROTOCOL,"status":"NOT_ENABLED","research_only":True,
         "execution_permission":False,"optimizer_permission":False,"trade_signal_enabled":False,
         "archived_weeks":0,"forecast_origins":0,"matched_origins":0,"pending":0,"outcomes":[],"summary":{}}
    if not enabled:return out
    try:
        now=pd.Timestamp.now(tz="UTC") if now is None else now
        records=read_records(client);status="WAITING_FOR_FRESH_WEEK"
        dates=detail.get("panel",{}).get("timestamps",[])
        if dates and any(v["origin"]==dates[-1] for v in records):status="WEEK_ALREADY_ARCHIVED"
        elif detail.get("status")=="RESEARCH_ONLY":
            v=capture(parent,detail,now,checked_commit())
            if v:
                raw=encode(v)
                try:client.table(TABLE).insert({"origin":v["origin"],"observed_at":v["observed_at"],"payload_sha256":digest(raw),"payload":raw}).execute()
                except Exception:
                    records=read_records(client)
                    if not any(x["origin"]==v["origin"] for x in records):raise
                records=read_records(client)
                if not any(x["origin"]==v["origin"] for x in records):raise ValueError("READBACK_MISSING")
                status="ARCHIVED"
        out.update(status=status,archived_weeks=len(records),forecast_origins=sum(v["status"]=="RESEARCH_ONLY" for v in records),
                   latest_origin=records[-1]["origin"] if records else None,latest_capture_status=records[-1]["status"] if records else None,
                   **settle(records,now))
    except Exception as e:
        out["status"]="SCHEMA_NOT_INSTALLED" if getattr(e,"code",None) in ("PGRST205","42P01") else "ARCHIVE_FAILED"
    return out
