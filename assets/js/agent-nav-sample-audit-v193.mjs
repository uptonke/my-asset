// Browser receipt validation: date/order, counts and actual-panel sample identity.
// A missing or invalid additive audit never promotes a fact or changes legacy selection.
const VERSION='CRO_NAV_SAMPLE_AUDIT_V193',OK='RECORDED_AUTOMATED_RECONCILED',WEEK=604800000;
const reasons=new Set([OK,'NAV_MISSING','NAV_DUPLICATE','ANCHOR_CAPTURE_MISSING_OR_UNSUPPORTED',
 'ANCHOR_NOT_AUTOMATED','ANCHOR_NEGATIVE_CASH','ANCHOR_LEDGER_OR_MARK_RECONCILIATION_FAILED','ANCHOR_UNVERIFIED']);
export function validateNavSampleAudit(a,h,selection){
 if(!a||a.version!==VERSION||a.nav_date!==h?.nav_date||!Array.isArray(a.anchors)||a.anchors.length!==53)return false;
 const n=h.verified_weeks,t=Date.parse(a.nav_date);
 if(!Number.isInteger(n)||n<1||n>52||!Number.isFinite(t)||new Date(t).getUTCDay()!==6||
  new Date(t).toISOString().slice(0,10)!==a.nav_date||a.verified_weeks!==n||a.risk_weeks!==n)return false;
 if(!a.anchors.every((r,i)=>Array.isArray(r)&&r.length===2&&r[0]===new Date(t-i*WEEK).toISOString().slice(0,10)&&reasons.has(r[1])))return false;
 const codes=a.anchors.map(r=>r[1]),first=codes.findIndex(c=>c!==OK);
 if((first===-1?53:first)!==n+1)return false;
 const pair=first===-1?null:a.anchors[first],b=h.nav_break;
 if(JSON.stringify(a.first_break)!==JSON.stringify(pair)||!b||b.date!==(pair?.[0]??null)||
   b.reason!==(pair?(['NAV_MISSING','NAV_DUPLICATE'].includes(pair[1])?'ANCHOR_NAV_MISSING_OR_DUPLICATE':pair[1]):'WINDOW_LIMIT'))return false;
 if(a.remaining_26!==Math.max(0,26-n)||a.remaining_52!==52-n||
    a.certified_anchors!==codes.filter(c=>c===OK).length||
    a.missing_anchors!==codes.filter(c=>c==='NAV_MISSING').length||
    a.duplicate_anchors!==codes.filter(c=>c==='NAV_DUPLICATE').length||
    a.recorded_uncertified_anchors!==codes.filter(c=>![OK,'NAV_MISSING','NAV_DUPLICATE'].includes(c)).length||
    a.unused_certified_endpoint_pairs!==codes.filter((c,i)=>i>n&&c===OK&&codes[i-1]===OK).length)return false;
 if(![null,n].includes(a.psr_weeks)||![null,n].includes(a.alpha_weeks))return false;
 const rows=selection?.statistical_governance?.rows;
 if(!Array.isArray(rows))return false;
 const expected={RET_DIETZ:n,RET_MWR:n,EFF_SHARPE:n,EFF_SORTINO:n,EFF_VOL:n,EFF_PSR:a.psr_weeks,SPY_ADJ_ALPHA:a.alpha_weeks,TW50_ADJ_ALPHA:a.alpha_weeks};
 return rows.every(r=>!Object.hasOwn(expected,r.id)||(expected[r.id]!==null&&r.sample_count===expected[r.id]));
}
