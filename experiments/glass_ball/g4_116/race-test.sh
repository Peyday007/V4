set -euo pipefail
root="$(pwd)"
mkdir -p repo artifact
cd repo
git init -q -b baseline
git config user.name 'Controlled G4 local fixture'
git config user.email 'fixture@example.invalid'
d=experiments/glass_ball
s=public-research-state.json
r=public-research-status.json
mkdir -p "$d"
printf '%s\n' '{"catalog":"original"}' > "$d/research-tick.json"
printf '%s\n' '{"claims":{"c1":{"id":"c1","url":"https://example.invalid/1","quote":"original"}}}' >"$d/$s"
python3 - "$d" "$s" "$r" <<'PY'
import hashlib,json,pathlib,sys
d,s,r=sys.argv[1:]; p=pathlib.Path(d)
(p/r).write_text(json.dumps({'ledger_sha256': hashlib.sha256((p/s).read_bytes()).hexdigest(), 'source_catalog_sha256':hashlib.sha256((p/'research-tick.json').read_bytes()).hexdigest()})+'\n')
PY
git add "$d";git commit -qm base; RUN_SHA="$(git rev-parse HEAD)"
git switch -qc producer
printf '%s\n' '{"claims":{"c1":{"id":"c1","url":"https://example.invalid/1","quote":"original"},"c2":{"id":"c2","url":"https://example.invalid/2","quote":"controlled distinct"}}}' >"$d/$s"
python3 - "$d" "$s" "$r" <<'PY'
import hashlib,json,pathlib,sys
d,s,r=sys.argv[1:];p=pathlib.Path(d)
(p/r).write_text(json.dumps({'ledger_sha256': hashlib.sha256((p/s).read_bytes()).hexdigest(), 'source_catalog_sha256':hashlib.sha256((p/'research-tick.json').read_bytes()).hexdigest()})+'\n')
PY
git add "$d/$s" "$d/$r";git commit -qm data; DATA_SHA="$(git rev-parse HEAD)"
cp "$d/$s" "$d/$r" "$root/artifact/"
ARTIFACT="$root/artifact"
unset MERGE_SHA
export RUN_SHA DATA_SHA ARTIFACT
echo "EXACT fixture input run=$RUN_SHA data=$DATA_SHA"
# clean control
git switch -q baseline
export TIP="$(git rev-parse HEAD)"
bash "$root/guard.sh"; echo "clean intake PASS"
git merge --no-ff -qm ordinary "$DATA_SHA"
export TIP="$(git rev-parse HEAD)"; export MERGE_SHA="$TIP"
bash "$root/guard.sh";echo "clean postmerge PASS"
# replay concurrent catalog-only change before ordinary merge
git switch -qc raced "$RUN_SHA"
printf '%s\n' '{"catalog":"changed"}' > "$d/research-tick.json"
git add "$d/research-tick.json";git commit -qm 'catalog-only race'; export TIP="$(git rev-parse HEAD)"
unset MERGE_SHA
if bash "$root/guard.sh";then echo "ERROR changed base accepted";exit 1;else x=$?; echo "raced intake REJECT exit=$x";fi
git merge --no-ff -qm 'raced ordinary merge' "$DATA_SHA"
export TIP="$(git rev-parse HEAD)"; export MERGE_SHA="$TIP"
python3 - "$d" "$s" "$r" <<'PY'
import hashlib,json,pathlib,sys
d,s,r=sys.argv[1:];p=pathlib.Path(d);v=json.loads((p/r).read_bytes());a=v['ledger_sha256']==hashlib.sha256((p/s).read_bytes()).hexdigest();b=v['source_catalog_sha256']==hashlib.sha256((p/'research-tick.json').read_bytes()).hexdigest();print('conflict-free raced merged ledger matches:',a,'catalog matches:',b);assert a and not b
PY
if bash "$root/guard.sh";then echo "ERROR raced merge accepted";exit 1;else x=$?;echo "raced postmerge REJECT exit=$x";fi
echo "4/4 assertions"
