"""Portable, append-only exact-wave archive for offline research retention.

A serialized archive is an immutable snapshot: content addressed records,
complete sequence (including repetitions), and exact manifest fingerprint.
V2 optionally retains original research rounds using exact prior-wave prefix
references, never replacing a round or reviewed wave with an asserted result.
Only caller-supplied originals are stored. This is not source authenticity,
semantic review, qualification or action authority.
"""
from copy import deepcopy
import os
import stat
from execution_intelligence import _fingerprint, _exact_json
from execution_workbench import _fields

MAX_RETAINED_WAVES=512
MAX_RETAINED_ROUNDS=512
MAX_RECOVERED_ROUNDS=16
MAX_ARCHIVE_FILE_BYTES=64*1024*1024
PROTOCOL="goal5_exact_wave_archive_v1"
ROUND_PROTOCOL="goal5_exact_wave_round_archive_v2"
WAVE_FIELDS=("request","directives","collection","notes","expected_fingerprint","recheck_by")


def _bounded(waves):
    if not isinstance(waves,list) or len(waves)>MAX_RETAINED_WAVES:
        raise ValueError("bounded exact wave history required; preserve full history when capacity reached")
    return waves


def _bounded_rounds(rounds):
    if not isinstance(rounds,list) or len(rounds)>MAX_RETAINED_ROUNDS:
        raise ValueError("bounded exact round history required; preserve full history when capacity reached")
    return rounds


def _round_id(value):
    return isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value)


def _checked_round(waves,round_):
    # Local import avoids the existing archive/retention/continuation cycle.
    from execution_workbench_continuation import _checked_origin
    if not isinstance(round_,dict) or not isinstance(round_.get("prior_waves"),list):
        raise ValueError("exact original round required")
    _checked_origin(round_["active_request"],waves,round_)
    return round_["round_fingerprint"]


def pack(waves,*,rounds=None):
    """Store one copy of each exact record; retain every position and optional round."""
    records={};order=[]
    for w in _bounded(waves):
        _fields(w,WAVE_FIELDS)
        key=_fingerprint(w)
        records.setdefault(key,deepcopy(w))
        order.append(key)
    body={"protocol":PROTOCOL,"order":order,"records":records}
    if rounds is not None:
        ids=[];round_records={}
        for r in _bounded_rounds(rounds):
            key=_checked_round(waves,r)
            item={"prior_wave_count":len(r["prior_waves"]),
                  "body":{k:deepcopy(v) for k,v in r.items() if k!="prior_waves"}}
            if round_records.setdefault(key,item)!=item:
                raise ValueError("conflicting exact round identity")
            ids.append(key)
        body.update(protocol=ROUND_PROTOCOL,round_order=ids,round_records=round_records)
    return dict(body,archive_fingerprint=_fingerprint(body))


def _decode(archive):
    if not isinstance(archive,dict):raise ValueError("exact wave archive required")
    extended=archive.get("protocol")==ROUND_PROTOCOL
    _fields(archive,("protocol","order","records","archive_fingerprint")+
            (("round_order","round_records") if extended else ()))
    body={k:v for k,v in archive.items() if k!="archive_fingerprint"}
    order=_bounded(archive["order"]);records=archive["records"]
    if (archive["protocol"] not in (PROTOCOL,ROUND_PROTOCOL) or not isinstance(records,dict)
        or any(not isinstance(k,str) for k in order)
        or set(order)!=set(records)
        or archive["archive_fingerprint"]!=_fingerprint(body)):
        raise ValueError("invalid exact wave archive manifest")
    for key,record in records.items():
        _fields(record,WAVE_FIELDS)
        if _fingerprint(record)!=key:
            raise ValueError("changed exact wave archive record")
    waves=[records[k] for k in order]
    if not extended:return waves,None
    ids=_bounded_rounds(archive["round_order"]);retained=archive["round_records"]
    if (not isinstance(retained,dict) or any(not _round_id(k) for k in ids)
            or set(ids)!=set(retained)):
        raise ValueError("invalid exact round archive manifest")
    rounds={}
    for key,record in retained.items():
        _fields(record,("prior_wave_count","body"))
        n=record["prior_wave_count"];r=record["body"]
        if (type(n) is not int or not 0<=n<=len(waves) or not isinstance(r,dict)
                or "prior_waves" in r or r.get("round_fingerprint")!=key
                or r.get("protocol")!="goal5_bounded_research_round_v1"
                or r.get("execution_authorized") is not False):
            raise ValueError("invalid exact original round archive record")
        original=dict(r,prior_waves=waves[:n])
        if _fingerprint({k:v for k,v in original.items() if k!="round_fingerprint"})!=key:
            raise ValueError("changed exact round archive record or prior-wave prefix")
        rounds[key]=original
    return waves,[rounds[k] for k in ids]


def unpack(archive):
    return _decode(archive)[0]


def normalize(waves):
    """Lists remain compatible; explicit manifests replay the complete list."""
    return unpack(waves) if isinstance(waves,dict) else _bounded(waves)


def append(archive,new_waves,*,expected_fingerprint,rounds=None):
    """New append-only snapshot with exact parent; preserve even unselected rounds."""
    old,originals=_decode(archive)
    if expected_fingerprint!=archive["archive_fingerprint"]:
        raise ValueError("archive parent fingerprint changed")
    new_rounds=None if originals is None and rounds is None else [
        *(originals or []),*(_bounded_rounds(rounds) if rounds is not None else [])]
    return pack([*old,*_bounded(new_waves)],rounds=new_rounds)


def complete_and_archive(archive,round_,notes,*,expected_fingerprint,recheck_by=None):
    """Complete explicit review and retain the exact original in one snapshot.

    Requires the complete current archive, not a historical prefix. An exact
    pinned local v2 file descriptor is also accepted, read-only. No file writes,
    inferred review, or authority; caller persists returned snapshot.
    """
    from execution_workbench_round import complete
    if not _round_id(expected_fingerprint):
        raise ValueError("exact archive parent fingerprint required")
    archive=_resolve_archive_input(archive)
    old,originals=_decode(archive)
    if expected_fingerprint!=archive["archive_fingerprint"]:
        raise ValueError("archive parent fingerprint changed")
    if not isinstance(round_,dict) or round_.get("prior_waves")!=old:
        raise ValueError("round must use exact current archive history")
    _bounded([*old,None])
    _bounded_rounds([*(originals or []),round_])
    result=complete(round_,notes,recheck_by=recheck_by)
    updated=pack(result["waves"],rounds=[*(originals or []),round_])
    return {"archive":updated,"completion":deepcopy(result),"execution_authorized":False}


def _validate_round_selectors(round_fingerprints,expected_fingerprint):
    if (not _round_id(expected_fingerprint) or not isinstance(round_fingerprints,list)
            or not 1<=len(round_fingerprints)<=MAX_RECOVERED_ROUNDS
            or any(not _round_id(k) for k in round_fingerprints)
            or len(set(round_fingerprints))!=len(round_fingerprints)):
        raise ValueError("explicit distinct original round selectors and archive fingerprint required")


def load_archive_file(path,*,expected_sha256):
    """Read one explicit pinned regular local archive; never initialize or mutate it.

    The raw bytes pin is independent from the exact archive manifest pin and
    the original-wave/round validations. Bounded read, no symlink or FIFO,
    no network, no implicit discovery of files or real action authority.
    """
    if (not isinstance(path,str) or not 0<len(path)<=4096 or chr(0) in path
            or not _round_id(expected_sha256)):
        raise ValueError("explicit local archive path and exact SHA-256 required")
    if not hasattr(os,"O_NOFOLLOW"):
        raise ValueError("safe local archive open is unavailable")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_ARCHIVE_FILE_BYTES:
            raise ValueError("bounded regular archive file required")
        with os.fdopen(fd,"rb",closefd=False) as stream:
            raw=stream.read(info.st_size+1)
        if not 0<len(raw)<=MAX_ARCHIVE_FILE_BYTES or len(raw)!=info.st_size:
            raise ValueError("changed or unbounded local archive file")
    finally:
        os.close(fd)
    value=_exact_json(raw,expected_sha256)
    if value.get("protocol")!=ROUND_PROTOCOL:
        raise ValueError("exact original-round archive file required")
    return value


def _resolve_archive_input(archive):
    """Resolve only the exact explicit local file descriptor, or original object."""
    if isinstance(archive,dict) and "archive_path" in archive:
        _fields(archive,("archive_path","archive_sha256"))
        return load_archive_file(archive["archive_path"],expected_sha256=archive["archive_sha256"])
    return archive


def _select_archive_context(archive,round_fingerprints,*,expected_fingerprint):
    """Internal exact decoded archive and selected identities; consumer checks scope/history."""
    _validate_round_selectors(round_fingerprints,expected_fingerprint)
    waves,rounds=_decode(archive)
    if expected_fingerprint!=archive["archive_fingerprint"]:
        raise ValueError("archive parent fingerprint changed")
    if rounds is None:
        raise ValueError("exact original-round archive required")
    by_id={r["round_fingerprint"]:r for r in rounds}
    if not set(round_fingerprints)<=set(by_id):
        raise ValueError("missing exact original round")
    return waves,[by_id[k] for k in round_fingerprints],rounds


def _select_rounds(archive,round_fingerprints,*,expected_fingerprint):
    waves,selected,_=_select_archive_context(archive,round_fingerprints,expected_fingerprint=expected_fingerprint)
    return waves,selected


def recover_rounds(archive,round_fingerprints,*,expected_fingerprint):
    """Reload explicitly selected complete originals; never treat references as evidence."""
    waves,selected=_select_rounds(archive,round_fingerprints,expected_fingerprint=expected_fingerprint)
    for r in selected:_checked_round(waves,r)
    return deepcopy(selected)
