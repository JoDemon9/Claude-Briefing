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
