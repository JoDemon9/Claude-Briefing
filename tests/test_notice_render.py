"""Synthetic reader checks for edition notices and the independent live clock."""
from copy import deepcopy
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('notice_render_build', ROOT/'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
ui = build.load_module('newspaper_ui')
daily = build.load_module('daily')
DATE = '2030-01-10'
MORNING, EVENING = DATE+'-morning', DATE+'-evening'
CORRECTED_AT = DATE+'T22:04:00+00:00'
BACKUP = dict(kind='backup', reason='Χρησιμοποιήθηκαν αποσπάσματα πηγών.', corrected_at=None)
CORRECTION = dict(kind='corrected', reason='Αποκαταστάθηκε η πλήρης σύνθεση.', corrected_at=CORRECTED_AT)
PAGE = """<html lang="el"><head></head><body><main class="wrap" id="main">
<div class="introbar"><b>Ημερομηνία</b><span>Δημοσίευση</span></div>
<nav class="edition-desk"><b>Εκδόσεις</b><a href="../morning/2030-01-10.html">Πρωινή</a></nav>
<article class="front-lead"><h2>Κύριο θέμα</h2></article>
</main></body></html>"""


class NoticeRenderTests(unittest.TestCase):
    def setUp(self):
        self.b = SimpleNamespace(**vars(build))
        self.b.edition_notices = {}
        self.edition = dict(id=EVENING, date=DATE, type='evening', timezone='Asia/Nicosia',
                            published_at=DATE+'T17:31:00+00:00', editorial_profile='oracle-v3')
        self.day = dict(date=DATE, timezone='Asia/Nicosia', updated_at=DATE+'T19:58:00+00:00',
                        missing_slots=[], editions=[
                            dict(id=MORNING, type='morning', url=f'morning/{DATE}.html',
                                 published_at=DATE+'T05:27:00+00:00'),
                            dict(id=EVENING, type='evening', url=f'evening/{DATE}.html',
                                 published_at=self.edition['published_at'])])

    def render(self, day=None, text=PAGE):
        before = deepcopy((self.edition, day, self.b.edition_notices))
        html = ui.decorate(self.b, text, self.edition, day)
        self.assertEqual((self.edition, day, self.b.edition_notices), before)
        return BeautifulSoup(html, 'html.parser')

    def test_normal_issue_does_not_inherit_other_slots_or_dates(self):
        normal = self.render()
        self.assertFalse(normal.select('.edition-notice'))
        self.assertFalse(normal.select('link[href*="edition-notices.css"]'))
        self.b.edition_notices = {MORNING: BACKUP, '2030-01-09-evening': CORRECTION}
        self.assertEqual(str(self.render()), str(normal))
        self.b.edition_notices.pop(MORNING)
        self.assertFalse(self.render(self.day).select('.edition-notice'))

    def test_backup_is_visible_by_the_original_clock_and_escapes_reason(self):
        reason = 'Η πλήρης σύνθεση <em>Α & Β</em> δεν ήταν διαθέσιμη.'
        self.b.edition_notices[EVENING] = dict(BACKUP, reason=reason)
        doc = self.render()
        note, = doc.select('.publication-bar ~ .edition-notice')
        self.assertEqual(note.get('role'), 'note')
        self.assertEqual(note['data-edition-id'], EVENING)
        self.assertEqual(note['data-edition-status'], 'backup')
        self.assertIn('Εφεδρική έκδοση', note.get_text(' ', strip=True))
        self.assertIn('βραδινή', note.get_text().lower())
        self.assertIn(reason, note.get_text())
        self.assertIsNone(note.find('em'))
        self.assertFalse(note.has_attr('hidden'))
        self.assertIsNone(note.find_parent('details'))
        self.assertFalse(note.select('.notice-corrected'))
        for selector in ('.introbar > span time', 'time.notice-published'):
            clock = doc.select_one(selector)
            self.assertEqual(clock['datetime'], self.edition['published_at'])
            self.assertIn('19:31', clock.get_text())

    def test_correction_crosses_local_midnight_without_replacing_publication(self):
        self.b.edition_notices[EVENING] = CORRECTION
        doc = self.render()
        note, = doc.select('.edition-notice[data-edition-status="corrected"]')
        self.assertIn('Διορθωμένη έκδοση', note.get_text(' ', strip=True))
        self.assertIn(CORRECTION['reason'], note.get_text())
        self.assertNotIn('Εφεδρική έκδοση', note.get_text())
        self.assertEqual(note.select_one('.notice-published')['datetime'], self.edition['published_at'])
        corrected, = note.select('time.notice-corrected')
        self.assertEqual(corrected['datetime'], CORRECTED_AT)
        self.assertIn('11/01', corrected.get_text())
        self.assertIn('00:04', corrected.get_text())

    def test_only_morning_was_corrected_and_no_correction_time_is_known(self):
        self.b.edition_notices[MORNING] = dict(CORRECTION, corrected_at=None)
        doc = self.render(self.day)
        note, = doc.select('.edition-notice')
        self.assertEqual(note['data-edition-id'], MORNING)
        self.assertIn('πρωινή', note.get_text().lower())
        self.assertIn('Διορθωμένη έκδοση', note.get_text(' ', strip=True))
        self.assertIn('07:27', note.get_text())
        self.assertNotIn('19:31', note.get_text())
        self.assertEqual([t['datetime'] for t in note.select('time')], [self.day['editions'][0]['published_at']])
        self.assertFalse(note.select('.notice-corrected'))
        self.assertEqual(doc.select_one('.introbar > span time')['datetime'], self.day['updated_at'])

    def test_both_slots_survive_redecoration_and_current_view_without_duplicates(self):
        self.b.edition_notices = {EVENING: CORRECTION, MORNING: BACKUP}
        doc = self.render(self.day)
        notes = doc.select('.edition-notice')
        self.assertEqual([n['data-edition-id'] for n in notes], [MORNING, EVENING])
        by_id = {n['data-edition-id']: n for n in notes}
        self.assertEqual(by_id[MORNING]['data-edition-status'], 'backup')
        self.assertEqual(by_id[EVENING]['data-edition-status'], 'corrected')
        expected = [str(n) for n in notes]
        decorated = self.render(self.day, str(doc))
        self.assertEqual([str(n) for n in decorated.select('.edition-notice')], expected)
        self.assertEqual(len(decorated.select('link[rel="stylesheet"][href*="edition-notices.css"]')), 1)
        before = deepcopy(self.day)
        daily.current_status(self.b, doc, self.day, ui.HUB)
        self.assertEqual(self.day, before)
        self.assertEqual([str(n) for n in doc.select('.edition-notice')], expected)
        clock, = doc.select('[data-published-slot]')
        self.assertEqual(clock['data-published-slot'], 'evening')
        self.assertEqual(clock['datetime'], self.edition['published_at'])
        self.assertTrue(doc.select_one('.wire-clock'))
        self.assertTrue(doc.select_one('[data-edition-delay]'))
