"""Offline regressions for the November and December production incidents."""
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from test_synthesis import ROOT, AT, compose, fixture, packmod, prefetch


class QuoteTests(unittest.TestCase):
    def test_provider_period_alone_cannot_establish_a_close(self):
        item=dict(instrument='AMZN',asset_class='equity',currency='USD',market_timezone='America/New_York')
        for day,clock,end,status in [
            ('27','18:00:02','18:00:00','previous_close'),
            ('27','17:59:59','18:00:00','delayed'),
            ('27','17:30:00','17:30:00','delayed'),
            ('26','21:00:00','21:00:00','delayed'),
            ('28','21:00:00','21:00:00','delayed')]:
            with self.subTest(day=day,clock=clock):
                def epoch(t):
                    return datetime.fromisoformat(f'2026-11-{day}T{t}Z').timestamp()
                period=dict(start=epoch('14:30:00'),end=epoch(end))
                meta=dict(symbol='AMZN',currency='USD',regularMarketPrice=200,
                          regularMarketTime=epoch(clock),currentTradingPeriod={'regular':period})
                at=datetime.fromisoformat('2026-11-29T11:30:00Z')
                row=dict(status='available',url=prefetch.endpoint('AMZN'),retrieved_at=at.isoformat(),
                         text=json.dumps({'chart':{'result':[{'meta':meta}]}}))
                q=prefetch.parse_quote(item,row,at)
                self.assertEqual(q['status'],status)
                self.assertEqual(datetime.fromisoformat(q['quoted_at']).timestamp(),epoch(clock))

    def test_daily_table_uses_european_dates_and_ignores_historical_tables(self):
        for key,rate in [('euribor-3m','2.843'),('euribor-6m','3.131'),('euribor-12m','3.298')]:
            html=f"""<table><tr><td>11/12/2026</td><td class="text-right">{rate} %</td></tr>
                     <tr><td>10/12/2026</td><td>-0,125 %</td></tr></table>
                     <table><tr><td>01/12/2026</td><td>9.999 %</td></tr></table>"""
            quote,issues=self.parse(key,html)
            self.assertEqual((quote['quoted_at'],quote['value']),('2026-12-11',float(rate)))
            self.assertEqual(issues,{})

    def parse(self,key,html):
        at=datetime.fromisoformat('2026-12-14T16:21:00Z')
        row=dict(status='available' if html else 'unavailable',reason='HTTP 503',
                 url=prefetch.endpoint(key),retrieved_at=at.isoformat(),text=html)
        issues={}
        return prefetch.parse_quote(dict(instrument=key,asset_class='rate'),row,at,issues),issues

    def test_euribor_requires_exact_day_first_dates(self):
        def table(day):
            return f'<table><tr><td>{day}</td><td>2.843 %</td></tr></table>'

        for key in prefetch.EURIBOR:
            self.assertEqual(prefetch.euribor_fixing(table('04/12/2026'),key),('2026-12-04',2.843))
            for invalid in ('10/23/2026','2026-12-04','4/12/2026','04/2/2026'):
                with self.subTest(key=key,date=invalid), self.assertRaisesRegex(ValueError,'invalid_fixing_date'):
                    prefetch.euribor_fixing(table(invalid),key)

    def test_expired_calendar_blocks_close_and_records_private_reason(self):
        at=datetime.fromisoformat('2029-01-03T11:30:00Z')
        close=datetime.fromisoformat('2029-01-02T21:00:00Z')
        item=dict(instrument='AMZN',asset_class='equity',currency='USD',market_timezone='America/New_York')
        with self.assertRaisesRegex(ValueError,'NYSE calendar ends in 2028'):
            compose.module('build').validate_us_previous_close(
                dict(item,status='previous_close',quoted_at=close.isoformat()),at.isoformat())
        period=dict(start=close.timestamp()-23400,end=close.timestamp())
        meta=dict(symbol='AMZN',currency='USD',regularMarketPrice=200,regularMarketTime=close.timestamp(),
                  currentTradingPeriod={'regular':period})
        row=dict(status='available',url=prefetch.endpoint('AMZN'),retrieved_at=at.isoformat(),
                 text=json.dumps({'chart':{'result':[{'meta':meta}]}}))
        issues={}
        self.assertEqual(prefetch.parse_quote(item,row,at,issues)['status'],'unavailable')
        self.assertIn('NYSE calendar ends in 2028',issues['AMZN'])

    def test_wrong_tenor_and_conflicting_rows_fail_closed(self):
        row='<tr><td>11/12/2026</td><td>2.843 %</td></tr>'
        for html,reason in [
            ('<h1>6 months Euribor rate</h1><table>'+row+'</table>','tenor_mismatch'),
            ('<table>'+row+row.replace('2.843','2.900')+'</table>','conflicting_fixing'),
            ('<table>'+row.replace('2.843 %','n/a')+'</table>','invalid_rate')]:
            quote,issues=self.parse('euribor-3m',html)
            self.assertEqual(issues,{'euribor-3m':reason})
            self.assertEqual(quote['status'],'unavailable')

    def test_missing_fixing_is_visible_in_private_collection_only(self):
        class Offline:
            def get(self,url):
                return dict(url=url,status='unavailable',reason='HTTP 503')

            def many(self,urls):
                return {u:self.get(u) for u in urls}

        result=prefetch.collect(ROOT,Offline(),AT)
        for key in prefetch.EURIBOR:
            self.assertEqual(result['market_failures'][key],'transport: HTTP 503')
        for quote in result['markets']:
            self.assertNotIn('reason',quote)

    def test_private_rejection_reasons_never_supply_an_undated_rate(self):
        for day,expected in [(None,'transport: HTTP 503'),('','invalid_fixing_date'),
                             ('01/12/2026','stale_observation'),('15/12/2026','future_observation'),
                             ('31/11/2026','invalid_fixing_date')]:
            html=None if day is None else f'<table><tr><td>{day}</td><td>2.0 %</td></tr></table>'
            quote,issues=self.parse('euribor-3m',html)
            self.assertEqual(issues,{'euribor-3m':expected})
            self.assertIsNone(quote['value'])
            self.assertIsNone(quote['quoted_at'])
        self.assertEqual(self.parse('euribor-3m','<html/>')[1],{'euribor-3m':'missing_table'})


class SubmissionTests(unittest.TestCase):
    def test_private_diagnostics_are_absent_from_public_compiler_and_render_inputs(self):
        pack,payload,_=fixture()
        pack=packmod.seal(dict(pack,metrics={'market_failures':{'euribor-3m':'PRIVATE_DIAGNOSTIC'}}))
        payload['research_pack_sha256']=pack['sha256']
        hydrated=packmod.hydrate(payload,pack,ROOT,AT.isoformat(),submission=True)
        edition,articles,files=compose.compile_payload(hydrated,ROOT)
        build=compose.module('build')
        html=build.markets(edition)
        self.assertTrue(html)
        self.assertEqual(set(edition['prefetch_provenance']),{'sha256','prepared_at'})
        for output in [json.dumps([edition,articles]),html,*[data.decode('utf8') for name,data in files.items() if name.endswith('.json')]]:
            self.assertNotIn('market_failures',output)
            self.assertNotIn('PRIVATE_DIAGNOSTIC',output)

    def test_duplicate_urls_and_stale_world_note_are_reported_together(self):
        pack,payload,_=fixture('morning')
        pack=packmod.seal(dict(pack,selection_policy='balanced-v1'))
        payload.update(research_pack_sha256=pack['sha256'],carry_story_ids=[],
                       selection_review={'coverage_notes':{'world':'A redundant explanation for this desk.'}})
        payload['articles']=[dict(story_id=str(i),section='world',change_status='NEW',
                                  analysis_sources=['https://example.org/a']*2) for i in range(4)]
        with self.assertRaises(ValueError) as caught:
            packmod.hydrate(payload,pack,ROOT,AT.isoformat(),submission=True)
        for message in ('duplicate analysis_sources','Remove stale world','cyprus coverage below four'):
            self.assertIn(message,str(caught.exception))

    def test_over_budget_and_selected_exclusion_block_before_writes(self):
        pack,_,_=fixture()
        evidence=dict(access='article_excerpt',excerpt='Evidence',source={'url':'https://example.org/c3'})
        pack=packmod.seal(dict(pack,coverage_policy='auditable-v1',evidence={'e1':evidence},
            candidates=[dict(id='c3',section='world',title='Selected',evidence=[evidence])]))
        ref=pack['baseline']
        text=f"""@Edition v=1 id={pack['edition_id']} published=auto completed=auto baseline={ref['edition_id']}@{ref['fingerprint']}
@Pack sha256={pack['sha256']}
@Tools searches=0 reads=0
@Review version=2 completed=auto
@Executive axis=geopolitics_macro stories=story | Summary
## world
### story | story=story identity=story status=NEW lead=true
@Headline Title
@Fact {'word '*4300}
@Evidence e1
@Exclude candidate=c3 reason="This event was already covered elsewhere."
"""
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'submission.md'
            path.write_text(text,encoding='utf8')
            sealed=path.with_suffix('.json')
            sealed.write_text(json.dumps(pack),encoding='utf8')
            original=compose.module
            real=packmod.hydrate
            view=mock.Mock()
            view.synthesis.return_value='{"id":"c3","section":"world"}'
            loader=packmod.module
            with mock.patch.object(compose,'module',side_effect=lambda n: packmod if n=='research_pack' else original(n)), \
                 mock.patch.object(packmod,'module',side_effect=lambda n: view if n=='context_view' else loader(n)), \
                 mock.patch.object(packmod,'hydrate',side_effect=lambda *a,**kw: real(*a,at=AT.isoformat(),**kw)), \
                 mock.patch.object(compose,'compile_payload') as compile_payload, self.assertRaises(ValueError) as caught:
                compose.compose_edition(path,root=ROOT,research_pack=sealed)
            self.assertIn('exceeds 4000',str(caught.exception))
            self.assertIn('Selected candidate cannot also be excluded: c3',str(caught.exception))
            compile_payload.assert_not_called()
            self.assertEqual(path.read_text(encoding='utf8'),text)
