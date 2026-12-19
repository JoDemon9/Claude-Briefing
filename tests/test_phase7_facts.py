"""Synthetic cases only. No private research is needed."""
import unittest

from test_phase4_editorial import _base_pack, _cand, load

news = load('news_digest')
view = load('context_view')
ranking = load('editorial_ranking')


class FactsTests(unittest.TestCase):
    def test_amounts_and_target_survive_a_byline(self):
        body = ('Όνομα Συντάκτη\nΤο κράτος πλήρωσε 260 εκατομμύρια ευρώ για έργο κόστους 410 εκατομμυρίων. '
                'Ο στόχος είναι να ολοκληρωθεί μέχρι το 2032.\n' + 'Άλλο κείμενο. ' * 60)
        out = news.fact_excerpt(body, 'Πληρώθηκαν €260 εκατομμύρια', 145)
        self.assertTrue(all(n in out for n in ('260','410','2032')))
        self.assertNotIn('Συντάκτη', out)
        self.assertLessEqual(len(out), 145)
        self.assertTrue(all(p in body for p in out.split('\n[…]\n')))

    def test_statements_and_qualifications_are_verbatim(self):
        body = ('This video cannot be played\nThe forward says he wants to leave because of limited minutes.\n'
                'The club denied that a transfer has been agreed.\nREAD MORE: Player signs for another side')
        out = news.fact_excerpt(body, 'Forward wants to leave club for €20m', 130)
        self.assertIn('wants to leave', out)
        self.assertIn('denied', out)
        self.assertNotIn('20m', out)
        self.assertNotIn('READ MORE', out)

    def test_only_new_packs_change_projection(self):
        c = _cand('c1','world','Flood kills 32 people',
                  'Staff writer\nThe flood killed 32 people, local officials said.\n' + 'Background material. '*180)
        pack = _base_pack(candidates=[c])
        before = view.synthesis(pack)
        after = view.synthesis(dict(pack, excerpt_policy='facts-v1'))
        self.assertIn('The flood killed 32 people', after)
        self.assertIn('Never infer home/away', after)
        self.assertNotIn('Never infer home/away', before)
        self.assertEqual(before, view.synthesis(pack))
        self.assertLessEqual(len(after.encode()), 48000)

    def test_local_priorities(self):
        def score(title):
            return ranking.score_discovery({'section':'cyprus','title':title})['total']
        for title in ('Έλεγχος για μονάδες αφαλάτωσης', 'Στήριξη €2 εκ. σε παραγωγούς',
                      'Αποσύρονται επικίνδυνες θερμάστρες', 'Προοπτικές ανάπτυξης της οικονομίας'):
            self.assertGreater(score(title), score('Ετήσια γενική συνέλευση'), title)
