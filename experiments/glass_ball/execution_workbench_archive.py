"""Portable, append-only exact-wave archive for offline research retention.

A serialized archive is an immutable snapshot: content addressed records,
complete sequence (including repetitions), and exact manifest fingerprint.
Only caller-supplied original receipts are stored. The archive is not source
authenticity or semantic review; all use replays the original evidence gates.
"""
from copy import deepcopy
from execution_intelligence import _fingerprint
from execution_workbench import _fields

MAX_RETAINED_WAVES=512
PROTOCOL="goal5_exact_wave_archive_v1"
WAVE_FIELDS=("request","directives","collection","notes","expected_fingerprint","recheck_by")


def _bounded(waves):
    if not isinstance(waves,list) or len(waves)>MAX_RETAINED_WAVES:
        raise ValueError("bounded exact wave history required; preserve full history when capacity reached")
    return waves


def pack(waves):
    """Store one copy of each complete exact record, retaining every position."""
    records={};order=[]
    for w in _bounded(waves):
        _fields(w,WAVE_FIELDS)
        key=_fingerprint(w)
        records.setdefault(key,deepcopy(w))
        order.append(key)
    body={"protocol":PROTOCOL,"order":order,"records":records}
    return dict(body,archive_fingerprint=_fingerprint(body))


def unpack(archive):
    _fields(archive,("protocol","order","records","archive_fingerprint"))
    body={k:v for k,v in archive.items() if k!="archive_fingerprint"}
    order=_bounded(archive["order"]);records=archive["records"]
    if (archive["protocol"]!=PROTOCOL or not isinstance(records,dict)
        or any(not isinstance(k,str) for k in order)
        or set(order)!=set(records)
        or archive["archive_fingerprint"]!=_fingerprint(body)):
        raise ValueError("invalid exact wave archive manifest")
    for key,record in records.items():
        _fields(record,WAVE_FIELDS)
        if _fingerprint(record)!=key:
            raise ValueError("changed exact wave archive record")
    return [records[k] for k in order]


def normalize(waves):
    """Lists remain compatible; explicit manifests replay the complete list."""
    return unpack(waves) if isinstance(waves,dict) else _bounded(waves)


def append(archive,new_waves,*,expected_fingerprint):
    """Return a new snapshot only when the caller pins the previous manifest."""
    old=unpack(archive)
    if expected_fingerprint!=archive["archive_fingerprint"]:
        raise ValueError("archive parent fingerprint changed")
    return pack([*old,*_bounded(new_waves)])
