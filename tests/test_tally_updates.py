"""Synthetic comparisons never establish identity or alter evidence."""
from datetime import timedelta
import copy
import unittest

from test_reader_memory import AT, pair, PROFILE, memory, prepare, load, _base_pack, _cand, view
from test_resilience import fixture

tallies = load('tally_updates')
ranking = load('editorial_ranking')
backup = load('resilience')


def history(title, days=1, key='earlier'):
    row = dict(headline=title,section='world',at=(AT-timedelta(days=days)).isoformat())
    return tallies.recent({key:[row]},AT)


def report(title):
    return dict(section='world',title=title)


class TallyTests(unittest.TestCase):
    def test_only_the_death_count_changes(self):
        for title in ('Σεισμός στη Λίμα με {} νεκρούς', '{} dead after earthquake in Lima'):
            old=history(title.format(5))
            for total in (7,8):
                self.assertTrue(tallies.comparison(report(title.format(total)),old)['same_wording'])
            self.assertFalse(tallies.comparison(report(title.format(7)),history(title.format(5),8)))
            self.assertFalse(tallies.comparison(report(title.format(7)),history(title.format(5),-1)))
        old=history('5 dead after earthquake in Lima on 12 May')
        self.assertIsNone(tallies.comparison(report('7 dead after earthquake in Lima on 14 May'),old))
        self.assertIsNone(tallies.comparison(report('7 νεκροί'),history('5 νεκροί')))

    def test_reworded_reports_are_comparisons_only(self):
        old=history('Στους 54 οι νεκροί από την κατολίσθηση στο νοτιοανατολικό Περού')
        newer=report('Περού: Σε 64 ανήλθε ο αριθμός των νεκρών από την κατολίσθηση λάσπης')
        self.assertFalse(tallies.comparison(newer,old)['same_wording'])
        newer=report('Περού: Στους 73 οι νεκροί από την κατολίσθηση λάσπης')
        self.assertFalse(tallies.comparison(newer,old)['same_wording'])
        self.assertIsNone(tallies.comparison(report('Ecuador landslides kill 17 as mudslide death toll in Peru climbs over 70'),old))

    def test_actor_is_not_location_and_cities_are_distinct(self):
        prior=history('Οι Χούθι αναφέρουν 28 νεκρούς από πλήγμα στο λιμάνι της Μόκα',key='yemen-mocha-airstrike')
        other=history('Οι Χούθι αναφέρουν 11 νεκρούς από πλήγμα στην Ταΐζ',key='yemen-taiz-airstrike')
        item=report('Saudi airstrike kills 37 in Houthi stronghold')
        body='The death toll from the airstrike in the port city of Mocha has risen to 37.'
        self.assertIsNone(tallies.comparison(item,other,body))
        self.assertFalse(tallies.comparison(item,prior,body)['same_wording'])
        self.assertIsNone(tallies.comparison(report('Στους 37 ανεβάζουν οι Χούθι τον απολογισμό του πλήγματος στη Μόκα'),other))
        self.assertIsNone(tallies.comparison(report('Στους 15 οι νεκροί από πλήγματα στο Κουρσκ'),
                          history('Στους 4 οι νεκροί από πλήγματα στην Ουκρανία'),'Η Ρωσία στην Ουκρανία.'))

    def test_new_action_in_any_report_protects_the_cluster(self):
        old=history('5 dead after earthquake in Lima')
        title='7 dead after earthquake in Lima'
        for change in ('New attack','Evacuation ordered','Survivors rescued','Correction','Police investigate',
                       'Άρχισε εκκένωση', 'Νέα πλήγματα', 'Διασώθηκαν δύο παιδιά', 'Νέα έρευνα'):
            with self.subTest(change=change):
                self.assertIsNone(tallies.comparison(report(title),old,'Details. '*100+change))
        c=_cand('c1','world',title,'An updated toll.')
        snapshot=copy.deepcopy(c)
        self.assertIn('c1',tallies.checks([c],old))
        self.assertEqual(c,snapshot)
        c['evidence'].append(dict(access='article_excerpt', title='New attack in Lima',excerpt='Other event'))
        self.assertFalse(tallies.checks([c],old))

    def test_distinct_choices_precede_recounts_and_emergencies_stay_protected(self):
        rows=[pair(str(i),section='world') for i in range(7)]
        rows[0][1].update(tally_followup=True)
        rows[1][1].update(tally_followup=True,exceptional=True)
        plan=ranking.plan_initial_allocation(rows)
        self.assertIn(rows[1],plan['selected_pairs'])
        self.assertNotIn(rows[0],plan['selected_pairs'])
        self.assertIn(rows[0],plan['queues']['world'])
        self.assertIn(rows[0],ranking.plan_initial_allocation(rows[:2])['selected_pairs'])

    def test_private_guide_joint_favourites_and_historical_compatibility(self):
        profile=dict(PROFILE,sports={'omonoia':3,'manutd':3,'realmadrid':2})
        c=_cand('c1','world','7 dead after earthquake in Lima','An updated toll.',pri=True)
        ctx=memory.context([c],profile,{},lambda t:[])
        ctx['tally_checks']=tallies.checks([c],history('5 dead after earthquake in Lima'))
        old=dict(_base_pack(candidates=[c]),excerpt_policy='facts-v1')
        previous,original=prepare.prepare_digest(old)
        pack,text=prepare.prepare_digest(dict(old,reader_context=ctx))
        self.assertIn('equal): omonoia, manutd',text)
        self.assertNotIn('Omonoia first.',text)
        self.assertIn('A revised toll alone',text)
        self.assertIn('Compare c1',text)
        self.assertIn('Required decisions: c1',text)
        self.assertEqual(pack['visible_candidate_ids'],previous['visible_candidate_ids'])
        self.assertEqual(view.synthesis(previous),original)
        self.assertIn('Omonoia first.',original)
        self.assertNotIn('A revised toll alone',original)
        self.assertEqual(view.synthesis(pack),text)

    def test_backup_records_why_a_repeated_count_was_skipped(self):
        pack,_=fixture()
        first=pack['candidates'][0]
        first['priority_required']=True
        pack['reader_context']={'tally_checks':{first['id']:dict(same_wording=True)}}
        text=backup.deterministic(pack)
        self.assertNotIn('@Headline '+first['title'],text)
        self.assertIn('@SkipPriority candidate='+first['id'],text)
        self.assertIn('απολογισμό',text)
