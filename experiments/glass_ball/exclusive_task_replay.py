"""Credential-free entry point to the existing G1 task stage.

The protected caller must supply the manifest hash and independently verify the
original source/authentication lineage, V4 checkout, and task comment identity.
This module verifies bytes and structure only; it never authenticates any
reviewer, grants permission, calls a source, or changes the existing paid hold.
Run in the separately pinned, uncredentialed, network-none V4 worker.
"""
import argparse
import hashlib
import json
import math
import os
import re
import stat
import sys
from pathlib import Path

from exclusive_task_review import stage, validate_response, SHAPE_AUTHORITY
from reviewed_source_priority import fingerprint

MANIFEST_PROTOCOL = "gb2_exclusive_task_stage_inputs_v1"
RESULT_PROTOCOL = "gb2_exclusive_task_stage_replay_v1"
REQUIRED = ("focus", "source_request", "source_response", "source_summary", "proposals")
OPTIONAL = "task_response"
MAX_FILE = 16 * 1024 * 1024
# V5 permits a 32 MiB raw quote-window index; base64 alone expands
# that to ~42.7 MiB. Only the original request may use this larger bound.
# An oversized exact request must be split/reissued before independent
# review; never trim the index or rehash an already reviewed source request.
MAX_SOURCE_REQUEST = 64 * 1024 * 1024
MAX_TOTAL = 96 * 1024 * 1024
MAX_MANIFEST = 4096


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _constant(_):
    raise ValueError("nonfinite JSON number")


def _float(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("nonfinite JSON number")
    return value


def _pinned_json(directory, name, expected, limit):
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("exact lowercase SHA256 required")
    # Fixed filenames only; reject symlinks, directories, devices and FIFOs.
    fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as reader:
        if not stat.S_ISREG(os.fstat(reader.fileno()).st_mode):
            raise ValueError("regular artifact required")
        raw = reader.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("artifact size exceeds bound")
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("artifact SHA256 mismatch")
    parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                        parse_constant=_constant, parse_float=_float)
    if not isinstance(parsed, dict):
        raise ValueError("artifact must be a JSON object")
    return parsed, len(raw)


def replay(directory, manifest_sha256, *, expected_packet_fingerprint=None):
    """Re-stage only from pinned original inputs; reject a supplied packet."""
    directory = Path(directory)
    manifest, _ = _pinned_json(directory, "manifest.json", manifest_sha256, MAX_MANIFEST)
    if set(manifest) != {"protocol", "artifacts"} or manifest["protocol"] != MANIFEST_PROTOCOL:
        raise ValueError("exact stage manifest required")
    artifacts = manifest["artifacts"]
    if not isinstance(artifacts, dict) or set(artifacts) not in (set(REQUIRED), set(REQUIRED) | {OPTIONAL}):
        raise ValueError("exact original artifact roles required")
    inputs = {}
    total = 0
    for role in REQUIRED + ((OPTIONAL,) if OPTIONAL in artifacts else ()):
        limit = MAX_SOURCE_REQUEST if role == "source_request" else MAX_FILE
        # Enforce aggregate bound while reading (before parsing), not after
        # potentially allocating an entire over-budget JSON object.
        data, size = _pinned_json(directory, role + ".json", artifacts[role], min(limit,MAX_TOTAL-total))
        total += size
        inputs[role] = data
    packet = stage(*(inputs[role] for role in REQUIRED))
    packet_id = fingerprint(packet)
    proposed = packet["counts"]["proposed"]
    if expected_packet_fingerprint is not None and expected_packet_fingerprint != packet_id:
        raise ValueError("reconstructed task packet fingerprint mismatch")
    response_result = None
    if OPTIONAL in inputs:
        if not proposed:
            raise ValueError("no task response permitted for all-deferred packet")
        if expected_packet_fingerprint is None:
            raise ValueError("exact independently pinned task packet fingerprint required for response")
        response_result = validate_response(packet, inputs[OPTIONAL])
    return {"protocol": RESULT_PROTOCOL, "authority": SHAPE_AUTHORITY,
            "manifest_sha256": manifest_sha256, "artifact_sha256": artifacts,
            "task_packet": packet, "task_packet_fingerprint": packet_id,
            "requires_task_review": bool(proposed), "response_structure": response_result,
            "reviewer_authenticated": False, "paid_ready": 0,
            "commercial_qualification": False, "rental_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir")
    parser.add_argument("manifest_sha256")
    parser.add_argument("--expected-packet-fingerprint")
    args = parser.parse_args(argv)
    try:
        result = replay(args.input_dir, args.manifest_sha256,
                        expected_packet_fingerprint=args.expected_packet_fingerprint)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        print("task stage replay refused: invalid, oversized or unbound input", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
