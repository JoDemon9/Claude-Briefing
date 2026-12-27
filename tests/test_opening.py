"""The front page reuses reviewed records without a new synthesis."""
import importlib.util
from pathlib import Path
from urllib.parse import urlsplit
import unittest
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('opening_build', ROOT/'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
daily = build.load_module('daily')
opening = build.load_module('opening')


class OpeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = build.read(ROOT/'docs/data/days/2026-12-27.json')
        bundles = []
        for record in cls.model['editions']:
            edition = build.read(ROOT/'content/editions'/(record['id']+'.json'))
            bundles.append((edition, [build.read(ROOT/'content'/p) for p in edition['articles']]))
        cls.morning, (cls.edition, cls.articles) = bundles
        cls.doc = BeautifulSoup(daily.render(build,cls.model,bundles),'html.parser')

    def test_lead_precedes_one_linked_mixed_desk_overview(self):
        doc = self.doc
        lead = self.articles[0]
        self.assertEqual(doc.select_one('.lead-reader')['href'],'../'+lead['url']+'?from=daily/2026-12-27.html')
        self.assertEqual(doc.select_one('.front-lead time')['datetime'],lead['published_at'])
        self.assertIn(lead['second_order_effects'],doc.select_one('.lead-impact').text)
        self.assertEqual(doc.text.count(lead['second_order_effects']),1)
        self.assertTrue(doc.select_one('.front-lead + .opening-updates'))
        self.assertFalse(doc.select('.scan-col'))
        self.assertNotIn(opening.EMPTY_AXIS,doc.text)
        self.assertIn(self.edition['availability_notes'][0],doc.select_one('.availability-notes').text)
        for point, row in zip(self.model['overview']['points'],doc.select('#summary li'),strict=True):
            self.assertEqual(doc.text.count(point['text']),1)
            self.assertEqual([doc.select_one(a['href'])['data-story-id'] for a in row.select('a')],point['story_ids'])
        self.assertEqual([s.text for s in doc.select('#summary .opening-link span')],['Διεθνή','Κύπρος'])

    def test_headline_only_archive_points_are_linked_once_and_survive_missing_targets(self):
        ed=build.read(ROOT/'content/editions/2026-12-19-evening.json')
        points=opening.edition_points(ed)
        articles=[build.read(ROOT/'content'/path) for path in ed['articles']]
        targets={a['story_id']:(a,'../'+a['url']) for a in articles}
        for links in (targets,{}):
            doc=BeautifulSoup(opening.overview(build,points,links),'html.parser')
            self.assertEqual(len(doc.select('.opening-link')),2 if links else 0)
            for point in points:
                self.assertEqual(doc.text.count(point['text']),1)

    def test_six_reviewed_changes_reach_the_exact_card_and_evidence(self):
        rows = self.doc.select('li[data-update-story]')
        self.assertEqual(len(rows),6)
        self.assertEqual(len(self.doc.select('.opening-updates > ol > li')),3)
        self.assertEqual(len(self.doc.select('.opening-more li')),3)
        self.assertCountEqual([row.p.text for row in rows],self.edition['delta_log'])
        for row in rows:
            card = self.doc.select_one(row.select_one('.opening-link')['href'])
            self.assertEqual(card['data-story-id'],row['data-update-story'])
            self.assertEqual(self.doc.text.count(row.p.text),1)
            proof = self.doc.select_one(row.select_one('.opening-evidence')['href'])
            self.assertIs(proof.find_parent('article'),card)
            self.assertTrue(proof.select('.source-item a'))
            old = row.select_one('.opening-before')
            if card['data-change-status']=='UPDATED':
                previous = next(a for a in self.morning[1] if a['story_id']==row['data-update-story'])
                self.assertEqual(old.a['href'],'../'+previous['url'])
                self.assertIn(previous['summary'],old.text)
            else:
                self.assertIsNone(old)

    def test_ambiguous_notes_stay_unassigned_and_corrections_are_separate(self):
        first,second,third=self.articles[:3]
        articles=[dict(first,change_status='CORRECTION'),second,dict(third,delta_update=second['delta_update'])]
        edition=dict(self.edition,delta_log=[first['delta_update'],second['delta_update'],'Άλλη καταχώριση.'])
        targets={a['story_id']:(a,'#'+a['id']) for a in articles}
        html=opening.developments(build,edition,articles,articles[0],targets,[])
        doc=BeautifulSoup(html,'html.parser')
        self.assertEqual(doc.h2.text,'Διορθώσεις')
        self.assertEqual(len(doc.select('[data-update-story]')),1)
        self.assertEqual(doc.select_one('.opening-link')['href'],'#'+first['id'])
        self.assertEqual([i.text for i in doc.select('li:not([data-update-story])')],edition['delta_log'][1:])

    def test_independent_markets_and_availability_survive_old_joined_scans(self):
        points=[{'text':p} for p in ('Πρώτο.', 'Δεύτερο.', 'Τρίτο.')]
        scan=dict(geopolitics_macro='Πρώτο. Τρίτο.',cyprus_institutions=opening.EMPTY_AXIS,
                  markets_tech='Ανεξάρτητη οικονομική ενημέρωση.',day_catalysts=['Ανακοίνωση.'])
        html=opening.extras(build,dict(executive_scan=scan,availability_notes=['Εκκρεμεί επιβεβαίωση.']),points)
        self.assertIn(scan['markets_tech'],html)
        self.assertIn(scan['day_catalysts'][0],html)
        self.assertIn('Εκκρεμεί επιβεβαίωση.',html)
        self.assertNotIn(scan['geopolitics_macro'],html)
        self.assertNotIn(opening.EMPTY_AXIS,html)

    def test_morning_has_linked_developments_without_an_invented_delta(self):
        e,articles=self.morning
        targets={a['story_id']:(a,'#'+a['id']) for a in articles}
        doc=BeautifulSoup(opening.render(build,e,articles,articles[0],targets,opening.edition_points(e)),'html.parser')
        self.assertEqual(len(doc.select('.opening-list a')),3)
        self.assertNotIn('#'+articles[0]['id'],[a['href'] for a in doc.select('.opening-list a')])
        self.assertFalse(doc.select('#latest-changes'))
        self.assertEqual(doc.text.count(e['daily']['summary_60s'][0]),1)

    def test_lead_time_identifies_the_edition_and_keeps_the_original_publication(self):
        ed=build.read(ROOT/'content/editions/2026-12-24-morning.json')
        a=build.read(ROOT/'content'/ed['articles'][0])
        self.assertNotEqual(ed['published_at'],a['published_at'])
        clock=BeautifulSoup(build.card(ed,a,True),'html.parser').select_one('.eyebrow time')
        self.assertEqual(clock['datetime'],ed['published_at'])
        self.assertIn(build.stamp(a['published_at'],ed['timezone']),clock['title'])

    def test_mobile_modes_jump_focus_print_and_static_access(self):
        text=str(self.doc)
        path=self.model['url']
        def route(r):
            name=urlsplit(r.request.url).path.removeprefix('/Claude-Briefing/')
            if name==path:return r.fulfill(body=text,content_type='text/html; charset=utf-8')
            asset=ROOT/'docs'/name
            if name=='assets/newspaper-ui.css':asset=ROOT/'templates/v2/newspaper-ui.css'
            if name.startswith('assets/') and asset.is_file():return r.fulfill(path=str(asset))
            return r.abort()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            for width,height,js in ((320,568,True),(390,844,True),(1440,900,False)):
                page=browser.new_page(viewport={'width':width,'height':height},
                                      reduced_motion='reduce',java_script_enabled=js)
                page.set_default_timeout(5000)
                errors=[]
                page.on('pageerror',lambda e: errors.append(str(e)))
                page.route('**/*',route)
                page.goto(build.BASE+path,wait_until='load')
                link=page.locator('.lead-reader')
                box=link.bounding_box()
                self.assertLessEqual(box['y']+box['height'],height)
                self.assertEqual(page.locator('[data-intelligence-story]:visible').count(),14)
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
                if js:
                    quick=page.locator('button[data-reading-mode=executive]')
                    quick.click()
                    self.assertLess(len(page.locator('body').inner_text().split()),120)
                    self.assertTrue(page.locator('#summary .summary-point').is_visible())
                    self.assertFalse(page.locator('.hero').is_visible())
                    for target in ('.opening-summary .opening-link','.opening-evidence'):
                        jump=page.locator(target).nth(1)
                        href=jump.get_attribute('href')
                        jump.focus()
                        page.keyboard.press('Enter')
                        page.wait_for_function('id=>document.activeElement.id===id',arg=href[1:])
                        self.assertTrue(page.locator(href).is_visible())
                        self.assertGreaterEqual(page.locator(href).bounding_box()['y'],page.locator('.stickybar').bounding_box()['height']-1)
                    page.locator('[data-theme-toggle]').click()
                    self.assertEqual(page.locator('html').get_attribute('data-theme'),'dark')
                    page.locator('button[data-reading-mode=full]').click()
                    self.assertTrue(page.locator('.hero .card-analysis[open]').is_visible())
                    quick.click()
                    page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
                    page.emulate_media(media='print')
                    self.assertEqual(page.locator('[data-intelligence-story]:visible').count(),14)
                    self.assertTrue(page.locator('#world').is_visible())
                    self.assertTrue(page.locator('#cyprus').is_visible())
                    page.emulate_media(media='screen')
                    page.evaluate("window.dispatchEvent(new Event('afterprint'))")
                    self.assertEqual(page.locator('html').get_attribute('data-reading-mode'),'executive')
                    self.assertFalse(page.locator('.hero').is_visible())
                else:
                    self.assertFalse(page.locator('[data-intelligence-controls]').is_visible())
                    self.assertEqual(page.locator('[data-intelligence-story] .sources-disclosure').count(),14)
                    self.assertEqual(page.locator('[data-intelligence-story]:not(:has(.source-item a))').count(),0)
                    page.locator('.opening-evidence').nth(1).click()
                    page.locator('.sources-disclosure[open] .source-item a').first.wait_for(state='visible')
                self.assertFalse(errors)
                page.close()
            browser.close()
