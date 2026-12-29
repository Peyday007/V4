"""Durable *synthetic-only* referral rehearsal over the existing pure reducer.

One dedicated, explicitly initialized SQLite file per exact blueprint. No
provider transport, real identities, actual action grants, or real settlement.
Journal replay is bounded; switching, deleting, or corrupting the file is not
a recovery protocol. Checksums detect inconsistent local state, not a malicious
writer with access to both history and metadata. No commercial authority.
"""
import json
from copy import deepcopy
import os
from pathlib import Path
import sqlite3

from execution_dry_run import _rehearse, prepare_dry_run
from execution_evidence import _exact_fields
from execution_intelligence import NOT_AUTHORIZED, _fingerprint

LIMIT = 512
PROTOCOL = "goal5_local_fixture_state_v1"


def rehearse_persisted(path, ledger_bytes, candidate, case, *, expected_ledger_sha256,
                       as_of, scenario, initialize=False):
    """Atomically serialize fixture claims and derive unresolved ambiguity.

    Recompute exact blueprint before entering the SQLite write lock, then
    derive all prior and new outcomes with the same pure reducer. A failed
    batch has no committed changes. Known no-effect remains the only retryable
    outcome; ambiguous legacy attempts remain held without a resolution API.
    An explicit empty scenario reads the state; it performs no fixture attempt.
    """
    p = prepare_dry_run(ledger_bytes, candidate, case, expected_ledger_sha256=expected_ledger_sha256,
                        as_of=as_of)
    return _persist_fixture(path,p,scenario,initialize=initialize,state_protocol=PROTOCOL,
        scenario_protocol="goal5_referral_fixture_v1",result_protocol="goal5_persisted_fixture_trace_v1",
        reducer=_rehearse)


def _persist_fixture(path,p,scenario,*,initialize,state_protocol,scenario_protocol,result_protocol,reducer):
    """Private shared transactional synthetic journal, never an actual action store."""
    _exact_fields(scenario, ("protocol", "blueprint_fingerprint", "events"))
    if (scenario["protocol"] != scenario_protocol
            or scenario["blueprint_fingerprint"] != p["blueprint_fingerprint"]
            or not isinstance(scenario["events"], list) or len(scenario["events"]) > LIMIT):
        raise ValueError("exact bounded synthetic scenario required")
    path = Path(path)
    if path.is_symlink():
        raise ValueError("dedicated fixture journal cannot be a symlink")
    initial_result = None
    if initialize:
        # The first batch has no retained history. Reject invalid nested
        # events before claiming the new path, so the same exact journal can
        # be initialized after correcting the input. Snapshot the input used
        # for both pure validation and persistence; do not replay it twice.
        scenario = deepcopy(scenario)
        initial_result = reducer(p, scenario, max_events=2*LIMIT)
        # Never reset existing history, even when invalid or from another case.
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    elif not path.is_file():
        raise FileNotFoundError("existing fixture journal required; no silent initialization")
    # mode=rw prevents SQLite silently recreating a lost state file.
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=30,
                           isolation_level=None)
    try:
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")
        objects = set(conn.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))
        if initialize:
            if objects:
                raise ValueError("new dedicated fixture journal required")
            conn.execute("""CREATE TABLE fixture_meta (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                protocol TEXT NOT NULL, blueprint TEXT NOT NULL,
                event_count INTEGER NOT NULL, history_digest TEXT NOT NULL)""")
            conn.execute("""CREATE TABLE fixture_events (
                seq INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL,
                payload TEXT NOT NULL)""")
            conn.execute("INSERT INTO fixture_meta VALUES (1,?,?,0,?)",
                         (state_protocol,p["blueprint_fingerprint"],_fingerprint([])))
        history = _load_fixture_history(conn,p,state_protocol)
        # Replay all retained unique events and this batch while the write lock
        # prevents a competing claim from observing stale history.
        if initialize:
            if history:
                raise ValueError("new fixture journal must have empty history")
            result = initial_result
        else:
            result = reducer(p,{**scenario,"events":history + scenario["events"]},max_events=2*LIMIT)
        old_count = len(history)
        trace = result["trace"]
        seen = {e["event_id"] for e in history}
        unique_trace = list(trace[:old_count])
        for event,row in zip(scenario["events"],trace[old_count:]):
            if event["event_id"] in seen:
                continue
            seen.add(event["event_id"])
            history.append(event)
            unique_trace.append(row)
        if len(history) > LIMIT:
            raise ValueError("fixture history capacity reached; no truncation or reset")
        for i,event in enumerate(history[old_count:],old_count+1):
            conn.execute("INSERT INTO fixture_events VALUES (?,?,?)",(i,event["event_id"],_canonical(event)))
        digest = _fingerprint(history)
        conn.execute("UPDATE fixture_meta SET event_count=?,history_digest=? WHERE singleton=1",
                     (len(history),digest))
        incoming_trace = trace[old_count:]
        receipt = {**result,"protocol": result_protocol,
            "scenario_fingerprint":_fingerprint(scenario), "trace":incoming_trace,
            "new_fixture_attempts":sum(r["fixture_attempted"] for r in incoming_trace),
            "recorded_event_count":len(history),"new_recorded_events":len(history)-old_count,
            "history_fingerprint":digest,
            # For generic synthetic reconciliation, derive the still-pending
            # effects from the exact replay, not historical ambiguity rows.
            # Legacy rehearsal has no recovery event and keeps all holds.
            "pending_ambiguous_request_ids":result.get("pending_ambiguous_request_ids",
                [r["request_id"] for r in unique_trace if r["status"]=="FIXTURE_AMBIGUOUS"]),
            "historical_review_event_ids":[r["event_id"] for r in unique_trace if r["human_review_required"]],
            "actual_status":p["actual_status"],"execution_authorized":False,"authority":NOT_AUTHORIZED}
        conn.commit()
        return receipt
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def _load_fixture_history(conn,p,state_protocol):
    """Validate the exact shared journal inside an existing transaction."""
    objects = set(conn.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))
    if objects != {("table","fixture_meta"), ("table","fixture_events")}:
        raise ValueError("not a dedicated initialized fixture journal")
    meta = conn.execute("SELECT singleton,protocol,blueprint,event_count,history_digest FROM fixture_meta").fetchall()
    if (len(meta) != 1 or meta[0][:3] != (1,state_protocol,p["blueprint_fingerprint"])
            or type(meta[0][3]) is not int or not 0 <= meta[0][3] <= LIMIT):
        raise ValueError("fixture journal protocol or exact blueprint mismatch")
    rows = conn.execute("SELECT seq,event_id,payload FROM fixture_events ORDER BY seq LIMIT ?",(LIMIT+1,)).fetchall()
    if len(rows) != meta[0][3]:
        raise ValueError("fixture history count mismatch")
    history = []
    for i,(seq,eid,raw) in enumerate(rows,1):
        event = json.loads(raw)
        if (seq != i or not isinstance(event,dict) or event.get("event_id") != eid
                or _canonical(event) != raw):
            raise ValueError("invalid fixture history row")
        history.append(event)
    if _fingerprint(history) != meta[0][4]:
        raise ValueError("fixture history digest mismatch")
    return history


def _read_fixture_scenario(path,p,*,state_protocol,scenario_protocol):
    """Read one consistent exact synthetic history snapshot; never create or write."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError("dedicated fixture journal cannot be a symlink")
    if not path.is_file():
        raise FileNotFoundError("existing fixture journal required; no silent initialization")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30,
                           isolation_level=None)
    try:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        history = _load_fixture_history(conn,p,state_protocol)
        return dict(protocol=scenario_protocol,blueprint_fingerprint=p["blueprint_fingerprint"],events=history)
    finally:
        if conn.in_transaction:
            conn.rollback()
        conn.close()


def _canonical(event):
    return json.dumps(event,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
