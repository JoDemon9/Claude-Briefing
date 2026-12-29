"""Maintenance checks for the real search page and worker with a synthetic archive."""
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


DOCS = Path(__file__).resolve().parents[1]/'docs'
TEMPLATES = DOCS.parent/'templates/v2'
SEARCH = 'http://archive.test/search.html'


def article(story, day, title, *, desk='cyprus', status='NEW', evening=False, body=''):
    date = f'2026-01-{day:02d}'
    edition = date + ('-evening' if evening else '-morning')
    return {
        'id': story, 'edition_id': edition, 'date': date,
        'edition_at': date + ('T19:30:00+02:00' if evening else 'T07:30:00+02:00'),
        'url': f'articles/{edition}/{story}.html', 'desk': desk, 'change_status': status,
        'headline': title, 'summary': 'Περίληψη', 'body': body, 'driver_tags': [],
    }


MORNING = article('port', 3, 'Κύπρος και θάλασσα')
EVENING = article('port', 3, MORNING['headline'], evening=True, status='UNCHANGED')
OTHER = article('seas', 4, MORNING['headline'], desk='world', status='')
BODY = article('freight', 5, 'Μεταφορές', body='Κύπρος και ανοικτή θάλασσα', status='UPDATED')
LITERAL = article('literal', 6, 'Δοκιμή <img src=x alt=sample>')
INDEX = [MORNING, EVENING, OTHER, BODY, LITERAL] + [
    article(f'stadium-{n}', 7, f'Στάδιο {n}', desk='sports') for n in range(25)
]
REVISIONS = [
    article(f'old-{n}', 3 if n < 6 else 4, f'Μεταφορές στο λιμάνι {n}', evening=True)
    for n in range(14)
]


def serve(route):
    path = urlsplit(route.request.url).path
    if path == '/search-index.json':
        route.fulfill(json=INDEX)
    elif path == '/data/saved-revisions.json':
        route.fulfill(json=[])
    elif path in ('/assets/search.js', '/assets/search-worker.js', '/assets/search.css',
                  '/assets/reading.js', '/assets/accessibility.css'):
        route.fulfill(path=TEMPLATES/path.split('/')[-1])
    elif path == '/daily/paper.html':
        route.fulfill(path=DOCS/'daily/2026-12-27.html')
    elif path in ('/'+MORNING['url'], '/'+EVENING['url'], '/'+REVISIONS[0]['url']):
        key = path.removeprefix('/articles/').removesuffix('.html')
        route.fulfill(content_type='text/html; charset=utf-8',body=f'''<!doctype html><html lang="el">
            <link rel="stylesheet" href="../../assets/accessibility.css">
            <script defer src="../../assets/reading.js"></script>
            <nav class="navlinks"><a href="../../search.html">Αναζήτηση</a></nav>
            <progress id="reading-progress"></progress>
            <main data-article-key="{key}"><div class="actions">
            <button data-bookmark>Αποθήκευση άρθρου</button><button data-resume hidden></button>
            <span data-storage-status role="status"></span></div></main></html>''')
    elif path == '/search.html' or re.fullmatch(r'/assets/[\w.-]+\.(js|css)', path):
        route.fulfill(path=DOCS/path[1:])
    else:
        route.fulfill(status=404)


class SearchBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        context = self.browser.new_context()
        self.addCleanup(context.close)
        self.page = context.new_page()
        self.page.context.route('**/*', serve)
        self.requests = []
        context.on('request', lambda request: self.requests.append(request.url))
        self.query = self.page.locator('#query')
        self.cards = self.page.locator('#results .search-result')
        self.links = self.cards.locator('h2 a')

    def revision_requests(self):
        return [url for url in self.requests if 'saved-revisions' in url]

    def test_phrase_groups_only_exact_story_ids_and_saves_the_earlier_url(self):
        self.page.goto(SEARCH)
        self.query.fill('«κυπροσ και θαλασσα»')
        self.query.press('Enter')
        expect(self.links).to_have_count(2)
        expect(self.links.first).to_be_focused()
        expect(self.links.first).to_have_attribute('href', OTHER['url'])
        expect(self.links.last).to_have_attribute('href', EVENING['url'])
        self.page.keyboard.press('/')
        expect(self.query).to_be_focused()
        self.cards.locator('summary').press('Enter')
        earlier = self.cards.locator('details')
        expect(earlier.locator('a')).to_have_attribute('href', MORNING['url'])
        earlier.locator('.save').click()
        key = 'oracle:article:2026-01-03-morning/port:bookmark'
        self.assertEqual(self.page.evaluate('key => localStorage.getItem(key)', key), 'true')
        self.page.reload()
        self.page.locator('#saved-only').check()
        expect(self.links).to_have_count(1)
        expect(self.links).to_have_attribute('href', MORNING['url'])
        expect(self.cards.locator('.save')).to_have_attribute('aria-pressed', 'true')
        self.assertEqual(self.revision_requests(), [])

    def test_relevance_edition_order_and_combined_filters(self):
        self.page.goto(SEARCH)
        self.query.fill('κυπροσ θαλασσα')
        expect(self.links).to_have_count(3)
        expect(self.links.last).to_have_attribute('href', BODY['url'])
        self.page.locator('#sort').select_option('newest')
        expect(self.links.first).to_have_attribute('href', BODY['url'])
        self.page.locator('#sort').select_option('oldest')
        self.page.locator('#view').select_option('editions')
        expect(self.links).to_have_count(4)
        expect(self.links.first).to_have_attribute('href', MORNING['url'])
        self.page.locator('#filters-toggle').click()
        self.page.locator('#desk').select_option('cyprus')
        expect(self.links).to_have_count(3)
        self.page.locator('#changes-only').check()
        expect(self.links).to_have_count(2)
        self.page.locator('#to').fill(MORNING['date'])
        expect(self.links).to_have_count(1)
        expect(self.links).to_have_attribute('href', MORNING['url'])
        self.page.locator('#to').fill(BODY['date'])
        expect(self.links).to_have_count(2)
        self.page.locator('#from').fill(BODY['date'])
        expect(self.links).to_have_count(1)
        expect(self.links).to_have_attribute('href', BODY['url'])
        self.page.locator('#reset').click()
        expect(self.query).to_have_value('')
        expect(self.cards).to_have_count(0)

    def test_page_limit_query_replacement_and_literal_text(self):
        self.page.goto(SEARCH)
        self.query.fill('σταδιο')
        expect(self.cards).to_have_count(24)
        first_page = self.links.all_text_contents()
        self.page.locator('#next').click()
        expect(self.cards).to_have_count(1)
        self.assertNotIn(self.links.inner_text(), first_page)
        self.query.fill('κυπροσ')
        self.query.fill('δοκιμη')
        expect(self.links).to_have_text([LITERAL['headline']])
        expect(self.cards.locator('img')).to_have_count(0)

    def test_return_to_deep_result_after_typing_keeps_focus_and_exact_scroll(self):
        self.page.set_viewport_size({'width': 390, 'height': 844})
        self.page.route('**/articles/**', lambda route: route.fulfill(
            content_type='text/html', body='<title>Report</title>'))
        self.page.goto(SEARCH)
        expect(self.page.locator('#coverage')).to_contain_text('άρθρα')
        self.query.fill('σταδιο')
        expect(self.cards).to_have_count(24)
        target = self.links.nth(19)
        target.evaluate("link => { link.focus(); link.scrollIntoView({block:'center'}); }")
        y = self.page.evaluate('scrollY')
        self.assertGreater(y, 1000)
        url = target.get_attribute('href')
        target.press('Enter')
        self.page.wait_for_url('http://archive.test/'+url)
        self.page.go_back()
        expect(target).to_be_focused()
        expect(target).to_have_attribute('href', url)
        expect(self.query).to_have_value('σταδιο')
        self.assertEqual(self.page.evaluate('scrollY'), y)

    def test_failed_index_leaves_archive_available_and_retries_current_query(self):
        self.page.route('**/search-index.json', lambda route: route.fulfill(status=503), times=1)
        self.page.goto(SEARCH)
        expect(self.page.locator('#retry')).to_be_visible()
        expect(self.page.locator('a[href="index.html"]')).to_be_visible()
        self.query.fill('Μεταφορές')
        self.page.locator('#retry').click()
        expect(self.links).to_have_attribute('href', BODY['url'])
        expect(self.page.locator('#retry')).to_be_hidden()
        self.assertTrue(any(urlsplit(w.url).path.endswith('/assets/search-worker.js') for w in self.page.workers))

    def test_denied_bookmark_storage_keeps_search_readable(self):
        self.page.add_init_script("""Object.defineProperty(window, 'localStorage', {
            get() { throw new DOMException('Denied', 'SecurityError'); }
        })""")
        self.page.goto(SEARCH + '?q=μεταφορές')
        expect(self.links).to_have_attribute('href', BODY['url'])
        expect(self.page.locator('#saved-only')).to_be_disabled()
        expect(self.cards.locator('.save')).to_be_disabled()
        expect(self.page.locator('#storage-note')).to_be_visible()

    def test_paper_shortcut_opens_each_saved_edition_and_syncs_open_articles(self):
        self.page.set_viewport_size({'width':320,'height':650})
        self.page.goto(SEARCH.replace('search.html','daily/paper.html'))
        self.page.evaluate("""() => {
          localStorage.setItem('oracle:article:date/story:progress','true');
          localStorage.setItem('oracle:article:date/story:bookmark','false');
        }""")
        shortcut = self.page.locator('.saved-shortcut')
        expect(shortcut).to_be_hidden()
        articles = []
        for n,row in enumerate((MORNING,EVENING),1):
            article_page = self.page.context.new_page()
            articles.append(article_page)
            article_page.goto('http://archive.test/'+row['url'])
            article_page.locator('[data-bookmark]').press('Enter')
            expect(article_page.locator('[data-bookmark]')).to_have_attribute('aria-pressed','true')
            expect(article_page.locator('.saved-shortcut')).to_have_accessible_name(f'Αποθηκευμένα άρθρα ({n})')
            expect(shortcut).to_have_accessible_name(f'Αποθηκευμένα άρθρα ({n})')
        for width in (320,390,1100,1440):
            self.page.set_viewport_size({'width':width,'height':800})
            expect(shortcut).to_be_visible()
            self.assertTrue(shortcut.evaluate("""link=>{
                const box=link.getBoundingClientRect();
                const nav=document.querySelector('.stickybar .wrap');
                const menu=[...nav.querySelectorAll('.section-menu,.navs')].find(e=>e.clientWidth);
                return box.width>=44 && box.height>=44 && box.right<=innerWidth &&
                    Math.abs(menu.getBoundingClientRect().top-box.top)<2 &&
                    document.documentElement.scrollWidth<=innerWidth+1;
            }"""))
        saved_url = SEARCH+'?saved=1&view=editions'
        expect(shortcut).to_have_attribute('href',saved_url)
        shortcut.press('Enter')
        self.page.wait_for_url(saved_url)
        expect(self.page.locator('h1')).to_have_text('Αποθηκευμένα άρθρα')
        expect(self.links).to_have_count(2)
        expect(self.links.first).to_have_attribute('href',EVENING['url'])
        expect(self.links.last).to_have_attribute('href',MORNING['url'])
        self.cards.first.locator('.save').press('Enter')
        expect(self.links).to_have_count(1)
        expect(self.links.first).to_be_focused()
        expect(articles[1].locator('[data-bookmark]')).to_have_attribute('aria-pressed','false')
        expect(articles[0].locator('.saved-shortcut')).to_have_accessible_name('Αποθηκευμένα άρθρα (1)')
        self.cards.first.locator('.save').press('Enter')
        expect(self.links).to_have_count(0)
        expect(self.page.locator('#saved-only')).to_be_focused()
        expect(articles[0].locator('.saved-shortcut')).to_be_hidden()
        self.page.locator('#saved-only').press('Space')
        expect(self.page.locator('h1')).to_have_text('Αναζήτηση άρθρων')

    def seed_saved_revisions(self):
        self.page.context.route('**/data/saved-revisions.json', lambda route: route.fulfill(json=REVISIONS))
        self.page.goto('http://archive.test/'+MORNING['url'])
        # Leave one previous article unsaved to check exact URL membership.
        rows = [BODY, *REVISIONS[:-1]]
        keys = [f"oracle:article:{row['edition_id']}/{row['id']}:bookmark" for row in rows]
        self.page.evaluate("keys => keys.forEach(key => localStorage.setItem(key, 'true'))", keys)
        return rows

    def test_saved_revisions_keep_original_links_and_stay_out_of_regular_search(self):
        self.page.set_viewport_size({'width': 320, 'height': 650})
        rows = self.seed_saved_revisions()
        self.page.goto(SEARCH+'?q=μεταφορές&view=editions')
        expect(self.links).to_have_attribute('href', BODY['url'])
        self.assertEqual(self.revision_requests(), [])
        saved = self.page.locator('#saved-only')
        saved.check()
        expect(self.links).to_have_count(14)
        self.assertEqual(self.revision_requests(), ['http://archive.test/data/saved-revisions.json'])
        self.assertCountEqual(self.links.evaluate_all('links => links.map(a => a.getAttribute("href"))'),
                              [row['url'] for row in rows])
        expect(self.cards.locator('.save[aria-pressed=true]')).to_have_count(14)
        previous = self.cards.filter(has_text='Προηγούμενη έκδοση')
        expect(previous).to_have_count(13)
        for day, count in (('2026-01-03', 6), ('2026-01-04', 7)):
            expect(previous.locator(f'.revision-link[href="evening/{day}.html"]')).to_have_count(count)
        expect(previous.locator('.revision-link').first).to_have_text('Διορθωμένο φύλλο')
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        article_page = self.page.context.new_page()
        article_page.goto('http://archive.test/'+REVISIONS[0]['url'])
        bookmark = article_page.locator('[data-bookmark]')
        expect(bookmark).to_have_attribute('aria-pressed', 'true')
        previous.locator(f'[data-save="{REVISIONS[0]["url"]}"]').press('Enter')
        expect(self.links).to_have_count(13)
        expect(self.cards.locator('h2 a:focus')).to_have_count(1)
        expect(bookmark).to_have_attribute('aria-pressed', 'false')
        saved.uncheck()
        expect(self.links).to_have_count(1)
        expect(self.links).to_have_attribute('href', BODY['url'])
        expect(previous).to_have_count(0)

    def test_back_from_shared_correction_link_restores_the_exact_saved_card(self):
        self.seed_saved_revisions()
        edition = 'evening/2026-01-04.html'
        self.page.route('**/'+edition, lambda route: route.fulfill(content_type='text/html', body='<title>Issue</title>'))
        self.page.goto(SEARCH+'?saved=1&view=editions')
        links = self.cards.locator(f'.revision-link[href="{edition}"]')
        expect(links).to_have_count(7)
        third = links.nth(2)
        original = third.evaluate("a => a.closest('article').querySelector('h2 a').getAttribute('href')")
        third.press('Enter')
        self.page.wait_for_url('http://archive.test/'+edition)
        self.page.go_back()
        card = self.cards.filter(has=self.page.locator(f'h2 a[href="{original}"]'))
        expect(card.locator('.revision-link')).to_be_focused()

    def test_missing_revisions_leave_current_bookmarks_readable_and_retryable(self):
        self.seed_saved_revisions()
        self.page.route('**/data/saved-revisions.json', lambda route: route.fulfill(status=503), times=1)
        self.page.goto(SEARCH+'?saved=1&view=editions')
        retry = self.page.locator('#retry')
        expect(retry).to_be_visible()
        expect(self.links).to_have_attribute('href', BODY['url'])
        status = self.page.locator('#search-status')
        expect(status).to_contain_text(re.compile('προηγούμεν', re.I))
        retry.click()
        expect(self.links).to_have_count(14)
        expect(retry).to_be_hidden()
        expect(status).not_to_contain_text(re.compile('προηγούμεν', re.I))

    def test_inconsistent_revision_edition_rejects_companion_only(self):
        self.seed_saved_revisions()
        mismatched = [REVISIONS[0], dict(REVISIONS[1], edition_id=MORNING['edition_id'])]
        self.page.route('**/data/saved-revisions.json', lambda route: route.fulfill(json=mismatched))
        self.page.goto(SEARCH+'?saved=1&view=editions')
        expect(self.page.locator('#retry')).to_be_visible()
        expect(self.links).to_have_attribute('href', BODY['url'])
        self.page.locator('#saved-only').uncheck()
        self.query.fill('δοκιμη')
        expect(self.links).to_have_attribute('href', LITERAL['url'])
        expect(self.page.locator('#retry')).to_be_hidden()

    def test_blocked_storage_never_claims_an_article_was_saved(self):
        self.page.add_init_script("""Object.defineProperty(window, 'localStorage', {
            get() { throw new DOMException('Denied', 'SecurityError'); }
        })""")
        self.page.goto('http://archive.test/'+EVENING['url'])
        self.page.locator('[data-bookmark]').click()
        expect(self.page.locator('[data-storage-status]')).to_contain_text('δεν είναι διαθέσιμη')
        expect(self.page.locator('[data-bookmark]')).to_have_attribute('aria-pressed','false')
        expect(self.page.locator('.saved-shortcut')).to_be_hidden()
