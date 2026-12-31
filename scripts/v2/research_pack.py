"""Sealed private handoff and mechanical hydration of one small synthesis response."""
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re


def module(name):
    spec=importlib.util.spec_from_file_location('pack_'+name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def seal(pack):
    pack=copy.deepcopy(pack)
    pack.pop('sha256',None)
    pack['sha256']=digest(pack)
    return pack


def load(path):
    pack=json.loads(Path(path).read_text(encoding='utf-8'))
    if pack.get('version')!=1 or seal(pack)!=pack:
        raise ValueError('Research pack integrity/version mismatch')
    return pack


def hydrate(payload,pack,root,at=None,*,submission=False):
    """No web access, inferred source review, price lookup, or implicit story inheritance."""
    payload=copy.deepcopy(payload)
    at=at or datetime.now(timezone.utc).isoformat()
    moment=module('research').instant(at)
    prepared=module('research').instant(pack['prepared_at'])
    if seal(pack)!=pack or payload.get('research_pack_sha256')!=pack['sha256']:
        raise ValueError('Synthesis must name the exact prepared research pack')
    if payload['edition_id']!=pack['edition_id'] or not timedelta(0)<=moment-prepared<=timedelta(minutes=90):
        raise ValueError('Missing, stale, future or mismatched pre-run pack; never collect inside the AI task')
    slot=payload['edition_id'].rsplit('-',1)[1]
    if pack.get('selection_policy') == 'balanced-v1' or payload['edition_id'][:10] >= '2026-10-28':
        payload['selection_policy'] = 'balanced-v1'
    v3=pack.get('editorial_profile')=='oracle-v3'
    if v3:
        payload['editorial_profile']='oracle-v3'
    if payload.get('baseline')!=pack['baseline']:
        raise ValueError('Synthesis baseline differs from the pre-run baseline')
    if slot!='morning' and not pack['baseline']:
        raise ValueError('Delta editions require an explicit published baseline')
    old_records={}
    if pack['baseline']:
        _,records=module('baseline').load(root,pack['baseline'])
        old_records={a['story_id']:a for a in records}
    routine=('markets','sports','panels','freshness','opportunities')
    if any(k in payload for k in routine):
        raise ValueError('Routine data belongs to Python; do not re-emit it in a synthesis')
    for key in ('published_at','editorial_completed_at'):
        if payload.get(key)=='auto':
            payload[key]=at
    if payload.get('reading_review',{}).get('completed_at')=='auto':
        payload['reading_review']['completed_at']=at
    for key in routine:
        payload[key]=copy.deepcopy(pack['data'][key])
    errors=[]
    if v3 and slot=='evening':
        _apply_evening_auto_carries(payload, pack, old_records, errors)
    if pack.get('financial_policy')=='news-insights-v1' and payload.get('market_briefs'):
        errors.append('Use financial insights instead of duplicate @Market explanations')
    try:
        module('sports_briefing').article_budget(payload['articles'],slot,payload['sports'],v3)
    except ValueError as error:
        errors.append(str(error))
    if any(not a.get('story_id') for a in payload['articles']):
        raise ValueError(' | '.join(errors+['Every article requires a story ID']))
    if submission:
        errors.extend(submission_errors(payload,old_records))
    # Independent checks operate on the private copy. Never return partial hydration.
    markets=module('market_briefing')
    checks=((review_candidates,(payload,pack,old_records)),
            (markets.hydrate,(payload,pack,old_records)),
            (module('financial_insights').hydrate,(payload,pack,markets)),
            (module('sports_briefing').hydrate,(payload,pack)))
    for check,args in checks:
        try:
            check(*args)
        except ValueError as error:
            errors.append(str(error))
    if module('sports_briefing').active(payload['sports']):
        payload['sports']['major_stories_reason']=payload.pop('sports_shortfall_reason','')
    if slot=='morning' and payload.get('carry_story_ids'):
        errors.append('Morning selects at most ten stories; carries belong to delta editions')
    if slot!='morning':
        baseline_ids={s['story_id'] for s in pack['baseline_stories']}
        emitted={a['story_id'] for a in payload['articles']}
        omitted=payload.get('selection_review',{}).get('omitted_stories',{})
        carries=set(payload.get('carry_story_ids',[]))
        same_day=bool(pack.get('baseline') and pack['baseline']['edition_id'][:10]==payload['edition_id'][:10])
        if not isinstance(omitted,dict) or any(not isinstance(v,str) or len(v.strip())<20 for v in omitted.values()):
            errors.append('Each omitted baseline story needs a specific reason')
        elif set(omitted)-baseline_ids or set(omitted)&(emitted|carries):
            errors.append('Omitted stories must belong only to the unselected baseline')
        if (same_day or not v3) and isinstance(omitted,dict) and baseline_ids - emitted - carries - set(omitted):
            errors.append('Each baseline story needs an update, @CarryOver id=... or @Omit id=... reason="..."')
    for article in payload['articles']:
        if article.get('change_status') not in ('NEW','UPDATED','REVERSAL','CORRECTION'):
            errors.append('Only new/materially changed articles may be emitted; use @CarryOver for unchanged')
            continue
        previous=old_records.get(article['story_id'])
        if article['change_status']!='NEW':
            if not previous or article['story_identity']!=previous['story_identity']:
                errors.append('Updated stories require the baseline story ID and identity')
                continue
            if article.get('published_at',previous['published_at'])!=previous['published_at']:
                errors.append('Updated story must preserve original publication time')
            article['published_at']=previous['published_at']
        elif previous:
            errors.append('A baseline story is an update, not a new identity')
    budget=payload.get('tool_usage')
    if not isinstance(budget,dict) or set(budget)!={'searches','reads'} or any(type(v)!=int or v<0 for v in budget.values()):
        errors.append('Declare search/read counts, including retries and each batched query')
    elif budget['searches']>(5 if slot=='morning' else 3) or budget['reads']>(2 if slot=='morning' else 1):
        errors.append('Declared web tool budget exceeded')
    points=payload.pop('synthesis_points',[])
    if not 1<=len(points)<=3 or sum(len(p['text'].split()) for p in points)>160:
        errors.append('Executive synthesis needs 1–3 points, at most 160 words')
    known={a['story_id'] for a in payload['articles']} | set(payload.get('carry_story_ids',[]))
    if any(not p['stories'] or not set(p['stories'])<=known for p in points):
        errors.append('Executive synthesis must reference selected or explicitly carried stories')
    scan={k:[] for k in ('geopolitics_macro','cyprus_institutions','markets_tech')}
    if any(p.get('axis') not in scan for p in points):
        errors.append('Unknown synthesis axis')
    if errors:
        raise ValueError(' | '.join(dict.fromkeys(errors)))
    payload['daily']={'summary_60s':[p['text'] for p in points],'summary_story_ids':[p['stories'] for p in points], 'follow_ups':[]}
    # V3 uses the reviewed points and their explicit story groups. A point
    # can span several desks, so never reclassify its prose under one axis.
    if not v3:
        for p in points:
            scan[p['axis']].append(p['text'])
    payload['executive_scan']={k:' '.join(v) for k,v in scan.items()} | {'day_catalysts':[]}
    market_scan=payload.pop('_market_scan','')
    if not any(p['axis']=='markets_tech' for p in points) and market_scan:
        payload['executive_scan']['markets_tech']=market_scan
    payload['delta_log']=[a.get('delta_update') or a['summary'] for a in payload['articles']] if slot!='morning' else []
    payload['synthesis_profile']='single-turn-v1'
    payload['prefetch_provenance']={'sha256':pack['sha256'],'prepared_at':pack['prepared_at']}
    module('source_photos').attach(payload,pack)
    return payload


def greek_prose(text):
    """Allow names, tickers and acronyms inside otherwise Greek news copy."""
    letters = [c for c in text if c.isalpha()]
    greek = sum('\u0370' <= c <= '\u03ff' or '\u1f00' <= c <= '\u1fff' for c in letters)
    return greek >= 2 and 2 * greek >= len(letters)


def submission_errors(payload,old_records):
    """Report independent source and desk defects before schema validation."""
    articles=payload['articles']
    if sum(bool(a.get('is_lead')) for a in articles)>1:
        yield 'Articles need a single unambiguous lead'
    seen=set()
    for article in articles:
        if article.get('section') in ('world','cyprus') and not all(
                greek_prose(article.get(key, '')) for key in ('headline','summary')):
            yield 'News headlines and summaries must be in Greek'
        if article['story_id'] in seen:
            yield f"Duplicate story ID: {article['story_id']}"
        seen.add(article['story_id'])
        urls=article.get('analysis_sources',[])
        if len(urls)!=len(set(urls)):
            yield f"{article['story_id']}: duplicate analysis_sources URL; check @AnalysisSources aliases"
    if payload.get('selection_policy')=='balanced-v1':
        selection=module('selection')
        selected=articles+[old_records[sid] for sid in payload.get('carry_story_ids',[]) if sid in old_records]
        counts={key:0 for key in selection.TARGETS}
        for article in selected:
            desk=article.get('section') or selection.section(article)
            if desk in counts:
                counts[desk]+=1
        yield from selection.coverage_errors(counts,payload.get('selection_review',{}),payload.get('editorial_profile')=='oracle-v3')


def visible_candidates(pack):
    """Validate the same selection before handoff and during submission."""
    if 'digest_policy' not in pack:
        # Older sealed packs predate the visibility list.
        _,ids=module('context_view').projection(pack)
        return set(ids)
    if pack['digest_policy']!='compact-v1':
        raise ValueError('Unknown digest policy')
    ids=pack.get('visible_candidate_ids')
    known={c['id'] for c in pack['candidates']}
    required={c['id'] for c in pack['candidates'] if c.get('priority_required')}
    if not isinstance(ids,list) or any(not isinstance(cid,str) for cid in ids):
        raise ValueError('Invalid sealed candidate visibility')
    visible=set(ids)
    if len(visible)!=len(ids) or not required <= visible <= known:
        raise ValueError('Invalid sealed candidate visibility')
    return visible


def review_candidates(payload,pack,old_records):
    """Account for every visible alternative at a shortage, without new research."""
    reasons=payload.pop('candidate_exclusions',{})
    if pack.get('coverage_policy')!='auditable-v1':
        if reasons:raise ValueError('@Exclude requires an auditable-v1 pack')
        return
    news=module('news_digest')
    candidates={c['id']:c for c in pack['candidates']}
    if set(reasons)-set(candidates) or any(not isinstance(v,str) or len(v.strip())<20 for v in reasons.values()):
        raise ValueError('Candidate exclusions need known IDs and specific reasons')
    selected=payload['articles']+[old_records[sid] for sid in payload.get('carry_story_ids',[]) if sid in old_records]
    counts={desk:sum((a.get('section') or module('selection').section(a))==desk for a in selected) for desk in ('world','cyprus')}
    def _aware(value):
        if not value:return None
        try:
            dt=datetime.fromisoformat(value.replace('Z','+00:00'))
            return dt if dt.tzinfo is not None else None
        except ValueError:return None
    fresh_urls={a['story_id']:{news.canonical(s['url']) for s in a.get('sources',[])} for a in payload['articles']}
    carried_times={sid:{news.canonical(s['url']):_aware(s.get('retrieved_at')) for s in old_records[sid].get('sources',[])}
                   for sid in payload.get('carry_story_ids',[]) if sid in old_records}
    visible=visible_candidates(pack)
    audit={}
    errors=[]
    for cid,candidate in candidates.items():
        if candidate['section'] not in counts:continue
        ev=candidate['evidence'];readable=[e for e in ev if e.get('access')=='article_excerpt' and e.get('source') and e.get('excerpt')]
        evidence_urls={news.canonical(e['source']['url']) for e in readable}
        owners={sid for sid,links in fresh_urls.items() if links & evidence_urls}
        if not owners:
            for sid,url_times in carried_times.items():
                for e in readable:
                    u=news.canonical(e['source']['url'])
                    cand_at=_aware(e['source'].get('retrieved_at'))
                    if u in url_times and cand_at is not None and url_times[u] is not None and cand_at<=url_times[u]:
                        owners.add(sid)
        if len(owners)>1 and news.event_hint(candidate['title']):
            errors.append('Distinct story slots reuse one explicit event: '+cid+'; review identity, never auto-merge')
        if owners:
            if cid in reasons:errors.append('Selected candidate cannot also be excluded: '+cid)
            continue
        if not readable:
            audit[cid]='evidence: '+', '.join(sorted({e.get('rejection_reason','feed_only') for e in ev}))
        elif cid not in visible:audit[cid]='input_byte_cap: not visible to synthesis'
        elif cid in reasons:audit[cid]=reasons[cid]
        elif counts[candidate['section']]<4:
            errors.append('Coverage below four needs @Exclude candidate='+cid+' reason="..."')
    if errors:
        raise ValueError(' | '.join(errors))
    payload.setdefault('selection_review',dict(version=2,completed_at=None,global_exception_reason=None,section_shortfalls={}))['candidate_exclusions']=audit


def _apply_evening_auto_carries(payload, pack, old_records, errors):
    """Compute same-day evening auto-carries deterministically with URL & section-cap eviction."""
    same_day=bool(pack.get('baseline') and pack['baseline']['edition_id'][:10]==payload['edition_id'][:10])
    explicit_carries=list(dict.fromkeys(payload.get('carry_story_ids',[])))
    if not same_day:
        if explicit_carries and payload.get('selection_policy')=='balanced-v1':
            errors.append('Cross-day carries are not permitted when morning edition is missing')
            payload['carry_story_ids']=[]
        return
    news=module('news_digest')
    selection=module('selection')
    sports_mod=module('sports_briefing')
    review=payload.setdefault('selection_review',{'version':2,'completed_at':None,'global_exception_reason':None,'section_shortfalls':{}})
    omitted=review.setdefault('omitted_stories',{})
    authored_ids={a.get('story_id') for a in payload['articles'] if a.get('story_id')}
    authored_slugs={a.get('slug') or a.get('id') for a in payload['articles'] if (a.get('slug') or a.get('id'))}
    if set(explicit_carries) & set(omitted):
        errors.append('Conflicting @CarryOver and @Omit for the same story')
        return
    if set(explicit_carries) & authored_ids:
        errors.append('A story cannot be both rewritten and carried')
        return
    authored_urls={news.canonical(s['url']) for a in payload['articles'] for s in a.get('sources',[]) if s.get('url')}
    fresh_counts={'cyprus':0,'world':0,'sports':0}
    fresh_sports_topics=set()
    for a in payload['articles']:
        desk=a.get('section') or selection.section(a)
        if desk in fresh_counts:
            fresh_counts[desk]+=1
        if desk=='sports':
            fresh_sports_topics |= (set(a.get('driver_tags',[])) & set(sports_mod.TOPICS))
    world_reason=(review.get('global_exception_reason') or '').strip()
    world_scores=re.findall(r'(?<![\d.])(?:8|9|10)/10\b',world_reason)
    world_cap=min(10,5+len(world_scores)) if len(world_reason)>=20 and world_scores else 5
    caps={'cyprus':5,'world':world_cap,'sports':3}
    counts=dict(fresh_counts)
    sports_topics=set(fresh_sports_topics)
    ranking=module('editorial_ranking')
    def carry_priority(record):
        # A local diplomatic response may be the only same-day coverage
        # of an international crisis. Keep order stable within each tier.
        if (record.get('daily') or {}).get('section') not in ('world','cyprus'):
            return 0
        headline=record.get('headline','')
        return int(ranking.military_escalation(headline+' '+record.get('summary',''))
                   or news.impact(headline)>=8)
    automatic=[s['story_id'] for s in pack.get('baseline_stories',[]) if s['story_id'] in old_records]
    automatic.sort(key=lambda sid:carry_priority(old_records[sid]),reverse=True)
    candidate_ids=list(dict.fromkeys(explicit_carries+automatic))
    kept=[]
    for sid in candidate_ids:
        if sid in authored_ids or sid in omitted:
            continue
        rec=old_records.get(sid)
        if not rec:
            kept.append(sid);continue
        rec_urls={news.canonical(s['url']) for s in rec.get('sources',[]) if s.get('url')}
        if rec_urls & authored_urls:
            omitted[sid]='Αντικαταστάθηκε από νεότερο βραδινό άρθρο στην ίδια πηγή.'
            continue
        rec_slug=rec.get('slug') or rec.get('id')
        if rec_slug and rec_slug in authored_slugs:
            omitted[sid]='Αποσύρθηκε αυτόματα λόγω σύγκρουσης αναγνωριστικού (slug) με νεότερο βραδινό άρθρο.'
            continue
        if payload['edition_id'][:10]>='2026-10-26' and not rec.get('image'):
            omitted[sid]='Αποσύρθηκε αυτόματα λόγω έλλειψης ελεγμένης φωτογραφίας.'
            continue
        desk=rec.get('daily',{}).get('section') or selection.section(rec)
        if desk in ('cyprus','world') and any(
                rec.get(key) and not greek_prose(rec[key]) for key in ('headline','summary')):
            omitted[sid]='Δεν υπάρχει ελληνικό κείμενο για πιστή αναδημοσίευση της είδησης.'
            continue
        if desk=='sports':
            topic_tags=set(rec.get('driver_tags',[])) & set(sports_mod.TOPICS)
            if rec.get('sports_interest')!='other' or len(topic_tags)!=1 or (topic_tags & sports_topics) or counts['sports']>=caps['sports']:
                omitted[sid]='Αποσύρθηκε αυτόματα λόγω συμπλήρωσης του ορίου αθλητικών από νεότερες ειδήσεις.'
                continue
            sports_topics |= topic_tags
            counts['sports']+=1
            kept.append(sid)
        elif desk in ('cyprus','world'):
            if counts[desk]>=caps[desk]:
                omitted[sid]='Αποσύρθηκε αυτόματα λόγω συμπλήρωσης του ορίου ενότητας από νεότερες βραδινές ειδήσεις.'
                continue
            counts[desk]+=1
            kept.append(sid)
    payload['carry_story_ids']=kept


def output_budget(text,slot):
    """Reference tokenizer, not a measurement of ChatGPT account consumption."""
    import tiktoken
    tokens=len(tiktoken.get_encoding('o200k_base').encode(text))
    limit=6500 if slot=='morning' else 4000
    if tokens>limit:
        raise ValueError(f'Synthesis exceeds {limit} o200k_base tokens ({tokens}); preserve input for correction')
    return tokens
