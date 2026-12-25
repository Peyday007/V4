"""Known support gates must contain object rows, not bare source IDs."""
import copy
import hashlib
import json
import unittest
import investigation as inv


class KnownSupportRows(unittest.TestCase):
    def test_nonobject_gate_never_overwrites_prior_typed_row_or_other_fields(self):
        previous={'inputs':[], 'unit':'job', 'decisive_gap':'current',
                  'support':{'acquisition':{'established':True,'finding_ids':['old'],'reads':'old'},
                             'cash_timing':{'established':False,'finding_ids':[],'reads':'unresolved'}}}
        for bad in (['new-id'], [], None, True, 42, 'id'):
            patch={'support_updates':{'acquisition':bad}, 'set':{'decisive_gap':'proposal'}}
            before=copy.deepcopy((previous,patch))
            with self.assertRaisesRegex(ValueError,'support_updates requires object rows for known gates: acquisition'):
                inv.apply_model_patch(previous,patch)
            diagnostic=inv.rejected_support_diagnostic(patch)
            self.assertEqual(diagnostic['authority'],'REJECTED_UNAPPLIED_PATCH_NOT_EVIDENCE')
            self.assertEqual(diagnostic['invalid_support_keys'],[])
            self.assertEqual(diagnostic['invalid_support_rows'],['acquisition'])
            self.assertEqual(diagnostic['rejected_delta'],patch)
            self.assertEqual(diagnostic['rejected_delta_sha256'],hashlib.sha256(json.dumps(patch,ensure_ascii=False,sort_keys=True).encode()).hexdigest())
            self.assertEqual((previous,patch),before)
            self.assertEqual(inv.cited_findings(previous),{'old'})
        good={'support_updates':{'cash_timing':{'established':False,'finding_ids':['new-cite'],'reads':'unresolved'}}}
        got=inv.apply_model_patch(previous,good)
        self.assertEqual(got['support']['acquisition'],previous['support']['acquisition'])
        self.assertEqual(got['support']['cash_timing'],good['support_updates']['cash_timing'])
        self.assertIsNone(inv.rejected_support_diagnostic(good))

    def test_large_rejected_known_gate_has_digest_but_not_unbounded_context(self):
        delta={'support_updates':{'cash_timing':['x'*9000]}}
        got=inv.rejected_support_diagnostic(delta)
        self.assertNotIn('rejected_delta',got)
        self.assertEqual(got['invalid_support_rows'],['cash_timing'])
        self.assertEqual(len(got['rejected_delta_sha256']),64)

    def test_existing_bounded_retry_carries_rejected_list_and_exact_prior_model(self):
        from test_investigation import job,G,STAND
        old=job(support={'cash_timing':{'established':False,'finding_ids':['g3'],'reads':'not established'}})
        seen=[]
        prior={'version':inv.VERSION,'findings':G,'model':old,
               'frame':{'business':'b','customer':'homeowners','job':'one lot'},
               'result':inv.compute(old,G,standing=STAND),'verdict':'OPEN','reason':'r',
               'finished_at':'t','rounds':[]}
        whole=dict({p:'none is needed because the crew brings its own' for p in inv.PARTS},labour=['hours','hired_wage'])
        bad={'support_updates':{'cash_timing':['g1']},'set':{'decisive_gap':'proposed'}}
        def ask(step,instruction,data,n):
            if step in ('patch','model'):
                seen.append((step,copy.deepcopy(data)))
                if len(seen)>1:
                    self.assertEqual(data['rejected_support_diagnostic']['rejected_delta'],bad)
                    self.assertEqual(data['validation_error'],'support_updates requires object rows for known gates: cash_timing')
                    pkey='previous_model' if step=='patch' else 'your_earlier_model'
                    self.assertEqual(data[pkey],seen[0][1]['previous_model'])
                return bad if step=='patch' else dict(old,covers=whole)
            return {'errors':[],'fatal':False} if step=='challenge' else {'searches':[],'pages':[],'findings':[]}
        class S:
            def search(self,q):return []
            def read(self,p,parse):return ''
        d=inv.investigate({'name':'x'},[prior],ask,S(),str,standing=STAND)
        self.assertEqual([t for t,_ in seen],['patch','patch','model'])
        self.assertEqual(d['work_receipt']['patch_errors'],2)
        self.assertEqual(d['work_receipt']['support_patch_feedback_calls'],1)
        self.assertEqual(d['work_receipt']['support_patch_feedback_full_calls'],1)
        self.assertEqual(len(d['work_receipt']['rejected_support_patch_diagnostics']),2)
        self.assertEqual(d['model']['support']['cash_timing'],old['support']['cash_timing'])

if __name__=='__main__':unittest.main()
