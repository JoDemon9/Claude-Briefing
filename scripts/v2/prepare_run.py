#!/usr/bin/env python3
"""Prepare a private editorial handoff for any ChatGPT model. No writing/review/release."""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[2]


def module(name):
    spec=importlib.util.spec_from_file_location('handoff_'+name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


def prepare_digest(body):
    """Seal the exact candidate list selected for a single model read."""
    packs=module('research_pack')
    view=module('context_view')
    if body.get('excerpt_policy')!='facts-v1' or body['edition_id'].endswith('-midday'):
        pack=packs.seal(body)
        return pack,view.synthesis(pack)

    # Reserve the fixed-width seal before budgeting. Bind only the header
    # once the selected IDs are known. Never edit source excerpts.
    placeholder='0'*64
    body=dict(body,digest_policy='compact-v1',news_detail='context-v1')
    text,visible=view.projection(dict(body,sha256=placeholder))
    pack=packs.seal(dict(body,visible_candidate_ids=visible))
    packs.visible_candidates(pack)
    return pack,text.replace('@Pack sha256='+placeholder,'@Pack sha256='+pack['sha256'],1)


def prepare(root,day,slot,at,private_root,wire_root=None,client=None,discovery_policy=None,ranking_policy=None):
    """Run outside the model task. Persist one sealed pack and one bounded digest."""
    root=Path(root).resolve()
    policy=discovery_policy or os.environ.get('ORACLE_DISCOVERY_POLICY') or 'legacy'
    rpolicy=ranking_policy or os.environ.get('ORACLE_RANKING_POLICY') or 'legacy'
    module('news_digest')._validate_policies(policy,rpolicy)
    research=module('research'); atomic=module('atomic'); transport=module('prefetch_http')
    folder=research.private_folder(root,private_root)
    reader=module('reader_memory')
    active=(slot in ('morning','evening') and rpolicy=='phase3-v1'
            and os.environ.get('ORACLE_EXCERPT_POLICY','facts-v1')=='facts-v1')
    profile=reader.load_profile(folder) if active else None
    packet,packet_path=research.prepare(root,day,slot,at,private_root,wire_root,reader_profile=profile)
    feeds=json.loads((root/'templates/v2/prefetch-feeds.json').read_text(encoding='utf-8'))
    sports_news=module('sports_news')
    grants=module('opportunities')
    feed_hosts={h for f in feeds for h in f['hosts']} | {h for f in feeds for fb in f.get('fallback_feeds',[]) for h in fb.get('hosts',[])}
    hosts=module('prefetch').HOSTS | module('sports_data').HOSTS | feed_hosts | {urlsplit(u).hostname for urls in sports_news.FEEDS.values() for u in urls}
    client=client or transport.Client(folder/'source-cache',hosts | grants.OFFICIAL_HOSTS)
    cutoff=research.instant(at)
    routine=module('prefetch').collect(root,client,cutoff,discovery_policy=policy)
    packet['market_alerts']=module('market_briefing').alerts(routine['markets'],at)
    packet['financial_policy']=module('financial_insights').POLICY
    if policy!='legacy':
        packet['discovery_policy']=policy
    if rpolicy!='legacy':
        packet['ranking_policy']=rpolicy
    sports=module('sports').prefetch(client,cutoff)
    sports['news_links']=sports_news.prefetch(client,cutoff,discovery_policy=policy)
    sports['briefing_policy']='intelligence-v1'
    sports['briefings']={}
    news=research.ingest(root,packet,client,cutoff,folder)
    evidence={}; count=0
    for candidate in news['candidates']:
        for row in candidate['evidence']:
            count+=1; row['id']='e'+str(count); evidence[row['id']]=row
    opportunities=[{**o['record'],'review_due':o['review']['due']} for o in packet['opportunities']]
    pending=grants.review_queue(packet['opportunities'],client) if slot=='morning' else []
    baseline_edition,baseline_records=module('baseline').load(root,packet['baseline']) if packet.get('baseline') else ({},[])
    photos=module('source_photos').prepare(evidence,root,folder/'source-cache/images')
    data_block=dict(markets=routine['markets'],sports=sports,panels=routine['weather']['panels'],freshness=routine['weather']['freshness'],opportunities=opportunities)
    if policy!='legacy' and 'ecb_announcements' in routine:
        data_block['ecb_announcements']=routine['ecb_announcements']
    pack_body=dict(version=1,protocol='oracle-synthesis/1',selection_policy='balanced-v1',coverage_policy='auditable-v1',briefing_policy='depth-markets-v1',edition_id=packet['edition_id'],
        editorial_profile='oracle-v3',authoring_preflight='scope-and-length-v1',projection_policy='evidence-first-v1',
        financial_policy=module('financial_insights').POLICY,market_context=routine.get('market_context',[]),
        baseline_financial=baseline_edition.get('financial_insights',[]),
        submission_workflow_installed=(Path(private_root)/'.github/workflows/submit-synthesis.yml').is_file(),
        submission_ready=(Path(private_root)/'.github/workflows/submit-synthesis.yml').is_file() and os.environ.get('ORACLE_SUBMISSION_READY')=='true',
        prepared_at=transport.now(),baseline=packet.get('baseline'),
        baseline_stories=[dict(story_id=a['story_id'],identity=a['story_identity'],headline=a['headline'],finding=a['summary'],
                              section=a['daily']['section'],published_at=a['published_at']) for a in baseline_records],
        candidates=news['candidates'],evidence=evidence,source_photos=photos,
        discovery_inventory=news.get('discovery_inventory',[]),
        data=data_block,
        weather_status=routine['weather']['status'],
        metrics={**news['metrics'],'opportunity_checks':pending,'market_failures':routine.get('market_failures',{}),'http_requests':len(client.records),'market_rows':len(routine['markets']),
            'market_available':sum(q['status']!='unavailable' for q in routine['markets']),'ai_collection_calls':0},
        failures=[r for r in client.records if r['status']=='unavailable'])
    if policy!='legacy':
        pack_body['discovery_policy']=policy
    if rpolicy!='legacy':
        pack_body['ranking_policy']=rpolicy
        if os.environ.get('ORACLE_EXCERPT_POLICY','facts-v1') == 'facts-v1':
            pack_body['excerpt_policy']='facts-v1'
        elif os.environ.get('ORACLE_EXCERPT_POLICY') != 'legacy':
            raise ValueError('Unknown excerpt policy')
        if 'ranking_report' in news:
            pack_body['ranking_report']=news['ranking_report']
    if profile:
        topics=module('news_digest').local_topics
        pack_body['reader_context']=reader.context(news['candidates'],profile,packet['reader_history'],
                                                   lambda title:topics(title,policy=policy))
        tallies=module('tally_updates')
        recent=tallies.recent(packet['reader_history'],cutoff)
        pack_body['reader_context']['tally_checks']=tallies.checks(news['candidates'],recent)
    pack,digest=prepare_digest(pack_body)
    run=packet_path.parent
    pack_path=run/'research_pack.json'; atomic.write_json(pack_path,pack)
    digest_path=run/'digest.md'
    digest_path.write_text(digest,encoding='utf-8')
    handoff=dict(version=2,edition_id=pack['edition_id'],prepared_at=pack['prepared_at'],sha256=pack['sha256'],
        paths=dict(research_pack=str(pack_path),digest=str(digest_path)),inventory=pack['metrics'],
        scope='Pre-run collection only. Read the digest once; write one synthesis, not routine data. No publication or editorial source-review claim.')
    handoff_path=run/'handoff.json'; atomic.write_json(handoff_path,handoff)
    return dict(edition_id=pack['edition_id'],handoff=str(handoff_path),research_pack=str(pack_path),digest=str(digest_path),inventory=pack['metrics'],status='prepared; editorial evidence review required')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT);parser.add_argument('--date',required=True)
    parser.add_argument('--slot',choices=('morning','midday','evening'),required=True)
    parser.add_argument('--at',required=True,help='Actual research time with UTC offset')
    parser.add_argument('--private-root',type=Path,required=True);parser.add_argument('--wire-root',type=Path)
    parser.add_argument('--discovery-policy',choices=('legacy','phase2-v1'),default=None)
    parser.add_argument('--ranking-policy',choices=('legacy','phase3-v1'),default=None)
    args=parser.parse_args()
    print(json.dumps(prepare(args.root,args.date,args.slot,args.at,args.private_root,args.wire_root,discovery_policy=args.discovery_policy,ranking_policy=args.ranking_policy),ensure_ascii=False))
