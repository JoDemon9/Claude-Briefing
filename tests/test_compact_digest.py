"""Use public fixtures to compare the author view with the full allocation."""
import json
import unittest
from unittest.mock import patch

from test_phase4_editorial import _base_pack, _cand, _morning_candidates, load

view = load('context_view')
prepare = load('prepare_run')
packs = load('research_pack')


def current(**kwargs):
    kwargs.setdefault('candidates', _morning_candidates())
    return packs.seal(dict(_base_pack(**kwargs), excerpt_policy='facts-v1'))


def excerpts(text):
    return [line for line in text.splitlines() if line.startswith(('{"id":"e','Additional evidence for '))]


class CompactDigestTests(unittest.TestCase):
    def test_richer_news_guidance_does_not_change_sealed_evidence(self):
        body = current()
        pack, digest = prepare.prepare_digest(body)
        previous = dict(pack)
        previous.pop('news_detail')
        old = view.synthesis(packs.seal(previous))
        self.assertIn('@Fact two factual sentences', old)
        self.assertIn('50–70 words in 3–4 sentences', digest)
        self.assertIn('≤75 fact words', digest)
        self.assertIn('≤90 combined', digest)
        self.assertEqual(excerpts(digest), excerpts(old))
        self.assertEqual(digest, view.synthesis(pack))
        self.assertLessEqual(len(digest.encode()), 48000)

    def test_filtered_pool_keeps_corroboration_without_expanding_primary_extract(self):
        body = current()
        first = body['candidates'][0]
        first['evidence'][0]['excerpt'] = ' '.join(
            f'Residents submitted their papers on day {i} before the committee closed.' for i in range(50))
        first['evidence'].append(_cand('extra','cyprus','Report','Independent account.')['evidence'][0])
        body['evidence']['e-extra'] = first['evidence'][-1]
        body['metrics'] = {'repeat_filter':dict(excluded=2,skipped_archives=1)}
        pack, digest = prepare.prepare_digest(body)
        self.assertIn('skip retellings',digest)
        self.assertIn('Independent account.',digest)
        self.assertNotIn('skipped_archives',digest)
        self.assertEqual(view.synthesis(pack),digest)
        evidence = {r['id']:r['excerpt'] for r in map(json.loads,
                    (line for line in excerpts(digest) if line.startswith('{')))}
        self.assertLessEqual(len(evidence[first['evidence'][0]['id']]),660)

    def test_exact_published_evidence_and_one_sealed_visibility_list(self):
        body = current()
        first = body['candidates'][0]
        second = _cand('second', 'cyprus', 'Άλλη πηγή', 'Δεύτερη ανεξάρτητη επιβεβαίωση.')['evidence'][0]
        first['evidence'].append(second)
        body['evidence'][second['id']] = second
        first['known_story_matches'] = ['existing-event']
        first['evidence'][0]['reporting_story_ids'] = ['existing-event']
        body = packs.seal(body)
        old = view.synthesis(body)
        pack, digest = prepare.prepare_digest(body)
        self.assertEqual(packs.seal(pack), pack)
        self.assertEqual(view.synthesis(pack), digest)
        self.assertIn('@Pack sha256='+pack['sha256'], digest)
        self.assertLess(len(digest.encode()), len(old.encode()))
        self.assertEqual(excerpts(digest), excerpts(old))
        self.assertIn('Additional evidence for ', digest)
        self.assertIn('existing-event', digest)
        self.assertNotIn('Collection pipeline:', digest)
        self.assertNotIn('"rank":', digest)
        self.assertIn('Required decisions:', digest)
        ids = [json.loads(line)['id'] for line in digest.splitlines() if line.startswith('{"id":"c')]
        self.assertEqual(ids, pack['visible_candidate_ids'])
        self.assertNotIn('visible_candidate_ids', body)

    def test_reduced_routine_tables_do_not_move_or_erase_evidence(self):
        body = current()
        body['data']['panels'].append(dict(paragraphs=['Weather '*8000]))
        body = packs.seal(body)
        pack, digest = prepare.prepare_digest(body)
        self.assertIn('## Compact routine context', digest)
        self.assertIn('## Candidate excerpts', digest)
        self.assertNotIn('Candidate inventory:', digest)
        self.assertEqual(excerpts(digest), excerpts(view.synthesis(body)))
        self.assertLessEqual(len(digest.encode()), 48000)
        self.assertEqual(view.synthesis(pack), digest)

    def test_only_the_relevant_slot_rules_are_shown(self):
        _, morning = prepare.prepare_digest(current(candidates=[]))
        self.assertNotIn('@CarryOver', morning)
        self.assertNotIn('@SkipPriority', morning)
        self.assertIn('6500 output tokens', morning)
        for date, expected in [('2026-12-18','Python auto-carries'), ('2026-12-17','No same-day baseline')]:
            ref = dict(edition_id=date+'-morning', fingerprint='a'*64)
            body = current(edition_id='2026-12-18-evening', baseline_ref=ref)
            _, evening = prepare.prepare_digest(body)
            self.assertIn(expected, evening)
            self.assertIn('4000 output tokens', evening)
            self.assertNotIn('6500 output tokens', evening)

    def test_no_reconstruction_or_silent_shortfall_on_submission(self):
        c = _cand('c1','world','A report','New evidence from the source.')
        pack, _ = prepare.prepare_digest(current(candidates=[c]))
        original = packs.module
        def guarded(name):
            self.assertNotEqual(name, 'context_view')
            return original(name)
        with patch.object(packs, 'module', guarded):
            with self.assertRaisesRegex(ValueError, '@Exclude candidate=c1'):
                packs.review_candidates(dict(articles=[]),pack,{})
            payload = dict(articles=[], candidate_exclusions={'c1':'Duplicate of earlier reporting.'})
            packs.review_candidates(payload,pack,{})
            self.assertIn('c1',payload['selection_review']['candidate_exclusions'])

    def test_inconsistent_visibility_is_rejected(self):
        c = _cand('c1','world','A report','New evidence from the source.',pri=True)
        pack, _ = prepare.prepare_digest(current(candidates=[c]))
        for value in (None, 'c1', ['c1','c1'], ['c2'], [], [{}]):
            invalid = packs.seal(dict(pack,visible_candidate_ids=value))
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'visibility'):
                packs.review_candidates(dict(articles=[]),invalid,{})
        with self.assertRaisesRegex(ValueError, 'Unknown digest policy'):
            packs.review_candidates(dict(articles=[]),dict(pack,digest_policy='unknown'),{})
        c['evidence'][0]['access'] = 'feed_only'
        with self.assertRaisesRegex(ValueError, 'visibility'):
            prepare.prepare_digest(current(candidates=[c]))

    def test_legacy_and_midday_keep_the_original_digest(self):
        for body in (_base_pack(), current(edition_id='2026-12-18-midday')):
            pack, text = prepare.prepare_digest(body)
            self.assertEqual(pack,body)
            self.assertEqual(text,view.synthesis(body))
