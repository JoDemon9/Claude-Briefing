"""Editorial controls across discovery, sealed input, compilation and reader output."""
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from bs4 import BeautifulSoup

from test_financial_insights import current, ROOT, AT, load, news, packmod, compose, build, finance

selection=load('selection')
grants=load('opportunities')
markets=load('market_briefing')


class CoverageTests(unittest.TestCase):
    def test_scored_expansion_in_both_slots_preserves_archives(self):
        counts={'world':10,'cyprus':5}
        review={'global_exception_reason':', '.join('8/10 event '+str(i) for i in range(5))}
        self.assertFalse(list(selection.coverage_errors(counts,review,True)))
        self.assertTrue(list(selection.coverage_errors(counts,review)))
        self.assertTrue(list(selection.coverage_errors(counts,{'global_exception_reason':'9/10 one decisive development'},True)))
        self.assertTrue(list(selection.coverage_errors(dict(counts,world=11),review,True)))
        sports=dict(briefing_policy='intelligence-v1')
        for slot,local in [('morning',5),('evening',1)]:
            articles=[dict(section='world')]*10+[dict(section='cyprus')]*local
            selection.sports_briefing.article_budget(articles,slot,sports,True)
            with self.assertRaises(ValueError):
                selection.sports_briefing.article_budget(articles+[dict(section='cyprus')],slot,sports,True)

    def test_discovery_prefers_housing_and_ten_major_events_within_cap(self):
        self.assertIn('Στέγαση και ακίνητα',news.local_topics('Καθυστέρηση στις άδειες οικοδομής στη Λεμεσό'))
        self.assertLess(news.impact('International fashion week opens in London'),8)
        major='EU declares emergency as earthquake displaces millions'
        self.assertGreaterEqual(news.impact(major),8)
        rows=[]
        def append(section,title,lane=None,financial=False):
            rows.append([dict(title=title,url=f'https://example.com/{len(rows)}',publisher='Paper',
                              section=section,sports_lane=lane,finance_candidate=financial)])
        for i in range(8):append('cyprus','Festival')
        append('cyprus','Limassol housing and mortgages')
        for i in range(3):append('world','Company earnings',financial=True)
        for i in range(10):append('world',major+str(i))
        for lane in ('omonoia','manutd','realmadrid','formula1','other','padel','football'):
            append('sports',lane,lane)
        class Offline:
            def many(self,urls):return {url:{'status':'unavailable'} for url in urls}
        chosen,pages,_=news.financial_collection(rows,Offline(),AT)
        self.assertLessEqual(len(pages),24)
        self.assertEqual(sum(r['title'].startswith(major) for r in chosen),10)
        self.assertTrue(any('Limassol' in r['title'] for r in chosen))
        self.assertTrue(set(selection.sports_briefing.INTERESTS) <= {r['sports_lane'] for r in chosen if r['section']=='sports'})

    def test_evening_reopens_only_same_day_sealed_discovery(self):
        with tempfile.TemporaryDirectory() as folder:
            key='2026-12-16-midday'
            path=Path(folder)/'runs'/key/'research_pack.json'
            path.parent.mkdir(parents=True)
            row=dict(title='Property news',url='https://cyprus-mail.com/test',section='cyprus',
                     access='article_excerpt',source={'publisher':'Cyprus Mail'},published_at='2026-12-16T08:30:00Z',excerpt='private')
            pack=packmod.seal(dict(version=1,edition_id=key,prepared_at='2026-12-16T10:20:00Z',evidence={'e1':row}))
            path.write_text(json.dumps(pack))
            def collect(slot,hosts):
                return news.midday_discovery(folder,'2026-12-16-'+slot,datetime(2026,12,16,16,tzinfo=timezone.utc),hosts)
            self.assertFalse(collect('morning',{'cyprus-mail.com'}))
            self.assertFalse(collect('evening',set()))
            links=collect('evening',{'cyprus-mail.com'})
            self.assertEqual(len(links),1)
            self.assertNotIn('excerpt',links[0])
            pack['evidence']['e1']['title']='modified'
            path.write_text(json.dumps(pack))
            self.assertFalse(collect('evening',{'cyprus-mail.com'}))

    def test_short_insight_and_ranked_moves_reach_reader(self):
        pack,payload,_=current()
        pack['editorial_profile']='oracle-v3'
        payload['financial_briefs'][0]['reported']='Η Alphabet ανακοίνωσε υψηλότερες δαπάνες.'
        pack=packmod.seal(pack)
        payload['research_pack_sha256']=pack['sha256']
        data=packmod.hydrate(payload,pack,ROOT,AT.isoformat())
        edition,_,_=compose.compile_payload(data,ROOT)
        finance.validate(edition)
        self.assertEqual(edition['editorial_profile'],'oracle-v3')
        self.assertTrue(edition['market_movers'])
        page=BeautifulSoup(build.markets(edition),'html.parser')
        self.assertEqual(len(page.select('[data-quote-key]')),39)
        self.assertIn('Κινήσεις που ξεχώρισαν',page.get_text())

    def test_quotes_alone_never_explain_moves(self):
        q=dict(instrument='X',name='X',value=1,status='delayed',asset_class='equity',quoted_at=AT.isoformat(),
               change_pct=1,sources=[dict(access='read',used_for_claims=True)])
        quotes=[dict(q,instrument=str(i),change_pct=i/10) for i in range(1,8)]
        quotes.append(dict(q,instrument='OLD',change_pct=40,quoted_at='2001-01-01T10:00:00Z'))
        moves=finance.movers(dict(data={'markets':quotes},prepared_at=AT.isoformat()),markets,[])
        self.assertEqual(len(moves),5)
        self.assertIn('(7)',moves[0]['text'])
        self.assertTrue(all('η αιτία δεν έχει επιβεβαιωθεί' in m['text'] for m in moves))

    def test_due_grant_check_does_not_renew_verification(self):
        url='https://www.industry.gov.cy/test'
        record=dict(id='test',status='open',sources=[dict(kind='primary',url=url)])
        class Client:
            def many(self,urls):return {url:dict(status='available',text='Original notice')}
        result=grants.review_queue([dict(record=record,review={'due':True})],Client())
        self.assertEqual(result[0]['status'],'review_required')
        self.assertNotIn('verified_at',record)

    def test_dossier_suppresses_expired_deadlines_and_evening_repeats(self):
        edition=json.loads((ROOT/'content/editions/2026-12-14-evening.json').read_text(encoding='utf-8'))
        article=dict(daily={'section':'cyprus'},url='articles/test.html',headline='Στεγαστικά δάνεια',change_status='UNCHANGED')
        records=[dict(r,review_due=False) for r in edition['opportunities']]
        html=grants.dossier(build,edition,[article],records)
        self.assertNotIn('opportunity-apply',html)
        self.assertNotIn('Στεγαστικά δάνεια',html)
        self.assertIn('Στεγαστικά δάνεια',grants.dossier(build,edition,[article],records,day=True))
        grant=next(r for r in records if r['status']=='open' and r['deadline'])
        grant['deadline']='2026-12-14'
        self.assertIn('opportunity-apply',grants.dossier(build,edition,[],[grant]))
        grant['review_due']=True
        self.assertNotIn('opportunity-apply',grants.dossier(build,edition,[],[grant]))
