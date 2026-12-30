"""Run the owner-local G3 journey projection without raw data entering G5 logs.

In the authorized source owner's local filesystem, supply a private regular
JSON file containing operation=project_owner_journey_exports, packet,
experiment, design, g3_scope, captures, dependent_captures; or the exact
opt-in money operation project_owner_money_exports with project_cost_capture
(in place of dependent_captures; null for no project sample), optionally
project_total_capture for the exact native as-of aggregate. Pass its exact
SHA-256 and an unused output path:
    python execution_workbench_g3_owner_cli.py --input owner.json --sha256 DIGEST --output projected.json
To consume authorized minimized files, use operation=review_owner_projection_receipts
with packet, experiment, design, g3_scope, allocations and records; supply
--money-projection and --money-sha256 and/or --journey-projection and
--journey-sha256. The existing canonical review preserves missing sources,
independent allocation requirements and contradictions.
Use operation=prepare_owner_capture_requests with packet, experiment, design,
g3_scope and optionally the same pinned prior projection files to prepare a
private dry-run exact source request manifest; it never calls native readers.
Use operation=append_owner_journey_events with packet, experiment, design,
g3_scope and only new dependent_captures, plus the pinned prior minimized
journey projection file. Already supplied raw parent rows are not needed.
For missing scoped money captures use operation=append_owner_money_captures
with only new captures and the pinned prior minimized money projection file.
Existing scoped/project data remain intact.
Only minimized results may be shared, subject to source-owner authorization.
No native source access, authentication, network, or commercial actions.
"""
import argparse
import json
import os
import stat
from pathlib import Path

from execution_intelligence import _exact_json, _publish_private_receipt
from execution_workbench import _fields
from execution_workbench_g3_owner_exports import project_owner_journey_exports,project_owner_money_exports

MAX_INPUT_BYTES=64*1024*1024
MAX_OUTPUT_BYTES=64*1024*1024
OPERATION="project_owner_journey_exports"
MONEY_OPERATION="project_owner_money_exports"
REVIEW_OPERATION="review_owner_projection_receipts"
MANIFEST_OPERATION="prepare_owner_capture_requests"
APPEND_OPERATION="append_owner_journey_events"
MONEY_APPEND_OPERATION="append_owner_money_captures"


def _read_owner_bytes(path):
    """Bound exact bytes and accept only a private owner-held regular file."""
    if not all(hasattr(os,k) for k in ("O_NOFOLLOW","O_NONBLOCK","geteuid")):
        raise ValueError("owner-private input requires POSIX ownership controls")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        handle=os.fdopen(fd,"rb")
    except BaseException:
        os.close(fd)
        raise
    with handle:
        info=os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077:
            raise ValueError("private owner-held regular input required")
        if info.st_size>MAX_INPUT_BYTES:raise ValueError("owner input exceeds byte bound")
        raw=handle.read(MAX_INPUT_BYTES+1)
        if len(raw)>MAX_INPUT_BYTES:raise ValueError("owner input exceeds byte bound")
    return raw


def load_owner_input(path,expected_sha256):
    return _exact_json(_read_owner_bytes(path),expected_sha256)


def project_file(input_path,expected_sha256,output_path,*,money_projection=None,money_sha256=None,journey_projection=None,journey_sha256=None):
    """Return only a minimized receipt and write it atomically to a new path."""
    output_path=Path(output_path)
    if output_path.exists() or output_path.is_symlink():
        raise FileExistsError("unused owner output path required")
    envelope=load_owner_input(input_path,expected_sha256)
    keys=("packet","experiment","design","g3_scope","captures")
    operation=envelope.get("operation")
    pairs=((money_projection,money_sha256),(journey_projection,journey_sha256))
    if any((path is None)!=(pin is None) for path,pin in pairs):
        raise ValueError("explicit projection file and digest must be supplied together")
    if operation not in (REVIEW_OPERATION,MANIFEST_OPERATION,APPEND_OPERATION,MONEY_APPEND_OPERATION) and any(path is not None for path,pin in pairs):
        raise ValueError("projection file inputs require explicit owner review, manifest or append operation")
    def source(path,pin):
        return None if path is None else (_read_owner_bytes(path),pin)
    if operation==OPERATION:
        _fields(envelope,("operation",)+keys+("dependent_captures",))
        result=project_owner_journey_exports(*(envelope[k] for k in keys),dependent_captures=envelope["dependent_captures"])
    elif operation==MONEY_OPERATION:
        optional=("project_total_capture",) if "project_total_capture" in envelope else ()
        _fields(envelope,("operation",)+keys+("project_cost_capture",)+optional)
        result=project_owner_money_exports(*(envelope[k] for k in keys),project_cost_capture=envelope["project_cost_capture"],
            project_total_capture=envelope.get("project_total_capture"))
    elif operation==REVIEW_OPERATION:
        from execution_workbench_g3_owner_intake import review_owner_projection_receipts,REVIEW_OPTIONS
        keys=("packet","experiment","design","g3_scope","allocations","records")
        optional=tuple(k for k in REVIEW_OPTIONS if k in envelope)
        _fields(envelope,("operation",)+keys+optional)
        result=review_owner_projection_receipts(*(envelope[k] for k in keys),
            money_receipt=source(money_projection,money_sha256),journey_receipt=source(journey_projection,journey_sha256),
            **{k:envelope[k] for k in optional})
    elif operation==MANIFEST_OPERATION:
        from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
        keys=("packet","experiment","design","g3_scope")
        _fields(envelope,("operation",)+keys)
        result=prepare_owner_capture_requests(*(envelope[k] for k in keys),
            money_receipt=source(money_projection,money_sha256),journey_receipt=source(journey_projection,journey_sha256))
    elif operation==APPEND_OPERATION:
        from execution_workbench_g3_owner_append import append_owner_journey_events
        keys=("packet","experiment","design","g3_scope","dependent_captures")
        optional=("base_captures",) if "base_captures" in envelope else ()
        _fields(envelope,("operation",)+keys+optional)
        if money_projection is not None:raise ValueError("journey append accepts only prior journey receipt")
        result=append_owner_journey_events(*(envelope[k] for k in keys[:-1]),
            source(journey_projection,journey_sha256),envelope["dependent_captures"],**{k:envelope[k] for k in optional})
    elif operation==MONEY_APPEND_OPERATION:
        from execution_workbench_g3_owner_append import append_owner_money_captures
        optional=tuple(k for k in ("project_cost_capture","project_total_capture") if k in envelope)
        _fields(envelope,("operation",)+keys+optional)
        if journey_projection is not None:raise ValueError("money append accepts only prior money receipt")
        result=append_owner_money_captures(*(envelope[k] for k in keys[:-1]),
            source(money_projection,money_sha256),envelope["captures"],**{k:envelope[k] for k in optional})
    else:raise ValueError("exact owner-local projection, review, manifest or append operation required")
    receipt=dict(protocol=("goal5_owner_local_review_file_v1" if operation==REVIEW_OPERATION else
                         "goal5_owner_local_manifest_file_v1" if operation==MANIFEST_OPERATION else
                         "goal5_owner_local_projection_file_v1"),operation=operation,
                 input_sha256=expected_sha256,result=result)
    raw=(json.dumps(receipt,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode("utf-8")
    if len(raw)>MAX_OUTPUT_BYTES:raise ValueError("owner output exceeds byte bound")
    _publish_private_receipt(output_path,raw)
    return receipt


class _PrivateParser(argparse.ArgumentParser):
    def error(self,message):
        # argparse normally interpolates invalid argument values into stderr.
        # Do not echo an accidental private path, value or raw text there.
        super().error("owner-local command refused or publication uncertain; inspect exact private inputs and output locally before retry")


def main():
    parser=_PrivateParser(description=__doc__)
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--money-projection",type=Path)
    parser.add_argument("--money-sha256")
    parser.add_argument("--journey-projection",type=Path)
    parser.add_argument("--journey-sha256")
    args=parser.parse_args()
    try:
        project_file(args.input,args.sha256,args.output,money_projection=args.money_projection,money_sha256=args.money_sha256,
                     journey_projection=args.journey_projection,journey_sha256=args.journey_sha256)
    except Exception:
        # Even malformed untrusted raw row fields must never be interpolated
        # into an external runner's logs; output may have been atomically linked
        # before a filesystem sync/cleanup failure. Inspect, never overwrite.
        parser.error("owner-local projection refused or publication uncertain; inspect exact private input and output locally before retry")


if __name__=="__main__":
    main()
