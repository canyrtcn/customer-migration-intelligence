import unittest as ut
from cmi.analytics import *
from cmi.ingest import money
from cmi.models import evaluate,features

def event(k='1',t='2011-01-01',when='',kind='purchase',ccy='TRY',val='10',user='u',inv=None):
    return (k,user,inv or k,t,kind,val,ccy,when)
def fixture(*rows,gaps=()):
    return panel(canonical(rows)[0],D(2011,1,1),D(2011,7,1),gaps=gaps)[0]

class Accounting(ut.TestCase):
    def test_invoice_refund(self):
        rows=[event(),event('2',inv='1'),event('3',kind='refund',val='-3'),event('4',user='')]
        self.assertEqual(fixture(*rows)[D(2011,4,1)]['u'][:4],('C',90,1,1700))
        self.assertEqual(canonical(rows)[1]['missing_id'],1)
    def test_sign(self):
        with self.assertRaises(ValueError):canonical([event(kind='refund')])
        self.assertEqual(money('-1.105'),-111)
    def test_duplicate(self):
        with self.assertRaises(ValueError):canonical([event(),event()])
    def test_invalid(self):
        with self.assertRaises(ValueError):canonical([event(),event('2',ccy='GBP')])
    def test_card(self):
        rows=[event(),event('2',kind='pending'),event('3',kind='card_closed')]
        self.assertEqual(len(canonical(rows)[0]),1)
    def test_boundary(self):
        self.assertEqual([policy(r,1,1,(2,100)) for r in [45,46,90,91]],list('ACCD'))
        self.assertNotIn('u',fixture(event(t='2011-04-01'))[D(2011,4,1)])
    def test_late(self):
        self.assertEqual(fixture(event(),event('2','2011-03-31','2011-04-01'))[D(2011,4,1)]['u'][1],90)
    def test_labels(self):
        for day,y in [('2011-04-01',0),('2011-05-30',0),('2011-05-31',1)]:
            self.assertEqual(fixture(event(),event('2',day))[D(2011,4,1)]['u'][5],y)
    def test_gap(self):
        gap=[(D(2011,4,10),D(2011,4,11))]
        h=fixture(event(),gaps=gap)
        self.assertIsNone(h[D(2011,4,1)]['u'][5])
        self.assertEqual(h[D(2011,5,1)]['u'][0],'?')
    def test_balance(self):
        orig={i:'A' for i in range(100)}|{100:'?',101:'?'}
        dest={i:'A' for i in list(range(92))+list(range(100,109))}
        m,e=balance(orig,dest,range(92,95))
        self.assertEqual([len(dest),sum(m[1]),*[sum(e[k]) for k in ('exit','lost','new','back')]],[101,92,3,5,7,2])
    def test_clock(self):
        for d in range(28,32):
            for r in range(1,150):
                a,b=[policy(i,1,1,(2,5)) for i in (r,r+d)]
                self.assertNotIn(a+b,('HD','AD','DC'))
                self.assertFalse(a==b=='C' and r+59<=90)
    def test_example(self):
        import numpy as np
        p=np.array([[60,25,15,0],[20,50,30,0],[10,20,45,25],[5,15,0,80]])/100
        v=np.array([120,60,40,30])
        np.testing.assert_allclose(v@p,[89.5,72.5,54,34])
        np.testing.assert_allclose(v@p@p,[75.3,74.525,59.475,40.7])
    def test_support_and_time(self):
        rows,quality=demo()
        start=D(2009,12,1)
        a=analyze(rows,start,D(2011,12,10),experiment=True)
        self.assertEqual(len(a['models']['migration']['detail']),24)
        for x in a['models']['inactivity']['detail']:
            self.assertLessEqual(D.fromisoformat(x['last_train'])+dt.timedelta(days=60),D(2011,6,1))
            self.assertEqual(sum(b[0] for b in x['bands']),x['n'])
        self.assertEqual(a['months'],analyze(rows,start,D(2011,12,10))['months'])
