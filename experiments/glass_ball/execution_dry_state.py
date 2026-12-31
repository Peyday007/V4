"""Durable *synthetic-only* referral rehearsal over the existing pure reducer.

One dedicated, explicitly initialized SQLite file per exact blueprint. No
provider transport, real identities, actual action grants, or real settlement.
Journal replay is bounded; switching, deleting, or corrupting the file is not
a recovery protocol. Initialization requires a local filesystem supporting
atomic no-clobber hard links and directory sync. An abandoned private staging
file after a process crash is not an authoritative journal. Checksums detect
inconsistent local state, not a malicious writer with access to both history
and metadata. No commercial authority.
"""
import json
from copy import deepcopy
import os
from pathlib import Path
import sqlite3
import tempfile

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


def _validate_fixture_scenario(p,scenario,scenario_protocol):
    _exact_fields(scenario, ("protocol", "blueprint_fingerprint", "events"))
    if (scenario["protocol"] != scenario_protocol
            or scenario["blueprint_fingerprint"] != p["blueprint_fingerprint"]
            or not isinstance(scenario["events"], list) or len(scenario["events"]) > LIMIT):
        raise ValueError("exact bounded synthetic scenario required")


def _persist_fixture(path,p,scenario,*,initialize,state_protocol,scenario_protocol,result_protocol,reducer,expected_history_fingerprint=None):
    """Private shared transactional synthetic journal, never an actual action store."""
    _validate_fixture_scenario(p,scenario,scenario_protocol)
    if expected_history_fingerprint is not None and (initialize or not scenario["events"]
            or not isinstance(expected_history_fingerprint,str) or len(expected_history_fingerprint)!=64
            or any(c not in "0123456789abcdef" for c in expected_history_fingerprint)):
        raise ValueError("exact history pin requires a nonempty existing fixture append")
    path = Path(path)
    if path.is_symlink():
        raise ValueError("dedicated fixture journal cannot be a symlink")
    if not initialize:
        if not path.is_file():
            raise FileNotFoundError("existing fixture journal required; no silent initialization")
        return _write_fixture(path,p,scenario,initialize=False,state_protocol=state_protocol,
            result_protocol=result_protocol,reducer=reducer,initial_result=None,expected_history_fingerprint=expected_history_fingerprint)

    # Validate before creating any file; snapshot exact input just once.
    scenario=deepcopy(scenario)
    initial_result=reducer(p,scenario,max_events=2*LIMIT)
    if path.exists():
        raise FileExistsError("existing fixture journal cannot be initialized again")
    # Build a complete standalone SQLite journal privately in the same
    # directory. Opening the final path before commit can strand an empty
    # file on I/O failure/crash, and makes concurrent reads observe partial
    # initialization. A hard-link publishes only a fully committed, closed DB
    # and atomically refuses every preexisting destination (including races).
    # Never replace/unlink the authoritative destination; after publication
    # an uncertain directory-sync result must be reconciled by reading it.
    dirfd=os.open(path.parent,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
    staged=None
    published=False
    primary=None
    try:
        fd,name=tempfile.mkstemp(prefix=".goal5-fixture-init-",dir=path.parent)
        staged=Path(name)
        os.close(fd)
        receipt=_write_fixture(staged,p,scenario,initialize=True,state_protocol=state_protocol,
            result_protocol=result_protocol,reducer=reducer,initial_result=initial_result)
        os.link(staged,path)
        published=True
        try:
            os.fsync(dirfd)
        except OSError as exc:
            raise OSError("fixture journal publication may have occurred; inspect exact final journal, never reset") from exc
        return receipt
    except BaseException as exc:
        primary=exc
        raise
    finally:
        # Cleanup must not turn a successful publication into an unexplained
        # retry signal, or mask the original initialization/sync failure.
        cleanup_errors=[]
        try:
            if staged is not None:staged.unlink(missing_ok=True)
        except OSError as exc:
            cleanup_errors.append(exc)
        try:
            os.close(dirfd)
        except OSError as exc:
            cleanup_errors.append(exc)
        if cleanup_errors:
            detail="fixture journal published; inspect exact final journal, never reset" if published else "private fixture staging cleanup failed"
            if primary is None:
                raise OSError(detail) from cleanup_errors[0]
            if hasattr(primary,"add_note"):
                primary.add_note(detail)


def _write_fixture(path,p,scenario,*,initialize,state_protocol,result_protocol,reducer,initial_result,expected_history_fingerprint=None):
    # Explicit empty replay is a consistent snapshot, not a writer. Preserve
    # the exact empty batch while reading, and never create/reset missing state.
    read_only=not initialize and not scenario["events"]
    if read_only:
        scenario={**scenario,"events":[]}
    mode="ro" if read_only else "rw"
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode="+mode, uri=True, timeout=30,
                           isolation_level=None)
    try:
        if read_only:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
        else:
            if initialize and conn.execute("PRAGMA journal_mode=DELETE").fetchone()!=("delete",):
                raise ValueError("standalone fixture journal initialization requires DELETE journal mode")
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
        # The optional compare-and-swap is inside the existing write lock,
        # after exact journal validation and before any transition is derived.
        if expected_history_fingerprint is not None and _fingerprint(history)!=expected_history_fingerprint:
            raise ValueError("stale fixture history; inspect and explicitly reprepare current work")
        # A nonempty writer holds the write lock, so the pure transition
        # always derives from the exact retained snapshot at commit.
        if initialize and history:
            raise ValueError("new fixture journal must have empty history")
        old_count=len(history)
        history,receipt=_derive_fixture_transition(p,history,scenario,result_protocol=result_protocol,
            reducer=reducer,initial_result=initial_result if initialize else None)
        for i,event in enumerate(history[old_count:],old_count+1):
            conn.execute("INSERT INTO fixture_events VALUES (?,?,?)",(i,event["event_id"],_canonical(event)))
        if not read_only:
            conn.execute("UPDATE fixture_meta SET event_count=?,history_digest=? WHERE singleton=1",
                         (len(history),receipt["history_fingerprint"]))
        conn.commit()
        return receipt
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()



def _derive_fixture_transition(p,history,scenario,*,result_protocol,reducer,initial_result=None):
    """Pure shared exact transition used for committed and read-only replay.

    Return a separate candidate history and the same receipt the committing
    journal writer would produce. This function never claims the transition
    was written; only the caller can compare a retained authenticated prefix.
    """
    if initial_result is not None and history:
        raise ValueError("prevalidated initialization requires empty history")
    result=initial_result if initial_result is not None else reducer(
        p,{**scenario,"events":history+scenario["events"]},max_events=2*LIMIT)
    history=list(history)
    old_count=len(history)
    trace=result["trace"]
    seen={e["event_id"] for e in history}
    unique_trace=list(trace[:old_count])
    for event,row in zip(scenario["events"],trace[old_count:]):
        if event["event_id"] in seen:
            continue
        seen.add(event["event_id"])
        history.append(event)
        unique_trace.append(row)
    if len(history)>LIMIT:
        raise ValueError("fixture history capacity reached; no truncation or reset")
    incoming_trace=trace[old_count:]
    receipt={**result,"protocol":result_protocol,"scenario_fingerprint":_fingerprint(scenario),
        "trace":incoming_trace,"new_fixture_attempts":sum(r["fixture_attempted"] for r in incoming_trace),
        "recorded_event_count":len(history),"new_recorded_events":len(history)-old_count,
        "history_fingerprint":_fingerprint(history),
        "pending_ambiguous_request_ids":result.get("pending_ambiguous_request_ids",
            [r["request_id"] for r in unique_trace if r["status"]=="FIXTURE_AMBIGUOUS"]),
        "historical_review_event_ids":[r["event_id"] for r in unique_trace if r["human_review_required"]],
        "actual_status":p["actual_status"],"execution_authorized":False,"authority":NOT_AUTHORIZED}
    return history,receipt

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
