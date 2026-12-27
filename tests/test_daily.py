import copy
import hashlib
import importlib.util
import json
import tempfile
import unittest
from build_fixture import build_fixture
from datetime import datetime, timezone
from pathlib import Path
from bs4 import BeautifulSoup
from PIL import UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[1]
def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/'scripts/v2'/f'{name}.py')
    value = importlib.util.module_from_spec(spec); spec.loader.exec_module(value)
    return value
daily = module('daily'); build = module('build'); compact = module('compact_markets')

class DailyTests(unittest.TestCase):
    def setUp(self):
        self.bundles = []
        for slot in daily.SLOTS:
            e = json.loads((ROOT/'content/editions'/f'2026-10-13-{slot}.json').read_text())
            aa = [json.loads((ROOT/'content'/p).read_text()) for p in e['articles']]
            self.bundles.append((e, aa))
        self.now = datetime(2026,10,13,21,tzinfo=timezone.utc)
    def compose(self, bundles=None, previous=None, now=None):
        return daily.compose('2026-10-13', bundles or self.bundles, previous, now=now or self.now)
    def test_three_slots_preserve_distinct_morning_stories_and_select_latest_reader(self):
        morning = self.compose(self.bundles[:1])
        midday = self.compose(self.bundles[:2], morning)
        evening = self.compose(previous=midday)
        self.assertEqual(len(morning['editions']),1)
        self.assertEqual(len(midday['editions']),2)
        self.assertEqual(len(evening['editions']),3)
        first = {s['story_id'] for s in morning['stories']}
        self.assertTrue(first.issubset({s['story_id'] for s in evening['stories']}))
        lead = next(s for s in evening['stories'] if s['story_id']=='2026-10-13-lead')
        self.assertEqual(lead['selected']['edition_id'],'2026-10-13-evening')
        self.assertEqual(len(lead['references']),2)
    def test_hash_text_or_image_change_alone_never_proves_novelty(self):
        e,aa=self.bundles[1]; e['changes']=[]
        aa[0]['story_id']='2026-10-13-lead'
        result=self.compose(self.bundles[:2])
        before=[x for x in result['updates'] if x['origin']['edition_id']==e['id']]
        aa[0]['headline']='Άλλη διατύπωση για την ίδια ιστορία'
        aa[0]['image']['caption']='Άλλη πραγματική λεζάντα φωτογραφίας'
        after=self.compose(self.bundles[:2],result)
        self.assertEqual(before,[x for x in after['updates'] if x['origin']['edition_id']==e['id']])
        self.assertTrue(all(x['kind'] in ('provenance','enrichment') for x in before))
    def test_explicit_substantive_event_records_actual_evidence_and_time(self):
        e,aa=self.bundles[-1]; a=aa[0]
        a['daily']={'events':[{'id':'leaders-result-v1','kind':'substantive_update','at':'2026-10-13T18:20:00+03:00','summary':'Δημοσιεύτηκε τεκμηριωμένη συνέχεια επαφών μετά τη συνάντηση.','source_urls':[a['sources'][0]['url']]}]}
        result=self.compose()
        event=next(x for x in result['updates'] if x['id']=='leaders-result-v1')
        self.assertEqual(event['at'],'2026-10-13T18:20:00+03:00')
        self.assertEqual(event['kind'],'substantive_update')
    def test_correction_and_enrichment_are_separate_from_substantive_development(self):
        e,aa=self.bundles[-1]; e['changes']=[]
        a=aa[0]; original_published=a['published_at']; sources=copy.deepcopy(a['sources'])
        initial=self.compose()
        e['image_revision_at']='2026-10-13T21:15:00+03:00'
        a['daily']={'events':[{'id':'correction-1','kind':'correction','at':'2026-10-13T21:15:00+03:00','summary':'Διόρθωση της διατύπωσης χωρίς νέο πραγματικό γεγονός.','source_urls':[a['sources'][0]['url']]}]}
        result=self.compose(previous=initial,now=datetime(2026,10,13,22,tzinfo=timezone.utc))
        added=[x for x in result['updates'] if x['id'] not in {y['id'] for y in initial['updates']}]
        self.assertEqual({x['kind'] for x in added},{'correction','enrichment'})
        self.assertEqual(a['published_at'],original_published);self.assertEqual(a['sources'],sources)
        self.assertEqual(result['created_at'],initial['created_at'])
        self.assertNotEqual(result['updated_at'],initial['updated_at'])
    def test_reexecution_is_byte_identical_without_duplicate_events(self):
        first=self.compose()
        second=self.compose(previous=first,now=datetime(2026,10,14,3,tzinfo=timezone.utc))
        self.assertEqual(first,second)
        self.assertEqual(len(second['updates']),len({e['id'] for e in second['updates']}))
    def test_partial_day_never_fabricates_morning(self):
        result=self.compose(self.bundles[1:])
        self.assertEqual(result['missing_slots'],['morning'])
        self.assertFalse(any(x['type']=='morning' for x in result['editions']))

    def test_change_filter_uses_all_reviewed_versions_and_documented_instants(self):
        morning,midday,evening=self.bundles
        for e,articles in self.bundles:
            e.update(intelligence_contract=1,changes=[])
            for article in articles:article['change_status']='UNKNOWN'
        start,noon,end=[e['published_at'] for e,_ in self.bundles]
        morning[1][0].update(story_id='ongoing',change_status='NEW')
        midday[1][0].update(story_id='earlier-id',change_status='UPDATED')
        evening[1][0].update(story_id='ongoing',change_status='UNCHANGED')
        for i,status in enumerate(('UPDATED','NEW','REVERSAL','CORRECTION'),1):
            evening[1][i].update(story_id=status.lower(),change_status=status)
        morning[1][1].update(story_id='carried',change_status='NEW')
        midday[1][1].update(story_id='carried',change_status='UNCHANGED')
        midday[1][2].update(story_id='provenance-only',change_status='UNKNOWN')
        midday[0]['image_revision_at']=end
        at='2026-10-13T15:00:00+03:00'
        event={'id':'reviewed-correction','kind':'correction','summary':'Διόρθωση','at':at,'source_urls':[]}
        evening[1][4]['daily']={'events':[event,dict(event,id='duplicate-time',at=end)]}
        model=daily.compose('2026-10-13',self.bundles,aliases={'earlier-id':'ongoing'})
        doc=BeautifulSoup(daily.render(build,model,self.bundles),'html.parser')
        times={node['data-story-id']:json.loads(node['data-change-times'])
               for node in doc.select('[data-intelligence-story]')}
        self.assertEqual(times['ongoing'],[start,noon])
        self.assertEqual(times['carried'],[start])
        self.assertEqual(times['provenance-only'],[])
        self.assertEqual(times['correction'],[at,end])
        self.assertEqual(build.change_times([(evening[0],evening[1][4])], [event]),[at,end])
        self.assertEqual(build.change_times([], [dict(event,kind='substantive_update')]),[])
        self.assertEqual([x['value'] for x in doc.select('[data-delta-baseline] option')],[start,noon])
        def changed(since):
            return {sid for sid,values in times.items() if any(daily.instant(t)>daily.instant(since) for t in values)}
        last={'new','updated','reversal','correction'}
        self.assertEqual(changed(start),last|{'ongoing'})
        self.assertEqual(changed(noon),last)
        self.assertFalse(any(x['kind']=='substantive_update' for x in model['updates']))

    def test_publication_schedule_and_missing_baseline(self):
        self.assertEqual(daily.expected_slots('2026-12-16'),daily.SLOTS)
        self.assertEqual(daily.expected_slots('2026-12-17'),('morning','evening'))
        date='2026-12-17'
        e=json.loads((ROOT/'content/editions/2026-12-17-morning.json').read_text(encoding='utf-8'))
        bundles=[(e,[json.loads((ROOT/'content'/p).read_text(encoding='utf-8')) for p in e['articles']])]
        model=daily.compose(date,bundles)
        self.assertEqual(model['missing_slots'],['evening'])
        self.assertEqual(daily.slot_states(date,model['editions']),
                         {'morning':'published','midday':'collection-only','evening':'pending'})
        for through,state in [(date,'pending'),('2026-12-18','missed')]:
            doc=BeautifulSoup(daily.render(build,model,bundles,through_date=through),'html.parser')
            self.assertEqual(doc.select_one('.edition-count').text,'1/2 εκδόσεις')
            self.assertIn('1/2',doc.select_one('.mobile-editions summary').text)
            for selector in ('.edition-desk','.mobile-edition-links'):
                self.assertEqual(doc.select_one(selector+' [data-slot-state]')['data-slot-state'],state)
                self.assertNotIn('Μεσημεριανή',doc.select_one(selector).text)
            self.assertEqual('Μερική ημέρα' in doc.text,state=='missed')
            for selector in ('[data-delta-only]','[data-delta-baseline]'):
                self.assertTrue(doc.select_one(selector).has_attr('disabled'))
        self.assertEqual(daily.slot_states(date,[{'type':'evening'}])['morning'],'missed')
        self.assertEqual(daily.slot_states(date,[{'type':'midday'}])['midday'],'published')

    def test_new_cadence_keeps_the_reviewed_day_clock_and_both_links(self):
        date='2026-12-27'
        bundles=[]
        for slot in ('morning','evening'):
            e=build.read(ROOT/'content/editions'/f'{date}-{slot}.json')
            bundles.append((e,[build.read(ROOT/'content'/p) for p in e['articles']]))
        model=daily.compose(date,bundles,now=self.now)
        legacy={key:value for key,value in model.items() if key not in ('created_at','updated_at','input_sha256')}
        legacy['missing_slots']=['midday']
        fingerprint=daily.digest({'model':legacy,'inputs':bundles,'aliases':{}})
        previous=dict(model,missing_slots=['midday'],input_sha256=fingerprint)
        rebuilt=daily.compose(date,bundles,previous)
        self.assertEqual(model,rebuilt)
        self.assertEqual(rebuilt['missing_slots'],[])
        doc=BeautifulSoup(daily.render(build,rebuilt,bundles),'html.parser')
        self.assertEqual(doc.select_one('.edition-count').text,'2/2 εκδόσεις')
        self.assertIn('2/2',doc.select_one('.mobile-editions summary').text)
        self.assertNotIn('Μερική ημέρα',doc.text)
        self.assertFalse(doc.select('.slot-state'))
        for selector in ('.edition-desk','.mobile-edition-links'):
            self.assertEqual([a['href'] for a in doc.select(selector+' a')],['../'+e['url'] for e,_ in bundles])
        with self.assertRaisesRegex(ValueError,'publishing schedule'):
            daily.validate(ROOT,previous,bundles)

    def test_next_day_only_reopens_an_unfinished_previous_day(self):
        incremental=module('incremental')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name in ('scripts','docs','.work','content/editions'):(root/name).mkdir(parents=True)
            def publish(date,slot):
                eid=date+'-'+slot
                record=dict(id=eid,date=date,type=slot,status='published',articles=[],published_at=date+'T07:30:00+02:00')
                (root/'content/editions'/f'{eid}.json').write_text(json.dumps(record))
                return eid
            def save():
                cache={'inputs':incremental.inputs(root,root/'scripts'),'outputs':{}}
                (root/'.work/build-cache.json').write_text(json.dumps(cache))
            first=publish('2026-12-17','morning')
            save()
            second=publish('2026-12-18','morning')
            self.assertEqual(incremental.affected(root,root/'scripts',True),{first,second})
            publish('2026-12-18','evening')
            save()
            third=publish('2026-12-19','morning')
            self.assertEqual(incremental.affected(root,root/'scripts',True),{third})

    def test_new_day_never_recycles_previous_stories(self):
        first=self.compose()
        e,aa=copy.deepcopy(self.bundles[:1][0]);e['date']='2026-10-14';e['id']='2026-10-14-morning';e['published_at']='2026-10-14T07:30:00+03:00'
        aa=aa[:1];aa[0]['story_id']='different-next-day';e['changes']=[]
        result=daily.compose(e['date'],[(e,aa)],now=self.now)
        self.assertEqual([x['story_id'] for x in result['stories']],['different-next-day'])
        self.assertNotEqual(result['input_sha256'],first['input_sha256'])
    def test_editorial_lead_and_priority_are_explicit(self):
        e,aa=self.bundles[-1];e['daily']={'lead_story_id':aa[1]['story_id']};aa[1]['daily']={'priority':1}
        result=self.compose()
        self.assertEqual(result['lead_story_id'],aa[1]['story_id'])
        self.assertEqual(result['stories'][0]['story_id'],aa[1]['story_id'])
    def test_alias_migration_merges_only_documented_ids(self):
        result=daily.compose('2026-10-13',self.bundles,aliases={'2026-10-13-world-3':'riyadh-airport-disruption'},now=self.now)
        story=next(s for s in result['stories'] if s['story_id']=='riyadh-airport-disruption')
        self.assertEqual(len(story['references']),2)
        self.assertNotIn('2026-10-13-world-3',{s['story_id'] for s in result['stories']})
    def test_unsupported_evidence_rejected_and_no_evidence_is_neutral(self):
        a=self.bundles[-1][1][0]
        event={'id':'one','kind':'substantive_update','at':'2026-10-13T18:20:00+03:00','summary':'Δεν υπάρχει τεκμήριο νέου γεγονότος.','source_urls':[]}
        a['daily']={'events':[event]}
        self.assertEqual(next(x for x in self.compose()['updates'] if x['id']=='one')['kind'],'provenance')
        event['source_urls']=['https://example.com/unreviewed']
        with self.assertRaisesRegex(ValueError,'reviewed article'):self.compose()
    def test_dst_athens_and_nicosia_use_zone_database(self):
        for tz in ['Europe/Athens','Asia/Nicosia']:
            self.assertIn('00:00',build.stamp('2026-10-24T21:00:00Z',tz))
            self.assertIn('22:00',build.stamp('2026-10-25T20:00:00Z',tz))
    def test_quote_instants_and_unknown_same_day_close_remain_truthful(self):
        old={'status':'delayed','quoted_at':'2026-10-13T19:30:00+03:00'}
        new={'status':'delayed','quoted_at':'2026-10-13T17:00:00Z'}
        self.assertTrue(daily.newer_quote(new,old,'Europe/Athens'))
        self.assertFalse(daily.newer_quote(old,new,'Europe/Athens'))
        closed={'status':'previous_close','quoted_at':'2026-10-13'}
        self.assertTrue(daily.newer_quote(closed,new,'Europe/Athens'))
        self.assertFalse(daily.newer_quote({'status':'unavailable','quoted_at':None},new,'Europe/Athens'))
        self.assertEqual(closed['quoted_at'],'2026-10-13')
    def test_daily_page_uses_published_refs_and_contributing_slots(self):
        build.ROOT=ROOT
        model=self.compose();daily.validate(ROOT,model,self.bundles)
        rendered=BeautifulSoup(daily.render(build,model,self.bundles),'html.parser')
        self.assertFalse(rendered.select('.edition-desk [aria-current]'))
        self.assertEqual(len(rendered.select('[data-story-id]')),len(model['stories']))
        self.assertIn('Συμμετέχουσες',rendered.select_one('.edition-desk').text)
        self.assertIn('3/3',rendered.select_one('.mobile-editions summary').text)
        self.assertEqual(rendered.select_one('.edition-count').text,'3/3 εκδόσεις')
        self.assertIn('../'+self.bundles[1][0]['url'],[a['href'] for a in rendered.select('.edition-desk a')])
        self.assertTrue(all('articles/' in a['href'] for a in rendered.select('.story-history a')))
    def test_missing_reader_or_edition_rejected(self):
        model=self.compose();model['stories'][0]['selected']['url']='articles/not-found.html'
        with self.assertRaisesRegex(ValueError,'unavailable reader'):daily.validate(ROOT,model,self.bundles)
    def test_compact_markets_preserves_every_quote_without_initial_long_table(self):
        e=self.bundles[-1][0];doc=BeautifulSoup(build.markets(e),'html.parser')
        self.assertLessEqual(len(doc.select('.core-quotes>.quote-card')),6)
        self.assertEqual(len(doc.select('[data-quote-key]')),len(e['markets']))
        self.assertFalse(doc.select('.quotes'))
        self.assertLessEqual(len(doc.select('.market-movers>.market-note')),3)
        for q in e['markets']:
            self.assertIn(build.stamp(q['quoted_at']),doc.text)
        self.assertNotIn('Ζωντανή',doc.text)
    def test_core_selection_can_change_without_deleting_full_dataset(self):
        e=self.bundles[-1][0];e['market_core']=['^FTSE','^GSPC']
        doc=BeautifulSoup(build.markets(e),'html.parser')
        self.assertEqual([x['data-quote-key'] for x in doc.select('.core-quotes>.quote-card')],['^FTSE','^GSPC'])
        self.assertEqual(len(doc.select('[data-quote-key]')),len(e['markets']))

    def fixture(self, directory):
        # A later day keeps a correction from becoming today's lead.
        return build_fixture(directory, '2026-10-13', '2026-10-15')

    def test_invalid_image_preserves_previous_day_and_independent_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root=self.fixture(directory)
            build.build(root)
            before={p:(root/'docs'/p).read_bytes() for p in ('today.html','latest.html','daily/2026-10-13.html')}
            image=self.bundles[-1][1][0]['image']['url']
            (root/'docs'/image).write_bytes(b'not an image')
            with self.assertRaises(UnidentifiedImageError):build.build(root)
            for p,raw in before.items():self.assertEqual((root/'docs'/p).read_bytes(),raw)

    def test_correction_build_updates_day_without_changing_publication_or_quotes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=self.fixture(directory)
            e=self.bundles[-1][0];quote_times=[q['quoted_at'] for q in e['markets']]
            target=root/'content'/e['articles'][0];a=json.loads(target.read_text())
            published=a['published_at']
            a['headline']+=' · συντακτική διόρθωση'
            a['daily']={'events':[{'id':'integrated-correction','kind':'correction','at':'2026-10-13T22:00:00+03:00','summary':'Διόρθωση διατύπωσης χωρίς νέο γεγονός.','source_urls':[a['sources'][0]['url']]}]}
            target.write_text(json.dumps(a,ensure_ascii=False))
            build.build(root)
            corrected_day=root/'docs/daily'/f'{e["date"]}.html'
            first=corrected_day.read_bytes()
            self.assertIn(a['headline'],first.decode())
            latest_day=json.loads((root/'docs/data/day-latest.json').read_text())['day_id']
            self.assertEqual(latest_day,'2026-10-15')
            self.assertNotIn(a['headline'],(root/'docs/today.html').read_text())
            model=json.loads((root/'docs/data/days/2026-10-13.json').read_text())
            self.assertEqual(next(x for x in model['updates'] if x['id']=='integrated-correction')['kind'],'correction')
            build.build(root)
            self.assertEqual(corrected_day.read_bytes(),first)
            self.assertEqual(json.loads(target.read_text())['published_at'],published)
            self.assertEqual([q['quoted_at'] for q in json.loads((root/'content/editions'/f'{e["id"]}.json').read_text())['markets']],quote_times)

    def test_changing_original_publication_timestamp_is_rejected_before_promotion(self):
        with tempfile.TemporaryDirectory() as directory:
            root=self.fixture(directory)
            marker=(root/'docs/today.html').read_bytes()
            target=root/'content/editions/2026-10-13-evening.json';e=json.loads(target.read_text());e['published_at']='2026-10-13T21:30:00+03:00';target.write_text(json.dumps(e))
            with self.assertRaisesRegex(ValueError,'original edition published_at'):build.build(root)
            self.assertEqual((root/'docs/today.html').read_bytes(),marker)

    def test_all_quotes_reachable_in_partial_dashboard_and_movers_are_limited(self):
        e=self.bundles[0][0]
        e['market_movers']=[{'text':'Πραγματική κίνηση με συγκεκριμένη τεκμηρίωση '+str(i),'sources':[e['markets'][0]['sources'][0]]} for i in range(5)]
        doc=BeautifulSoup(build.markets(e),'html.parser')
        self.assertEqual(len(doc.select('.market-movers>.market-note')),3)
        self.assertEqual(len(doc.select('.market-movers>details .market-note')),2)
        self.assertEqual(len(doc.select('[data-quote-key]')),len(e['markets']))

    def test_rate_units_remain_percentages_in_the_compact_dashboard(self):
        e=copy.deepcopy(self.bundles[0][0])
        q=copy.deepcopy(next(q for q in e['markets'] if q.get('asset_class')=='rate'))
        q.update(instrument='ecb-rate-test',currency='EUR',unit='% ετησίως')
        e['markets']=[q]
        doc=BeautifulSoup(build.markets(e),'html.parser')
        label=doc.select_one('[data-quote-key="ecb-rate-test"] .quote-unit').text
        self.assertEqual(label,'% ετησίως')
        self.assertNotIn('EUR /',label)

if __name__=='__main__':unittest.main()
