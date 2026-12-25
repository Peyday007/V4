"""Narrow third-party price gap guard, actual septic replay separately."""
import copy
import unittest
from investigation import defer_provider_only_price_retry

MODEL={'unit':'USD per job','revenue':'revenue','inputs':[{'name':'revenue','role':'revenue','low':None,'high':None,'finding_ids':[]}]}
RESULT={'unknown':['revenue'],'best':None,'middle':None,'worst':None}
FRAME={'business':'Coordinate and schedule state-licensed septic system inspections for rural homeowners, charging a service fee.',
       'job':'One unit = arranging one annual septic inspection for a single property'}
PAY={'id':'pay','url':'https://example.test/provider','basis':'observed','source_kind':'web','supports':'cash_timing','low':None,'high':None,
     'quote':'Payment is made directly to the Septic Inspector; we do not collect for them just schedule the inspection so he can be there at the same time we are.'}
FEE={'id':'fee','url':PAY['url'],'basis':'observed','source_kind':'web','supports':'economics','low':300,'high':300,
     'quote':'Performed by a Florida Licensed Septic Contractor Fee is $300.00'}
GUIDE={'id':'guide','url':'https://example.test/guide','basis':'observed','source_kind':'guide','supports':'economics','low':150,'high':450,
       'quote':'A septic inspection costs $150 to $450 for routine maintenance or $300 to $650 for a real estate transaction or Title 5 inspection.'}

class ProviderOnlyPrice(unittest.TestCase):
    def test_missing_coordinator_price_stays_unknown(self):
        m,r,fs=copy.deepcopy((MODEL,RESULT,[PAY,FEE,GUIDE]))
        out=defer_provider_only_price_retry(m,r,fs,FRAME)
        self.assertEqual(out['authority'],'PROVIDER_ONLY_PRICE_CONTEXT_COORDINATOR_REVENUE_UNKNOWN')
        self.assertEqual(set(out['provider_price_ids']),{'fee','guide'})
        self.assertEqual((m,r,fs),(MODEL,RESULT,[PAY,FEE,GUIDE]))
        self.assertFalse(out['revenue_admitted'])
    def test_ambiguous_and_positive_own_price_paths_retain_retry(self):
        for frame,m,r,fs in [
            (dict(FRAME,business='Perform septic inspection and collect payment',job='one licensed inspection'),MODEL,RESULT,[PAY,FEE]),
            (FRAME,MODEL,RESULT,[FEE,GUIDE]),
            (FRAME,MODEL,RESULT,[dict(PAY,quote=PAY['quote'].replace('do not','do')),FEE]),
            (FRAME,MODEL,RESULT,[PAY,dict(FEE,url='https://example.test/other')]),
            (FRAME,MODEL,RESULT,[PAY,FEE,dict(GUIDE,quote='Coordinator scheduling fee $45 per inspection',low=45,high=45)]),
            (FRAME,dict(MODEL,inputs=[dict(MODEL['inputs'][0],low=45,high=45)]),RESULT,[PAY,FEE]),
            (FRAME,MODEL,dict(RESULT,best=100),[PAY,FEE]),
            (FRAME,MODEL,RESULT,[PAY,FEE,dict(GUIDE,basis='projection')]),
            (FRAME,MODEL,RESULT,[PAY,FEE,dict(GUIDE,supports='cash_timing',quote='Coordinator scheduling fee $45',low=45,high=45)]),
            (FRAME,MODEL,RESULT,[PAY,FEE,dict(GUIDE,quote='We charge a coordinator fee of forty-five dollars.',low=None,high=None)]),
            (FRAME,MODEL,RESULT,[PAY,FEE,dict(GUIDE,low=1,high=5)]),
        ]:
            with self.subTest(frame=frame,model=m,result=r,findings=fs):
                self.assertIsNone(defer_provider_only_price_retry(m,r,fs,frame))
