"""Run the owner-local G3 journey projection without raw data entering G5 logs.

In the authorized source owner's local filesystem, supply a private regular
JSON file containing operation=project_owner_journey_exports, packet,
experiment, design, g3_scope, captures, dependent_captures; or the exact
opt-in money operation project_owner_money_exports with project_cost_capture
(in place of dependent_captures; null for no project sample). Pass its exact
SHA-256 and an unused output path:
    python execution_workbench_g3_owner_cli.py --input owner.json --sha256 DIGEST --output projected.json
Only the minimized result may be shared, subject to source-owner authorization.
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


def load_owner_input(path,expected_sha256):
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
    return _exact_json(raw,expected_sha256)


def project_file(input_path,expected_sha256,output_path):
    """Return only a minimized receipt and write it atomically to a new path."""
    output_path=Path(output_path)
    if output_path.exists() or output_path.is_symlink():
        raise FileExistsError("unused owner output path required")
    envelope=load_owner_input(input_path,expected_sha256)
    keys=("packet","experiment","design","g3_scope","captures")
    operation=envelope.get("operation")
    if operation==OPERATION:
        _fields(envelope,("operation",)+keys+("dependent_captures",))
        result=project_owner_journey_exports(*(envelope[k] for k in keys),dependent_captures=envelope["dependent_captures"])
    elif operation==MONEY_OPERATION:
        _fields(envelope,("operation",)+keys+("project_cost_capture",))
        result=project_owner_money_exports(*(envelope[k] for k in keys),project_cost_capture=envelope["project_cost_capture"])
    else:raise ValueError("exact owner-local projection operation required")
    receipt=dict(protocol="goal5_owner_local_projection_file_v1",operation=operation,
                 input_sha256=expected_sha256,result=result)
    raw=(json.dumps(receipt,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode("utf-8")
    if len(raw)>MAX_OUTPUT_BYTES:raise ValueError("owner output exceeds byte bound")
    _publish_private_receipt(output_path,raw)
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    try:
        project_file(args.input,args.sha256,args.output)
    except Exception:
        # Even malformed untrusted raw row fields must never be interpolated
        # into an external runner's logs; output may have been atomically linked
        # before a filesystem sync/cleanup failure. Inspect, never overwrite.
        parser.error("owner-local projection refused or publication uncertain; inspect exact private input and output locally before retry")


if __name__=="__main__":
    main()
