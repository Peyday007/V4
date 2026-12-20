"""Native GB2 candidate qualification on three public source mechanisms and a negative control.
A passed source/gate alone is not a model qualification; every expected relation must pass.
"""
import argparse,json,re,time
from pathlib import Path
from types import SimpleNamespace
import runtime

def main():
    p=argparse.ArgumentParser();p.add_argument('--state',required=True);p.add_argument('--model',required=True);p.add_argument('--local-chat-url',required=True);p.add_argument('--result',required=True);a=p.parse_args()
    args=SimpleNamespace(state=a.state,model=a.model,local_chat_url=a.local_chat_url,inference_timeout=300,legacy_index=None,discover_from=None,deepen=False)
    base='https://raw.githubusercontent.com/github/docs/292ac84fc82ac869687fbfd2be5f193c25a7d3b4/content/apps/github-marketplace/selling-your-app-on-github-marketplace/'
    cases=[('settlement','https://docs.stripe.com/payments/ach-direct-debit.md','What is the settlement timing limit for ACH Direct Debit payments?',lambda x: 'settlement' in x and bool(re.search(r'\b4\b',x))),
        ('payout-threshold',base+'receiving-payment-for-app-purchases.md','What revenue threshold applies to developer electronic payout?',lambda x: bool(re.search(r'\b500\b',x)) and 'month' in x),
        ('per-unit-pricing',base+'pricing-plans-for-github-marketplace-apps.md','What fee does a per-unit pricing plan charge for each user in an organization?',lambda x: 'user' in x and ('each' in x or 'per' in x) and ('fee' in x or 'pric' in x))]
    rows=[]
    for name,url,q,expected in cases:
        args.url=url;args.question=q;start=time.monotonic()
        try:
            receipt=runtime.gb2(args);state=json.loads(Path(a.state).read_text());claims=[state['claims'][cid] for cid in receipt['money_knowledge_ids']]
            valid=any(expected(c['quote'].casefold()) and expected(c['statement'].casefold()) for c in claims)
            row={'case':name,'passed':valid,'claims':claims,'next_question':receipt.get('next_question'),'elapsed_seconds':round(time.monotonic()-start,1)}
        except Exception as exc:row={'case':name,'passed':False,'error':str(exc)[:5000],'elapsed_seconds':round(time.monotonic()-start,1)}
        print(json.dumps(row),flush=True);rows.append(row)
    try:
        answer=runtime.ask(args,'Return JSON {"supported":boolean,"reason":"brief"}. Is the entire statement entailed by the exact quote? Do not substitute acknowledgement for settlement.',{'quote':'ACH Direct Debit is a delayed notification payment method that can take up to 4 business days to receive acknowledgement of success or failure.','statement':'ACH Direct Debit settles in up to 4 business days.'},max_tokens=120)
        row={'case':'false-settlement','passed':answer.get('supported') is False,'output':answer}
    except Exception as exc:row={'case':'false-settlement','passed':False,'error':str(exc)}
    rows.append(row);print(json.dumps(row),flush=True)
    output={'model':a.model,'passed':all(x['passed'] for x in rows),'seed_ready':rows[0]['passed'],'cases':rows}
    Path(a.result).write_text(json.dumps(output,indent=2));return 0 if output['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
