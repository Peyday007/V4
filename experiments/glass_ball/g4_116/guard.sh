set -euo pipefail
# Supply independently verified full commit IDs and the extracted run/attempt artifact.
: "${RUN_SHA:?}" "${DATA_SHA:?}" "${TIP:?}" "${ARTIFACT:?}"
d=experiments/glass_ball
s=public-research-state.json
r=public-research-status.json
test "$(git show -s --format=%P "$DATA_SHA")" = "$RUN_SHA"
if test -n "${MERGE_SHA:-}"; then
  test "$TIP" = "$MERGE_SHA"
  test "$(git show -s --format=%P "$MERGE_SHA")" = "$RUN_SHA $DATA_SHA"
  test "$(git rev-parse "$MERGE_SHA^{tree}")" = "$(git rev-parse "$DATA_SHA^{tree}")"
else
  test "$TIP" = "$RUN_SHA"
fi
git diff --quiet "$RUN_SHA" "$DATA_SHA" -- . ":(exclude)$d/$s" ":(exclude)$d/$r"
for file in "$s" "$r"; do
  test "$(git ls-tree "$DATA_SHA" "$d/$file" | cut -d' ' -f1)" = 100644
  git show "$DATA_SHA:$d/$file" | cmp - "$ARTIFACT/$file"
done
catalog=$(git show "$RUN_SHA:$d/research-tick.json" | sha256sum | cut -d' ' -f1)
python3 - "$ARTIFACT/$s" "$ARTIFACT/$r" "$catalog" "$RUN_SHA:$d/$s" <<'PY'
import hashlib, json, pathlib, subprocess, sys
state, status, catalog, original = sys.argv[1:]
raw = pathlib.Path(state).read_bytes()
receipt = json.loads(pathlib.Path(status).read_bytes())
if (receipt["ledger_sha256"], receipt["source_catalog_sha256"]) != (hashlib.sha256(raw).hexdigest(), catalog):
    sys.exit("ledger or catalog digest mismatch")
def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs): sys.exit("duplicate JSON key")
    return obj
old = json.loads(subprocess.check_output(["git", "show", original]), object_pairs_hook=unique)["claims"]
new = json.loads(raw, object_pairs_hook=unique)["claims"]
if old.keys() - new.keys() or any(k != v["id"] for k,v in new.items()):
    sys.exit("claim identity changed or lost")
seen = {(v["url"], v["quote"]) for v in old.values()}
for k in sorted(new):
    v = new[k]
    if k in old:
        if (v["url"],v["quote"]) != (old[k]["url"],old[k]["quote"]): sys.exit("changed source under retained ID")
        continue
    key = (v["url"], v["quote"])
    if key in seen: sys.exit("repeated evidence requires review")
    seen.add(key)
print("Added claim IDs for independent review", sorted(new.keys() - old.keys()))
PY
