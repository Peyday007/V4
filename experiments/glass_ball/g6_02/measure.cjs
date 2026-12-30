'use strict';
// Local read-only replay. Receipts contain aggregate counts, public IDs and timestamps.
const {select, replay} = require('./handoff_delta.cjs');
function measure(first, second, minutes, pins) {
  const selected = select(first,second,pins);
  const before = new Map(first.comments.map(row => [row.id, row]));
  const changes = second.comments.filter(row => !before.has(row.id) ||
    JSON.stringify(row) !== JSON.stringify(before.get(row.id)));
  const kept = new Set(selected.rows.map(row => row.id));
  const tail = new Set([...second.comments].sort((a,b) => Date.parse(a.created_at) - Date.parse(b.created_at) || a.id-b.id).slice(-8).map(r=>r.id));
  const sizes = rows => rows.reduce((n,r)=>n+r.body.length,0);
  const day = replay(first,Date.parse('2026-12-29T00:00:00Z'),Date.parse('2026-12-30T00:00:00Z'),minutes);
  return {
    issue:first.issue.url, priorIssueUpdated:first.issue.updated_at, nextIssueUpdated:second.issue.updated_at,
    firstRows:first.comments.length, secondRows:second.comments.length,
    pins, selectedRows:selected.rows.length, fullRead:selected.fullRead,
    added:selected.added, edited:selected.edited, disappeared:selected.missing,
    changedCount:changes.length,
    htmlOnly:changes.filter(row=>{
      const prior = before.get(row.id);
      if (!prior || prior.body_html === row.body_html) return false;
      const {body_html:oldHtml,...previousFields} = prior;
      const {body_html:newHtml,...nextFields} = row;
      return JSON.stringify(previousFields)===JSON.stringify(nextFields);
    }).map(row=>row.id),
    changedMisses:changes.filter(r=>!kept.has(r.id)).map(r=>r.id),
    tailOnlyChangedMisses:changes.filter(r=>!tail.has(r.id)).map(r=>r.id),
    tailOnlyPinMisses:pins.filter(id=>!tail.has(id)),
    fullCommentCodeUnits:sizes(second.comments), selectedCommentCodeUnits:sizes(selected.rows),
    priorDayWindowReplay:{...day,tailMisses:day.tailMisses.length}
  };
}
module.exports = measure;
if (require.main===module) {
  const [first,second,minutes,...pins] = process.argv.slice(2);
  if (!first || !second || !minutes || !pins.length)
    throw Error('Usage: node measure.cjs FIRST.json SECOND.json WINDOW_MINUTES PIN_ID [PIN_ID ...]');
  const read = path => JSON.parse(require('node:fs').readFileSync(path,'utf8'));
  console.log(JSON.stringify(measure(read(first),read(second),Number(minutes),pins.map(Number)),null,2));
}
