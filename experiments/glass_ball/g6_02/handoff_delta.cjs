'use strict';
// Read-only changed-comment selector. Operates on complete, trusted GitHub snapshots.
// This is a reading aid. Always recheck open blockers, native leases, heads,
// authority and release evidence directly before acting. There is no write path.
function checked({issue, comments}) {
  if (!issue || !Array.isArray(comments) || issue.comments !== comments.length ||
      typeof issue.body !== 'string' || !/^https:\/\/github\.com\/[^/]+\/[^/]+\/issues\/\d+$/.test(issue.url) ||
      !Number.isFinite(Date.parse(issue.updated_at))) {
    throw Error('Incomplete input. Refresh the full issue and all pages.');
  }
  const seen = new Map();
  for (const row of comments) {
    if (!row || !Number.isSafeInteger(row.id) || row.id <= 0 || seen.has(row.id) ||
        typeof row.body !== 'string' || !row.user?.login ||
        row.url !== issue.url + '#issuecomment-' + row.id ||
        !Number.isFinite(Date.parse(row.created_at)) || !Number.isFinite(Date.parse(row.updated_at)) ||
        Date.parse(row.created_at) > Date.parse(row.updated_at) ||
        Date.parse(row.updated_at) > Date.parse(issue.updated_at)) {
      throw Error('Inconsistent comment snapshot. Refresh both sources.');
    }
    seen.set(row.id, row);
  }
  return seen;
}

function select(previous, current, outstandingIds, tail = 8) {
  const currentById = checked(current);
  if (!Array.isArray(outstandingIds) || !Number.isSafeInteger(tail) || tail < 0)
    throw Error('Explicit outstanding IDs and a valid tail size are required.');
  for (const id of outstandingIds) {
    if (!currentById.has(id)) throw Error('Outstanding comment unavailable. Reconcile the full history.');
  }
  const previousById = previous ? checked(previous) : new Map();
  if (previous && (previous.issue.url !== current.issue.url ||
      Date.parse(previous.issue.updated_at) > Date.parse(current.issue.updated_at)))
    throw Error('Different issue or older snapshot.');
  const ordered = [...currentById.values()].sort((a,b) => Date.parse(a.created_at) - Date.parse(b.created_at) || a.id-b.id);
  const keep = new Set(outstandingIds);
  if (tail) for (const row of ordered.slice(-tail)) keep.add(row.id);
  const added = [], edited = [], missing = [];
  for (const row of ordered) {
    const old = previousById.get(row.id);
    if (!old) added.push(row.id);
    else if (old.created_at !== row.created_at || Date.parse(row.updated_at) < Date.parse(old.updated_at))
      throw Error('Conflicting comment history.');
    // Any visible change is material for triage, including same-second edits.
    // A serialization-order change can trigger an extra read, never an omission.
    else if (JSON.stringify(row) !== JSON.stringify(old)) edited.push(row.id);
  }
  for (const id of previousById.keys()) if (!currentById.has(id)) missing.push(id);
  for (const id of [...added, ...edited]) keep.add(id);
  // Reload all surviving rows if any disappeared: absence is never closure.
  const fullRead = !previous || missing.length > 0 || previous.issue.body !== current.issue.body ||
      previous.issue.state !== current.issue.state || previous.issue.title !== current.issue.title;
  return {issue: current.issue, fullRead, missing, added, edited, rows: fullRead ? ordered : ordered.filter(r => keep.has(r.id))};
}

// Counterfactual only. Project each currently visible row's creation and final edit into windows.
// Earlier edits and deleted comments are unavailable. This counts comment rows, not API calls,
// tokens, elapsed time, or work saved. It does not estimate historical bodies or infer ownership.
function replay(snapshot, start, stop, minutes, tail = 8) {
  const rows = [...checked(snapshot).values()].sort((a,b) => Date.parse(a.created_at) - Date.parse(b.created_at) || a.id-b.id);
  const step = minutes * 60000;
  if (!Number.isSafeInteger(tail) || tail < 0 || !Number.isSafeInteger(minutes) || minutes <= 0 || !Number.isFinite(start) ||
      !Number.isFinite(stop) || start >= stop || (stop-start)%step ||
      stop > Date.parse(snapshot.issue.updated_at)) throw Error('Invalid replay interval.');
  let fullRows = 0, createOnly = 0, withFinalEdits = 0;
  const missedIds = [], tailMisses = [];
  let tailRows = 0, changedPlusTail = 0;
  for (let prior=start; prior<stop; prior+=step) {
    const available = rows.filter(r => Date.parse(r.created_at) <= prior + step);
    const recent = new Set(tail ? available.slice(-tail).map(r=>r.id) : []);
    tailRows += recent.size;
    changedPlusTail += recent.size;
    for (const row of available) {
      const created = Date.parse(row.created_at), edited = Date.parse(row.updated_at);
      fullRows++;
      if (created > prior) createOnly++;
      else if (edited > prior && edited <= prior+step) missedIds.push(row.id);
      else continue;
      withFinalEdits++;
      if (!recent.has(row.id)) { tailMisses.push(row.id); changedPlusTail++; }
    }
  }
  return {minutes, windows:(stop-start)/step, fullRows, createOnly, withFinalEdits, missedIds, tail, tailRows, tailMisses, changedPlusTail};
}
module.exports = {select, replay};
