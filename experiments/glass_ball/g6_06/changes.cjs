'use strict';
const { select } = require('../g6_02/handoff_delta.cjs');
// Explicitly limited to the two shared engineering records. Only GitHub reads.
// Use the returned changes to prioritize inspection. They confer no authority.
function ensure(test, why) { if (!test) throw Error(why); }
function source(issue) {
  const match=/^https:\/\/github\.com\/Peyday007\/(V4|V5)\/issues\/(2|2024)$/.exec(issue.url);
  ensure(match && Number(match[2])===issue.issue_number &&
    (match[1]==='V4'?match[2]==='2':match[2]==='2024'), 'wrong issue');
  return {repository_full_name:'Peyday007/'+match[1],issue_number:issue.issue_number,
    api:'https://api.github.com/repos/Peyday007/'+match[1]+'/issues'};
}
function normalized(row, issue, raw=false) {
  const {api}=source(issue);
  const link=issue.url+'#issuecomment-'+row.id;
  ensure(raw?row.html_url===link && row.url===api+'/comments/'+row.id &&
    row.issue_url===api+'/'+issue.issue_number : row.url===link,'foreign row');
  ensure(Number.isSafeInteger(row.user?.id) && row.user.id>0 && typeof row.user.login==='string',
    'missing author');
  return {id:row.id,url:link,user:{id:row.user.id,login:row.user.login},created_at:row.created_at,
    updated_at:row.updated_at,body:row.body};
}
function normalize(snapshot) {
  return {issue:snapshot.issue,comments:snapshot.comments.map(row=>normalized(row,snapshot.issue))};
}
const same=(a,b,fields)=>fields.every(k=>a[k]===b[k]);
const identity=['url','id','issue_number','created_at','body','title','state','closed_at','state_reason'];
function start(snapshot) {
  const base=normalize(snapshot);
  const {issue,comments}=base;
  const {api}=source(issue);
  ensure(comments.length>0 && comments.length===issue.comments,'no complete baseline');
  const last=comments.reduce((v,c)=>Math.max(v,Date.parse(c.updated_at)),0);
  ensure(last<=Date.parse(issue.updated_at),'invalid watermark');
  const since=new Date(last-2000).toISOString().replace('.000Z','Z');
  return {base,since,url:api+'/'+issue.issue_number+'/comments?since='+encodeURIComponent(since)+'&per_page=100&page=1'};
}
function reconcile(request, before, delta, after, pins) {
  const {base,since}=request;
  ensure(same(base.issue,before,identity) && same(before,after,[...identity,'updated_at','comments']),
    'contract or count changed during read');
  ensure(Array.isArray(delta) && delta.length>0 && delta.length<100,'incomplete or page limit');
  const rows=new Map(base.comments.map(r=>[r.id,r]));
  const required=new Set(base.comments.filter(r=>Date.parse(r.updated_at)>Date.parse(since)).map(r=>r.id));
  let last=0;
  for (const raw of delta) {
    const r=normalized(raw,after,true), old=rows.get(r.id);
    ensure(r.id>last && Date.parse(r.updated_at)>=Date.parse(since),'overlap order');
    ensure(!old || (old.user.id===r.user.id && old.created_at===r.created_at),'identity changed');
    rows.set(r.id,r);
    required.delete(r.id);
    last=r.id;
  }
  ensure(!required.size && rows.size===after.comments,'gap, deletion or count mismatch');
  const next={issue:after,comments:[...rows.values()].sort((a,b)=>a.id-b.id)};
  const selected=select(base,next,pins);
  ensure(!selected.fullRead && !selected.missing.length,'full comparison required');
  return {snapshot:next,selected,sourceRows:delta.length};
}
async function run(previous,pins,read) {
  const {repository_full_name,issue_number}=source(previous.issue);
  const header=()=>read.issue({repository_full_name,issue_number});
  let reason;
  try {
    const req=start(previous);
    const before=await header();
    ensure(same(req.base.issue,before,identity),'changed contract');
    const delta=await read.page({url:req.url});
    const after=await header();
    return {mode:'triage',...reconcile(req,before,delta,after,pins)};
  } catch(error) {reason=error.message;}
  // Never close missing pins or silently treat a full read as an empty delta.
  const before=await header();
  const rows=await read.all({repo_full_name:repository_full_name,issue_number});
  const after=await header();
  ensure(same(previous.issue,after,['url','id','issue_number','created_at']) &&
    same(before,after,[...identity,'updated_at','comments']) &&
    Date.parse(after.updated_at)>=Date.parse(previous.issue.updated_at),'unresolved full snapshot');
  const snapshot=normalize({issue:after,comments:rows});
  const full=select(null,snapshot,pins);
  // The fallback always displays the complete history. Its change lists must
  // never present old work as new. Unknown changes require manual comparison.
  let changes;
  try {
    const {added,edited,missing}=select(normalize(previous),snapshot,pins);
    changes={added,edited,missing};
  } catch {
    changes={added:null,edited:null,missing:null};
  }
  return {mode:'full',reason,snapshot,selected:{...full,...changes},sourceRows:rows.length};
}
module.exports={start,reconcile,run};
