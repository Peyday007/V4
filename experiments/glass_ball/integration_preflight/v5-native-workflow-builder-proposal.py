"""Build a V5 workflow proposal from exact #2022 source + reviewed future pins.

No bootstrap result is invented. This builder is a local proposal generator,
not a dispatch action and never edits production. Protection must review the
actual generated patch and pins before deployment.
"""
import re

OLD='a225a7c7784fa7084650105fb1a9371d221d5b0d'
REPLAY='ebd9adc22034295da05296bf907d000cc1979e53'
ORIGINAL_SHA='3fd01fa55bd50adb54e53b74412f2be2e156b5d153b5c218eac3b72c3cdbbf18'
ORIGINAL_FP='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
CATALOG_RAW='a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87'

def expr(s):return '${{ '+s+' }}'
def one(text,old,new):
    if text.count(old)!=1:raise ValueError('unexpected exact workflow fragment count')
    return text.replace(old,new,1)

def build(workflow,gate,pin,bootstrap_delta_sha256,base_sha256,base_fp,catalog_fp):
    for val,n in ((pin,40),(bootstrap_delta_sha256,64),(base_sha256,64),(base_fp,64),(catalog_fp,64)):
        if not isinstance(val,str) or not re.fullmatch('[a-f0-9]{'+str(n)+'}',val):raise ValueError('actual reviewed exact pins required')
    if pin in (OLD,REPLAY):raise ValueError('dedicated generic V4 pin required')
    pair=f"inputs.v4_ref == '{OLD}' || inputs.v4_ref == '{REPLAY}'"
    generic=f"github.event_name == 'workflow_dispatch' && inputs.mode == 'prepare' && inputs.focus_file == '' && inputs.v4_ref == '{pin}'"
    # Old native and paid branches preserved. Generic is a third strictly
    # scoped prepare-only pin, never eligible for rental.
    if workflow.count(pair)!=9:raise ValueError('unexpected original gate denominator')
    w=workflow.replace(pair,pair+f" || inputs.v4_ref == '{pin}'")
    old_replay=f"github.event_name == 'workflow_dispatch' && inputs.mode == 'prepare' && inputs.focus_file == '' && inputs.v4_ref == '{REPLAY}'"
    # Only canonical ledger-download step: require same exact retained public archive for both replay pins.
    w=one(w,'          NATIVE_REPLAY: '+expr(old_replay)+'\n        run: |\n          set -euo pipefail\n          mkdir -p',
          '          NATIVE_REPLAY: '+expr('('+old_replay+') || ('+generic+')')+'\n        run: |\n          set -euo pipefail\n          mkdir -p')
    marker='''      - name: Resolve protected native continuation predecessor
        if: GENERIC
        env:
          GITHUB_TOKEN: ${{ github.token }}
          NATIVE_PIN: ${{ inputs.v4_ref }}
          CONNECTOR_ENVELOPE: ${{ inputs.connector_envelope }}
        run: |
          set -euo pipefail
          umask 077
          test -z "${CONNECTOR_ENVELOPE:-}" || { echo "generic native continuation does not take arbitrary connector input"; exit 1; }
          mkdir -m 700 "$RUNNER_TEMP/gb2-native-continuation-origin"
          python3 scripts/gb2-native-continuation-host.py resolve --native-pin "$NATIVE_PIN" --output "$RUNNER_TEMP/gb2-native-continuation-origin"
'''.replace('GENERIC',expr(generic))
    w=one(w,'      - name: CPU evidence preparation before any GPU is rented\n',marker+'      - name: CPU evidence preparation before any GPU is rented\n')
    w=one(w,'          FOCUS_FILE: '+expr('steps.request.outputs.focus_file || inputs.focus_file')+'\n',
          '          NATIVE_GENERIC: '+expr(generic)+'\n          FOCUS_FILE: '+expr('steps.request.outputs.focus_file || inputs.focus_file')+'\n')
    w=one(w,'          min_transport=6\n','''          min_transport=6
          preflight_command=(python3 research_preflight.py)
          frame_command=(python3 native_frame_packet.py)
''')
    w=one(w,'            if [ "$NATIVE_REPLAY" = true ]; then\n              mkdir -m 700',
          '            if [ "$NATIVE_REPLAY" = true ] || [ "$NATIVE_GENERIC" = true ]; then\n              mkdir -m 700')
    advance=r'''            if [ "$NATIVE_GENERIC" = true ]; then
              min_transport=0
              test -z "${CONNECTOR_ENVELOPE:-}"
              selection_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
              printf '%s\n' "$selection_at" > "$RUNNER_TEMP/gb2-native-private-input/selection-at"
              origin="$RUNNER_TEMP/gb2-native-continuation-origin"
              input="$RUNNER_TEMP/gb2-native-private-input"
              docker run --rm --network none -e PYTHONDONTWRITEBYTECODE=1 --user "$(id -u):$(id -g)" \
                -v "$PWD/v4:/v4:ro" -v "$input:/native-inputs" \
                -v "$PWD/.github/gb2-native-bootstrap-delta.json:/bootstrap.json:ro" \
                -w /v4/experiments/glass_ball python:3.12-slim \
                python3 native_bootstrap_materialize.py --base /native-inputs/original/ledger.json \
                  --catalog /v4/experiments/glass_ball/research-tick.json --delta /bootstrap.json \
                  --expect-base-sha256 ORIGINAL_SHA --expect-catalog-sha256 CATALOG_RAW \
                  --expect-delta-sha256 BOOT_DELTA --expect-original-fingerprint ORIGINAL_FP \
                  --expect-catalog-fingerprint CATALOG_FP --expect-result-fingerprint BASE_FP \
                  --expect-result-sha256 BASE_RAW --out /native-inputs/bootstrap.json
              # Host handoff stays read-only and contains exact prior packet
              # hashes, never the repository token. No shell evaluation.
              python3 - "$origin/handoff.json" "$input/advance-args.json" <<'PYCONTINUE'
          import json,sys
          x=json.load(open(sys.argv[1]))
          assert x['base_sha256']=='BASE_RAW' and x['base_fingerprint']=='BASE_FP'
          assert x['catalog_sha256']=='CATALOG_RAW' and x['catalog_fingerprint']=='CATALOG_FP'
          args=[]
          if not x['is_bootstrap']:
              args=['--expect-packet-sha256',x['packet_sha256'],'--expect-starting-state',x['starting_state_fingerprint'],
                    '--selection-at',x['original_selection_at']]
              if x['previous_sha256'] is not None:
                  args+=['--previous','/origin/previous.json','--expect-previous-sha256',x['previous_sha256'],
                         '--expect-previous-fingerprint',x['previous_fingerprint']]
          with open(sys.argv[2],'w') as f:json.dump(args,f)
          PYCONTINUE
              if python3 -c 'import json,sys;raise SystemExit(0 if json.load(open(sys.argv[1]))["is_bootstrap"] else 1)' "$origin/handoff.json"; then
                ledger_args=(--state /native-inputs/bootstrap.json)
              else
                mapfile -t replay_args < <(python3 -c 'import json,sys; print(*json.load(open(sys.argv[1])),sep="\n")' "$input/advance-args.json")
                docker run --rm --network none -e PYTHONDONTWRITEBYTECODE=1 --user "$(id -u):$(id -g)" \
                  -v "$PWD/v4:/v4:ro" -v "$input:/native-inputs" -v "$origin:/origin:ro" \
                  -w /v4/experiments/glass_ball python:3.12-slim \
                  python3 native_continuation_runner.py --base /native-inputs/bootstrap.json \
                    --catalog /v4/experiments/glass_ball/research-tick.json --packet /origin/packet.json \
                    --expect-base-sha256 BASE_RAW --expect-catalog-sha256 CATALOG_RAW \
                    --next-selection-at "$selection_at" --output-dir /native-inputs/replayed "${replay_args[@]}" \
                    > "$input/continuation-summary.json"
                ledger_args=(--state /native-inputs/replayed/ledger.json)
              fi
              native_args=(--native-only --effective-ledger-output /native-inputs/ledger.json)
              preflight_command=(python3 -m native_clocked_cli --selection-at "$selection_at" research_preflight)
              frame_command=(python3 -m native_clocked_cli --selection-at "$selection_at" native_frame_packet)
            fi
'''.replace('ORIGINAL_SHA',ORIGINAL_SHA).replace('ORIGINAL_FP',ORIGINAL_FP).replace('CATALOG_RAW',CATALOG_RAW).replace('BOOT_DELTA',bootstrap_delta_sha256).replace('CATALOG_FP',catalog_fp).replace('BASE_FP',base_fp).replace('BASE_RAW',base_sha256)
    w=one(w,'          elif [ -n "${CONNECTOR_ENVELOPE:-}" ]; then\n',advance+'          elif [ -n "${CONNECTOR_ENVELOPE:-}" ]; then\n')
    w=one(w,'            python3 research_preflight.py "${ledger_args[@]}"','            "${preflight_command[@]}" "${ledger_args[@]}"')
    w=one(w,'              python3 native_frame_packet.py --ledger','              "${frame_command[@]}" --ledger')
    w=one(w,'          if not scoped and not frames:\n              raise SystemExit',
          "          if not scoped and not frames and os.environ.get('NATIVE_GENERIC')!='true':\n              raise SystemExit")
    transport=r'''      - name: Export native transport checkpoint before review
        if: GENERIC
        run: |
          set -euo pipefail
          umask 077
          input="$RUNNER_TEMP/gb2-native-private-input"
          origin="$RUNNER_TEMP/gb2-native-continuation-origin"
          pub="$RUNNER_TEMP/gb2-native-continuation-public"
          scratch="$RUNNER_TEMP/gb2-native-transport-private"
          selection_at=$(cat "$input/selection-at")
          mkdir -m 700 "$pub" "$scratch"
          docker run --rm --network none -e PYTHONDONTWRITEBYTECODE=1 --user "$(id -u):$(id -g)" \
            -v "$PWD/v4:/v4:ro" -v "$input:/native-inputs:ro" -v "$scratch:/scratch" \
            -v "$RUNNER_TEMP/gb2/prepared:/prepared:ro" -w /v4/experiments/glass_ball python:3.12-slim \
            python3 -m native_clocked_cli --selection-at "$selection_at" native_transport_replay \
              --ledger /native-inputs/ledger.json --catalog /v4/experiments/glass_ball/research-tick.json \
              --bundle /prepared/preflight.json --out /scratch/transport.json
          # Recheck the actual effective state in credential-free computation.
          ledger_fp=$(docker run --rm --network none -e PYTHONDONTWRITEBYTECODE=1 \
            -v "$PWD/v4:/v4:ro" -v "$input:/native-inputs:ro" -w /v4/experiments/glass_ball python:3.12-slim \
            python3 -c 'import json; from reviewed_source_priority import fingerprint; print(fingerprint(json.load(open("/native-inputs/ledger.json"))))')
          overlay_args=()
          if [ -f "$input/replayed/starting-overlay.json" ]; then
            overlay_args=(--starting-overlay "$input/replayed/starting-overlay.json")
          fi
          python3 scripts/gb2-native-continuation-host.py publish --handoff "$origin/handoff.json" \
            --preflight "$RUNNER_TEMP/gb2/out/preflight-summary.json" --transport "$scratch/transport.json" \
            --ledger-fingerprint "$ledger_fp" --selection-at "$selection_at" --output "$pub" "${overlay_args[@]}"
          # Never upload raw bundle, restored ledger, original packet, or positive work.
          install -m 600 "$pub/preflight-summary.json" "$RUNNER_TEMP/gb2/out/preflight-summary.json"
          install -m 600 "$pub/native-transport-checkpoint.json" "$RUNNER_TEMP/gb2/out/native-transport-checkpoint.json"
          if [ -f "$pub/starting-overlay.json" ]; then
            install -m 600 "$pub/starting-overlay.json" "$RUNNER_TEMP/gb2/out/starting-overlay.json"
          fi
'''.replace('GENERIC',expr(generic))
    w=one(w,'      - name: Export bounded unscoped native framing request (free hypothesis only)\n',transport+'      - name: Export bounded unscoped native framing request (free hypothesis only)\n')
    w=one(w,'          output="$RUNNER_TEMP/gb2-native-private-output"\n','''          output="$RUNNER_TEMP/gb2-native-private-output"
          native_prepare_command=(python3 -m exclusive_native_runner)
          native_disposition_command=(python3 native_review_outcomes.py)
          if [ "$NATIVE_PIN" = 'GENERIC_PIN' ]; then
            selection_at=$(cat "$input/selection-at")
            native_prepare_command=(python3 -m native_clocked_cli --selection-at "$selection_at" exclusive_native_runner)
            native_disposition_command=(python3 -m native_clocked_cli --selection-at "$selection_at" native_review_outcomes)
          fi
'''.replace('GENERIC_PIN',pin))
    w=one(w,'            python3 -m exclusive_native_runner --mode prepare','            "${native_prepare_command[@]}" --mode prepare')
    w=one(w,'            python3 native_review_outcomes.py --ledger','            "${native_disposition_command[@]}" --ledger')
    g=one(gate,'NATIVE_PREPARE_PINS = (NATIVE_PREPARE_PIN, NATIVE_REPLAY_PIN)',
          f"NATIVE_GENERIC_PIN = '{pin}'\nNATIVE_PREPARE_PINS = (NATIVE_PREPARE_PIN, NATIVE_REPLAY_PIN, NATIVE_GENERIC_PIN)")
    return w,g
