"""Synthetic cases for reviewed edition notices, independent of the public archive."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('notice_build', ROOT/'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
backend = build.load_module('backend')
notices = build.load_module('edition_notices')
EDITION = '2032-03-15-morning'
REASON = 'Διορθώθηκε η ημερομηνία της ανακοίνωσης.'


class EditionNoticeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root/'content/edition-notices.json'
        self.path.parent.mkdir()
        self.edition = dict(id=EDITION, type='morning', date='2032-03-15', status='published',
                            title='Πρωινή σάρωση · 2032-03-15', timezone='Europe/Athens',
                            published_at='2032-03-15T07:30:00+02:00', url='morning/2032-03-15.html')
        self.articles = [dict(id='story', headline='Η ανακοίνωση του δήμου')]
        self.bundles = [(self.edition, self.articles)]

    def record(self, **fields):
        return {'reporting_sha256': backend.reporting_fingerprint(self.edition, self.articles),
                'reason': REASON, **fields}

    def collect(self, data):
        self.path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return notices.collect(self.root, self.bundles, backend)

    def test_only_exact_generated_titles_identify_backups_without_a_record(self):
        for route in ('Αποσπάσματα πηγών', 'Gemini'):
            with self.subTest(route=route):
                self.edition['title'] = f'Εφεδρική έκδοση · {route} · {EDITION}'
                notice = notices.collect(self.root, self.bundles, backend)[EDITION]
                self.assertEqual(notice['kind'], 'backup')
                self.assertTrue(notice['reason'].strip())
                self.assertIsNone(notice['corrected_at'])
        self.assertFalse(self.path.exists())

    def test_no_title_guessing_or_confusion_with_other_revisions(self):
        self.edition.update(image_revision_at='2032-03-15T07:40:00+02:00',
                            analysis_revision_at='2032-03-15T07:45:00+02:00',
                            sports_revision_at='2032-03-15T07:50:00+02:00',
                            metadata_revision_at='2032-03-15T08:00:00+02:00')
        self.articles[0].update(change_status='UPDATED', revision_note='Νεότερη εξέλιξη')
        for title in (self.edition['title'], 'Πρωινή σάρωση · Διορθωμένη έκδοση · 2032-03-15',
                      f'Εφεδρική έκδοση · Άλλη μέθοδος · {EDITION}',
                      'Εφεδρική έκδοση · Αποσπάσματα πηγών · 2032-03-15-evening',
                      f'Αφιέρωμα · Εφεδρική έκδοση · Gemini · {EDITION}'):
            with self.subTest(title=title):
                self.edition['title'] = title
                self.assertEqual(self.collect({}), {})

    def test_reviewed_correction_does_not_invent_a_time_or_change_reporting(self):
        self.edition['editorial_completed_at'] = '2032-03-15T07:30:00+02:00'
        before = deepcopy(self.bundles)
        result = self.collect({EDITION: self.record()})
        self.assertEqual(result, {EDITION: dict(kind='corrected', reason=REASON, corrected_at=None)})
        self.assertEqual(self.bundles, before)

    def test_explicit_correction_time_uses_absolute_instants_and_preserves_input(self):
        for stamp in ('2032-03-15T05:30:00+00:00', '2032-03-15T06:00:00+00:00',
                      '2032-03-15T05:30:00.123456Z', '2032-03-16T00:02:21+02:00'):
            with self.subTest(stamp=stamp):
                result = self.collect({EDITION: self.record(corrected_at=stamp)})
                self.assertEqual(result[EDITION]['corrected_at'], stamp)

    def test_invalid_or_earlier_correction_time_fails_closed(self):
        for stamp in ('', '2032-03-15', '2032-03-15T08:15:00', '2032-02-31T12:15:00+02:00',
                      '2032-03-15T08:29:59+03:00', '2032-03-15T09:00:00+25:00',
                      '2032-03-15T09:00:00+02:61', '2032-03-15 09:00:00+02:00', None, 42):
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                self.collect({EDITION: self.record(corrected_at=stamp)})

    def test_notice_cannot_follow_changed_reporting_or_move_to_another_slot(self):
        record = self.record()
        with self.assertRaises(ValueError):
            self.collect({'2032-03-15-evening': record})
        self.articles[0]['headline'] = 'Αλλαγή στον τίτλο'
        with self.assertRaises(ValueError):
            self.collect({EDITION: record})
        self.edition['status'] = 'draft'
        with self.assertRaises(ValueError):
            self.collect({EDITION: self.record()})

    def test_photo_maintenance_preserves_reviewed_notice(self):
        record = self.record()
        self.edition['image_revision_at'] = '2032-03-16T08:00:00+02:00'
        self.articles[0]['image'] = {'url': 'assets/photo.webp'}
        self.assertEqual(self.collect({EDITION: record})[EDITION]['reason'], REASON)

    def test_conflicting_backup_and_correction_are_rejected(self):
        self.edition['title'] = f'Εφεδρική έκδοση · Αποσπάσματα πηγών · {EDITION}'
        with self.assertRaises(ValueError):
            self.collect({EDITION: self.record()})

    def test_public_reason_must_be_one_bounded_line(self):
        for reason in ('', ' ', ' αρχή', 'τέλος ', 'δύο\nγραμμές', 'δύο\rγραμμές', 'α' * 161, None, 7):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                self.collect({EDITION: self.record(reason=reason)})
        self.assertEqual(self.collect({EDITION: self.record(reason='α' * 160)})[EDITION]['reason'], 'α' * 160)

    def test_unknown_or_missing_fields_and_wrong_container_types_are_rejected(self):
        for invalid in ([], {EDITION: []}, {EDITION: {'reason': REASON}},
                        {EDITION: {'reporting_sha256': self.record()['reporting_sha256']}},
                        {EDITION: self.record(internal='fixture')}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.collect(invalid)

    def test_duplicate_json_keys_are_rejected_at_both_levels(self):
        record = json.dumps(self.record())
        key = json.dumps(EDITION)
        for raw in ('{' + key + ':' + record + ',' + key + ':' + record + '}',
                    '{' + key + ':{"reason":"discarded",' + record[1:] + '}'):
            self.path.write_text(raw, encoding='utf-8')
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                notices.collect(self.root, self.bundles, backend)
