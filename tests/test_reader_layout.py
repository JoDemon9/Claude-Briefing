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
                    initial = first.bounding_box()['height']
                    summary = first.locator('.story-findings summary')
                    facts = first.locator('.story-findings .abstract p').first
                    original = facts.inner_text()
                    size = 'n=>parseFloat(getComputedStyle(n).fontSize)'
                    normal = facts.evaluate(size)
                    compact = page.locator('button[data-compact-cards]')
                    self.assertGreaterEqual(compact.bounding_box()['height'],44)
                    self.assertLess(page.locator('.stickybar').bounding_box()['height'],130)
                    if width==320:
                        # Exercise the extra space required by wide fallback fonts.
                        page.add_style_tag(content='.section-menu>summary {letter-spacing:1.2px}')
                        self.assertLess(page.locator('.stickybar').bounding_box()['height'],130)
                        self.assertGreaterEqual(page.locator('button[data-reading-mode=executive]').bounding_box()['width'],44)
                    self.assertGreater(page.locator('.hero figure.photo img').first.bounding_box()['height'],100)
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
                    self.assertEqual(page.evaluate("localStorage.getItem('oracle:reader-font-size')"),'20')
                    lede = page.locator('.lede')
                    large = lede.evaluate(size)
                    page.locator('[data-font-step="-1"]').click()
                    self.assertLess(lede.evaluate(size),large)
                    self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))
                    self.assertFalse(errors,errors)
                    page.close()
            browser.close()
