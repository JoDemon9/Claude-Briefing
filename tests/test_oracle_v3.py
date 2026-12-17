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


class Phase3IntegrationTests(unittest.TestCase):
    def test_midday_only_link_survives_collect_24_request_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'public'
            priv = Path(folder) / 'private'
            (root / 'templates/v2').mkdir(parents=True)
            (root / 'content/editions').mkdir(parents=True)
            for name in ('research-policy.json', 'source-photo-policy.json', 'market-instruments.json'):
                (root / 'templates/v2' / name).write_text((ROOT / 'templates/v2' / name).read_text(encoding='utf-8'), encoding='utf-8')
            feeds = [{'url': 'https://cyprus-mail.com/feed', 'section': 'cyprus', 'publisher': 'Cyprus Mail', 'hosts': ['cyprus-mail.com']},
                     {'url': 'https://reuters.com/feed', 'section': 'world', 'publisher': 'Reuters', 'hosts': ['reuters.com']}]
            (root / 'templates/v2/prefetch-feeds.json').write_text(json.dumps(feeds), encoding='utf-8')
            mid_key = '2026-12-16-midday'
            mid_path = priv / 'runs' / mid_key / 'research_pack.json'
            mid_path.parent.mkdir(parents=True)
            mid_url = 'https://cyprus-mail.com/midday-only-exclusive'
            mid_row = dict(title='Midday exclusive housing ruling', url=mid_url, section='cyprus',
                           access='article_excerpt', source={'publisher': 'Cyprus Mail'},
                           published_at='2026-12-16T09:00:00Z', excerpt='private')
            mid_pack = packmod.seal(dict(version=1, edition_id=mid_key, prepared_at='2026-12-16T10:20:00Z', evidence={'e1': mid_row}))
            mid_path.write_text(json.dumps(mid_pack), encoding='utf-8')
            rss_cy = '<rss><channel>' + ''.join(
                f'<item><title>Cyprus item {i}</title><link>https://cyprus-mail.com/c{i}</link><pubDate>Wed, 16 Dec 2026 14:00:00 +0000</pubDate></item>'
                for i in range(15)) + '</channel></rss>'
            rss_w = '<rss><channel>' + ''.join(
                f'<item><title>World item {i}</title><link>https://reuters.com/w{i}</link><pubDate>Wed, 16 Dec 2026 14:00:00 +0000</pubDate></item>'
                for i in range(15)) + '</channel></rss>'
            body = '<html><body><article><p>' + ('Detailed verified reporting sentence about housing ruling. ' * 6) + '</p></article></body></html>'
            class Client:
                def many(self, urls):
                    out = {}
                    for u in urls:
                        if u == 'https://cyprus-mail.com/feed':
                            out[u] = dict(status='available', text=rss_cy, retrieved_at='2026-12-16T16:00:00Z', url=u)
                        elif u == 'https://reuters.com/feed':
                            out[u] = dict(status='available', text=rss_w, retrieved_at='2026-12-16T16:00:00Z', url=u)
                        else:
                            out[u] = dict(status='available', text=body, retrieved_at='2026-12-16T16:00:00Z', url=u)
                    return out
            packet = dict(edition_id='2026-12-16-evening', as_of='2026-12-16T16:00:00+00:00', stories=[], financial_policy='news-insights-v1', market_alerts=[])
            res = news.collect(root, packet, Client(), datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc), priv)
            self.assertLessEqual(res['metrics']['article_requests'], 24)
            urls = {e['source']['url'] for c in res['candidates'] for e in c['evidence'] if e.get('source')}
            self.assertIn(mid_url, urls)

    def test_fresh_update_same_url_cancels_carry_and_satisfies_priority(self):
        from test_synthesis import fixture as synth_fixture
        spack, spayload, _ = synth_fixture()
        baseline_mod = load('baseline')
        morning_ed = json.loads((ROOT / 'content/editions/2026-12-16-morning.json').read_text(encoding='utf-8'))
        sold = [json.loads((ROOT / 'content' / p).read_text(encoding='utf-8')) for p in morning_ed['articles']]
        ref = {'edition_id': '2026-12-16-morning', 'fingerprint': baseline_mod.fingerprint(morning_ed, sold)}
        spack.update(edition_id='2026-12-16-evening', editorial_profile='oracle-v3', selection_policy='balanced-v1',
                     briefing_policy='depth-markets-v1',
                     baseline=ref, baseline_stories=[dict(story_id=a['story_id'], identity=a['story_identity'],
                     headline=a['headline'], finding=a['summary'], section=a['daily']['section'],
                     published_at=a['published_at']) for a in sold])
        target = sold[0]
        fresh_at = '2026-12-16T18:00:00+00:00'
        spack['prepared_at'] = '2026-12-16T17:30:00+00:00'
        spack['candidates'] = [dict(id='c1', section=target['daily']['section'], title='Updated priority',
                                    priority_required=True,
                                    evidence=[dict(id='e1', access='article_excerpt',
                                                   source=dict(target['sources'][0], retrieved_at=fresh_at),
                                                   title='Updated priority', excerpt='Fresh priority update.')])]
        spack['evidence'] = {'e1': spack['candidates'][0]['evidence'][0]}
        spack = packmod.seal(spack)
        spayload.update(edition_id='2026-12-16-evening', baseline=ref, research_pack_sha256=spack['sha256'],
                        carry_story_ids=[s['story_id'] for s in sold],
                        synthesis_points=[dict(axis='geopolitics_macro', stories=[sold[1]['story_id']], text='Σύνοψη ημέρας.')])
        # Without fresh article, carried story with OLDER retrieved_at cannot cover fresh priority_required
        with self.assertRaisesRegex(ValueError, 'priority candidate c1'):
            packmod.hydrate(spayload, spack, ROOT, fresh_at)
        # With fresh article at same URL, carry is cancelled and fresh article covers priority
        spayload['articles'] = [dict(slug='fresh-upd', story_id='fresh-upd', story_identity='fresh-upd',
                                     section=target['daily']['section'], change_status='NEW',
                                     headline='Νέα εξέλιξη', summary='Νέα ενημέρωση στην ίδια πηγή.',
                                     sources=[dict(target['sources'][0], retrieved_at=fresh_at)])]
        spayload['synthesis_points'] = [dict(axis='geopolitics_macro', stories=['fresh-upd'], text='Σύνοψη ημέρας.')]
        hydrated = packmod.hydrate(spayload, spack, ROOT, fresh_at)
        self.assertNotIn(target['story_id'], hydrated['carry_story_ids'])
        self.assertIn(target['story_id'], hydrated['selection_review']['omitted_stories'])

    def test_evening_without_morning_allows_zero_cross_day_carries(self):
        from test_synthesis import fixture as synth_fixture
        spack, spayload, _ = synth_fixture()
        spack['editorial_profile'] = 'oracle-v3'
        spack['selection_policy'] = 'balanced-v1'
        # Baseline is previous day (2026-10-25), evening is 2026-10-26
        spack['baseline']['edition_id'] = '2026-10-25-evening'
        spack = packmod.seal(spack)
        spayload['research_pack_sha256'] = spack['sha256']
        spayload['baseline'] = spack['baseline']
        spayload['carry_story_ids'] = []
        spayload['articles'] = [dict(slug='new-only', story_id='new-only', story_identity='new-only',
                                     section='world', change_status='NEW', is_lead=True,
                                     headline='Μόνο νέα είδηση', summary='Νέα βραδινή είδηση.',
                                     sources=[dict(publisher='P', url='https://example.com/1',
                                                   published_at=None, retrieved_at=AT.isoformat(), reporting_group='P',
                                                   kind='reporting', access='read', used_for_claims=True)])]
        spayload['synthesis_points'] = [dict(axis='geopolitics_macro', stories=['new-only'], text='Σύνοψη ημέρας.')]
        errors = []
        packmod._apply_evening_auto_carries(spayload, spack, {}, errors)
        self.assertFalse(errors)
        self.assertEqual(spayload['carry_story_ids'], [])
        # Explicit cross-day carry is rejected
        spayload['carry_story_ids'] = [spack['baseline_stories'][0]['story_id']]
        spayload['selection_policy'] = 'balanced-v1'
        packmod._apply_evening_auto_carries(spayload, spack, {}, errors)
        self.assertTrue(any('Cross-day carries' in e for e in errors))

    def test_section_cap_overflow_auto_evicts_old_carries(self):
        from test_synthesis import fixture as synth_fixture
        spack, spayload, sold = synth_fixture()
        spack['edition_id'] = '2026-10-26-evening'
        spack['baseline']['edition_id'] = '2026-10-26-morning'
        spack['editorial_profile'] = 'oracle-v3'
        spayload['edition_id'] = '2026-10-26-evening'
        spayload['baseline'] = spack['baseline']
        cyprus_old = [s for s in sold if s['daily']['section'] == 'cyprus']
        extra_records = []
        while len(cyprus_old) + len(extra_records) < 5:
            idx = len(cyprus_old) + len(extra_records)
            extra = dict(sold[0], id=f'cy-{idx}', story_id=f'cy-{idx}',
                         story_identity=f'cy-{idx}', daily={'section': 'cyprus', 'priority': 10})
            extra_records.append(extra)
        all_old = sold + extra_records
        spack['baseline_stories'] = [dict(story_id=a['story_id'], identity=a['story_identity'],
                                          headline=a['headline'], finding=a['summary'],
                                          section=a['daily']['section'], published_at=a['published_at'])
                                     for a in all_old]
        spack = packmod.seal(spack)
        spayload['research_pack_sha256'] = spack['sha256']
        spayload['carry_story_ids'] = []
        spayload['articles'] = [dict(slug='new-cy', story_id='new-cy', story_identity='new-cy',
                                     section='cyprus', change_status='NEW', is_lead=True,
                                     headline='Νέα Κύπρος', summary='Νέα κυπριακή είδηση.',
                                     sources=[dict(publisher='P', url='https://example.com/cy',
                                                   published_at=None, retrieved_at=AT.isoformat(), reporting_group='P',
                                                   kind='reporting', access='read', used_for_claims=True)])]
        spayload['synthesis_points'] = [dict(axis='cyprus_institutions', stories=['new-cy'], text='Κύπρος.')]
        old_map = {a['story_id']: a for a in all_old}
        errors = []
        packmod._apply_evening_auto_carries(spayload, spack, old_map, errors)
        self.assertFalse(errors)
        kept_cy = [sid for sid in spayload['carry_story_ids'] if old_map[sid]['daily']['section'] == 'cyprus']
        self.assertEqual(len(kept_cy), 4)  # 4 carried + 1 new = 5 cap
        self.assertTrue(spayload['selection_review']['omitted_stories'])

    def test_dedup_preserves_revised_body_and_drops_exact_body_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'public'
            priv = Path(folder) / 'private'
            (root / 'templates/v2').mkdir(parents=True)
            (root / 'content/editions').mkdir(parents=True)
            for name in ('research-policy.json', 'source-photo-policy.json', 'market-instruments.json'):
                (root / 'templates/v2' / name).write_text((ROOT / 'templates/v2' / name).read_text(encoding='utf-8'), encoding='utf-8')
            feeds = [{'url': 'https://reuters.com/feed', 'section': 'world', 'publisher': 'Reuters', 'hosts': ['reuters.com']}]
            (root / 'templates/v2/prefetch-feeds.json').write_text(json.dumps(feeds), encoding='utf-8')
            import hashlib
            old_body_text = 'European Central Bank officials kept policy rates unchanged today. ' * 6
            old_sha = hashlib.sha256(old_body_text.strip().encode()).hexdigest()
            (priv / 'news-state.json').parent.mkdir(parents=True, exist_ok=True)
            (priv / 'news-state.json').write_text(json.dumps({
                'https://reuters.com/ecb-1': {'sha256': old_sha, 'retrieved_at': '2026-12-16T07:05:00+00:00'}
            }), encoding='utf-8')
            rss = ('<rss><channel>'
                   '<item><title>ECB holds rates steady</title><link>https://reuters.com/ecb-1</link><pubDate>Wed, 16 Dec 2026 07:00:00 +0000</pubDate></item>'
                   '<item><title>ECB press conference copy</title><link>https://reuters.com/ecb-syndicated</link><pubDate>Wed, 16 Dec 2026 07:00:00 +0000</pubDate></item>'
                   '<item><title>ECB holds rates steady</title><link>https://reuters.com/ecb-revised</link><pubDate>Wed, 16 Dec 2026 14:00:00 +0000</pubDate></item>'
                   '</channel></rss>')
            old_html = '<html><body><article><p>' + old_body_text + '</p></article></body></html>'
            revised_html = '<html><body><article><p>' + ('European Central Bank announced a surprise emergency liquidity facility after the afternoon meeting. ' * 6) + '</p></article></body></html>'
            class Client:
                def many(self, urls):
                    out = {}
                    for u in urls:
                        txt = rss if u.endswith('/feed') else (revised_html if u.endswith('/ecb-revised') else old_html)
                        out[u] = dict(status='available', text=txt, retrieved_at='2026-12-16T16:00:00Z', url=u)
                    return out
            packet = dict(edition_id='2026-12-16-evening', as_of='2026-12-16T16:00:00+00:00',
                          stories=[dict(story_id='ecb', headline='ECB holds rates steady', published_at='2026-12-16T07:00:00Z',
                                        available_at='2026-12-16T07:10:00Z',
                                        sources=[dict(url='https://reuters.com/ecb-1', retrieved_at='2026-12-16T07:10:00Z')])],
                          financial_policy='news-insights-v1', market_alerts=[])
            res = news.collect(root, packet, Client(), datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc), priv)
            kept_urls = {e['source']['url'] for c in res['candidates'] for e in c['evidence'] if e.get('source')}
            self.assertIn('https://reuters.com/ecb-revised', kept_urls)
            self.assertNotIn('https://reuters.com/ecb-1', kept_urls)
            self.assertNotIn('https://reuters.com/ecb-syndicated', kept_urls)

    def test_aware_timestamps_and_slug_collision_on_auto_carry(self):
        from test_synthesis import fixture as synth_fixture
        spack, spayload, _ = synth_fixture()
        baseline_mod = load('baseline')
        morning_ed = json.loads((ROOT / 'content/editions/2026-12-16-morning.json').read_text(encoding='utf-8'))
        sold = [json.loads((ROOT / 'content' / p).read_text(encoding='utf-8')) for p in morning_ed['articles']]
        ref = {'edition_id': '2026-12-16-morning', 'fingerprint': baseline_mod.fingerprint(morning_ed, sold)}
        # Test slug collision auto-eviction
        colliding_slug = sold[0]['id']
        spack.update(edition_id='2026-12-16-evening', editorial_profile='oracle-v3', selection_policy='balanced-v1',
                     baseline=ref, baseline_stories=[dict(story_id=a['story_id'], identity=a['story_identity'],
                     headline=a['headline'], finding=a['summary'], section=a['daily']['section'],
                     published_at=a['published_at']) for a in sold])
        spack = packmod.seal(spack)
        spayload.update(edition_id='2026-12-16-evening', baseline=ref, research_pack_sha256=spack['sha256'],
                        carry_story_ids=[],
                        articles=[dict(slug=colliding_slug, story_id='different-story-id', story_identity='different-story-id',
                                       section='world', change_status='NEW', is_lead=True,
                                       headline='Νέο άρθρο με ίδιο slug', summary='Δοκιμή σύγκρουσης slug.',
                                       sources=[dict(publisher='P', url='https://example.com/diff', published_at=None,
                                                     retrieved_at='2026-12-16T18:00:00+00:00', reporting_group='P',
                                                     kind='reporting', access='read', used_for_claims=True)])],
                        synthesis_points=[dict(axis='geopolitics_macro', stories=['different-story-id'], text='Σύνοψη.')])
        old_map = {a['story_id']: a for a in sold}
        errors = []
        packmod._apply_evening_auto_carries(spayload, spack, old_map, errors)
        self.assertFalse(errors)
        self.assertNotIn(sold[0]['story_id'], spayload['carry_story_ids'])
        self.assertIn(sold[0]['story_id'], spayload['selection_review']['omitted_stories'])
        # Test aware datetime comparison: 09:00+02:00 (07:00Z) is older than 08:00+00:00
        old_with_offset = dict(sold[0], sources=[dict(sold[0]['sources'][0], retrieved_at='2026-12-16T09:00:00+02:00')])
        spack['briefing_policy'] = 'depth-markets-v1'
        spack['prepared_at'] = '2026-12-16T17:30:00+00:00'
        spack['candidates'] = [dict(id='c1', section=sold[0]['daily']['section'], title='Tz priority',
                                    priority_required=True,
                                    evidence=[dict(id='e1', access='article_excerpt',
                                                   source=dict(sold[0]['sources'][0], retrieved_at='2026-12-16T08:00:00+00:00'),
                                                   title='Tz priority', excerpt='Newer UTC.')])]
        spack['evidence'] = {'e1': spack['candidates'][0]['evidence'][0]}
        spack = packmod.seal(spack)
        tz_payload = dict(spayload, articles=[], carry_story_ids=[sold[0]['story_id']],
                          research_pack_sha256=spack['sha256'],
                          synthesis_points=[dict(axis='geopolitics_macro', stories=[sold[0]['story_id']], text='Σύνοψη.')])
        with self.assertRaisesRegex(ValueError, 'priority candidate c1'):
            markets.hydrate(tz_payload, spack, {sold[0]['story_id']: old_with_offset})

    def test_evening_insights_and_sport_brief_preserve_references(self):
        pack, payload, _ = current()
        pack['editorial_profile'] = 'oracle-v3'
        pack['data']['sports']['briefing_policy'] = 'intelligence-v1'
        pack['evidence']['es1'] = dict(id='es1', access='article_excerpt', sports_lane='omonoia',
                                       title='Omonoia', excerpt='Omonoia wins.',
                                       source=dict(publisher='Kerkida', url='https://kerkida.net/o', published_at=None,
                                                   retrieved_at=AT.isoformat(), reporting_group='Kerkida',
                                                   kind='reporting', access='read', used_for_claims=True))
        pack = packmod.seal(pack)
        payload['research_pack_sha256'] = pack['sha256']
        payload['financial_briefs'][0]['reported'] = 'Η Alphabet ανακοίνωσε υψηλότερες δαπάνες.'
        payload['sport_briefs'] = {'omonoia': dict(evidence=['es1'], changed='Νίκη Ομόνοιας',
                                                   meaning='Άνοδος στη βαθμολογία', watch='Επόμενο ντέρμπι')}
        hydrated = packmod.hydrate(payload, pack, ROOT, AT.isoformat())
        self.assertEqual(len(hydrated['financial_insights']), 1)
        self.assertIn('omonoia', hydrated['sports']['briefings'])

    def test_workflow_examples_parse_and_scope_gemini_env(self):
        import yaml
        prep = yaml.safe_load((ROOT / 'deployment/private-prepare-synthesis.yml.example').read_text(encoding='utf-8'))
        self.assertIn('prepare', prep['jobs'])
        self.assertIn('backup', prep['jobs'])
        cron = (prep.get('on') or prep[True])['schedule'][0]['cron']
        self.assertIn('3-6', cron)
        self.assertIn('15-18', cron)
        sub = yaml.safe_load((ROOT / 'deployment/private-submit-synthesis.yml.example').read_text(encoding='utf-8'))
        compile_step = next(s for s in sub['jobs']['compile']['steps'] if s.get('id') == 'compile')
        for var in ('GEMINI_API_KEY', 'GEMINI_MODEL', 'BACKUP'):
            self.assertIn(var, compile_step.get('env', {}))


class Phase4ReadingExperienceTests(unittest.TestCase):
    def test_v3_hierarchy_url_photo_preservation_and_legacy_archive_build(self):
        import shutil
        from urllib.parse import urljoin, urlsplit
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            shutil.copytree(ROOT / 'templates', tmp / 'templates')
            shutil.copyfile(ROOT / 'BRIEFING_SPEC.md', tmp / 'BRIEFING_SPEC.md')
            (tmp / 'content/editions').mkdir(parents=True)
            (tmp / 'content/articles').mkdir(parents=True)
            (tmp / 'content/legacy-editions.json').write_text('[]', encoding='utf-8')
            shutil.copytree(ROOT / 'docs/assets', tmp / 'docs/assets')
            (tmp / 'docs/data').mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / 'docs/data/edition-contracts.json', tmp / 'docs/data/edition-contracts.json')

            pack, payload, _ = current()
            pack['editorial_profile'] = 'oracle-v3'
            pack = packmod.seal(pack)
            payload['research_pack_sha256'] = pack['sha256']
            data = packmod.hydrate(payload, pack, ROOT, AT.isoformat())
            v3_ed, v3_arts, _ = compose.compile_payload(data, ROOT)

            old_urls = []
            for prefix in ('2026-10-14-', '2026-10-24-'):
                for p in sorted((ROOT / 'content/editions').glob(prefix + '*.json')):
                    ed = json.loads(p.read_text(encoding='utf-8'))
                    old_urls.append(ed['url'])
                    shutil.copyfile(p, tmp / 'content/editions' / p.name)
                    for ap in ed['articles']:
                        src = ROOT / 'content' / ap
                        dst = tmp / 'content' / ap
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(src, dst)
                        art = json.loads(src.read_text(encoding='utf-8'))
                        im = art.get('image')
                        if im and im.get('url') and not im['url'].startswith(('https://', 'data:')):
                            isrc = ROOT / 'docs' / im['url']
                            idst = tmp / 'docs' / im['url']
                            if isrc.exists():
                                idst.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copyfile(isrc, idst)

            (tmp / 'content/editions' / f"{v3_ed['id']}.json").write_text(json.dumps(v3_ed, ensure_ascii=False, indent=2), encoding='utf-8')
            for a in v3_arts:
                dst = tmp / 'content' / f"articles/{v3_ed['id']}/{a['id']}.json"
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(json.dumps(a, ensure_ascii=False, indent=2), encoding='utf-8')
                im = a.get('image')
                if im and im.get('url') and not im['url'].startswith(('https://', 'data:')):
                    isrc = ROOT / 'docs' / im['url']
                    idst = tmp / 'docs' / im['url']
                    if isrc.exists():
                        idst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(isrc, idst)

            build.build(tmp)
            for page_rel in old_urls + [v3_ed['url'], f"daily/{v3_ed['date']}.html", 'daily/2026-10-14.html', 'daily/2026-10-24.html']:
                page_path = tmp / 'docs' / page_rel
                self.assertTrue(page_path.is_file(), f'Missing rendered page: {page_rel}')
                doc = BeautifulSoup(page_path.read_text(encoding='utf-8'), 'html.parser')
                for node in doc.select('img[src], link[href], script[src]'):
                    val = node.get('src') or node.get('href')
                    if not val or val.startswith(('http://', 'https://', 'data:', '#')):
                        continue
                    resolved = urlsplit(urljoin('https://example.com/' + page_rel, val)).path.lstrip('/')
                    self.assertTrue((tmp / 'docs' / resolved).is_file(), f'Broken asset {val} in {page_rel}')
                for anchor in doc.select('a[href]'):
                    href = anchor['href']
                    if href.startswith(('http://', 'https://', 'data:', '#', 'mailto:', 'tel:')):
                        continue
                    resolved = urlsplit(urljoin('https://example.com/' + page_rel, href)).path.lstrip('/')
                    if resolved.startswith('articles/'):
                        self.assertTrue((tmp / 'docs' / resolved).is_file(), f'Broken article link {href} in {page_rel}')

            v3_doc = BeautifulSoup((tmp / 'docs' / v3_ed['url']).read_text(encoding='utf-8'), 'html.parser')
            section_ids = [n.get('id') for n in v3_doc.select('main > section, main > details')]
            self.assertLess(section_ids.index('opportunities'), section_ids.index('world'))
            self.assertLess(section_ids.index('world'), section_ids.index('cyprus'))
            self.assertTrue(v3_doc.select('.personal-dossier'))
            panel_doc = BeautifulSoup(build.edition_panels(dict(v3_ed, panels=[{'id': 'tech-watch', 'heading': 'Τεχνολογία', 'paragraphs': ['Σημείωση'], 'sources': []}])), 'html.parser')
            self.assertTrue(panel_doc.select('details.panel-details'))

            v3_daily = BeautifulSoup((tmp / 'docs' / f"daily/{v3_ed['date']}.html").read_text(encoding='utf-8'), 'html.parser')
            daily_ids = [n.get('id') for n in v3_daily.select('main > section, main > details')]
            self.assertLess(daily_ids.index('opportunities'), daily_ids.index('world'))
            self.assertLess(daily_ids.index('world'), daily_ids.index('cyprus'))

    def test_legacy_edition_missing_v3_fields_graceful_degradation(self):
        daily = load('daily')
        edition = json.loads((ROOT / 'content/editions/2026-10-14-evening.json').read_text(encoding='utf-8'))
        articles = [json.loads((ROOT / 'content' / p).read_text(encoding='utf-8')) for p in edition['articles']]
        for key in ('editorial_profile', 'executive_scan', 'delta_log', 'fast_wire', 'availability_notes',
                    'market_movers', 'financial_insights', 'reading_review', 'daily'):
            edition.pop(key, None)
        edition['opportunities'] = None
        edition['panels'] = None
        for a in articles:
            a.pop('daily', None)
        self.assertEqual(build.edition_scan(edition), '')
        self.assertEqual(build.edition_panels(edition), '')
        markets_html = build.markets(edition)
        self.assertIn('id="markets"', markets_html)
        dossier_html = grants.dossier(build, edition, articles, edition['opportunities'])
        self.assertIn('Ο φάκελός μου', dossier_html)
        card_html = build.card(edition, articles[0])
        self.assertIn(articles[0]['url'], card_html)
        if articles[0].get('image'):
            self.assertIn(articles[0]['image']['url'], card_html)
        model = daily.compose(edition['date'], [(edition, articles)])
        daily_html = daily.render(build, model, [(edition, articles)])
        self.assertIn('id="main"', daily_html)


class Phase5AuditRegressionTests(unittest.TestCase):
    def test_expired_greek_deadline_cannot_remain_open_or_actionable(self):
        ed = json.loads((ROOT / 'content/editions/2026-12-14-evening.json').read_text(encoding='utf-8'))
        eic = next(o for o in ed['opportunities'] if o['id'] == 'eu-eic-accelerator-2026')
        self.assertTrue(grants.expired_at(eic, '2026-12-14'))
        with self.assertRaises(ValueError):
            grants.validate([eic], edition_date='2026-12-14')
        demoted = grants.demote_expired(dict(eic), '2026-12-14')
        self.assertEqual(demoted['status'], 'needs_verification')
        for field in ('title', 'action', 'change_note', 'deadline_note'):
            self.assertNotIn('4 Νοεμβρίου', demoted.get(field, ''))
            self.assertNotIn('4/11', demoted.get(field, ''))
            self.assertNotIn('γύρο Νοεμβρίου', demoted.get(field, ''))
        grants.validate([demoted], edition_date='2026-12-14')
        dossier_html = grants.dossier(build, dict(ed, date='2026-12-14'), [], [demoted])
        self.assertNotIn('Δέχεται αιτήσεις', dossier_html)
        self.assertNotIn('4 Νοεμβρίου', dossier_html)

    def test_v3_evening_hides_unchanged_cards_in_closed_details(self):
        import shutil
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            shutil.copytree(ROOT / 'templates', tmp / 'templates')
            shutil.copyfile(ROOT / 'BRIEFING_SPEC.md', tmp / 'BRIEFING_SPEC.md')
            (tmp / 'content/editions').mkdir(parents=True)
            (tmp / 'content/articles').mkdir(parents=True)
            (tmp / 'content/legacy-editions.json').write_text('[]', encoding='utf-8')
            shutil.copytree(ROOT / 'docs/assets', tmp / 'docs/assets')
            (tmp / 'docs/data').mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / 'docs/data/edition-contracts.json', tmp / 'docs/data/edition-contracts.json')

            pack, payload, _ = current()
            pack['editorial_profile'] = 'oracle-v3'
            pack = packmod.seal(pack)
            payload['research_pack_sha256'] = pack['sha256']
            data = packmod.hydrate(payload, pack, ROOT, AT.isoformat())
            ed, arts, _ = compose.compile_payload(data, ROOT)
            for a in arts:
                a['change_status'] = 'NEW'
                a.setdefault('delta_update', a['summary'])
                a.pop('baseline_origin', None)
            baseline_mod = load('baseline')
            m_ed = dict(ed, id=f"{ed['date']}-morning", type='morning', edition_mode='morning_scan', url=f"morning/{ed['date']}.html",
                        published_at='2026-10-26T05:30:00+00:00', editorial_completed_at='2026-10-26T05:25:00+00:00',
                        articles=[f"articles/{ed['date']}-morning/{a['id']}.json" for a in arts])
            m_ed.pop('baseline', None)
            m_ed.pop('synthesis_profile', None)
            m_ed.pop('financial_policy', None)
            m_ed.pop('financial_insights', None)
            m_arts = [dict(a, edition_id=m_ed['id'], url=f"articles/{m_ed['id']}/{a['id']}.html",
                           published_at='2026-10-26T05:30:00+00:00', updated_at='2026-10-26T05:25:00+00:00') for a in arts]
            (tmp / 'content/editions' / f"{m_ed['id']}.json").write_text(json.dumps(m_ed, ensure_ascii=False), encoding='utf-8')
            for a in m_arts:
                p = tmp / 'content' / f"articles/{m_ed['id']}/{a['id']}.json"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(a, ensure_ascii=False), encoding='utf-8')
            fp = baseline_mod.fingerprint(m_ed, m_arts)
            ref = {'edition_id': m_ed['id'], 'fingerprint': fp}
            ed['type'] = 'evening'
            ed['edition_mode'] = 'evening_synthesis'
            ed['url'] = f"evening/{ed['date']}.html"
            ed['baseline'] = ref
            ed['technology_briefing'] = [{'story_id': arts[5]['story_id'], 'url': arts[5]['url'], 'headline': arts[5]['headline']}]
            ed.pop('synthesis_profile', None)
            for a in arts[5:]:
                a['change_status'] = 'UNCHANGED'
                a['baseline_origin'] = ref
                a.pop('delta_update', None)
                m_match = next(x for x in m_arts if x['story_id'] == a['story_id'])
                a['published_at'] = m_match['published_at']
                a['updated_at'] = m_match['updated_at']
            (tmp / 'content/editions' / f"{ed['id']}.json").write_text(json.dumps(ed, ensure_ascii=False), encoding='utf-8')
            for a in arts:
                p = tmp / 'content' / f"articles/{ed['id']}/{a['id']}.json"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(a, ensure_ascii=False), encoding='utf-8')
                im = a.get('image')
                if im and im.get('url') and not im['url'].startswith(('https://', 'data:')):
                    isrc = ROOT / 'docs' / im['url']
                    idst = tmp / 'docs' / im['url']
                    if isrc.exists():
                        idst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(isrc, idst)
            build._render(tmp)
            doc = BeautifulSoup((tmp / 'docs' / ed['url']).read_text(encoding='utf-8'), 'html.parser')
            unchanged_box = doc.select_one('details#unchanged-morning')
            self.assertIsNotNone(unchanged_box)
            self.assertNotIn('open', unchanged_box.attrs)
            self.assertIsNotNone(unchanged_box.select_one(f"#{arts[5]['id']}"))
            main_cards = [c.get('id') for c in doc.select('main .newscard') if c.find_parent('details', id='unchanged-morning') is None]
            self.assertNotIn(arts[5]['id'], main_cards)
            unchanged_box.decompose()
            main_text = doc.select_one('main').get_text(' ', strip=True)
            for ua in arts[5:]:
                self.assertNotIn(ua['headline'], main_text)

    def test_financial_validator_rejects_unsupported_comparative_and_cross_day_duplicate(self):
        pack, payload, _ = current()
        pack['editorial_profile'] = 'oracle-v3'
        pack = packmod.seal(pack)
        payload['research_pack_sha256'] = pack['sha256']
        data = packmod.hydrate(payload, pack, ROOT, AT.isoformat())
        ed, _, _ = compose.compile_payload(data, ROOT)
        ed['financial_insights'][0]['statistics'] = []
        ed['financial_insights'][0]['reported'] = 'Η Alphabet υστέρησε έναντι του Nasdaq στις τελευταίες συνεδριάσεις.'
        with self.assertRaisesRegex(ValueError, 'Comparative performance claim requires supporting statistics'):
            finance.validate(ed)

        # Cross-day duplicate rejection
        ed2, _, _ = compose.compile_payload(data, ROOT)
        ed2['baseline'] = {'edition_id': '2026-10-25-evening', 'fingerprint': '0' * 64}
        with self.assertRaisesRegex(ValueError, 'Cross-day duplicate financial insight'):
            finance.validate(ed2, baseline_insights=ed2['financial_insights'])
