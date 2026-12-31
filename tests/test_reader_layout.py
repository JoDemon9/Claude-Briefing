"""Preview the maintained reader assets on a fixed public newspaper and article."""
from pathlib import Path
import unittest
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
DAY = 'https://oracle.test/daily/2026-12-31.html'


def local(route):
    url = urlsplit(route.request.url)
    if url.hostname != 'oracle.test':
        return route.abort()
    path = url.path.lstrip('/')
    template = ROOT/'templates/v2'/Path(path).name
    if path.startswith('assets/') and template.is_file():
        return route.fulfill(path=template)
    asset = ROOT/'docs'/path
    if asset.is_file():
        return route.fulfill(path=asset)
    return route.abort()


class ReaderLayoutTests(unittest.TestCase):
    def test_photo_led_paper_and_visible_context(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for js in (False, True):
                with self.subTest(javascript=js):
                    page = browser.new_page(java_script_enabled=js, viewport=dict(width=390, height=844))
                    page.route('**/*', local)
                    page.goto(DAY)
                    # The evening edition can reorder the day or lead with an
                    # unchanged report. Check the original story and its delta.
                    card = page.locator(
                        '#world .newscard[data-story-id="russia-kursk-supermarket-strike-governor-toll-2026-12-30"]'
                    )
                    self.assertEqual(card.count(), 1)
                    change = card.locator('.article-delta-callout')
                    self.assertEqual(change.count(), 1)
                    self.assertTrue(change.is_visible())
                    self.assertNotEqual(page.locator('.back-top').evaluate('n=>getComputedStyle(n).position'), 'fixed')
                    self.assertTrue(card.evaluate("""n=>{
                        const box=s=>n.querySelector(s).getBoundingClientRect();
                        const photo=box('figure.photo'), facts=box('.story-findings');
                        return photo.width>=n.clientWidth-2 && photo.height>=145 &&
                            photo.bottom<=box('h3').top && box('h3').bottom<=box('.article-delta-callout').top &&
                            box('.article-delta-callout').bottom<=facts.top+1 && facts.width>=n.clientWidth-32 &&
                            box('.article-actions').width>=facts.width-1 &&
                            getComputedStyle(n.querySelector('h3')).fontFamily.includes('Georgia');
                    }"""))
                    original = change.text_content()
                    self.assertTrue(original.strip())
                    self.assertTrue(card.locator('.story-origin time').is_visible())
                    self.assertTrue(card.locator('.abstract').is_visible())
                    self.assertTrue(page.locator('.hero .lead-impact').is_visible())
                    if js:
                        compact = page.locator('[data-compact-cards]')
                        self.assertEqual(compact.get_attribute('aria-pressed'), 'false')
                        page.locator('.utility-menu > summary').click()
                        compact.focus()
                        page.keyboard.press('Enter')
                        self.assertFalse(card.locator('.abstract').is_visible())
                        self.assertTrue(change.is_visible())
                        page.set_viewport_size(dict(width=844, height=390))
                        page.wait_for_selector('html:not([data-small-cards])')
                        self.assertTrue(card.locator('.abstract').is_visible())
                        page.set_viewport_size(dict(width=390, height=844))
                        page.wait_for_selector('html[data-small-cards]')
                        self.assertFalse(card.locator('.abstract').is_visible())
                        page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
                        self.assertTrue(card.locator('.abstract').is_visible())
                        page.evaluate("window.dispatchEvent(new Event('afterprint'))")
                        self.assertFalse(card.locator('.abstract').is_visible())
                        page.reload()
                        self.assertEqual(compact.get_attribute('aria-pressed'), 'true')
                        self.assertIsNone(page.evaluate("localStorage.getItem('oracle:compact-cards')"))
                    self.assertEqual(change.text_content(), original)
                    page.close()
            browser.close()

    def test_readable_text_and_unobstructed_mobile_page(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for js in (False, True):
                with self.subTest(javascript=js):
                    page = browser.new_page(java_script_enabled=js,viewport=dict(width=390,height=844))
                    page.route('**/*',local)
                    page.goto(DAY)
                    groups = page.locator('.story-findings .abstract p:visible')
                    self.assertGreater(groups.count(),1)
                    self.assertTrue(groups.evaluate_all("""rows=>rows.every(p=>{
                        const style=getComputedStyle(p);
                        return p.innerText===p.textContent && style.fontSize==='16px' &&
                          parseFloat(style.lineHeight)>=1.6*parseFloat(style.fontSize) &&
                          p.scrollWidth<=p.clientWidth+1;
                    })"""))
                    if js:
                        self.assertGreater(page.locator('.hero .sentence-gap').count(),0)
                        card=page.locator('#world .newscard').first
                        self.assertTrue(card.evaluate("""n=>{
                            const top=s=>n.querySelector(s).getBoundingClientRect().top;
                            return top('h3')<top('.abstract') && top('.abstract')<top('.driver-tags');
                        }"""))
                        page.evaluate("document.documentElement.style.setProperty('--reader-font-size','24px')")
                        for width in (320,768,1440):
                            page.set_viewport_size(dict(width=width,height=920))
                            self.assertTrue(groups.evaluate_all("""rows=>rows.every(p=>
                                getComputedStyle(p).fontSize==='24px' && p.scrollWidth<=p.clientWidth+1)"""))
                        self.assertTrue(page.locator('#world .newscard').evaluate_all("""cards=>{
                            const [a,b,c]=cards.map(c=>c.getBoundingClientRect());
                            const headline=document.querySelector('.hero h2').getBoundingClientRect();
                            const photo=document.querySelector('.hero figure.photo').getBoundingClientRect();
                            return a.width>350 && a.width<480 && a.right<b.left && b.right<c.left &&
                              a.top===b.top && b.top===c.top && headline.right<photo.left;
                        }"""))
                        lead = page.locator('.hero .abstract p').first
                        screen_text = lead.inner_text()
                        page.emulate_media(media='print')
                        self.assertEqual(lead.inner_text(),screen_text)
                    page.close()
            browser.close()

    def test_sizes_and_density(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width in (320,390,768,1440):
                with self.subTest(width=width):
                    page = browser.new_page(viewport=dict(width=width,height=920),reduced_motion='reduce')
                    page.set_default_timeout(6000)
                    page.route('**/*',local)
                    errors = []
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    page.goto(DAY)
                    first = page.locator('#world .newscard').first
                    compact = page.locator('button[data-compact-cards]')
                    self.assertEqual(compact.get_attribute('aria-pressed'), 'false')
                    self.assertFalse(compact.is_visible())
                    initial = first.bounding_box()['height']
                    summary = first.locator('.story-findings summary')
                    facts = first.locator('.story-findings .abstract p').first
                    original = facts.inner_text()
                    size = 'n=>parseFloat(getComputedStyle(n).fontSize)'
                    normal = facts.evaluate(size)
                    self.assertEqual(normal,16)
                    self.assertLess(page.locator('.stickybar').bounding_box()['height'],130)
                    if width==320:
                        # Exercise the extra space required by wide fallback fonts.
                        page.add_style_tag(content='.section-menu>summary {letter-spacing:1.2px}')
                        self.assertLess(page.locator('.stickybar').bounding_box()['height'],130)
                        self.assertGreaterEqual(page.locator('button[data-reading-mode=executive]').bounding_box()['width'],44)
                    self.assertGreater(page.locator('.hero figure.photo img').first.bounding_box()['height'],100)
                    page.locator('.utility-menu > summary').click()
                    self.assertGreaterEqual(compact.bounding_box()['height'],44)
                    compact.click()
                    self.assertLess(first.bounding_box()['height'],initial)
                    self.assertFalse(facts.is_visible())
                    page.reload()
                    self.assertEqual(compact.get_attribute('aria-pressed'),'true')
                    self.assertFalse(facts.is_visible())
                    summary.focus()
                    page.keyboard.press('Enter')
                    self.assertEqual(facts.inner_text(),original)
                    page.locator('button[data-reading-mode=full]').click()
                    self.assertEqual(compact.get_attribute('aria-pressed'),'false')
                    self.assertTrue(facts.is_visible())
                    page.locator('button[data-reading-mode=standard]').click()
                    self.assertFalse(facts.is_visible())
                    page.locator('.utility-menu > summary').click()
                    compact.click()
                    page.locator('.utility-menu > summary').click()
                    page.locator('[data-font-step="1"]').click()
                    self.assertGreater(facts.evaluate(size),normal)
                    page.keyboard.press('Escape')
                    page.locator('[data-theme-toggle]').first.click()
                    self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
                    self.assertTrue(page.locator('.article-actions:visible').evaluate_all("""bars=>bars.every(bar=>{
                        const actions=[...bar.querySelectorAll(':scope>details>summary,:scope>.story-actions>a')];
                        return actions.every(a=>a.offsetHeight>=44 && a.scrollWidth<=a.clientWidth+1)
                    })"""))
                    page.locator('a.lead-reader').first.click()
                    page.wait_for_url('**/articles/**')
                    self.assertEqual(page.locator('html').get_attribute('data-theme'),'dark')
                    self.assertEqual(page.evaluate("localStorage.getItem('oracle:reader-font-size')"),'17')
                    lede = page.locator('.lede')
                    large = lede.evaluate(size)
                    self.assertEqual(large,17)
                    self.assertEqual(lede.inner_text(),lede.text_content())
                    page.locator('[data-font-step="-1"]').click()
                    self.assertLess(lede.evaluate(size),large)
                    self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
                    self.assertFalse(errors,errors)
                    page.close()
            browser.close()
