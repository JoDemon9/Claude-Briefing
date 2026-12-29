"""Search keeps one record per published appearance of a story."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('search_build', ROOT/'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
baseline = build.load_module('baseline')


class SearchIndexTests(unittest.TestCase):
    def setUp(self):
        self.edition = {
            'id': '2026-01-03-morning', 'date': '2026-01-03',
            'published_at': '2026-01-03T07:32:00+02:00',
        }
        self.article = {
            'id': 'lead', 'story_id': 'shipping-route', 'category': 'Πρώτο θέμα',
            'published_at': '2026-01-02T18:00:00Z', 'headline': 'Νέα διαδρομή',
            'summary': 'Αλλαγές στα δρομολόγια.',
            'sections': [{'paragraphs': ['Πρώτη παράγραφος.', 'Δεύτερη παράγραφος.']}],
        }

    def test_exact_story_has_independent_dated_links_and_edition_times(self):
        evening = dict(self.edition, id='2026-01-03-evening', published_at='2026-01-03T19:41:00+02:00')
        lead = dict(self.article, daily={'section': 'world'}, change_status='NEW',
                    driver_tags=['shipping'], second_order_effects=['Κόστος μεταφοράς.'])
        carry = dict(lead, id='shipping', change_status='UNCHANGED')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'search-index.json'
            count = build.write_search_index(path, [(self.edition, [lead]), (evening, [carry])])
            text = path.read_text(encoding='utf-8')
        self.assertEqual(count, 2)
        first, second = json.loads(text)
        self.assertIn('"headline":"Νέα διαδρομή"', text)
        self.assertEqual(len(text.splitlines()), 1)
        self.assertEqual([first['id'], second['id']], ['shipping-route', 'shipping-route'])
        self.assertEqual(first['url'], 'articles/2026-01-03-morning/lead.html')
        self.assertEqual(second['url'], 'articles/2026-01-03-evening/shipping.html')
        self.assertEqual(first['edition_at'], self.edition['published_at'])
        self.assertEqual(second['edition_at'], evening['published_at'])
        self.assertEqual(first['desk'], 'world')
        self.assertEqual(second['change_status'], 'UNCHANGED')
        self.assertEqual(first['driver_tags'], ['shipping'])
        self.assertIn('Πρώτη παράγραφος. Δεύτερη παράγραφος.', first['body'])
        self.assertIn('Κόστος μεταφοράς.', first['body'])

    def test_legacy_desks_and_unrecorded_metadata_are_not_guessed(self):
        edition = dict(self.edition, published_at=None)
        for category, desk in [('Διεθνή', 'world'), ('Κύπρος', 'cyprus'),
                               ('Αθλητικά', 'sports'), ('Πρώτο θέμα', 'lead')]:
            with self.subTest(category=category):
                record = build.search_record(edition, dict(self.article, category=category))
                self.assertEqual(record['desk'], desk)
                self.assertIsNone(record['edition_at'])
                self.assertEqual(record['change_status'], '')
                self.assertEqual(record['driver_tags'], [])

    def test_explicit_status_survives_without_reclassification(self):
        for status in ('NEW', 'UPDATED', 'REVERSAL', 'CORRECTION', 'UNKNOWN'):
            with self.subTest(status=status):
                article = dict(self.article, change_status=status)
                self.assertEqual(build.search_record(self.edition, article)['change_status'], status)

    def revision_fixture(self, root, *, edition_changes=None, article_changes=None):
        eid = self.edition['id']
        current = dict(self.edition, type='morning', url='morning/2026-01-03.html',
                       status='published', articles=[f'articles/{eid}/kept.json'])
        kept = dict(self.article, id='kept', story_id='other', edition_id=eid,
                    url=f'articles/{eid}/kept.html')
        old = dict(self.article, edition_id=eid, url=f'articles/{eid}/lead.html')
        old.update(article_changes or {})
        prior = dict(current, articles=[*current['articles'], f'articles/{eid}/lead.json'])
        prior.update(edition_changes or {})
        articles = [kept, old]
        for path, article in zip(prior['articles'], articles):
            for folder in ('content', 'docs/data'):
                build.write(root/folder/path, json.dumps(article))
            key = Path(path).stem
            build.write(root/'docs'/f'articles/{eid}/{key}.html',
                        f'<main id="main" data-article-key="{eid}/{key}"></main>')
        fingerprint = baseline.fingerprint(prior, articles)
        manifest = root/'content/edition-revisions'/f'{fingerprint}.json'
        build.write(manifest, json.dumps(prior))
        return [(current, [kept])], prior, old, manifest

    def test_saved_revisions_keep_only_superseded_urls_and_clear_stale_index(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundles, prior, old, manifest = self.revision_fixture(root)
            # Two corrections preserve the same original article under one dated URL.
            *_, earlier = self.revision_fixture(root, edition_changes={'title': 'Αρχική έκδοση'})
            output = root/'docs/data/saved-revisions.json'
            canonical = root/'docs/search-index.json'
            build.write_search_index(canonical, bundles)
            before = canonical.read_bytes()
            self.assertEqual(build.write_saved_revisions(root, bundles), 1)
            self.assertEqual(build.read(output), [build.search_record(prior, old)])
            self.assertEqual(canonical.read_bytes(), before)
            manifest.unlink()
            earlier.unlink()
            self.assertEqual(build.write_saved_revisions(root, bundles), 0)
            self.assertEqual(build.read(output), [])

    def test_saved_revisions_reject_mismatches_even_with_a_valid_fingerprint(self):
        for field, value in [('published_at', '2026-01-03T08:00:00+02:00'),
                             ('edition_id', '2026-01-03-evening'),
                             ('url', 'articles/2026-01-03-morning/other.html')]:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                changes = 'edition_changes' if field == 'published_at' else 'article_changes'
                bundles, *_ = self.revision_fixture(root, **{changes: {field: value}})
                with self.assertRaises(ValueError):
                    build.write_saved_revisions(root, bundles)

    def test_saved_revisions_require_intact_manifest_and_original_public_copies(self):
        for fault in ('fingerprint', 'missing HTML', 'wrong HTML', 'missing JSON', 'wrong JSON'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                bundles, prior, old, manifest = self.revision_fixture(root)
                html = root/'docs'/old['url']
                data = root/'docs/data'/prior['articles'][-1]
                if fault == 'fingerprint':
                    build.write(manifest, json.dumps(dict(prior, title='Changed')))
                elif fault == 'wrong HTML':
                    build.write(html, '<main data-article-key="2026-01-03-morning/kept"></main>')
                elif fault == 'wrong JSON':
                    build.write(data, json.dumps(dict(old, headline='Changed')))
                else:
                    (html if fault == 'missing HTML' else data).unlink()
                with self.assertRaises(ValueError):
                    build.write_saved_revisions(root, bundles)

    def test_revision_inputs_do_not_replace_the_current_cache_entry(self):
        cache = build.load_module('incremental')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundles, prior, old, manifest = self.revision_fixture(root)
            current = bundles[0][0]
            build.write(root/'content/editions'/f"{current['id']}.json", json.dumps(current))
            before = cache.inputs(root, root/'scripts')
            build.write(root/'content'/prior['articles'][-1], json.dumps(dict(old, headline='Changed')))
            edited = cache.inputs(root, root/'scripts')
            manifest.unlink()
            removed = cache.inputs(root, root/'scripts')
            self.assertEqual(before['editions'], edited['editions'])
            self.assertEqual(before['editions'], removed['editions'])
            self.assertEqual(len({state['common'] for state in (before, edited, removed)}), 3)
