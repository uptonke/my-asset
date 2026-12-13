"""Independent research archive extension. No inference, trading or model promotion."""
import base64
import hashlib
import json
import math
import re
import zlib
from datetime import date,timedelta
from pathlib import Path
from econometrics_research_governance_v174 import build as build_v174, canonical, digest, FLAGS

VERSION="ECON_1.7.4.1-1.7.4.5"
ROOT=Path(__file__).resolve().parents[1]
MAX_RAW=4_000_000
MAX_WIRE=4_000_000

def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def finite(x):
    return type(x) in (float,int) and math.isfinite(x)

def compound(xs):
    if not all(finite(x) and x>-1 for x in xs):return None
    return math.expm1(math.fsum(math.log1p(x) for x in xs))

def plus(d,n):
    return (date.fromisoformat(d)+timedelta(weeks=n)).isoformat()

def effective_n(dates,values):
    """Descriptive Bartlett long-run variance ratio for a mean, not a power estimate."""
    n=len(values)
    out={"n":n,"effective_n":None,"lag":None,"status":"INSUFFICIENT_OR_NONCONTIGUOUS"}
    if n<26 or len(dates)!=n or any(plus(a,1)!=b for a,b in zip(dates,dates[1:])) or not all(finite(v) for v in values):
        return out
    mean=math.fsum(values)/n
    x=[v-mean for v in values]
    v=math.fsum(a*a for a in x)/n
    if v<=1e-24:return {**out,"status":"CONSTANT_DIFFERENTIAL"}
    lag=min(8,n//4)
    lrv=v+2*math.fsum((1-k/(lag+1))*math.fsum(x[i]*x[i-k] for i in range(k,n))/n for k in range(1,lag+1))
    if not finite(lrv) or lrv<=0:return {**out,"lag":lag,"status":"INVALID_LONG_RUN_VARIANCE"}
    return {"n":n,"lag":lag,"effective_n":min(float(n),n*v/lrv),"status":"DESCRIPTIVE_ONLY"}

def loss_row(rows,names,hindex,min_assets):
    common=[]
    for r in rows:
        p,y=r.get("predictions"),r.get("actual")
        if y is None or p is None:continue
        if len(p)!=len(names) or any(len(q)<=hindex for q in p) or len(y)<=hindex:
            raise ValueError("LOSS_SHAPE")
        if finite(y[hindex]) and all(finite(q[hindex]) for q in p):
            common.append((r["asset_id"],[(q[hindex]-y[hindex])**2 for q in p]))
    if len({a for a,_ in common})!=len(common):raise ValueError("DUPLICATE_ASSET")
    if len(common)<min_assets:return {"asset_count":len(common),"asset_ids":[a for a,_ in common],"losses":None}
    return {"asset_count":len(common),"asset_ids":[a for a,_ in common],
            "losses":[math.fsum(x[k] for _,x in common)/len(common) for k in range(len(names))]}

def diagnostics(origins,names):
    rows=[r for r in origins if r["losses"] is not None]
    ds=[r["origin"] for r in rows]
    baseline=names.index("TRAIN_MEAN")
    return {"common_origins":len(rows),"minimum_policy":104,
            "candidate_differentials":[{"candidate":m,**effective_n(ds,[r["losses"][baseline]-r["losses"][i] for r in rows])}
                                       for i,m in enumerate(names) if i!=baseline]}

def prospective_losses(e,names,horizons,signal_weeks=52,min_assets=10):
    """Only archived predictions and archived outcomes; no refit or retrospective repair."""
    f=e.get("freeze");ws=e.get("weeks",[])
    if not ws:return {"status":"NO_ARCHIVE","horizons":[],"basis":"FIRST_OBSERVED_PROXY"}
    if not f or digest(f)!=e["freeze_sha256"]:raise ValueError("FREEZE_MISMATCH")
    if [m["name"] for m in f["models"]]!=list(names) or f["horizons"]!=list(horizons):
        raise ValueError("FROZEN_SPECIFICATION")
    ids=f["eligible"]
    if len(ids)!=len(set(ids)):raise ValueError("FROZEN_UNIVERSE")
    ds=[w["origin"] for w in ws]
    if ds!=sorted(set(ds)) or ds[0]!=f["first_origin"]:raise ValueError("ARCHIVE_IDENTITY")
    by={}
    for w in ws:
        if [r["asset_id"] for r in w["rows"]]!=ids:raise ValueError("ARCHIVE_UNIVERSE")
        by[w["origin"]]={r["asset_id"]:r for r in w["rows"]}
    out=[]
    for j,h in enumerate(horizons):
        origins=[]
        for k in range(signal_weeks):
            origin=plus(f["first_origin"],k)
            if origin>ds[-1]:break
            need=[plus(origin,i) for i in range(1,h+1)]
            row={"origin":origin,"target":need[-1],"losses":None,"asset_count":0,"asset_ids":[]}
            if origin not in by:row["status"]="MISSING_SIGNAL"
            elif need[-1]>ds[-1]:row["status"]="PENDING"
            elif not all(d in by for d in need):row["status"]="MISSING_OUTCOME_WEEK"
            else:
                matched=[]
                for a in ids:
                    pred=by[origin][a]["predictions"]
                    y=compound([by[d][a]["weekly_return"] for d in need])
                    if pred is not None and y is not None:
                        matched.append({"asset_id":a,"predictions":pred,"actual":[y]*len(horizons)})
                row.update(loss_row(matched,names,j,min_assets))
                row["status"]="OBSERVED_PROXY" if row["losses"] is not None else "INSUFFICIENT_COMMON_ASSETS"
            origins.append(row)
        out.append({"horizon":h,"origins":origins,"diagnostics":diagnostics(origins,names)})
    return {"status":"RESEARCH_ONLY","basis":"FIRST_OBSERVED_PROXY_NOT_CERTIFIED_PIT",
            "freeze_sha256":e["freeze_sha256"],"candidate_names":list(names),"horizons":out}

def panel_losses(detail,extended=False):
    from econometrics_panel_oos import MODELS,HORIZONS,MIN_ENTITIES,panel_inputs,run_protocol
    source=detail["panel_oos"]["walkforward"]
    if extended:
        _,dates,x,y,regimes=panel_inputs(detail["panel"],detail["cross_asset_summary"])
        folds,targets=run_protocol("PURGED_EXPANDING",dates,x,y,regimes,count_override=104)
        protocol="PURGED_EXPANDING_104"
    else:
        folds,targets=source["folds"],source["target_origins"]
        protocol="PURGED_EXPANDING_EXISTING"
    trials=[];origins=[]
    for f in folds:
        if f["last_train_label_end"] is not None and f["last_train_label_end"]>=f["fit_origin"]:
            raise ValueError("LABEL_LOOKAHEAD")
        models={m["name"]:m for m in f["models"]}
        for name in MODELS:
            m=models.get(name)
            spec={"engine":"ECON_PANEL","protocol":protocol,"model":name,"fit_origin":f["fit_origin"],
                  "train_sample_sha256":f["sample_sha256"],"train_start":f["train_start"],"train_end":f["train_end"],
                  "test_start":f["test_start"],"test_end":f["test_end"]}
            trials.append({"trial_id":digest(spec),"specification":spec,
                           "status":m["status"] if m else "NOT_FITTED",
                           "parameter_sha256":digest(m) if m else None})
        origins.extend(f["origins"])
    if [o["feature_date"] for o in origins]!=targets:raise ValueError("PANEL_ORIGIN_ALIGNMENT")
    horizons=[]
    for j,h in enumerate(HORIZONS):
        rows=[{"origin":o["feature_date"],"target":o["target_dates"][j],
               **loss_row(o["rows"],MODELS,j,MIN_ENTITIES)} for o in origins]
        horizons.append({"horizon":h,"origins":rows,"diagnostics":diagnostics(rows,MODELS)})
    return {"status":"RESEARCH_ONLY","basis":"RETROSPECTIVE_CURRENT_VINTAGE_CONTAMINATED",
            "protocol":protocol,"candidate_names":list(MODELS),"scheduled_origins":len(targets),
            "trials":trials,"horizons":horizons}

def optimizer_matrix(source):
    """Validate exact exported common-mark rows against fold aggregates. No inference."""
    if source.get("status")!="OK_RESEARCH_ONLY" or not source.get("scenarios"):
        return {"status":"SOURCE_UNAVAILABLE"}
    scenarios=[];trials=[]
    for s in source["scenarios"]:
        m=s.get("period_matrix")
        if not m:return {"status":"REGENERATE_OPTIMIZER_REQUIRED"}
        names=m["candidate_names"];ds=m["dates"];net=m["net_returns"];gross=m["gross_returns"]
        if ds!=sorted(set(ds)) or not names or len(names)!=len(set(names)) or len(net)!=len(ds) or len(gross)!=len(ds):
            raise ValueError("OPTIMIZER_MATRIX_IDENTITY")
        if any(len(x)!=len(names) for x in net+gross) or not all(finite(v) and v>-1 for x in net+gross for v in x):
            raise ValueError("OPTIMIZER_MATRIX_DOMAIN")
        offset=0
        for f in s["folds"]:
            n=sum(f["test_start"]<=d<=f["test_end"] for d in ds)
            if not n or ds[offset]!=f["test_start"] or ds[offset+n-1]!=f["test_end"] or not f["train_end"]<f["execution_date"]<f["test_start"]:
                raise ValueError("OPTIMIZER_FOLD_ALIGNMENT")
            if set(f["methods"])!=set(names):raise ValueError("OPTIMIZER_CANDIDATE_FAMILY")
            for i,name in enumerate(names):
                a=f["methods"][name];fee=a["oneoff_cost_pct"]/100
                if not 0<=fee<1:raise ValueError("OPTIMIZER_COST_DOMAIN")
                for j in range(offset,offset+n):
                    expected=(1-fee)*(1+gross[j][i])-1 if j==offset else gross[j][i]
                    if not math.isclose(net[j][i],expected,abs_tol=1e-12,rel_tol=1e-10):raise ValueError("OPTIMIZER_COST_IDENTITY")
                for field,values in (("net_return_pct",net),("gross_return_pct",gross)):
                    if not math.isclose(compound([v[i] for v in values[offset:offset+n]])*100,a[field],abs_tol=1e-8,rel_tol=1e-9):
                        raise ValueError("OPTIMIZER_FOLD_RETURN")
                spec={"engine":"COST_WALK_FORWARD","cost_multiplier":s["cost_multiplier"],"method":name,
                      "train_start":f["train_start"],"train_end":f["train_end"],"execution_date":f["execution_date"],
                      "test_start":f["test_start"],"test_end":f["test_end"],
                      "source_input_sha256":source.get("period_input_sha256"),
                      "config_sha256":digest([source["config"],source["optimizer_assumptions"]])}
                trials.append({"trial_id":digest(spec),"specification":spec,"status":a["status"]})
            offset+=n
        if offset!=len(ds):raise ValueError("OPTIMIZER_UNMATCHED_DATES")
        for i,name in enumerate(names):
            a=s["aggregate"][name]
            if a["observations"]!=len(ds) or not math.isclose(compound([v[i] for v in net])*100,a["net_return_pct"],abs_tol=1e-8,rel_tol=1e-9):
                raise ValueError("OPTIMIZER_AGGREGATE_IDENTITY")
        scenarios.append({"cost_multiplier":s["cost_multiplier"],"common_observations":len(ds),
                          "period_matrix":m,"observation_basis":"IRREGULAR_COMMON_MARKS_NOT_INDEPENDENT_DAYS"})
    return {"status":"RESEARCH_ONLY","basis":"FIXED_PUBLIC_ILLUSTRATIVE_UNIVERSE_CONTAMINATED",
            "source_input_sha256":source.get("period_input_sha256"),"trials":trials,"scenarios":scenarios}

def load_optimizer(*,include_alignment=False):
    p=ROOT/"data/optimizer/walk_forward_backtest_latest.json"
    if not p.is_file():return {"status":"SOURCE_UNAVAILABLE"}
    raw=p.read_bytes()
    if len(raw)>8_000_000:raise ValueError("OPTIMIZER_SOURCE_LIMIT")
    source=json.loads(raw).get("cost_aware_v3",{})
    out=optimizer_matrix(source)
    if include_alignment:
        out["calendar_alignment_v1712"]=source.get("calendar_alignment_v1712")
    out["artifact_sha256"]=hashlib.sha256(raw).hexdigest()
    return out

def split_sections(v174,extras):
    """Column metadata + per-date blocks. Exact values, no rounding or imputing."""
    meta={k:v for k,v in v174.items() if k not in ("forecast_loss_matrix","strategy_return_matrix","trial_registry")}
    sections={"metadata":meta,"registry":v174["trial_registry"]}
    f=v174["forecast_loss_matrix"];s=v174["strategy_return_matrix"]
    fields=("actuals","predictions","losses","reasons","training")
    group_field="mean_loss_matrix"
    sections["forecast/meta"]={"dates":f["dates"],"series":[{k:v for k,v in r.items() if k not in fields} for r in f["series"]],
                               "matched_groups":[{k:v for k,v in g.items() if k!=group_field} for g in f["matched_groups"]]}
    for i,d in enumerate(f["dates"]):
        sections["forecast/"+d]={"series":[[r[k][i] for k in fields] for r in f["series"]],
                                "group_losses":[g[group_field][i] if g[group_field] else None for g in f["matched_groups"]]}
    sf=("net_returns","gross_returns","period_status")
    sections["strategy/meta"]={"dates":s["dates"],"scenarios":[{k:v for k,v in r.items() if k not in sf} for r in s["scenarios"]]}
    for i,d in enumerate(s["dates"]):
        sections["strategy/"+d]=[[r[k][i] for k in sf] for r in s["scenarios"]]
    # Additional lanes are separated so unchanged components are reused.
    for k,v in extras.items():sections["extra/"+k]=v
    return sections

def encode_sections(sections):
    refs={};blocks={}
    for key,value in sorted(sections.items()):
        raw=canonical(value)
        if len(raw)>MAX_RAW:raise ValueError("RAW_BLOCK_LIMIT")
        encoded=base64.b64encode(zlib.compress(raw,9)).decode("ascii")
        sha=sha_text(encoded)
        refs[key]=sha;blocks[sha]=encoded
    if sum(len(v) for v in blocks.values())>MAX_WIRE:raise ValueError("WIRE_LIMIT")
    return refs,blocks

def decode_sections(refs,blocks):
    out={}
    for key,sha in refs.items():
        encoded=blocks[sha]
        if sha_text(encoded)!=sha:raise ValueError("BLOCK_DIGEST")
        d=zlib.decompressobj()
        raw=d.decompress(base64.b64decode(encoded,validate=True),MAX_RAW+1)
        if len(raw)>MAX_RAW or not d.eof or d.unused_data or d.unconsumed_tail:raise ValueError("BLOCK_DECOMPRESSION")
        out[key]=json.loads(raw)
        if canonical(out[key])!=raw:raise ValueError("BLOCK_CANONICAL")
    return out

def capture(client,detail,report_id,commit,*,extended=False,robustness=False,placebo=False,dsr=False,pbo=False,calendar_alignment=False,trial_registry=False,dashboard=False):
    projection=None;saved_bytes=0
    try:
        from econometrics_panel_oos import MODELS,HORIZONS
        from econometrics_prospective_economic import _validate_evidence
        v=build_v174(detail,report_id,commit)
        e=detail["prospective_economic"]["evidence"]
        _validate_evidence(e)
        extras={"optimizer":load_optimizer(include_alignment=calendar_alignment),"prospective":prospective_losses(e,MODELS,HORIZONS),
                "panel":panel_losses(detail,extended)}
        if robustness:
            from econometrics_research_robustness_v177 import build as build_robustness
            extras["robustness"]=build_robustness(extras["panel"],extras["optimizer"],extras["prospective"])
        if placebo:
            from econometrics_placebo_v178 import build as build_placebo
            extras["placebo"]=build_placebo(detail,extras["panel"])
        if dsr:
            from econometrics_dsr_v179 import build as build_dsr
            extras["dsr"]=build_dsr(extras["optimizer"])
        if pbo:
            from econometrics_pbo_v1710 import build as build_pbo
            extras["pbo"]=build_pbo(extras["optimizer"])
        if calendar_alignment:
            from econometrics_calendar_alignment_v1712 import revalidate
            aligned=extras["optimizer"].pop("calendar_alignment_v1712",None)
            extras["calendar_alignment"]=revalidate(extras["optimizer"],aligned)
        if trial_registry:
            from econometrics_trial_registry_v1713 import collect
            extras["trial_registry"]=collect(client,v,extras)
            registry=extras["trial_registry"]
            print("ECON_TRIAL_REGISTRY_V1713",registry["status"],registry.get("reason") or (registry.get("forward") or {}).get("admission"),flush=True)
        if dashboard:
            # Dashboard/compaction must not prevent a normal full archive.
            from econometrics_research_dashboard_v1711 import project,compact_registry
            try:projection=project(v,extras)
            except Exception:print("ECON_DASHBOARD_V1711 PROJECTION_INVALID",flush=True)
            if trial_registry:
                try:extras["trial_registry"],saved_bytes=compact_registry(v,extras)
                except Exception:print("ECON_DASHBOARD_V1711 COMPACTION_SKIPPED",flush=True)
        sections=split_sections(v,extras)
        refs,blocks=encode_sections(sections)
        if decode_sections(refs,blocks)!=sections:raise ValueError("ROUNDTRIP")
        manifest={"version":VERSION,**FLAGS,"report_id":report_id,"commit":commit,"codec":"CANONICAL_JSON_ZLIB_BASE64_V1",
                  "refs":refs,"section_sha256":digest(sections),
                  "holdout_status":"CONTAMINATED_HOLDOUT","trial_coverage":"DECLARED_EXPORTED_FAMILIES_ONLY",
                  "independent_trial_count":None,"inference_permission":False,
                  "optimizer_status":extras["optimizer"]["status"],"prospective_status":extras["prospective"]["status"],
                  "panel_protocol":extras["panel"]["protocol"],"panel_scheduled_origins":extras["panel"]["scheduled_origins"],
                  "dsr":"BLOCKED_INCOMPLETE_TRIAL_REGISTRY","pbo":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY",
                  "reality_check":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY","spa":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY"}
        if robustness:
            manifest.update(robustness_status=extras["robustness"]["status"],robustness_sha256=digest(extras["robustness"]))
        if placebo:
            manifest.update(placebo_status=extras["placebo"]["status"],placebo_sha256=digest(extras["placebo"]))
        if dsr:
            manifest.update(dsr_diagnostic_status=extras["dsr"]["status"],dsr_diagnostic_sha256=digest(extras["dsr"]))
        if pbo:
            manifest.update(pbo_diagnostic_status=extras["pbo"]["status"],pbo_diagnostic_sha256=digest(extras["pbo"]))
        if calendar_alignment:
            manifest.update(calendar_alignment_status=extras["calendar_alignment"]["status"],
                            calendar_alignment_sha256=digest(extras["calendar_alignment"]))
        if trial_registry:
            manifest.update(trial_registry_status=extras["trial_registry"]["status"],
                            trial_registry_sha256=digest(extras["trial_registry"]))
            if dashboard:
                manifest["trial_registry_representation"]=extras["trial_registry"].get("historical_index_representation","FULL_INDEX")
        raw=canonical(manifest).decode("utf-8");sha=sha_text(raw)
        ans=client.rpc("archive_econ_research_v1745",{"p_report_id":report_id,"p_manifest":raw,"p_sha256":sha,"p_blocks":blocks}).execute().data
        if not isinstance(ans,dict) or ans.get("status") not in ("ARCHIVED","ALREADY_ARCHIVED") or ans.get("report_id")!=report_id or ans.get("manifest_sha256")!=sha:
            archive_status="ARCHIVE_UNCONFIRMED"
        else:archive_status=ans["status"]
    except Exception as exc:
        archive_status="NOT_ENABLED" if getattr(exc,"code",None) in ("PGRST202","42883") else "ARCHIVE_BLOCKED"
    # Projection is independent of full-archive budget; never suppress failures.
    if dashboard:
        dashboard_status="PROJECTION_UNAVAILABLE"
        if projection is not None:
            try:
                from econometrics_research_dashboard_v1711 import publish
                dashboard_status=publish(client,projection,archive_status,saved_bytes)
            except Exception as exc:
                dashboard_status="NOT_ENABLED" if getattr(exc,"code",None) in ("PGRST202","42883","42P01") else "DASHBOARD_BLOCKED"
        print("ECON_DASHBOARD_V1711",dashboard_status,"FULL_ARCHIVE",archive_status,"INDEX_SAVED_BYTES",saved_bytes,flush=True)
    return archive_status
