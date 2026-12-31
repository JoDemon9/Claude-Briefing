"""Offline end-to-end replay using only already-public records and a frozen clock."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from test_synthesis import ROOT, load

r = load('resilience')
ID = '2026-12-15-morning'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def fixture():
    edition = read(ROOT/'content/editions'/f'{ID}.json')
    data = {k:edition[k] for k in ('markets','sports','panels','freshness','opportunities')}
    data['sports'].update(major_stories=[], briefings={})
    evidence, photos, candidates = {}, {}, []
    for path in edition['articles']:
        doc = read(ROOT/'content'/path)
        image = doc['image']
        desk = doc['daily']['section']
        if desk == 'sports' or 'source_review' not in image:
            continue
        source = next(s for s in doc['sources'] if s['url'] == image['source_url'])
        i = str(len(candidates)+1)
        alias = 'e'+i
        photos[alias] = dict(image=image,data=base64.b64encode((ROOT/'docs'/image['url']).read_bytes()).decode())
        ev = dict(id=alias,source=source,access='article_excerpt',title=doc['headline'],excerpt=doc['summary'])
        evidence[alias] = ev
        candidates.append(dict(id='c'+i,section=desk,title=doc['headline'],evidence=[ev]))
    pack = r.packs.seal(dict(version=1,edition_id=ID,baseline=None,baseline_stories=[],
        prepared_at=edition['prefetch_provenance']['prepared_at'],coverage_policy='auditable-v1',
        briefing_policy='depth-markets-v1', financial_policy='news-insights-v1',
        evidence=evidence,candidates=candidates,data=data,weather_status='available',
        source_photos=dict(photos=photos),failures=['private-canary']))
    return pack, datetime.fromisoformat(edition['published_at'])


class Resilience(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT/'templates/v2',self.root/'templates/v2')
        self.private = self.root/'private'
        self.run_dir = self.private/'research/runs'/ID
        self.run_dir.mkdir(parents=True)
        self.pack, now = fixture()
        self.path = self.run_dir/'research_pack.json'
        self.path.write_text(json.dumps(self.pack),encoding='utf-8')
        digest = r.module('context_view').synthesis(self.pack)
        (self.run_dir/'digest.md').write_text(digest,encoding='utf-8')
        self.text = r.deterministic(self.pack)
        self.target = self.root/'content/editions'/f'{ID}.json'
        self.submission = self.private/'sources/synthesis'/f'{ID}.md'
        self.submission.parent.mkdir(parents=True)
        self.ask = Mock(return_value=self.text)
        self.events = []
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now
        original = r.compose.module
        def frozen(name):
            obj = original(name)
            if name == 'research_pack':
                obj.datetime = Clock
            return obj
        self.enterContext(patch.object(r,'datetime',Clock))
        self.enterContext(patch.object(r.compose,'module',frozen))

    def submit(self, path=None):
        return r.compile_slot(self.root,self.private,ID,path,ask=self.ask,
                              report=lambda *event:self.events.append(event))

    def test_chatgpt(self):
        self.submission.write_text(self.text,encoding='utf-8')
        self.assertIsNone(self.submit())
        self.assertEqual(self.submit(self.submission),'chatgpt')
        self.ask.assert_not_called()

    def test_metadata_repairs_keep_report_and_require_real_priority_review(self):
        ev = next(line.split()[1] for line in self.text.splitlines() if line.startswith('@Evidence '))
        cid = next(c['id'] for c in self.pack['candidates'] if c['evidence'][0]['id'] == ev)
        text = self.text.replace('@Headline ', '@Tags red_sea,power_outages\n@Headline ', 1)
        text += f'@SkipPriority candidate={cid} reason="Το ρεπορτάζ υπάρχει ήδη στην έκδοση."\n'
        self.submission.write_text(text, encoding='utf-8')
        self.assertEqual(self.submit(self.submission), 'chatgpt')
        self.ask.assert_not_called()
        self.assertEqual(self.submission.read_text(encoding='utf-8'), text)
        first = read(self.root/'content'/read(self.target)['articles'][0])
        self.assertEqual(first['driver_tags'], ['red-sea','power-outages'])
        self.assertIn('@Headline '+first['headline'], self.text)

    def test_full_priority_set_survives_submission_and_backup(self):
        candidates = self.pack['candidates']
        lead = candidates[0]
        for i, candidate in enumerate(candidates):
            candidate.update(market_priority=0 if i == 0 else 7,
                             ranking=dict(evidence_delta=0, post_fetch_score=10-i))
        ranking = Mock()
        ranking.world_priority.side_effect = lambda c: 3 if c is lead else 0
        news = r.module('news_digest')
        news.mark_priorities(candidates, ranking)
        expected = {c['id'] for c in candidates[:3]}
        self.assertEqual({c['id'] for c in candidates if c.get('priority_required')}, expected)
        self.assertTrue(lead['world_review'])
        self.pack = r.packs.seal(self.pack)
        self.path.write_text(json.dumps(self.pack), encoding='utf-8')
        text = r.deterministic(self.pack)
        self.submission.write_text(text, encoding='utf-8')
        self.assertEqual(self.submit(self.submission), 'chatgpt')
        self.ask.assert_not_called()
        review = read(self.target)['selection_review']['priority_candidates']
        self.assertEqual(set(review), expected)
        self.assertTrue(all(value.startswith('covered:') for value in review.values()))

    def test_recomputing_priorities_clears_stale_flags_and_counts_overlap_once(self):
        candidates = self.pack['candidates']
        for i, candidate in enumerate(candidates):
            candidate.update(market_priority=8-i, ranking=dict(evidence_delta=0, post_fetch_score=10-i))
        candidates[-1].update(world_review=True, priority_required=True)
        ranking = Mock()
        ranking.world_priority.side_effect = lambda c: 3 if c is candidates[0] else 0
        news = r.module('news_digest')
        news.mark_priorities(candidates, ranking)
        self.assertEqual([c for c in candidates if c.get('world_review')], candidates[:1])
        self.assertEqual([c for c in candidates if c.get('priority_required')], candidates[:2])
        news.mark_priorities(candidates, None)
        self.assertFalse(any(c.get('world_review') for c in candidates))
        self.assertEqual([c for c in candidates if c.get('priority_required')], candidates[:2])

    def test_schema_rejection_tries_sealed_backup_once_without_model(self):
        self.submission.write_text(self.text, encoding='utf-8')
        compile_payload = r.compose.compile_payload
        def reject_original(payload, root):
            if 'Εφεδρική έκδοση' not in payload.get('title', ''):
                raise r.ValidationError('private-canary')
            return compile_payload(payload, root)
        with patch.object(r.compose, 'compile_payload', side_effect=reject_original) as compile_mock:
            self.assertEqual(self.submit(self.submission), 'deterministic-fallback')
            self.assertEqual(compile_mock.call_count, 2)
        self.assertEqual(self.events, [(ID, 'chatgpt', 'schema_rejection'),
                                       (ID, 'deterministic-fallback', 'compiled')])
        self.assertEqual(self.submission.read_text(encoding='utf-8'), self.text)
        self.ask.assert_not_called()

    def test_shared_schema_failure_stops_after_backup_without_writing(self):
        self.submission.write_text(self.text, encoding='utf-8')
        with patch.object(r.compose, 'compile_payload', side_effect=r.ValidationError('private-canary')) as compile_mock:
            with self.assertRaises(r.ValidationError):
                self.submit(self.submission)
            self.assertEqual(compile_mock.call_count, 2)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.events[-1], (ID, 'deterministic-fallback', 'compiler_failed'))
        self.ask.assert_not_called()

    def test_backup_chooses_greek_and_protects_late_international_event(self):
        world = [c for c in self.pack['candidates'] if c['section'] == 'world']
        world[0]['evidence'][0]['title'] = 'An English headline about Cyprus'
        world[1]['evidence'][0]['excerpt'] = 'An English report from an agency with a single Greek name Κύπρος. ' * 3
        last = world[-1]
        last['title'] = last['evidence'][0]['title'] = 'Στρατιωτική επίθεση σε λιμάνι'
        last['ranking'] = dict(post_fetch_score=8)
        ranking = r.module('editorial_ranking')
        r.module('news_digest').protect_world_event(self.pack['candidates'], ranking)
        self.assertTrue(last['priority_required'])
        self.assertTrue(last['world_review'])
        text = r.deterministic(self.pack)
        self.assertEqual(next(l for l in text.splitlines() if l.startswith('@Headline ')),
                         '@Headline '+last['title'])
        self.assertNotIn('An English', text)
        for candidate in self.pack['candidates']:
            candidate['evidence'][0]['title'] = 'Only English is available'
        with self.assertRaisesRegex(ValueError, 'no_eligible_reporting'):
            r.deterministic(self.pack)

    def test_mixed_language_submission_cannot_publish(self):
        article = dict(story_id='a', section='world', headline='Ελληνικός τίτλος',
                       summary='A full English news report about Αθήνα.')
        self.assertIn('News headlines and summaries must be in Greek',
                      list(r.packs.submission_errors(dict(articles=[article]), {})))
        self.assertTrue(r.packs.greek_prose('Η ΕΕ ζητά εξηγήσεις από την OpenAI'))

    def test_current_report_beats_funeral_and_history_in_both_paths(self):
        ranking = r.module('editorial_ranking')
        world = [c for c in self.pack['candidates'] if c['section'] == 'world']
        funeral, lead = world[0], world[-1]
        funeral['ranking'] = dict(post_fetch_score=14, exceptional=True)
        funeral['title'] = 'Funeral held for commander killed in air strike'
        funeral['evidence'][0]['excerpt'] = 'The funeral took place on Monday after an air strike.'
        lead['ranking'] = dict(post_fetch_score=8, exceptional=True)
        lead['title'] = lead['evidence'][0]['title'] = 'Μια αναδρομή στην παλαιότερη εισβολή'
        past = 'Η εισβολή τον Απρίλιο του 1961 αποδείχθηκε μεγάλη αποτυχία, όπως ανακοίνωσε η τότε κυβέρνηση.'
        current = 'Η νέα στρατιωτική επίθεση ξεκίνησε τα ξημερώματα της Δευτέρας στο λιμάνι.'
        lead['evidence'][0]['excerpt'] = past
        self.assertFalse(list(ranking.current_action_passages(past)))
        lead['evidence'][0]['excerpt'] += '\n[…]\n'+current
        r.module('news_digest').protect_world_event([funeral, lead], ranking)
        self.assertTrue(lead['world_review'])
        self.assertNotIn('world_review', funeral)
        first = next(l for l in r.deterministic(self.pack).splitlines() if l.startswith('@Fact '))
        self.assertIn(current, first)
        self.assertNotIn(past, first)

    def test_crisis_survives_evening_cap_but_respects_explicit_omission(self):
        records = {key:dict(story_id=key, id=key, image={'url':'photo'}, daily={'section':'cyprus'},
                            headline='Ανακοίνωση του υπουργείου', summary='Νέα μέτρα στην πόλη.')
                   for key in ('local','diplomacy')}
        records['diplomacy']['summary'] = 'Ανησυχία για τη στρατιωτική επιχείρηση στο εξωτερικό.'
        pack = dict(baseline={'edition_id':ID}, baseline_stories=list(records.values()))
        for omitted in ({}, {'diplomacy':'Η πρωινή ανακοίνωση έχει ήδη αντικατασταθεί.'}):
            payload = dict(edition_id=ID.replace('morning','evening'),
                           articles=[dict(section='cyprus') for _ in range(4)],
                           selection_review={'omitted_stories':dict(omitted)})
            errors = []
            r.packs._apply_evening_auto_carries(payload, pack, records, errors)
            self.assertEqual(errors, [])
            self.assertEqual(payload['carry_story_ids'], ['local' if omitted else 'diplomacy'])

    def test_republished_baseline_still_requires_exact_historical_evidence(self):
        baseline = r.module('baseline')
        prior = dict(id=ID, status='published', articles=['articles/day/a.json'])
        ref = dict(edition_id=ID, fingerprint=baseline.fingerprint(prior, [{'id':'a'}]))
        for name,value in [('editions/'+ID+'.json', dict(prior,title='Διόρθωση')),
                           ('edition-revisions/'+ref['fingerprint']+'.json',prior),
                           ('articles/day/a.json',{'id':'a'})]:
            path = self.root/'content'/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(value),encoding='utf-8')
        self.assertEqual(baseline.load(self.root,ref)[0],prior)
        path.write_text('{"id":"other"}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'fingerprint mismatch'):
            baseline.load(self.root,ref)

    def test_single_repair(self):
        broken = self.text.replace('lead=false','lead=true',1)
        indexes = [i for i,line in enumerate(broken.splitlines(),1) if 'lead=true' in line]
        self.submission.write_text(broken,encoding='utf-8')
        self.ask.return_value = json.dumps(indexes[1:])
        self.assertEqual(self.submit(self.submission),'chatgpt+gemini-repair')
        self.ask.assert_called_once()
        self.assertNotIn('private-canary',self.ask.call_args.args[0])
        self.assertEqual(self.submission.read_text(encoding='utf-8'),broken)

    def test_rejected_file_recovers_once_without_overwriting_submission(self):
        broken = self.text.replace('@Evidence ', '@Evidence missing-', 1)
        self.submission.write_text(broken,encoding='utf-8')
        self.assertEqual(self.submit(self.submission),'gemini-backup')
        self.assertEqual(self.events,[(ID,'chatgpt','compiler_rejection'),
            (ID,'chatgpt+gemini-repair','no_safe_edit'),(ID,'gemini-backup','compiled')])
        self.assertIn('Gemini',read(self.target)['title'])
        self.assertEqual(self.submission.read_text(encoding='utf-8'),broken)
        self.assertIsNone(self.submit())
        self.ask.assert_called_once()

    def test_v3_emergency_evening_counts_carries_before_coverage(self):
        morning = read(ROOT/'content/editions'/f'{ID}.json')
        articles = [read(ROOT/'content'/path) for path in morning['articles']]
        baseline = dict(edition_id=ID,fingerprint=r.module('baseline').fingerprint(morning,articles))
        pack = r.packs.seal(dict(self.pack,edition_id=ID.replace('morning','evening'),
            editorial_profile='oracle-v3',baseline=baseline,
            baseline_stories=[dict(story_id=a['story_id']) for a in articles]))
        text = r.deterministic(pack,ROOT)
        self.assertNotIn('@Omit ',text)
        # Three fresh world extracts plus one carry. Only two Cyprus stories exist.
        self.assertNotIn('@Coverage section=world',text)
        self.assertIn('@Coverage section=cyprus',text)
        for candidate in pack['candidates']:
            if candidate['section'] == 'world':
                self.assertNotIn('@Exclude candidate='+candidate['id']+' ',text)

    def test_wrong_pack_does_not_trigger_generation(self):
        self.submission.write_text(self.text.replace(self.pack['sha256'],'0'*64),encoding='utf-8')
        with self.assertRaisesRegex(r.Unavailable,'pack_mismatch'):
            self.submit(self.submission)
        self.ask.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_backup(self):
        self.assertEqual(self.submit(),'gemini-backup')
        prompt = self.ask.call_args.args[0]
        for forbidden in ('private-canary','PUBLIC_BRIEFING_TOKEN','submission_ready','Collection pipeline'):
            self.assertNotIn(forbidden,prompt)
        self.assertIn('Gemini',read(self.target)['title'])

    def check_fallback(self, reason):
        self.ask = r.gemini
        self.assertEqual(self.submit(),'deterministic-fallback')
        self.assertIn((ID,'gemini-backup',reason),self.events)
        edition = read(self.target)
        self.assertEqual(edition['prefetch_provenance']['sha256'],self.pack['sha256'])
        self.assertEqual(len(edition['markets']),len(self.pack['data']['markets']))
        self.assertEqual(edition['sports']['coverage'],self.pack['data']['sports']['coverage'])
        self.assertEqual(edition['panels'],self.pack['data']['panels'])
        self.assertNotIn(reason,json.dumps(edition))

    @patch.object(os, 'environ', dict(os.environ, GEMINI_API_KEY=''))
    def test_no_key(self):
        self.check_fallback('missing_key')

    @patch.object(os, 'environ', dict(os.environ, GEMINI_API_KEY='fixture', GEMINI_MODEL=''))
    def test_throttled(self):
        with patch.object(r.http.client,'HTTPSConnection') as conn:
            conn.return_value.getresponse.return_value.__enter__.return_value.status = 429
            self.check_fallback('http_429')
            conn.return_value.request.assert_called_once()

    def test_tamper(self):
        self.path.write_text(json.dumps(self.pack | {'version':2}),encoding='utf-8')
        with self.assertRaises(ValueError):
            self.submit()
        self.ask.assert_not_called()

    def test_race(self):
        started, resume = threading.Event(), threading.Event()
        def paused(prompt):
            started.set()
            resume.wait(10)
            return self.text
        self.ask.side_effect = paused
        with ThreadPoolExecutor(2) as pool:
            backup = pool.submit(self.submit)
            self.assertTrue(started.wait(10))
            self.submission.write_text(self.text,encoding='utf-8')
            try:
                with self.assertRaisesRegex(ValueError,'Another publication'):
                    self.submit(self.submission)
            finally:
                resume.set()
            self.assertEqual(backup.result(),'gemini-backup')
        self.assertIsNone(self.submit(self.submission))
        self.assertEqual(sum(event[-1]=='compiled' for event in self.events),1)

    def test_bad_patch_cannot_rewrite_and_backup_falls_through_once(self):
        broken = self.text.replace('lead=false','lead=true',1)
        self.ask.side_effect = [broken, '{"1":"replacement"}']
        self.assertEqual(self.submit(),'deterministic-fallback')
        self.assertEqual(self.ask.call_count,2)
        self.assertIn((ID,'gemini-backup','invalid_patch'),self.events)

    def test_digest_tamper_never_sent(self):
        (self.run_dir/'digest.md').write_text('private-canary',encoding='utf-8')
        self.assertEqual(self.submit(),'deterministic-fallback')
        self.ask.assert_not_called()

    def test_aggregate_repairs_only_reported_lines(self):
        stale = '@Coverage section=world reason="Redundant coverage explanation."'
        text = self.text + stale+'\n@Exclude candidate=c100 reason="Conflicts with selection."\n'
        issues = ValueError('Selected candidate cannot also be excluded: c100 | '
                            'Remove stale world coverage note after meeting the target')
        last = len(text.splitlines())
        self.ask.return_value = json.dumps([last-1,last])
        fixed = r.repair(text,issues,self.pack,self.ask)
        self.assertEqual(fixed.rstrip(),self.text.rstrip())
        self.ask.assert_called_once()

    def test_midday_ai_and_recovery_are_disabled(self):
        midday = '2026-12-16-midday'
        self.assertIsNone(r.compile_slot(self.root, self.private, midday, ask=self.ask,
                                         report=lambda *event: self.events.append(event)))
        self.assertIn((midday, 'skip', 'midday_disabled'), self.events)
        self.ask.assert_not_called()
