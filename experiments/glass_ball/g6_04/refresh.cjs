'use strict';
// Read-only refresh for exact source text. Caller supplies trusted pins and
// verifies all cached and returned bytes before use with stack/replay.py.
const sha = x => typeof x === 'string' && /^[0-9a-f]{40}$/.test(x);
const repo = 'Peyday007/V5';
const groups = ['canon', 'g2deps', 'g3deps', 'g3over'];
const absent = 'server/domain/executionAskTransport.ts';
function plan(pins, production, g3) {
  if (!sha(production) || !sha(g3) || !pins || !pins.input ||
      Object.keys(pins.input).length !== 4) throw Error('Invalid inputs');
  return groups.flatMap((group,i) => {
    const entries = Object.entries(pins.input[group] || {});
    if (entries.length !== [16,3,3,5][i]) throw Error('Incomplete scope');
    return entries.map(([path,expected]) => {
      const isNew = group === 'canon' && path === absent;
      if (!/^server\/(?:[A-Za-z0-9_-]+\/)+[A-Za-z0-9_-]+\.ts$/.test(path) ||
          !(isNew ? expected === null : sha(expected))) throw Error('Invalid pin');
      return {group,path,expected,ref:i<2 ? production : g3};
    });
  });
}
async function refresh(pins, production, g3, hasLocal, fetchFile) {
  const queue=plan(pins,production,g3);
  const rows=[], files=[];
  async function read() {
    for (let row; (row=queue.shift());) {
      const {path,ref,expected}=row;
      const reuse=!!expected && (await hasLocal(row))===true;
      const input={repository_full_name:repo,path,ref};
      if (reuse) Object.assign(input,{start_line:1,end_line:1});
      const res=await fetchFile(input);
      if (expected === null) {
        if (!res || res.error_code !== 'NOT_FOUND' || String(res.error_data?.status)!=='404')
          throw Error('New path not confirmed missing, reconcile in clean checkout');
        rows.push({...row,kind:'missing',contentLength:0});
        continue;
      }
      if (!res || res.sha!==expected || res.git_lfs_pointer ||
          res.display_url!=='https://github.com/'+repo+'/blob/'+ref+'/'+path ||
          typeof res.content!=='string' || res.encoding!=='utf-8')
        throw Error('Source changed or unverifiable: '+path);
      if (!reuse) files.push({...row,data:res.content});
      rows.push({...row,kind:reuse?'pinned':'full',contentLength:res.content.length});
    }
  }
  await Promise.all(Array.from({length:6},read));
  if (rows.length!==27 || rows.filter(r=>r.kind==='missing').length!==1)
    throw Error('Incomplete scope');
  return {rows,files};
}
// Snapshot fast path is confined to the two immutable commits independently
// confirmed in stack/pins.json. It never transfers a missing-file result to
// another revision. Missing bytes are resolved through the normal reader.
async function current(pins, hasLocal, fetchFile, fetchHead) {
  const [production,g3] = await Promise.all(['production','codex/goal-3-real-world-adaptation']
    .map(async commit_sha=>(await fetchHead({repo_full_name:repo,commit_sha})).commit?.sha));
  const rows=plan(pins,production,g3);
  const same = production==='77379d9355595e231388398fec523163174434e6' &&
    g3==='f2d9d86949927b18c68f3424491e921a403650d1' &&
    production===pins.production && g3===pins.g3;
  if (same && (await Promise.all(rows.map(async row=>row.expected===null ||
      (await hasLocal(row))===true))).every(Boolean)) {
    return {production,g3,mode:'PINNED_CONTENT_PENDING_LOCAL_VERIFICATION',files:[],rows};
  }
  return {production,g3,mode:'REFRESH_PENDING_LOCAL_VERIFICATION',
    ...await refresh(pins,production,g3,hasLocal,fetchFile)};
}
module.exports={plan,refresh,current};
