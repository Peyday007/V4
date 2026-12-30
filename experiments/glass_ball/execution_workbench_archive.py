"""Portable, append-only exact-wave archive for offline research retention.

A serialized archive is an immutable snapshot: content addressed records,
complete sequence (including repetitions), and exact manifest fingerprint.
V2 optionally retains original research rounds using exact prior-wave prefix
references, never replacing a round or reviewed wave with an asserted result.
V3 also retains exact auxiliary bounded-window review receipts with their
original round and ordinary reviewed-wave positions.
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
WINDOW_PROTOCOL="goal5_exact_wave_round_window_archive_v3"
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


def _window_receipts(archive):
    if archive["protocol"]!=WINDOW_PROTOCOL:
        return []
    return [archive["window_review_records"][key] for key in archive["window_review_order"]]


def _check_window_records(archive,waves,rounds):
    ids=_bounded(archive["window_review_order"])
    records=archive["window_review_records"]
    if (not ids or any(not _round_id(k) for k in ids) or len(set(ids))!=len(ids)
            or not isinstance(records,dict) or set(ids)!=set(records)):
        raise ValueError("invalid exact window-review archive manifest")
    by_round={r["round_fingerprint"]:r for r in rounds}
    last=-1
    for key in ids:
        receipt=records[key]
        grouped=isinstance(receipt,dict) and receipt.get("protocol")=="goal5_untrusted_window_round_completion_v2"
        base=("protocol","round_fingerprint","progress","selections","notes","unselected_review_ids",
              "independent_review_authenticated","source_context_authenticated","best_proven",
              "execution_authorized","authority","limitation","recheck_by","receipt_fingerprint")
        _fields(receipt,base+(("wave_fingerprints","deadline_partition") if grouped else ("wave_fingerprint",))+
                (("submitted_results",) if isinstance(receipt,dict) and "submitted_results" in receipt else ()))
        if (receipt["protocol"] not in ("goal5_untrusted_window_round_completion_v1",
                                        "goal5_untrusted_window_round_completion_v2")
                or receipt["receipt_fingerprint"]!=key
                or _fingerprint({k:v for k,v in receipt.items() if k!="receipt_fingerprint"})!=key
                or not _round_id(receipt["round_fingerprint"])
                or receipt["round_fingerprint"] not in by_round
                or any(receipt[k] is not False for k in ("execution_authorized","best_proven",
                           "independent_review_authenticated","source_context_authenticated"))):
            raise ValueError("changed or out-of-scope exact window receipt")
        r=by_round[receipt["round_fingerprint"]]
        pos=len(r["prior_waves"])
        if pos<=last or pos>=len(waves):
            raise ValueError("window receipt requires unique ordered completed original wave")
        c=r.get("collection");p=receipt["progress"]
        if (not isinstance(c,dict) or not isinstance(p,dict)
                or p.get("protocol")!="goal5_untrusted_window_review_progress_v1"
                or p.get("progress_fingerprint")!=_fingerprint({k:v for k,v in p.items()
                                                                 if k!="progress_fingerprint"})
                or any(p.get(k) is not False for k in ("execution_authorized","best_proven",
                           "independent_review_authenticated","source_context_authenticated"))
                or p.get("collection_fingerprint")!=c["collection_fingerprint"]):
            raise ValueError("window receipt does not match exact original progress")
        if grouped:
            from execution_workbench_round_deadlines import _partition_round_waves,_partition_receipt
            derived,mapping=_partition_round_waves(r,receipt["notes"],receipt["recheck_by"])
            end=pos+len(derived)
            if (waves[pos:end]!=derived
                    or receipt["wave_fingerprints"]!=[_fingerprint(w) for w in derived]
                    or receipt["deadline_partition"]!=_partition_receipt(r,receipt["notes"],receipt["recheck_by"],derived,mapping)):
                raise ValueError("window receipt does not match all exact derived original waves")
            last=end-1
        else:
            last=pos;wave=waves[pos]
            if (wave!={"request":r["active_request"],"directives":r["directives"],
                       "collection":c,"notes":receipt["notes"],
                       "expected_fingerprint":c["collection_fingerprint"],"recheck_by":receipt["recheck_by"]}
                    or receipt["wave_fingerprint"]!=_fingerprint(wave)):
                raise ValueError("window receipt does not match exact completed original wave")


def _with_window_receipts(archive,receipts):
    # Only internal completion/append paths attach auxiliary receipts.
    # V1/V2 output is byte-identical when no window receipts are retained.
    if not receipts:return archive
    if archive["protocol"]!=ROUND_PROTOCOL:
        raise ValueError("exact original round archive required for window receipts")
    order=[];records={}
    for receipt in _bounded(receipts):
        key=receipt["receipt_fingerprint"]
        order.append(key);records[key]=deepcopy(receipt)
    body={k:v for k,v in archive.items() if k!="archive_fingerprint"}
    body.update(protocol=WINDOW_PROTOCOL,window_review_order=order,window_review_records=records)
    updated=dict(body,archive_fingerprint=_fingerprint(body))
    _decode(updated)
    return updated


def _decode(archive):
    if not isinstance(archive,dict):raise ValueError("exact wave archive required")
    window=archive.get("protocol")==WINDOW_PROTOCOL
    extended=archive.get("protocol") in (ROUND_PROTOCOL,WINDOW_PROTOCOL)
    _fields(archive,("protocol","order","records","archive_fingerprint")+
            (("round_order","round_records") if extended else ()) +
            (("window_review_order","window_review_records") if window else ()))
    body={k:v for k,v in archive.items() if k!="archive_fingerprint"}
    order=_bounded(archive["order"]);records=archive["records"]
    if (archive["protocol"] not in (PROTOCOL,ROUND_PROTOCOL,WINDOW_PROTOCOL) or not isinstance(records,dict)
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
    originals=[rounds[k] for k in ids]
    if window:_check_window_records(archive,waves,originals)
    return waves,originals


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
    return _with_window_receipts(pack([*old,*_bounded(new_waves)],rounds=new_rounds),
                                 _window_receipts(archive))


def complete_and_archive(archive,round_,notes,*,expected_fingerprint,recheck_by=None,separate_deadlines=False):
    """Complete explicit review and retain the exact original in one snapshot.

    Requires the complete current archive, not a historical prefix. An exact
    pinned local v2 file descriptor is also accepted, read-only. No file writes,
    inferred review, or authority; caller persists returned snapshot.
    """
    from execution_workbench_round import complete
    archive,originals=_archive_completion_base(archive,round_,expected_fingerprint)
    result=complete(round_,notes,recheck_by=recheck_by,separate_deadlines=separate_deadlines)
    updated=_with_window_receipts(pack(result["waves"],rounds=[*originals,round_]),
                                  _window_receipts(archive))
    return {"archive":updated,"completion":deepcopy(result),"execution_authorized":False}


def _archive_completion_base(archive,round_,expected_fingerprint):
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
    return archive,originals or []


def complete_window_review_and_archive(archive,round_,results,selections,*,expected_fingerprint,
                                       expected_round_fingerprint,expected_progress_fingerprint,
                                       max_chars,overlap_chars,max_next_windows,recheck_by=None,next_policy="ORDERED",context_resolutions=None,
                                       separate_deadlines=False):
    """Atomically return ordinary wave, original round and exact auxiliary receipt.

    The caller persists the immutable V3 snapshot. No file write, semantic
    admission, or action authority. All older receipts survive appends.
    """
    from execution_workbench_round import complete_window_review_round
    archive,originals=_archive_completion_base(archive,round_,expected_fingerprint)
    result=complete_window_review_round(round_,results,selections,
        expected_round_fingerprint=expected_round_fingerprint,
        expected_progress_fingerprint=expected_progress_fingerprint,max_chars=max_chars,
        overlap_chars=overlap_chars,max_next_windows=max_next_windows,recheck_by=recheck_by,next_policy=next_policy,
        context_resolutions=context_resolutions,separate_deadlines=separate_deadlines)
    updated=_with_window_receipts(pack(result["waves"],rounds=[*originals,round_]),
        [*_window_receipts(archive),result["window_review_receipt"]])
    return {"archive":updated,"completion":deepcopy(result),"execution_authorized":False}


def recover_window_review_receipts(archive,receipt_fingerprints,*,expected_fingerprint):
    """Replay selected caller-declared receipts against original round/wave.

    Manifest/record hashes alone do not establish even deterministic review
    correctness. Re-run the exact completion for selected receipts only.
    """
    _validate_round_selectors(receipt_fingerprints,expected_fingerprint)
    archive=_resolve_archive_input(archive)
    waves,rounds=_decode(archive)
    if archive["archive_fingerprint"]!=expected_fingerprint or archive["protocol"]!=WINDOW_PROTOCOL:
        raise ValueError("exact window review archive fingerprint required")
    return _replay_selected_window_receipts(archive,waves,rounds,receipt_fingerprints,set())


def _replay_selected_window_receipts(archive,waves,rounds,receipt_fingerprints,checked_round_ids):
    """Private: only call with the freshly decoded exact archive in this invocation."""
    from execution_workbench_round import complete_window_review_round
    by_round={r["round_fingerprint"]:r for r in rounds}
    by_id=archive["window_review_records"]
    if not set(receipt_fingerprints)<=set(by_id):
        raise ValueError("missing exact window review receipt")
    selected=[]
    for key in receipt_fingerprints:
        receipt=by_id[key];r=by_round[receipt["round_fingerprint"]];p=receipt["progress"]
        if r["round_fingerprint"] not in checked_round_ids:
            _checked_round(waves,r)
            checked_round_ids.add(r["round_fingerprint"])
        try:
            done=complete_window_review_round(r,receipt["submitted_results"] if "submitted_results" in receipt
                     else p["results"],receipt["selections"],expected_round_fingerprint=r["round_fingerprint"],
                     expected_progress_fingerprint=p["progress_fingerprint"],max_chars=p["max_chars"],
                     overlap_chars=p["overlap_chars"],max_next_windows=p["max_next_windows"],
                     recheck_by=receipt["recheck_by"],next_policy=p.get("next_policy","ORDERED"),
                     context_resolutions=p.get("context_resolutions"),
                     separate_deadlines=receipt["protocol"]=="goal5_untrusted_window_round_completion_v2")
        except (KeyError,TypeError) as exc:
            raise ValueError("invalid exact window review replay input") from exc
        pos=len(r["prior_waves"]);end=len(done["waves"])
        if (done["window_review_receipt"]!=receipt
                or done["waves"][pos:end]!=waves[pos:end]):
            raise ValueError("window review receipt does not reproduce exact completed wave")
        selected.append(receipt)
    return deepcopy(selected)


def recover_rounds_and_window_receipts(archive,round_fingerprints,receipt_fingerprints,*,expected_fingerprint):
    """Joint exact selected originals and receipts with one fresh V3 archive decode.

    Existing bounds, full manifest checks, original wave checks and selected
    semantic completion replay all remain mandatory. Never share decoded
    context across invocations, or let a caller supply a purported checked set.
    """
    _validate_round_selectors(round_fingerprints,expected_fingerprint)
    _validate_round_selectors(receipt_fingerprints,expected_fingerprint)
    archive=_resolve_archive_input(archive)
    waves,rounds=_decode(archive)
    if archive["archive_fingerprint"]!=expected_fingerprint or archive["protocol"]!=WINDOW_PROTOCOL:
        raise ValueError("exact window review archive fingerprint required")
    by_id={r["round_fingerprint"]:r for r in rounds}
    if not set(round_fingerprints)<=set(by_id):
        raise ValueError("missing exact original round")
    checked=set();selected=[]
    for key in round_fingerprints:
        r=by_id[key];_checked_round(waves,r);checked.add(key);selected.append(r)
    receipts=_replay_selected_window_receipts(archive,waves,rounds,receipt_fingerprints,checked)
    return deepcopy(selected),receipts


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
    if value.get("protocol") not in (ROUND_PROTOCOL,WINDOW_PROTOCOL):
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
