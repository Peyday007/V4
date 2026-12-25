"""G5 advertised shared-mail fulfillment alternatives; exact cent arithmetic only.

An untrusted public quote receipt is not a checked-out supplier quote, evidence
admission, paid demand, a plan, verified contribution or execution authority.
This stage retains different quality/route/terms and charges still unpriced; G2
owns actual fixed-batch cash/obligation planning, G3 owns measured outcomes.
"""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from execution_intelligence import NOT_AUTHORIZED, _exact_json, _fingerprint, _ids, _text, _time, ledger_research_intake
from execution_evidence import _exact_fields

COMMON_UNPRICED = ("acquisition","design","payment_fees","refunds_reprints","human_minutes",
                   "refund_obligations","nondelivery","operator_overhead","tax")
DIY_UNPRICED = {"shipping","bundling","paperwork","dropoff"}


def _positive(value):
    if type(value) is not int or not 0 < value <= 10**9:
        raise ValueError("positive bounded integer required")
    return value


def _quote(entry, sources, provider, pieces=None):
    _exact_fields(entry, ("cents","source_id"))
    cents = _positive(entry["cents"])
    sid = entry["source_id"]
    if not isinstance(sid,str) or sid not in sources or sources[sid]["provider"] != provider:
        raise ValueError("price source scope mismatch")
    excerpt = sources[sid]["excerpt"]
    dollars, frac = divmod(cents,100)
    # Exact currency token, not a substring of a different amount.
    forms = [f"{dollars:,}.{frac:02d}",f"{dollars}.{frac:02d}"]
    if not frac:
        forms.extend([f"{dollars:,}",str(dollars)])
    if not any(re.search(r"\$"+re.escape(form)+r"(?!\d|[,.]\d)",excerpt) for form in forms):
        raise ValueError("declared cents missing as exact quoted currency token")
    if pieces is not None and not any(re.search(r"(?<![\d,])"+re.escape(n)+r"(?!\d|,\d)",excerpt)
                                      for n in {str(pieces),f"{pieces:,}"}):
        raise ValueError("declared piece count missing from quoted scope")
    return cents


def compare(ledger_bytes, case_bytes, *, expected_ledger_sha256, expected_case_sha256):
    case = _exact_json(case_bytes,expected_case_sha256)
    _exact_fields(case, ("protocol","candidate","ledger_sha256","intake_fingerprint","observed_at",
                         "scope","advertiser_price","scenario_slot_counts","baseline_id","sources","alternatives"))
    if case["protocol"] != "goal5_mailing_quote_context_v1" or case["ledger_sha256"] != expected_ledger_sha256:
        raise ValueError("wrong case or ledger binding")
    intake = ledger_research_intake(ledger_bytes,case["candidate"],expected_ledger_sha256=expected_ledger_sha256)
    if case["intake_fingerprint"] != _fingerprint(intake):
        raise ValueError("exact retained candidate intake required")
    _time(case["observed_at"])
    scope = case["scope"]
    _exact_fields(scope,("size","pieces","currency","route"))
    pieces = _positive(scope["pieces"])
    _text(scope["size"]); _text(scope["route"])
    if scope["currency"] != "USD":
        raise ValueError("USD price context only")
    sources = {}
    if not isinstance(case["sources"],list) or not case["sources"]:
        raise ValueError("explicit public context sources required")
    for s in case["sources"]:
        _exact_fields(s,("id","provider","url","excerpt","scope"))
        sid = _ids([s["id"]])[0]
        _text(s["provider"]); _text(s["excerpt"]); _text(s["scope"])
        u=urlsplit(_text(s["url"]))
        if sid in sources or u.scheme!="https" or not u.hostname or u.username or u.password:
            raise ValueError("unique public HTTPS source required")
        sources[sid]=s
    ap=case["advertiser_price"]
    _exact_fields(ap,("cents","source_id","note"))
    _text(ap["note"])
    if not isinstance(ap["source_id"],str) or ap["source_id"] not in sources:
        raise ValueError("advertiser source missing")
    rate=_quote({"cents":ap["cents"],"source_id":ap["source_id"]},sources,
                sources[ap["source_id"]]["provider"],pieces)
    counts=case["scenario_slot_counts"]
    if (not isinstance(counts,list) or not counts or len(counts)>64
        or any(type(n) is not int or not 0<=n<=512 for n in counts)
        or len(set(counts))!=len(counts)):
        raise ValueError("bounded distinct hypothetical paid slot counts required")
    if not isinstance(case["alternatives"],list) or len(case["alternatives"])<2:
        raise ValueError("credible alternatives required")
    rows={}
    for a in case["alternatives"]:
        _exact_fields(a,("id","provider","size","pieces","variant","price","postage","material",
                         "scope_note","unpriced","terms_context"))
        aid=_ids([a["id"]])[0]
        if aid in rows or a["size"]!=scope["size"] or type(a["pieces"]) is not int or a["pieces"]!=pieces:
            raise ValueError("duplicate or unmatched size/count")
        for key in ("provider","material","scope_note"):_text(a[key])
        if not isinstance(a["unpriced"],list) or not a["unpriced"] or not isinstance(a["terms_context"],list) or not a["terms_context"]:
            raise ValueError("explicit missing charges and terms context required")
        extras=_ids(a["unpriced"])
        if len(set(extras))!=len(extras):raise ValueError("duplicate cost labels")
        for t in a["terms_context"]:_text(t)
        price=_quote(a["price"],sources,a["provider"],pieces)
        if a["variant"]=="FULL_SERVICE" and a["postage"] is None:
            postage=0 # already included, not a free postage assertion
        elif a["variant"]=="PRINT_ONLY" and a["postage"] is not None and DIY_UNPRICED<=set(extras):
            postage=pieces*_quote(a["postage"],sources,"usps")
        else:
            raise ValueError("postage must not double-count; DIY requires explicit missing work/costs")
        subtotal=price+postage
        rows[aid]={**a,"advertised_subtotal_cents":subtotal,"separate_postage_cents":postage,
            "unpriced_costs":list(dict.fromkeys([*COMMON_UNPRICED,*extras])),
            "cost_only_minimum_slots":(subtotal+rate-1)//rate,
            "scenarios":[{"hypothetical_paid_slots":n,"illustrative_gross_cents":n*rate,
                          "remainder_before_unpriced_costs_cents":n*rate-subtotal} for n in counts],
            "actual_quote_cleared":False,"actual_profit_cents":None}
    if not isinstance(case["baseline_id"],str) or case["baseline_id"] not in rows:
        raise ValueError("exact baseline alternative required")
    base=rows[case["baseline_id"]]["advertised_subtotal_cents"]
    for row in rows.values():row["outlay_difference_vs_baseline_cents"]=row["advertised_subtotal_cents"]-base
    result={"protocol":"goal5_advertised_mailing_quote_comparison_v1",
            "candidate":case["candidate"],"ledger_sha256":expected_ledger_sha256,
            "case_sha256":expected_case_sha256,"intake_fingerprint":case["intake_fingerprint"],
            "scope":scope,"observed_at":case["observed_at"],"advertiser_price_context":ap,
            "baseline_id":case["baseline_id"],"sources":case["sources"],
            "retained_source_references":intake["source_references"],"all_levers":intake["packet"]["research"],
            "alternatives":list(rows.values()),
            "exact_scope_comparability_proven":False,"source_admission_authenticated":False,
            "actual_cleared_net_cash":None,"actual_human_minutes":None,"selected_alternative":None,
            "best_proven":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
            "next_action":"Obtain exact same route, stock, count, inclusions, checkout cost and contract terms before G2 fixed-batch review; compare paid demand and all assigned-unit cash only through authenticated G3 receipts. No order, proof approval, contacts or funds authorized."}
    result["comparison_fingerprint"]=_fingerprint(result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("ledger","case","output"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--ledger-sha256",required=True);p.add_argument("--case-sha256",required=True)
    a=p.parse_args()
    if a.output.exists() or a.output.resolve() in (a.case.resolve(),a.ledger.resolve()):
        p.error("new comparison output path required")
    result=compare(a.ledger.read_bytes(),a.case.read_bytes(),expected_ledger_sha256=a.ledger_sha256,
                   expected_case_sha256=a.case_sha256)
    with a.output.open("x") as f:json.dump(result,f,indent=2,ensure_ascii=False);f.write("\n")


if __name__=="__main__":main()
