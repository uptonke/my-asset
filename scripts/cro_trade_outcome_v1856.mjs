// Same archived market panel for both hypothetical sleeves. Not actual trade P&L.
import {marketPanel} from './cro_counterfactual_v1710.mjs';
import {scenarioSpec} from './cro_counterfactual_v174.mjs';
export function tradeWeek({spec,records,anchor_date,end_date}){
 const s=scenarioSpec(spec);
 if(!s||Date.parse(end_date)-Date.parse(anchor_date)!==7*86400000)return {status:'UNAVAILABLE',reason:'INVALID_SPEC_OR_WEEK'};
 return marketPanel(s,records,{anchor_date,end_date});
}
