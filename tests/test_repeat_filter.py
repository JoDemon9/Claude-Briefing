"""Repeat decisions happen before clustering, priority assignment and authoring."""
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from test_phase3_ranking import AT, _html, _rss, load, news, packmod

repeat = load('repeat_filter')
tallies = load('tally_updates')
EDITION = '2026-12-17-evening'
HISTORY = {'example':[dict(edition=EDITION,at=(AT-timedelta(hours=10)).isoformat(),
                           section='cyprus',headline='Prior story')]}
BODY = ('The municipality has approved the first housing support programme for residents of the district. '
        'Applications for the first apartments will open on 12 May and close on 25 May at noon local time. '
        'Residents must include a copy of the lease and documentation of their annual household income.')


def article(text=BODY, title='New housing support programme', **changes):
    return dict(dict(id='e1',title=title,source={'url':'https://example.org/a'},access='article_excerpt',
                     excerpt=text,excerpt_truncated=False,content_sha256=hashlib.sha256(text.encode()).hexdigest()),**changes)


def archive(root, at=AT-timedelta(hours=10)):
    folder = root/'research'
    run = folder/'runs'/EDITION
    run.mkdir(parents=True,exist_ok=True)
    pack = packmod.seal(dict(version=1,edition_id=EDITION,prepared_at=at.isoformat(),
                             evidence={'e1':article(),'e2':article('Hidden article',id='e2')}))
    (run/'research_pack.json').write_text(json.dumps(pack),encoding='utf-8')
    ref = '@Pack sha256='+pack['sha256']
    (run/'digest.md').write_text(ref+'\n{"id":"e1","access":"article_excerpt","excerpt":"Test"}\n',encoding='utf-8')
    draft = root/'sources'/'synthesis'/(EDITION+'.md')
    draft.parent.mkdir(parents=True,exist_ok=True)
    draft.write_text('@Edition v=1\n'+ref+'\n',encoding='utf-8')
    return folder


def restore(folder,history=HISTORY):
    filt = repeat.RepeatFilter(tallies)
    filt.restore(folder,history,AT,packmod.load)
    return filt


class RepeatTests(unittest.TestCase):
    def test_any_desk_reprints_and_material_changes(self):
        f = repeat.RepeatFilter(tallies)
        f.remember(article())
        for desk in ('cyprus','world','sports'):
            ev = article(title='Another publisher reports',section=desk,source={'url':'https://other.example/new'})
            self.assertEqual(f.reason(ev),'repeat_body')
        self.assertEqual(f.reason(article(BODY.upper())),'repeat_text')
        self.assertEqual(f.reason(article(BODY.split('. ',1)[1]+' '+BODY.split('. ',1)[0]+'.')),'repeat_text')
        for text in (BODY.replace('approved','not approved'),BODY.replace('25 May','24 May'),
                     BODY+' Rates fell by 0.1%.',BODY+' Η ομάδα ανακοίνωσε τη μεταγραφή.'):
            self.assertIsNone(f.reason(article(text)))
        self.assertIsNone(f.reason(article(title='Correction: Applications suspended')))
        self.assertIsNone(f.reason(article(BODY.upper(),excerpt_truncated=True)))
        self.assertIsNone(f.reason(article(access='feed_only')))
        self.assertIsNone(f.reason(article('A generic headline.',content_sha256=None)))

    def test_reverted_source_and_fresh_corroboration(self):
        f = repeat.RepeatFilter(tallies)
        f.remember(article())
        f.remember(article(BODY+' The scheme has been suspended.'))
        self.assertIsNone(f.reason(article()))
        self.assertIsNone(f.reason(article(BODY+' Applications have resumed.',source={'url':'https://other.example'})))

    def test_toll_and_an_independent_development(self):
        f = repeat.RepeatFilter(tallies)
        def toll(n,extra=''):
            title = str(n)+' dead after earthquake in Lima'
            return article(title+'. The report concerns Monday.'+extra,title)
        f.remember(toll(5))
        self.assertEqual(f.reason(toll(7)),'repeat_toll')
        self.assertIsNone(f.reason(toll(8,' A road reopened.')))
        self.assertIsNone(f.reason(toll(8,' Evacuation ordered.')))
        self.assertIsNone(f.reason(dict(toll(8),title='8 dead after earthquake in Cusco')))
        f = repeat.RepeatFilter(tallies)
        f.remember(toll(5),recent=False)
        self.assertIsNone(f.reason(toll(7)))

    def test_only_available_submitted_visible_evidence_in_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = archive(root,AT-timedelta(days=30))
            self.assertEqual(restore(folder).reason(article()),'repeat_body')
            self.assertIsNone(restore(folder).reason(article('Hidden article')))
            self.assertIsNone(restore(folder,{}).reason(article()))
            for age in (-1,31):
                self.assertIsNone(restore(archive(root,AT-timedelta(days=age))).reason(article()))
            archive(root)
            draft = root/'sources'/'synthesis'/(EDITION+'.md')
            draft.write_text('@Pack sha256=other',encoding='utf-8')
            self.assertIsNone(restore(folder).reason(article()))
            archive(root)
            (folder/'runs'/EDITION/'research_pack.json').write_text('{}',encoding='utf-8')
            f = restore(folder)
            self.assertEqual(f.skipped,1)
            self.assertIsNone(f.reason(article()))

    def test_filter_before_priorities_and_repair_same_favourite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = archive(root)
            feeds = []
            pages = {}
            def feed(desk, articles):
                base = 'https://'+desk+'.example/'
                feeds.append(dict(publisher=desk,section=desk,url=base+'rss',hosts=[desk+'.example']))
                pages[base+'rss'] = _rss([dict(title=t,url=base+str(i)) for i,(t,b) in enumerate(articles)])
                for i,(title,body) in enumerate(articles):
                    pages[base+str(i)] = _html(body)
            feed('sports',[('Manchester United confirms signing of a new striker',BODY),
                           ('Man Utd training update ahead of derby',BODY+' Return confirmed on Friday.')])
            feed('world',[('Global markets: chip maker reports quarterly earnings',BODY),
                          ('Storm affects commuters around the harbour',BODY+' Ferry cancelled.'),
                          ('Unrelated headline from the same wire',BODY+' Ferry cancelled.')])
            feed('cyprus',[('Residents receive briefing on housing in Limassol',BODY)])
            (root/'templates/v2').mkdir(parents=True)
            (root/'templates/v2/prefetch-feeds.json').write_text(json.dumps(feeds),encoding='utf-8')
            class Client:
                def many(self,urls):
                    return {u:dict(status='available',url=u,retrieved_at=AT.isoformat(),text=pages[u]) for u in urls}
            packet = dict(reader_profile={'cyprus':{}},reader_history=HISTORY,edition_id='2026-12-18-morning',
                          discovery_policy='phase2-v1',ranking_policy='phase3-v1')
            result = news.collect(root,packet,Client(),AT,folder)
            self.assertEqual(result['metrics']['repeat_filter'],dict(skipped_archives=0,excluded=4))
            self.assertLessEqual(result['metrics']['article_requests'],24)
            self.assertEqual(sorted(c['section'] for c in result['candidates']),['sports','world'])
            self.assertEqual(sum(r['reason']=='repeat_body' for r in result['discovery_inventory']),4)
            sports = next(c for c in result['candidates'] if c['section']=='sports')
            self.assertEqual(sports['sports_lane'],'manutd')
            self.assertEqual(sports['ranking']['selection_reason'],'repair_sports_manutd')
