"""Actual failure family: all settled selections dispatched alphabetical work."""
import unittest
import investigation as inv

def book():
    return {'investigations': {'candidates': {
        'a_settled': {'price_page':'https://example.com/settled'},
        'b_ready': {'price_page':'https://example.com/ready'},
        'c_ready': {'price_page':'https://example.com/second'},
        'd_busy': {'price_page':'https://example.com/busy'}},
        'dossiers': {'a_settled':[{'version':inv.VERSION,'verdict':'ABANDONED','reason':'r'}]}, 'decisions':[]}}

class ChoiceAllocation(unittest.TestCase):
    def test_all_invalid_old_fallback_no_longer_dispatches_alphabetically(self):
        state=book(); packets=[]
        def ask(step, instruction, data, tokens):
            packets.append(data)
            return {'chosen':[{'choice_id':'a_settled'}, {'choice_id':'d_busy'}, {'choice_id':'bogus'}]}
        self.assertEqual(inv.choose(state,ask,2,busy={'d_busy'}),[])
        self.assertEqual(len(packets),2)
        self.assertIn('correction',packets[1])
        receipt=state['investigations']['decisions'][-1]
        self.assertEqual(receipt['eligible'],['b_ready','c_ready'])
        self.assertEqual(receipt['selection_receipt']['status'],'INVALID_NO_SELECTION')
        self.assertEqual(len(receipt['selection_receipt']['calls'][0]['invalid']),3)
        self.assertEqual(len(state['investigations']['candidates']),4)
    def test_targeted_repair_can_choose_non_alphabetical_candidate(self):
        state=book(); packets=[]
        def ask(step,instruction,data,tokens):
            packets.append(data)
            if len(packets)==1: return {'chosen':[{'choice_id':'a_settled'}]}
            return {'chosen':[{'choice_id':data['candidates'][1]['choice_id'],'why_now':'better evidence'}]}
        self.assertEqual(inv.choose(state,ask,2,busy={'d_busy'}),['c_ready'])
        self.assertEqual(len(packets),2)
        self.assertTrue(all('choice_id' not in r for r in packets[0]['historical_context']))
    def test_explicit_stop_does_not_force_arbitrary_candidate(self):
        state=book(); calls=[]
        def ask(*args):
            calls.append(args)
            return {'chosen':[],'stop_reason':'All remaining candidates lack a decisive public source'}
        self.assertEqual(inv.choose(state,ask,1),[])
        self.assertEqual(len(calls),1)
        self.assertEqual(state['investigations']['decisions'][-1]['selection_receipt']['status'],'JUDGMENT_DEFERRED')
    def test_reserved_slots_are_not_model_work(self):
        state=book()
        state['investigations']['candidates']['old']={'origin':'existing_ledger','legacy_evidence_count':12,'legacy_missing_facets':[]}
        calls=[]
        def ask(*args):
            calls.append(args)
            return {'chosen':[{'choice_id':args[2]['candidates'][0]['choice_id']}]}
        self.assertEqual(inv.choose(state,ask,1),['old'])
        self.assertEqual(calls,[])
        self.assertEqual(inv.choose(state,ask,2,busy={'d_busy'}),['old','b_ready'])
        self.assertEqual(calls[0][2]['choose'],1)
        self.assertEqual([r['name'] for r in calls[0][2]['already_reserved']],['old'])
        self.assertNotIn('old',[r['name'] for r in calls[0][2]['candidates']])
    def test_partial_response_does_not_research_duplicate_or_over_capacity(self):
        accepted,bad=inv.decode_choices({'chosen':[{'choice_id':'c2'},{'choice_id':'c2'},{'choice_id':'gone'},{'choice_id':'c1'}]},
            {'c1':{'name':'first'},'c2':{'name':'second'}},1)
        self.assertEqual([x['name'] for x in accepted],['second'])
        self.assertEqual([x['reason'] for x in bad],['duplicate','not_selectable','over_capacity'])
