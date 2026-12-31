"""Private preparation with synthetic interests and dated public fixtures."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from test_phase4_editorial import load, _base_pack, _cand

memory = load('reader_memory')
rank = load('editorial_ranking')
view = load('context_view')
prepare = load('prepare_run')
resilience = load('resilience')
AT = datetime(2026,12,31,5,tzinfo=timezone.utc)
PROFILE = dict(cyprus={'regional':3,'bills':2}, sports={'football':1}, major_world=3, markets_technology=2)


def row(days=1, **fields):
    stamp = (AT-timedelta(days=days)).isoformat()
    return dict(dict(story_id='sid',edition_id='previous',section='cyprus',headline='Dated report',
                     finding='Known fact',change_status='NEW',published_at=stamp,available_at=stamp,
                     watch_next='Observe the next decision',sources=[dict(url='https://example.org/a')]), **fields)


def pair(label, score=4, *, topics=(), section='cyprus', exceptional=False, market=False):
    item = dict(title=label,url='https://example.org/'+label,section=section,publisher=label,
                local_topics=topics,finance_candidate=market)
    grade = rank.score_discovery([item],[],AT)
    grade.update(total=score,exceptional=exceptional,topic_key=label)
    return ([item],grade)


def order(rows):
    memory.order_local(rows,PROFILE,set(),rank.sort_key)


class ReaderMemoryTests(unittest.TestCase):
    def test_profile_is_optional_and_invalid_input_does_not_stop_preparation(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            self.assertIsNone(memory.load_profile(folder))
            path=folder/'reader-profile.json'
            for malformed in ('{', '[]', json.dumps(dict(PROFILE,version=1,major_world=True))):
                path.write_text(malformed,encoding='utf-8')
                with self.assertWarns(UserWarning):
                    self.assertIsNone(memory.load_profile(folder))
            path.write_text(json.dumps(dict(PROFILE,version=1,private_note='never expose')),encoding='utf-8')
            self.assertEqual(memory.load_profile(folder),PROFILE)

    def test_close_local_choice_without_double_counting_or_freshening_old_urls(self):
        rows=[pair('important',8),pair('recent',5),pair('local',4,topics=['regional','bills'])]
        order(rows)
        self.assertEqual([g[0]['title'] for g,s in rows],['important','local','recent'])
        self.assertEqual(rows[1][1]['total'],4)
        memory.order_local(rows,PROFILE,{'https://example.org/local'},rank.sort_key)
        self.assertEqual(rows[-1][0][0]['title'],'local')

    def test_reservations_diversity_and_emergencies_stay_fixed(self):
        rows=[pair('urgent'+str(i),8,exceptional=True) for i in range(3)]
        for group,score in rows:
            group[0]['publisher']='shared'
            score['topic_key']='storm'
        rows += [pair('fund',5,market=True), pair('other',5,section='world',market=True),
                 pair('world',8,section='world',exceptional=True),pair('sport',section='sports'),
                 pair('a'), pair('b'),pair('c'),pair('regional',topics=['regional'])]
        original=rank.plan_initial_allocation(rows)
        changed=rank.plan_initial_allocation(rows,local_order=order)
        for desk in ('finance','sports','world'):
            self.assertEqual(original['queues'][desk],changed['queues'][desk])
        self.assertEqual([p for p in original['selected_pairs'] if p[1]['exceptional']],
                         [p for p in changed['selected_pairs'] if p[1]['exceptional']])
        self.assertIn(rows[-1],changed['selected_pairs'])
        self.assertNotIn(rows[-1],original['selected_pairs'])
        self.assertLessEqual(len(changed['selected_pairs']),24)

    def test_rolling_window_excludes_future_and_carries_and_keeps_real_updates(self):
        rows=[row(31,story_id='expired'),row(1,story_id='carry',change_status='UNCHANGED'),
              row(2,story_id='unavailable',available_at=(AT+timedelta(seconds=1)).isoformat()),
              row(30,story_id='old'),row(39,edition_id='update',updated_at=(AT-timedelta(hours=2)).isoformat(),
                                         available_at=AT.isoformat(),change_status='UPDATED')]
        history=memory.window(rows,{'old':'sid'},{},AT)
        self.assertEqual(list(history),['sid'])
        self.assertEqual([v['status'] for v in history['sid']],['NEW','UPDATED'])
        self.assertEqual(len(memory.window(rows,{'old':'sid'},{},AT+timedelta(seconds=1))['sid']),1)

    def test_only_a_dated_review_with_later_read_evidence_settles_a_prediction(self):
        rows=[row(4),row(1,edition_id='update',change_status='UPDATED',delta_update='New fact')]
        review=dict(prediction='previous',report='update',source='https://example.org/a',outcome='confirmed')
        note=dict(reviewed_at=AT.isoformat(),next_check_at=AT.isoformat(),watch_review=review)
        latest=memory.window(rows,{},dict(sid=note),AT)['sid'][-1]
        self.assertTrue(latest['due'])
        self.assertEqual(latest['reviewed_outcome']['outcome'],'confirmed')
        for wrong in (dict(note,watch_review=dict(review,source='unknown')),
                      dict(note,reviewed_at=(AT+timedelta(hours=1)).isoformat()),{}):
            self.assertNotIn('reviewed_outcome',memory.window(rows,{},dict(sid=wrong),AT)['sid'][-1])

    def test_checkpoint_retains_only_supported_review_fields(self):
        research = load('research')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/'source'
            private = Path(d)/'private'
            (root/'content/editions').mkdir(parents=True)
            (root/'content/articles').mkdir()
            edition = dict(id='report', articles=['articles/item.json'])
            (root/'content/editions/report.json').write_text(json.dumps(edition), encoding='utf-8')
            source = dict(url='https://example.org/a',access='read',used_for_claims=True)
            article = dict(story_id='sid',sources=[source])
            (root/'content/articles/item.json').write_text(json.dumps(article), encoding='utf-8')
            review = dict(prediction='earlier',report='report',source=source['url'],outcome='contradicted')
            research.remember(root,'report',AT.isoformat(),private,{'sid':dict(watch_review=review)})
            path = private/'research/editorial-memory.json'
            self.assertEqual(research.read(path)['stories']['sid']['watch_review'],review)
            with self.assertRaisesRegex(ValueError,'Watch review'):
                research.remember(root,'report',AT.isoformat(),private,
                                  {'sid':dict(watch_review=dict(review,source='unknown'))})
            self.assertEqual(research.read(path)['stories']['sid']['watch_review'],review)

    def test_exact_link_required_even_for_similar_or_shared_headlines(self):
        stories=memory.window([row()],{},{},AT)
        c=dict(id='c1',section='cyprus',title='Dated report',local_topics=['regional'])
        def context():
            return memory.context([c],PROFILE,stories,lambda t:['regional'])
        self.assertFalse(context()['history'])
        self.assertEqual(len(context()['followups']),1)
        c['known_story_matches']=[dict(story_id='sid'),dict(story_id='other')]
        self.assertFalse(context()['history'])
        c['known_story_matches'].pop()
        self.assertEqual(context()['history'][0]['last'],'Known fact')
        self.assertFalse(context()['followups'])

    def test_private_context_is_bounded_and_excluded_from_evidence_and_backup_prompt(self):
        c=_cand('c1','cyprus','Headline','Factual excerpt from the source.')
        c.update(local_topics=['regional'],known_story_matches=[dict(story_id='sid')])
        pack=dict(_base_pack(candidates=[c]),excerpt_policy='facts-v1')
        old,plain=prepare.prepare_digest(pack)
        history=memory.window([row(watch_next='private-canary')],{},{},AT)
        data=memory.context([c],PROFILE,history,lambda t:[])
        data['focus']['c99']=3
        new,digest=prepare.prepare_digest(dict(pack,reader_context=data))
        self.assertEqual(view.synthesis(new),digest)
        self.assertNotIn('c99',digest)
        self.assertIn('private-canary',digest)
        self.assertEqual(old['visible_candidate_ids'],new['visible_candidate_ids'])
        self.assertLessEqual(len(digest.encode())-len(plain.encode()),1200)
        self.assertEqual(memory.hint_lines(data,{'c1'},10),[])
        for text in (plain,digest):
            self.assertIn('Factual excerpt',text)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'digest.md'
            path.write_text(digest,encoding='utf-8')
            public=resilience.public_digest(new,path)
            self.assertNotIn('private-canary',public)
            self.assertNotIn('Reader interests',public)
