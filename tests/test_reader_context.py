"""Reader context is constrained to information known at publication."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('context_build', ROOT/'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
reader, ranking = build.reader_modules()
grants = build.load_module('opportunities')
incremental = build.load_module('incremental')


class ContextTests(unittest.TestCase):
    def test_syndication_unread_context_and_unattributed_sources(self):
        source = dict(publisher='Daily', kind='wire', reporting_group='Reuters',
                      used_for_claims=True, access='read')
        sources = [source, dict(source, publisher='News', reporting_group='REUTERS'),
                   dict(source, kind='context', reporting_group='Reference'),
                   dict(source, access='blocked', reporting_group='Blocked'),
                   dict(source, used_for_claims=False, reporting_group='Unused'),
                   dict(source, publisher='Unknown', reporting_group=None)]
        article = dict(sources=sources, evidence_note='Reviewed <limit>')
        label, html = reader.evidence(article, ranking, build.esc)
        self.assertIn('Μία', label)
        self.assertIn('κοινή προέλευση', html)
        self.assertIn('Πρακτορείο', html)
        self.assertIn('Δεν τεκμηριώνεται δεύτερη', html)
        self.assertIn('Reviewed &lt;limit&gt;', html)
        self.assertNotRegex(html, 'Reference|Blocked|Unused|Unknown|evidence-watch')
        sources.append(dict(source, kind='primary', publisher='City', reporting_group='City'))
        label, html = reader.evidence(article, ranking, build.esc, 'next')
        self.assertTrue(label.startswith('2 '))
        self.assertIn('Πρωτογενής', html)
        self.assertIn('href="#next"', html)
        self.assertIn('Δεν επιβεβαιώνουν απαραίτητα', html)

    def test_registry_cutoff_aliases_and_explicit_connections(self):
        records, stories = [], {}
        for day, sid, status in [(1,'city','NEW'), (2,'city','CORRECTION'), (3,'city','UNCHANGED'),
                                 (3,'other','NEW'), (3,'unlinked','NEW'), (4,'city','UPDATED')]:
            key = f'{sid}-{day}'
            ed = dict(id=key, type='morning', date=f'2026-12-0{day}', timezone='Asia/Nicosia',
                      published_at=f'2026-12-0{day}T08:00:00+02:00', intelligence_contract=1)
            article = dict(id=key, url=key+'.html', headline='Same headline', change_status=status,
                           related_story_ids=['other','old'] if sid=='city' else [])
            stories.setdefault(sid, []).append(dict(edition_id=key, article_id=key))
            records.append((ed, [article]))
        archive = reader.Archive(dict(stories=stories, aliases={'old':'city'}), reversed(records))
        html = archive.render(build, 'old', records[2][0])
        doc = BeautifulSoup(html, 'html.parser')
        self.assertEqual([a['href'] for a in doc.select('a')], ['../city-1.html','../city-2.html',
                                                                '../city-3.html','../other-3.html'])
        self.assertIn('Πρώτη αναφορά', doc.select('ol li')[0].text)
        self.assertIn('Διόρθωση · Τελευταία μεταβολή', doc.select('ol li')[1].text)
        self.assertIn('Χωρίς αλλαγή', doc.select('ol li')[2].text)
        self.assertNotIn('Διόρθωση', archive.render(build, 'city', records[0][0]))

    def test_correcting_an_earlier_day_invalidates_later_histories_only(self):
        editions = {key: dict(date='2026-12-0'+key, history=key!='2', published=True,
                              type='evening') for key in '1234'}
        cache = dict(inputs=dict(common='same', editions=editions), outputs={})
        now = dict(common='same', editions={**editions,'2':dict(editions['2'], fingerprint='changed')})
        with tempfile.TemporaryDirectory() as folder, patch.object(incremental, 'inputs', return_value=now):
            work = Path(folder)/'.work'
            work.mkdir()
            (work/'build-cache.json').write_text(json.dumps(cache), encoding='utf8')
            self.assertEqual(incremental.affected(Path(folder), None, True), {'2','3','4'})

    def test_only_verified_current_deadlines_are_actionable_and_archive_is_complete(self):
        ed = build.read(ROOT/'content/editions/2026-12-14-evening.json')
        record = next(r for r in ed['opportunities'] if r['status']=='open' and r['deadline'])
        grant = dict(record, title='Example', deadline_note='Example', deadline=ed['date'], review_due=False)
        archived = [dict(grant, id=f'old-{i}', review_due=True) for i in range(7)]
        archived.append(dict(grant, id='ended', deadline=ed['published_at']))
        doc = BeautifulSoup(grants.dossier(build, ed, [], [*archived, grant]), 'html.parser')
        self.assertEqual(len(doc.select('.opportunity-apply')), 1)
        self.assertEqual(len(doc.select('[data-current-call] .opportunity-apply')), 1)
        self.assertEqual(len(doc.select('.opportunity-watch [data-follow-program] time')), 8)
        self.assertIn('Έληξε', doc.select_one('#opportunity-ended [data-program-status]').text)
        self.assertEqual(len(doc.select('.opportunity-watch a[href^="https://"]')), 8)
        self.assertFalse(doc.select('.opportunity-watch[open],.opportunity-watch .opportunity-apply'))

    def test_dossier_keyboard_persistence_navigation_and_storage_denied(self):
        model = build.read(ROOT/'docs/data/days/2026-12-27.json')
        bundles = []
        for record in model['editions']:
            ed = build.read(ROOT/'content/editions'/(record['id']+'.json'))
            bundles.append((ed, [build.read(ROOT/'content'/p) for p in ed['articles']]))
        registry = build.read(ROOT/'docs/data/story-registry.json')
        ids = {e['id'] for e, _ in bundles}
        registry['stories'] = {key:[ref for ref in refs if ref['edition_id'] in ids]
                               for key, refs in registry['stories'].items()}
        b = SimpleNamespace(**vars(build), archive=reader.Archive(registry, bundles))
        html = build.load_module('daily').render(b, model, bundles)

        def route(r):
            path = urlsplit(r.request.url).path.removeprefix('/Claude-Briefing/')
            if path == model['url']:
                return r.fulfill(body=html, content_type='text/html; charset=utf-8')
            asset = ROOT/'docs'/path
            if path in ('assets/reading.js','assets/newspaper-ui.css'):
                asset = ROOT/'templates/v2'/Path(path).name
            if path.startswith('assets/') and asset.is_file():
                return r.fulfill(path=str(asset))
            return r.abort()

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width':320,'height':660}, reduced_motion='reduce')
            page.route('**/*', route)
            page.set_default_timeout(4000)
            page.goto(build.BASE+model['url'])
            self.assertEqual(page.locator('.coverage-history').count(), 14)
            self.assertEqual(page.locator('.evidence-guide').count(), 14)
            panel = page.locator('[data-follow-panel]')
            self.assertFalse(panel.locator('input:checked').count())
            panel.locator('summary').press('Enter')
            panel.locator('input[value="tag:cyprus"]').press('Space')
            panel.locator('input[value^="call:"]').first.press('Space')
            self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
            page.reload()
            self.assertEqual(panel.locator('input:checked').count(), 2)
            matches = panel.locator('[data-follow-list] li a')
            self.assertGreater(matches.count(), 1)
            # The morning-only Cyprus item is still in the day, below the two evening changes.
            self.assertEqual(panel.locator('[data-follow-list] li span').all_text_contents()[:3],
                             ['Νέο','Νέο','Στην έκδοση'])
            self.assertTrue(matches.last.get_attribute('href').startswith('#opportunity-'))
            # One focus handoff per activation, including the same fragment twice.
            matches.last.evaluate("""a=>{
                const target=document.getElementById(a.hash.slice(1));
                const focus=target.focus.bind(target);
                window.focusCalls=0;
                target.focus=(...args)=>{window.focusCalls++;return focus(...args)};
            }""")
            matches.last.press('Enter')
            page.wait_for_selector('.opportunity-watch[open] [data-follow-program]:focus')
            page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
            self.assertEqual(page.evaluate('window.focusCalls'), 1)
            matches.last.press('Enter')
            page.wait_for_selector('.opportunity-watch[open] [data-follow-program]:focus')
            self.assertEqual(page.evaluate('window.focusCalls'), 2)
            panel.locator('summary').press('Enter')
            panel.locator('[data-follow-clear]').press('Enter')
            self.assertIsNone(page.evaluate("localStorage.getItem('oracle:follows:v1')"))
            page.add_init_script("Object.defineProperty(window,'localStorage',{get(){throw Error()}})")
            page.reload()
            panel.locator('summary').press('Enter')
            panel.locator('input[value="tag:cyprus"]').press('Space')
            self.assertIn('μόνο για αυτή', panel.locator('[role=status]').text_content())
            self.assertGreater(matches.count(), 0)
            self.assertEqual(page.locator('[data-intelligence-story]:visible').count(), 14)
            browser.close()
