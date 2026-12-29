"""Bounded market alerts and reviewed explanations. No inferred price causality."""
import copy
from datetime import datetime, timedelta
import math
import re
import unicodedata
from zoneinfo import ZoneInfo

POLICY = 'depth-markets-v1'
COMPANIES = {
    'GOOGL': r'\balphabet\b|\bgoogle\b|\bgoogl?\b|αλφαμπετ',
    'AMZN': r'\bamazon\b|\bamzn\b|αμαζον',
    'NVDA': r'\bnvidia\b|\bnvda\b', 'MSFT': r'\bmicrosoft\b|\bmsft\b',
    'AAPL': r'\bapple\b|\baapl\b', 'META': r'\bmeta\b|\bfacebook\b',
    'TSM': r'\btsmc\b|\btsm\b', 'MU': r'\bmicron\b',
    'GS': r'\bgoldman sachs\b|\bgs\b', 'BAC': r'\bbank of america\b|\bbac\b',
    'BLK': r'\bblackrock\b|\bblk\b', 'STT': r'\bstate street\b|\bstt\b',
    'JNJ': r'\bjohnson\s*(?:&|and)\s*johnson\b|\bjnj\b',
    'BTC-USD': r'\bbitcoin\b|\bbtc\b', 'ETH-USD': r'\bethereum\b|\beth\b',
}
SECURITY = (r'\b(?:hack\w*|ransomware|cyberattack\w*|malware|phishing|cyber attack\w*|data breach\w*|security breach\w*)\b'
            r'|κυβερνοεπιθεσ|χακαρ|παραβιασ\w*\s+(?:δεδομεν|συστηματ|ασφαλει|λογαριασμ)|κλοπη\w*\s+(?:δεδομεν|κρυπτο|ψηφιακ)')
INCIDENT_EVIDENCE = (r'\b(?:breach\w*|ransomware|cyberattack\w*|cyber[- ]attack\w*|malware|phishing|hacked|hackers?|'
                     r'exploit\w*|stolen|outage\w*)\b|κυβερνοεπιθεσ|χακαρ|'
                     r'παραβιασ\w*\s+(?:δεδομεν|συστηματ|ασφαλει|λογαριασμ)|κλοπη\w*\s+(?:δεδομεν|κρυπτο|ψηφιακ)')
ROUTINE_TECH_LAUNCH = r'\b(?:launch(?:es|ed)?|unveil(?:s|ed)?|introduc(?:es|ed)|adds?|joins?|pact|feature|wallpaper|ai model|chatbot)\b'
BUSINESS = r'\b(?:earnings|guidance|revenue|profit\w*|shares?|stocks?|antitrust|chips?|semiconductors?|outage\w*|cloud|artificial intelligence)\b|κερδ|μετοχ|εσοδ|τεχνητη νοημοσυνη'
BUSINESS_CATALYST = (r'\b(?:earnings|quarterly results?|q[1-4]\b|guidance|outlook|revenue|profit\w*|loss(?:es)?|shares?|stocks?|'
                     r'antitrust|ftc|sec\b|doj\b|fine[ds]?|settlement|capital raise|mergers?|acquisitions?|buyback|dividend|'
                     r'chip exports?|semiconductor\w*|outage\w*|capex|capital expenditure)\b|κερδ|μετοχ|εσοδ|εξαγορ|προστιμ|καθοδηγ')


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.casefold()) if not unicodedata.combining(c))


def topic(title, lane=None, *, policy='legacy'):
    text = normalized(title)
    digital_incident=(re.search(r'\b(?:breach\w*|exploit\w*|stolen|theft)\b',text) and
                      re.search(r'\b(?:wallet\w*|exchange\w*|protocol\w*|blockchain|software|vulnerabilit\w*|defi|binance|crypto\w*|account\w*)\b',text))
    if policy == 'legacy':
        if re.search(SECURITY, text) or digital_incident: return 'security'
        if re.search(BUSINESS, text) or any(re.search(p, text) for p in COMPANIES.values()): return 'markets-tech'
        return lane if lane in ('finance', 'technology', 'security') else None
    if digital_incident or (re.search(SECURITY, text) and (re.search(INCIDENT_EVIDENCE, text) or not re.search(ROUTINE_TECH_LAUNCH, text))):
        return 'security'
    if re.search(BUSINESS_CATALYST, text) and (any(re.search(p, text) for p in COMPANIES.values()) or
                                               re.search(r'\b(?:earnings|guidance|revenue|profit\w*|shares?|stocks?|antitrust|semiconductor\w*|chip exports?)\b', text)):
        return 'markets-tech'
    if re.search(ROUTINE_TECH_LAUNCH, text) and not re.search(INCIDENT_EVIDENCE, text):
        return 'technology'
    return lane if lane in ('finance', 'technology', 'security') else None


def threshold(quote):
    return {'equity':3, 'index':1.5, 'futures_index':1.5, 'crypto':5}.get(quote.get('asset_class'))


def alerts(quotes, at, *, rank_all=False):
    """Use dated provider observations; rank by threshold multiples, with no cause claim."""
    moment = datetime.fromisoformat(at.replace('Z', '+00:00'))
    result = []
    for q in quotes:
        limit = threshold(q)
        if rank_all and not limit:
            limit = {'eurusd':1, 'brent':3, 'GC=F':2}.get(q.get('instrument'))
        change, value = q.get('change_pct'), q.get('value')
        if not limit or any(type(v) not in (int, float) or not math.isfinite(v) for v in (change, value)):
            continue
        if value <= 0 or (not rank_all and abs(change)<limit) or not change or q.get('status') not in ('live', 'delayed', 'previous_close'):
            continue
        try:
            observed = datetime.fromisoformat(q['quoted_at'].replace('Z', '+00:00'))
            if not observed.tzinfo or not moment.tzinfo: continue
            max_age = timedelta(hours=2 if q.get('asset_class') == 'crypto' else 96)
            if not timedelta(0) <= moment-observed <= max_age: continue
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
        sources = [s for s in q.get('sources', []) if s.get('access') == 'read' and s.get('used_for_claims')]
        if not sources: continue
        result.append(dict(instrument=q['instrument'], name=q['name'], change_pct=change, quoted_at=q['quoted_at'],
                           status=q['status'], priority=q.get('asset_class') == 'equity' and abs(change) >= 5,
                           session=q.get('session'),score=abs(change)/limit, sources=copy.deepcopy(sources)))
    if rank_all:
        return sorted(result,key=lambda a:(-a['score'],a['instrument']))
    return sorted(result, key=lambda a:(not a['priority'], -a['score'], a['instrument']))


def discovery_score(title, lane=None, market_alerts=(), *, policy='legacy'):
    text = normalized(title)
    category = topic(title, lane, policy=policy)
    if policy == 'legacy':
        score = 6 if category == 'security' else 3 if category else 0
        if any(a['instrument'] in COMPANIES and re.search(COMPANIES[a['instrument']], text) for a in market_alerts):
            score += 5
        return score
    score = 6 if category == 'security' else 3 if category in ('markets-tech', 'finance') else 1 if category == 'technology' else 0
    if category in ('security', 'markets-tech', 'finance') and any(
            a['instrument'] in COMPANIES and re.search(COMPANIES[a['instrument']], text) for a in market_alerts):
        score += 5
    return score


def reserve(groups, count=2):
    """Reserve within an existing queue, never add article requests or assign identity."""
    picked = sorted([g for g in groups if g[0].get('topic')],
                    key=lambda g:g[0].get('market_priority', 0), reverse=True)[:count]
    # Keep four general-news primary places when available. Extra topic
    # candidates remain in the queue for genuine shortages and repairs.
    return picked + [g for g in groups if not g[0].get('topic')] + [g for g in groups if g[0].get('topic') and g not in picked]


def quote_note(alert, *, related=False):
    delta = f'{alert["change_pct"]:+.2f}'.replace('.', ',')
    # A delayed observation is not automatically an exchange close.
    status = {'live':'ενδοσυνεδριακή', 'delayed':'με καθυστέρηση', 'previous_close':'κλείσιμο'}[alert['status']]
    session={'regular':'κανονική συνεδρίαση','pre':'πριν από το άνοιγμα','post':'μετά το κλείσιμο'}.get(alert.get('session'))
    if session:status+=' · '+session
    reference='το κλείσιμο της κανονικής συνεδρίασης' if alert.get('session') in ('pre','post') else 'την προηγούμενη τιμή αναφοράς του παρόχου'
    display_time=datetime.fromisoformat(alert['quoted_at'].replace('Z','+00:00')).astimezone(ZoneInfo('Asia/Nicosia')).strftime('%d/%m/%Y %H:%M %Z')
    qualifier='.' if related else '· η αιτία δεν έχει επιβεβαιωθεί.'
    return {'text':f'{alert["name"]} ({alert["instrument"]}): {delta}% · {status}, χρόνος τιμής {display_time}. '
                   f'Μεταβολή έναντι {reference}{qualifier}',
            'sources':copy.deepcopy(alert['sources'])}


def hydrate(payload, pack, old_records):
    """Resolve short model directives against the sealed evidence and exact carries."""
    if pack.get('briefing_policy') != POLICY:
        if payload.get('market_briefs') or payload.get('priority_skips'):
            raise ValueError('Market directives require a current briefing pack')
        return
    payload['briefing_policy'] = POLICY
    quotes = {q['instrument']:q for q in pack['data']['markets']}
    current_alerts = alerts(pack['data']['markets'], pack['prepared_at'])
    lookup = {a['instrument']:a for a in current_alerts}
    fresh_records = [a for a in payload['articles'] if a.get('change_status') != 'UNCHANGED']
    carried_records = [old_records[sid] for sid in payload.get('carry_story_ids', []) if sid in old_records]
    records = fresh_records + carried_records
    required = [c for c in pack['candidates'] if c.get('priority_required')]
    skips = payload.pop('priority_skips', {})
    # A stray skip on an already reported, non-priority item is a no-op.
    # Never infer a different ID or waive a required decision.
    if skips:
        reported = {s['url'] for a in fresh_records for s in a.get('sources', [])
                    if s.get('access') == 'read' and s.get('used_for_claims')}
        for c in pack['candidates']:
            if c['id'] in skips and not c.get('priority_required') and any(
                    ev.get('access') == 'article_excerpt' and (ev.get('source') or {}).get('url') in reported
                    for ev in c['evidence']):
                del skips[c['id']]
    if set(skips) - {c['id'] for c in required}:
        raise ValueError('Priority omission must refer to a required visible candidate')
    review = {}
    def _aware(value):
        if not value:
            return None
        try:
            dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return dt if dt.tzinfo is not None else None
        except ValueError:
            return None
    for candidate in required:
        cand_evs = [e for e in candidate['evidence'] if e.get('source') and e.get('access') == 'article_excerpt']
        urls = {e['source']['url'] for e in cand_evs}
        covered = next((a['story_id'] for a in fresh_records if any(s.get('url') in urls and s.get('access') == 'read'
                       and s.get('used_for_claims') for s in a.get('sources', []))), None)
        if not covered:
            covered = next((a['story_id'] for a in carried_records if any(
                s.get('url') == e['source']['url'] and s.get('access') == 'read' and s.get('used_for_claims')
                and (cand_at := _aware(e['source'].get('retrieved_at'))) is not None
                and (carried_at := _aware(s.get('retrieved_at'))) is not None
                and cand_at <= carried_at
                for e in cand_evs for s in a.get('sources', []))), None)
        if not covered and not candidate.get('world_review') and pack.get('financial_policy')=='news-insights-v1':
            covered=next(('financial-insight' for brief in payload.get('financial_briefs',[]) if any(
                (pack['evidence'].get(alias,{}).get('source') or {}).get('url') in urls for alias in brief['evidence'])),None)
        if covered and candidate['id'] in skips:
            raise ValueError('A covered priority candidate cannot also be omitted')
        if not covered and len(skips.get(candidate['id'], '').strip()) < 20:
            raise ValueError('Cover priority candidate '+candidate['id']+' or supply @SkipPriority with a specific reason')
        review[candidate['id']] = 'covered:'+covered if covered else skips[candidate['id']]
    payload.setdefault('selection_review', {'version':2,'completed_at':payload['editorial_completed_at'],
        'global_exception_reason':None,'section_shortfalls':{}})['priority_candidates'] = review
    technology=[]
    for article in records:
        if not any(s.get('access')=='read' and s.get('used_for_claims') for s in article.get('sources',[])):
            continue
        tags=set(article.get('driver_tags',[]))
        if tags & {'technology','cybersecurity','ai','cloud','chips','earnings','markets-tech'} or topic(article.get('headline','')):
            slug=article.get('slug') or article.get('id')
            technology.append({'story_id':article['story_id'],'headline':article['headline'],
                               'url':article.get('url') or f'articles/{payload["edition_id"]}/{slug}.html'})
    payload['technology_briefing']=technology[:3]
    notes, explained, observations = [], set(), {}
    briefs = payload.pop('market_briefs', [])
    if len(briefs) > 3: raise ValueError('At most three market explanations')
    for brief in briefs:
        instrument = brief['instrument']
        if instrument not in quotes or instrument in explained:
            raise ValueError('Market explanation needs one unique inventory instrument')
        if not 10 <= len(brief['text'].split()) <= 65:
            raise ValueError('Market explanation must contain 10–65 words')
        evidence = [pack['evidence'].get(alias) for alias in brief['evidence']]
        if not evidence or any(not e or e.get('access') != 'article_excerpt' or not e.get('source')
                               or e['source'].get('access')!='read' or not e['source'].get('used_for_claims') for e in evidence):
            raise ValueError('Market explanations require article evidence, never feed-only or quote evidence')
        # Relate the explanation to its instrument without asserting that a keyword proves causation.
        if not any(re.search(COMPANIES.get(instrument, r'(?<!\w)'+re.escape(instrument.casefold())+r'(?!\w)'),
                             normalized(e.get('title', '')+' '+e.get('excerpt', ''))) for e in evidence):
            raise ValueError('Market evidence must identify the explained instrument')
        quote = quotes[instrument]
        if not quote.get('sources') or quote.get('value') is None:
            raise ValueError('Market explanation needs an available quote')
        observation = quote_note(lookup[instrument])['text'] if instrument in lookup else (
            f'{quote["name"]} ({instrument}) · χρόνος τιμής {quote["quoted_at"]}. Η αιτία δεν έχει επιβεβαιωθεί.')
        observation=observation.replace('η αιτία δεν έχει επιβεβαιωθεί.','η τεκμηριωμένη εξήγηση ακολουθεί.')
        observation=observation.replace('Η αιτία δεν έχει επιβεβαιωθεί.','Η τεκμηριωμένη εξήγηση ακολουθεί.')
        sources = copy.deepcopy(quote['sources'])
        for e in evidence:
            if e['source'] not in sources: sources.append(copy.deepcopy(e['source']))
        notes.append({'text':f'{quote["name"]} ({instrument}): '+brief['text'], 'sources':sources})
        observations[instrument]={'text':observation, 'sources':copy.deepcopy(quote['sources'])}
        explained.add(instrument)
    # The three highest-ranked moves stay visible without an invented catalyst.
    payload['market_movers'] = notes
    priority_notes = [observations.get(a['instrument'], quote_note(a)) for a in current_alerts]
    payload['market_summary'] = (priority_notes + [n for key,n in observations.items() if key not in lookup])[:3]
    payload['_market_scan'] = ' '.join(n['text'] for n in payload['market_summary'][:2])
