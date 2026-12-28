"""Synthetic tests for the explicit, offline local-read comparison."""
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


def load(name):
    path = Path(__file__).resolve().parents[1]/'scripts/v2'/(name+'.py')
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


ranking = load('editorial_ranking')
trial = load('cyprus_priority')
news = load('news_digest')
AT = datetime(2026, 12, 1, 5, tzinfo=timezone.utc)


def pair(key, title, *, section='cyprus', origin=None, exceptional=False, **extra):
    item = dict(title=title, publisher=origin or key, section=section,
                url=f'https://paper.example/{key}', published_at=(AT-timedelta(hours=1)).isoformat(),
                feed_retrieved_at=AT.isoformat())
    item.update(extra)
    score = dict(topic_key=key, exceptional=exceptional, total=1,
                 dimensions=dict(scale=1, sports_confirmation=1, local_personal=0))
    return ([item],score)


def plan_with(old, *pool):
    queue = [old] + [pair(str(i),f'Local report {i}') for i in range(5)] + list(pool)
    return ranking.plan_initial_allocation(queue)


def compare(plan, stories=()):
    return trial.revise(plan, AT, stories, ranking.canonical_url)


class LocalReadTests(unittest.TestCase):
    def setUp(self):
        self.recap = pair('recap','Οι ειδήσεις που διαβάσατε περισσότερο')
        self.road = pair('road','Κλειστός δρόμος στη Λεμεσό')

    def test_action_and_location_then_official_origin(self):
        other = pair('a','Road closure in Nicosia')
        official = pair('b','Road closure in Ypsonas',url='https://traffic.gov.cy/works')
        plan = plan_with(self.recap, pair('c','Limassol photo gallery'), other, self.road, official)
        revised = compare(plan)
        self.assertEqual(revised['selected_pairs'][0], official)
        self.assertEqual(plan['selected_pairs'][0], self.recap)
        self.assertEqual(revised['cyprus_changes'][0]['reason'],'recap')
        self.assertFalse(trial.official('https://gov.cy.example/works'))

    def test_high_consequence_precedes_location_bonus(self):
        plan = plan_with(self.recap,pair('a','Master plan for Limassol'),pair('b','Water cut in Larnaca'))
        self.assertEqual(compare(plan)['selected_pairs'][0][0][0]['url'],'https://paper.example/b')
        for title in ('Lemesos housing permit approved','Νομοσχέδιο για τη φορολογία επιχειρήσεων',
                      'Public consultation on property tax','New infrastructure approved'):
            self.assertIsNotNone(trial.priority(pair('d', title)[0][0], AT))

    def test_never_trade_protected_slots_or_clusters(self):
        for extra in ({'exceptional':True},{'finance_candidate':True},{'midday_only':True},{'sports_lane':'football'}):
            for old,new in ((pair('a','Most read stories',**extra),self.road),
                            (self.recap,pair('b','Road closure',**extra))):
                self.assertEqual(compare(plan_with(old,new))['cyprus_changes'],[])
        for candidate in (self.recap,self.road):
            candidate[0].append(pair('copy','Second source')[0][0])
            self.assertFalse(compare(plan_with(self.recap,self.road))['cyprus_changes'])
            candidate[0].pop()
        for title in ('Our view: official emergency warning','Cyprus team beat visitors for 2-1 win',
                      'Police arrest another suspect in Ypsonas'):
            self.assertFalse(compare(plan_with(pair('a',title),self.road))['cyprus_changes'])

    def test_stale_future_missing_and_foreign_items(self):
        for when in (None,'not a date','2026-12-01T04:30:00',(AT+timedelta(seconds=1)).isoformat(),
                     (AT-timedelta(hours=18,seconds=1)).isoformat()):
            item=pair('a','Water cut in Limassol',published_at=when)
            self.assertFalse(compare(plan_with(self.recap,item))['cyprus_changes'])
        for title in ('Road closure in Athens','Water cut in London','Warning lifted in Cyprus',
                      'Limassol retrospective','Opinion: New mortgage terms',
                      'Player suspension in Limassol','Current squad approved'):
            self.assertFalse(compare(plan_with(self.recap,pair('b',title)))['cyprus_changes'])

    def test_no_repeated_headline_url_or_loss_of_diversity(self):
        plan = plan_with(self.recap,self.road)
        for previous in ({'headline':'ΚΛΕΙΣΤΟΣ  ΔΡΟΜΟΣ ΣΤΗ ΛΕΜΕΣΟ'},
                         {'sources':[{'url':'https://paper.example/road?utm_source=wire'}]}):
            self.assertFalse(compare(plan,[previous])['cyprus_changes'])
        self.assertFalse(compare(plan_with(self.recap,pair('a','Deadline in Cyprus',origin='1')))['cyprus_changes'])

    def test_two_slot_limit_and_deterministic_order(self):
        rows = [pair(str(i),f'Most read stories {i}') for i in range(6)]
        rows += [pair('r'+str(i),f'Road closure {i}') for i in range(4)]
        plan=ranking.plan_initial_allocation(rows)
        first=compare(plan)
        self.assertEqual(first,compare(plan))
        self.assertEqual(len(first['cyprus_changes']),2)
        self.assertEqual(len(first['reasons']),6)

    def test_full_request_queue_preserves_other_desks_and_corroboration(self):
        rows = [self.recap]+[pair(str(i),f'Report {i}') for i in range(5)]+[self.road]
        rows += [pair('w'+str(i),f'World {i}',section='world',exceptional=i<5) for i in range(20)]
        rows[7][0].append(pair('confirm','Independent confirmation',section='world')[0][0])
        rows += [pair('f'+str(i),f'Finance {i}',section='world',finance_candidate=True) for i in range(3)]
        rows += [pair(lane,lane,section='sports',sports_lane=lane) for lane in ranking.CORE_FAVOURITES]
        class Client:
            def many(self,urls):
                return {url:{} for url in urls}
        with patch.object(news,'_read_evidence',return_value={'access':'article_excerpt'}):
            old = news._phase3_collection(rows,Client(),AT,policy='phase2-v1',news_led=True)
            new = news._phase3_collection(rows,Client(),AT,policy='phase2-v1',news_led=True,cyprus_trial=[])
        self.assertEqual(len(old[0]),24)
        self.assertEqual(len(new[1]),24)
        self.assertEqual(set(new[1])-set(old[1]),{'https://paper.example/road'})
        self.assertEqual(set(old[1])-set(new[1]),{'https://paper.example/recap'})
        self.assertEqual(new[-1],old[-1])
        self.assertEqual(new[-1]['independent_confirmed'],1)
        self.assertEqual(new[3]['https://paper.example/road'],'cyprus_service_priority')

    def test_unavailable_swap_cannot_spend_last_confirmation_or_sports_repair(self):
        rows = [self.recap]+[pair(str(i),f'Report {i}') for i in range(5)]+[self.road]
        rows += [pair('w'+str(i),f'World {i}',section='world',exceptional=True) for i in range(10)]
        rows[7][0].append(pair('confirm','Independent confirmation',section='world')[0][0])
        rows += [pair('f'+str(i),f'Finance {i}',section='world',finance_candidate=True) for i in range(3)]
        rows += [pair(lane,lane,section='sports',sports_lane=lane) for lane in ranking.CORE_FAVOURITES]
        lane = next(iter(ranking.CORE_FAVOURITES))
        rows.append(pair('backup','Second club report',section='sports',sports_lane=lane))

        class Client:
            def many(self,urls):
                return {url:{} for url in urls}

        for unavailable, final in [({'road'},'confirm'),({'road',lane},'backup')]:
            def evidence(item, *args):
                failed = item['url'].rsplit('/',1)[1] in unavailable
                return {'access':'unavailable' if failed else 'article_excerpt'}
            with self.subTest(final=final), patch.object(news,'_read_evidence',side_effect=evidence):
                old = news._phase3_collection(rows,Client(),AT,policy='phase2-v1',news_led=True)
                new = news._phase3_collection(rows,Client(),AT,policy='phase2-v1',news_led=True,cyprus_trial=[])
                self.assertEqual(len(old[1]),24)
                self.assertEqual(len(new[1]),24)
                self.assertEqual(new[-1],old[-1])
                self.assertEqual(new[-1]['independent_confirmed'],int(final=='confirm'))
                self.assertIn('https://paper.example/'+final,new[1])
                self.assertNotIn('https://paper.example/recap',new[1])
                self.assertEqual(new[2]['https://paper.example/road']['access'],'unavailable')

    def test_explicit_trial_only_accepts_ranked_mornings(self):
        for slot,rank in [('midday','phase3-v1'),('evening','phase3-v1'),('morning','legacy')]:
            with self.assertRaisesRegex(ValueError,'ranked morning'):
                news.collect('.',{'edition_id':'2026-12-01-'+slot},None,AT,None,
                             discovery_policy='phase2-v1',ranking_policy=rank,cyprus_trial=True)
