// Independent conditional legacy CRO wealth replay on supplied shocks.
// NumPy generates z and weighted aggregate jump components. This is NOT RNG parity.
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const near=(a,b)=>finite(a)&&finite(b)&&Math.abs(a-b)<=Math.max(1e-10,1e-9*Math.max(Math.abs(a),Math.abs(b)));
function must(ok){if(!ok)throw Error('INVALID_JUMP_WITNESS');}
export function replayLegacyJump(d,n){
 must(Number.isInteger(n)&&n>0&&n<=20000&&finite(d?.drift)&&finite(d?.sigma)&&d.sigma>0&&Array.isArray(d.steps)&&d.steps.length===13);
 const w=Array(n).fill(1);
 for(const s of d.steps){
  must(Array.isArray(s.z)&&Array.isArray(s.jump)&&s.z.length===n&&s.jump.length===n);
  for(let i=0;i<n;i++){must(finite(s.z[i])&&finite(s.jump[i]));const r=Math.min(3,Math.max(-.95,d.drift+d.sigma*s.z[i]+s.jump[i]));w[i]*=1+r;must(finite(w[i])&&w[i]>0);}
 }
 return w.map(x=>x-1);
}
export function legacyMetrics(t){
 must(Array.isArray(t)&&t.length>0&&t.every(x=>finite(x)&&x>=-1));
 const a=[...t].sort((x,y)=>x-y),i=(a.length-1)*.05,k=Math.floor(i),q=a[k]+(i-k)*(a[Math.min(k+1,a.length-1)]-a[k]);
 const tail=a.filter(x=>x<=q);
 return {var:q,es:tail.reduce((x,y)=>x+y,0)/tail.length,crash:100*a.filter(x=>x<=-.10).length/a.length};
}
export function checkLegacyFull(d,terminal,expected){
 must(Array.isArray(terminal)&&terminal.length===20000);
 const t=replayLegacyJump(d,20000),m=legacyMetrics(t);
 return t.every((x,i)=>near(x,terminal[i]))&&['var','es','crash'].every(k=>near(m[k],expected?.[k]));
}
export function checkLegacyWitness(d,terminal){
 must(Array.isArray(terminal)&&terminal.length===8);
 return replayLegacyJump(d,8).every((x,i)=>near(x,terminal[i]));
}
