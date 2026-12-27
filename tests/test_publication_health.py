"""Clocks, fallback and accessibility on deterministic public readings."""
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('health_build',ROOT/'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
daily = build.load_module('daily')
latest = build.load_module('latest')


def current(morning=False):
    model = build.read(ROOT/'docs/data/days/2026-12-27.json')
    if morning:
        model['editions'] = model['editions'][:1]
    doc = BeautifulSoup((ROOT/'docs'/model['url']).read_text('utf8'),'html.parser')
    doc.head.append(doc.new_tag('meta',attrs={'name':'oracle-day-id','content':model['date']}))
    daily.current_status(build,doc,model,latest.PORTAL)
    return str(doc)


def offline(page, html, report=None, calls=None, images=True):
    def route(r):
        path = urlsplit(r.request.url).path.removeprefix('/Claude-Briefing/')
        if path=='daily/test.html':
            return r.fulfill(body=html,content_type='text/html; charset=utf-8')
        if path.endswith('/wire-health.json'):
            if calls is not None:calls.append(path)
            return r.fulfill(json=report) if report else r.abort()
        if path.startswith('assets/') and (images or r.request.resource_type!='image'):
            template = ROOT/'templates/v2'/Path(path).name
            if template.is_file() and template.suffix in ('.js','.css'):
                return r.fulfill(path=template)
            return r.fulfill(path=ROOT/'docs'/path)
        return r.abort()
    page.route('**/*',route)
    page.set_default_timeout(5000)
    page.goto(build.BASE+'daily/test.html')


class PublicationTests(unittest.TestCase):
    def test_only_the_current_view_uses_an_independent_clock(self):
        day = build.read(ROOT/'docs/data/days/2026-12-27.json')
        doc = BeautifulSoup(current(),'html.parser')
        self.assertEqual(doc.select_one('[data-published-slot]')['datetime'],day['editions'][-1]['published_at'])
        self.assertNotEqual(doc.select_one('[data-published-slot]')['datetime'],day['updated_at'])
        self.assertIn('portal-archive.html#liveWireBar',doc.select_one('.wire-clock')['href'])
        self.assertNotIn('publication-status.js',(ROOT/'docs'/day['url']).read_text('utf8'))

    def test_late_evening_midnight_morning_partial_and_failed_wire(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width':320,'height':660},reduced_motion='reduce')
            page.clock.install(time='2026-12-27T17:59:00Z')
            report = dict(status='degraded',last_success_at='2026-12-27T16:30:00Z')
            calls = []
            offline(page,current(morning=True),report,calls)
            page.wait_for_selector('.wire-clock[data-health=degraded]')
            self.assertIn('18:30',page.locator('.wire-clock').inner_text())
            delay = page.locator('[data-edition-delay]')
            self.assertTrue(delay.is_hidden())
            page.clock.fast_forward(120000)
            self.assertIn('βραδινή',delay.inner_text())
            self.assertTrue(page.locator('.wire-clock[data-health=late]').is_visible())
            self.assertEqual(len(calls),1)
            report['status']='failed'
            page.clock.fast_forward(30*60000)
            page.wait_for_function("document.querySelector('.wire-clock').textContent.includes('αποτυχία')")
            self.assertEqual(page.locator('.wire-clock time').get_attribute('datetime'),report['last_success_at'])
            self.assertEqual(page.locator('[data-intelligence-story]:visible').count(),14)
            page.close()
            page = browser.new_page()
            page.clock.install(time='2026-12-27T22:15:00Z')
            offline(page,current())
            page.wait_for_selector('.wire-clock[data-health=unknown]')
            self.assertTrue(page.locator('[data-edition-delay]').is_hidden())
            page.clock.fast_forward(8*3600000)
            self.assertIn('πρωινή',page.locator('[data-edition-delay]').inner_text())
            self.assertNotIn('μεσημεριανή',page.locator('[data-edition-delay]').inner_text())
            browser.close()

    def test_usable_without_media_and_no_inert_controls_when_scripts_are_off(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width':390,'height':800},reduced_motion='reduce')
            offline(page,current(),images=False)
            page.wait_for_selector('.image-unavailable [data-image-fallback]')
            self.assertTrue(page.locator('.hero h2').is_visible())
            page.locator('.intelligence-filters > summary').press('Enter')
            label=page.locator('label:has([data-delta-only])')
            self.assertGreaterEqual(label.bounding_box()['height'],44)
            label.press('Escape')
            self.assertTrue(page.locator('.intelligence-filters > summary:focus').count())
            page.close()
            static = browser.new_page(java_script_enabled=False)
            offline(static,current())
            self.assertEqual(static.locator('button:visible').count(),0)
            self.assertTrue(static.locator('.wire-clock').is_visible())
            self.assertEqual(static.locator('[data-intelligence-story]:visible').count(),14)
            browser.close()

    def test_interrupted_refresh_never_replaces_the_good_copy(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.set_default_timeout(5000)
            saved = ('<meta name="oracle-day-id" content="2026-12-27">'
                     '<meta name="oracle-day-updated-at" content="2026-12-27T18:00:00Z">'
                     '<meta name="oracle-snapshot-sha256" content="old">'
                     '<script defer src="loader.js"></script><main id="main"><h1>Saved</h1></main>')
            image = build.BASE+'assets/test.png'
            candidate = ('<meta name="oracle-day-id" content="2026-12-28">'
                         '<main id="main"><h1>New</h1><img src="'+image+'"></main>')
            desc = dict(status='published',day_id='2026-12-28',version='a'*64,
                        html_url=build.BASE+'today.html',updated_at='2026-12-28T07:00:00Z',
                        html_sha256=hashlib.sha256(candidate.encode()).hexdigest(),
                        asset_sha256={image:hashlib.sha256(b'bad image').hexdigest()})
            def route(r):
                path = urlsplit(r.request.url).path
                if path.endswith('loader.js'):return r.fulfill(path=ROOT/'templates/v2/latest-briefing.js')
                if path.endswith('day-latest.json'):return r.fulfill(json=desc)
                if path.endswith('today.html'):
                    return r.abort('connectionreset') if failure=='html' else r.fulfill(body=candidate)
                if path.endswith('test.png'):
                    return r.abort() if failure=='asset' else r.fulfill(body=b'bad image',content_type='image/png')
                return r.fulfill(body=saved, content_type='text/html')
            page.route('**/*',route)
            for failure in ('html','asset','decode','stale'):
                if failure=='stale':desc['updated_at']='2026-12-20T11:00:00Z'
                page.goto(latest.PORTAL)
                page.wait_for_selector('#latest-status[role=status]')
                self.assertEqual(page.locator('#main h1').inner_text(),'Saved')
            browser.close()
