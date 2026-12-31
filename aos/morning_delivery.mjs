const endpoint = 'https://yrccanqxzrcoknzabifz.supabase.co/functions/v1/muse-brief';

export function museSender(token, audit) {
  return async (op, row = null) => {
    if (!['publish', 'check', 'repair'].includes(op)) throw Error('INVALID_OPERATION');
    const attempt = crypto.randomUUID();
    let id, outcome = 'UNCONFIRMED';
    try {
      if (op === 'check' ? row !== null : !row ||
          Object.keys(row).sort().join() !== (row.version === 'AOS_MACRO_BRIEF_V2' ? 'at,count,date,headline,items,limited,version' : 'at,count,date,headline,limited,version')) throw Error('INVALID_SUMMARY');
      const response = await fetch(endpoint + '/' + op, {
        method: 'POST', redirect: 'error', signal: AbortSignal.timeout(15000),
        headers: { 'Content-Type': 'application/json', 'x-muse-token': token },
        body: JSON.stringify(row),
      });
      const receipt = await response.json();
      if (!/^[a-f0-9-]{36}$/.test(receipt.id)) throw Error('INVALID_RECEIPT');
      id = receipt.id;
      if (!response.ok || !['PRESENT', 'MISSING', 'STORED'].includes(receipt.outcome)) throw Error('DELIVERY_FAILED');
      outcome = receipt.outcome;
      return outcome;
    } finally {
      await audit({ attempt, id, op, outcome, at: new Date().toISOString() });
    }
  };
}

export async function checkWindow(send, loadSaved, now = Date.now()) {
  const local = new Date(now + 28800000).toISOString();
  if (local.slice(11, 16) < '09:15') throw Error('TOO_EARLY');
  const status = await send('check');
  if (status === 'PRESENT') return status;
  if (status !== 'MISSING') throw Error('MUSE_CHECK_FAILED');
  const row = await loadSaved(local.slice(0, 10));
  if (!row || row.date !== local.slice(0, 10)) throw Error('MUSE_MISSING');
  const result = await send('repair', row);
  if (!['PRESENT', 'STORED'].includes(result)) throw Error('MUSE_REPAIR_FAILED');
  return result;
}
