"""Bind exact retained connector metadata to the effective merged GB2 ledger.

No network, authority, claim admission, new candidate, or ledger write.
Original and merged inputs independently pass the existing native selector
and metadata importer. The private replay envelope records both identities.
"""
import argparse
import hashlib
import json
from pathlib import Path

import connector_discovery_import as connector
import gpu_session
import research_preflight as pre


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def bind(original, prior, catalog, envelope_raw, checkpoint):
    # Validate original metadata before allowing replay on another ledger.
    envelope=json.loads(envelope_raw)
    connector.import_targeted_connector_leads(original,catalog,envelope)
    base,other=json.loads(original),json.loads(prior)
    if gpu_session.extends(base,other):
        state=base
    elif gpu_session.extends(other,base):
        state=other
    else:
        state=gpu_session.merge_ledgers(base,other)
    merged=(json.dumps(state,indent=2,ensure_ascii=False)+'\n').encode()
    rebound=dict(envelope,ledger_sha256=sha(merged),checkpoint_url=checkpoint,
                 replay_history={'original_envelope_sha256':sha(envelope_raw),
                                 'original_checkpoint_url':envelope['checkpoint_url'],
                                 'original_ledger_sha256':sha(original),
                                 'prior_ledger_sha256':sha(prior)})
    # Do not carry leads into a changed decision question or an excluded model.
    _,receipt=connector.import_targeted_connector_leads(merged,catalog,rebound)
    return state,rebound,receipt


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--canonical',type=Path,required=True)
    p.add_argument('--prior',type=Path,required=True)
    p.add_argument('--catalog',type=Path,required=True)
    p.add_argument('--envelope',type=Path,required=True)
    p.add_argument('--output-dir',type=Path,required=True)
    p.add_argument('--checkpoint',required=True)
    for name in ('canonical','prior','catalog','envelope','merged'):
        p.add_argument('--expect-'+name,required=True)
    args=p.parse_args()
    data={k:getattr(args,k).read_bytes() for k in ('canonical','prior','catalog','envelope')}
    for k,v in data.items():
        if sha(v)!=getattr(args,'expect_'+k):
            raise ValueError('exact retained '+k+' changed; refresh reviewed input pins')
    state,rebound,receipt=bind(data['canonical'],data['prior'],data['catalog'],data['envelope'],args.checkpoint)
    if sha((json.dumps(state,indent=2,ensure_ascii=False)+'\n').encode())!=args.expect_merged:
        raise ValueError('effective merged ledger changed; refresh exact reviewed input')
    # Reuse owner-only exclusive-create writer; never mutate original inputs.
    pre.capture_effective_ledger(state,args.output_dir/'merged.json')
    pre.capture_effective_ledger(rebound,args.output_dir/'rebound-envelope.json')
    print(json.dumps({'authority':'UNVERIFIED_REPLAY_METADATA_ONLY',
                      'merged_ledger_sha256':args.expect_merged,
                      'native_receipts':len(receipt['receipt_ids']),
                      'new_leads':len(receipt['new_lead_ids'])}))


if __name__=='__main__':
    main()
