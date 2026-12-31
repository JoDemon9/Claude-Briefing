"""Private preparation only. A 30-day publication history is context, never evidence."""
from datetime import datetime, timedelta, timezone
import json
import warnings


def load_profile(folder):
    path = folder / 'reader-profile.json'
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or data.get('version') != 1
                or not isinstance(data.get('cyprus'), dict) or not isinstance(data.get('sports'), dict)):
            raise ValueError
        levels = [*data['cyprus'].values(), *data['sports'].values(),
                  data.get('major_world'), data.get('markets_technology')]
        if any(type(n) is not int or n not in (1, 2, 3) for n in levels):
            raise ValueError
        return {k:data[k] for k in ('cyprus','sports','major_world','markets_technology')}
    except (OSError, ValueError):
        warnings.warn('Reader profile unavailable. Using ordinary editorial priorities.')
        return None


def level(item, profile):
    if item['section'] == 'sports':
        return profile['sports'].get(item.get('sports_lane'), 0)
    if item['section'] == 'world' and (item.get('world_review') or (item.get('impact_hint') or 0) >= 8
                                      or (item.get('ranking') or {}).get('exceptional')):
        return profile['major_world']
    market = item.get('finance_candidate') or item.get('topic') in ('technology','finance','markets-tech')
    local = (item.get('local_topics') or []) if item['section'] == 'cyprus' else []
    return max([profile['markets_technology'] if market else 0] +
               [profile['cyprus'].get(key, 0) for key in local])


def order_local(scored, profile, prior, sort_key):
    """Reorder close Cyprus alternatives only. Keep urgent and non-local slots fixed."""
    eligible = []
    for pos, (group, score) in enumerate(scored):
        if (group[0]['section'] != 'cyprus' or score['exceptional']
                or score['dimensions']['local_personal'] >= 5 or score['dimensions']['scale'] >= 6
                or score['dimensions']['urgency'] >= 3):
            continue
        key = sort_key(group, score, prior)
        interest = 0 if 'scale:minor_or_restored' in score['reasons'] else level(group[0], profile)
        # One or two points, never additive. Keep the existing new-URL boundary.
        eligible.append((pos, (key[0], key[1]+max(0,interest-1), interest, *key[2:]), (group,score)))
    for (pos, _, _), (_, _, pair) in zip(eligible, sorted(eligible,key=lambda x:x[1],reverse=True)):
        scored[pos] = pair


def instant(value):
    dt = datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Reader history needs explicit time zones')
    return dt.astimezone(timezone.utc)


def window(eligible, aliases, notes, at):
    """Rebuild from eligible published editions. A carry never renews the clock."""
    end = at.astimezone(timezone.utc)
    start = end - timedelta(days=30)
    stories = {}
    for row in sorted(eligible, key=lambda r:instant(r.get('updated_at') or r['published_at'])):
        if row.get('change_status') == 'UNCHANGED' or instant(row['available_at']) > end:
            continue
        stamp = row.get('updated_at') or row['published_at']
        if not start <= instant(stamp) <= end:
            continue
        sid = row['story_id']
        seen = set()
        while sid in aliases:
            if sid in seen:
                raise ValueError('Story alias cycle in reader history')
            seen.add(sid)
            sid = aliases[sid]
        entry = stories.setdefault(sid, [])
        change = dict(at=stamp, edition=row['edition_id'], status=row.get('change_status'),
                      headline=row['headline'], finding=row['finding'], delta=row.get('delta_update'),
                      watch=row.get('watch_next'), section=row['section'])
        note = notes.get(sid) or {}
        if note.get('reviewed_at') and instant(stamp) <= instant(note['reviewed_at']) <= end:
            change['unresolved'] = note.get('unresolved', [])
            if note.get('next_check_at'):
                change['next_check_at'] = note['next_check_at']
                change['due'] = instant(note['next_check_at']) <= end
            # A later article alone does not establish a prediction's outcome.
            # Require a dated review identifying both reports and a read source.
            review = note.get('watch_review')
            if (isinstance(review,dict) and review.get('report') == row['edition_id']
                    and review.get('outcome') in ('confirmed','contradicted')
                    and instant(row['available_at']) <= instant(note['reviewed_at'])
                    and review.get('source') in {s['url'] for s in row['sources']}
                    and any(v['edition']==review.get('prediction') and v['watch']
                            and instant(v['at'])<instant(stamp) for v in entry)):
                change['reviewed_outcome'] = {k:review[k] for k in ('prediction','outcome')}
        entry.append(change)
    return stories


def context(candidates, profile, stories, local_topics):
    """Exact source links and topical follow-ups are deliberately separate."""
    focus = {}
    history = []
    local = set()
    linked = set()
    for c in candidates:
        weight = level(c, profile)
        if weight:
            focus[c['id']] = weight
        if c['section'] == 'cyprus':
            local.update(t for t in c.get('local_topics',[]) if t in profile['cyprus'])
        matches = c.get('known_story_matches') or []
        linked.update(m['story_id'] for m in matches)
        if len(matches) != 1:
            continue
        sid = matches[0]['story_id']
        if sid not in stories:
            continue
        changes = stories[sid]
        last = changes[-1]
        outcome = last.get('reviewed_outcome')
        earlier = next((v['watch'] for v in reversed(changes[:-1]) if v['watch']
                        and (not outcome or v['edition']==outcome['prediction'])), None)
        history.append(dict(candidate=c['id'], story_id=sid, at=last['at'],
                            changes=len(changes), headline=last['headline'], last=last['delta'] or last['finding'],
                            previous_outcome=outcome['outcome'] if outcome else None,
                            previous_watch=earlier, watch=last['watch'], next_check_at=last.get('next_check_at')))
    followups = []
    for sid, changes in stories.items():
        last = changes[-1]
        if sid in linked or not last['watch']:
            continue
        related = last['section']=='cyprus' and local.intersection(local_topics(last['headline']))
        if related or last.get('due'):
            followups.append(dict(story_id=sid, at=last['at'], watch=last['watch'],
                                  due=bool(last.get('due')), next_check_at=last.get('next_check_at')))
    followups.sort(key=lambda f:(f['due'],instant(f['at'])),reverse=True)
    return dict(days=30, stories=len(stories), focus=focus, history=history, followups=followups[:1],
                top_clubs=[key for key,weight in profile['sports'].items() if weight==3
                           and key in ('omonoia','manutd','realmadrid','formula1')])


def hint_lines(context, visible, budget):
    """Only private digest lines. Do not truncate facts, URLs or quotations."""
    def encode(data):
        return json.dumps(data,ensure_ascii=False,separators=(',',':'))
    checks = context.get('tally_checks',{})
    groups = {name:[cid for cid,n in context['focus'].items() if n==value and cid in visible and cid not in checks]
              for name,value in [('first',3),('high',2),('selective',1)]}
    lines = []
    if context.get('top_clubs'):
        lines.append('Top sports priorities (equal): '+', '.join(context['top_clubs']))
    for cid,check in checks.items():
        if cid in visible:
            lines.append('Compare '+cid+' (possible tally follow-up, no identity link): '+
                         encode([check['date'],check['headline']]))
    if any(groups.values()):
        lines.append('Reader interests (ties only): '+' '.join(k+'='+','.join(v) for k,v in groups.items() if v))
    matches = [row for row in context['history'] if row['candidate'] in visible]
    if matches:
        lines.append('Private 30d context, never evidence. Verify identity and changes. Outcomes unknown unless supported.')
    for row in matches:
        # Candidate headers already give the exact historical ID and headline.
        info = {k:v for k,v in row.items() if v and k not in ('story_id','headline')}
        if len(encode(info).encode()) > 900//len(matches):
            info.pop('last',None)
        lines.append('30d source match: '+encode(info))
    for row in context['followups']:
        if row['due'] or not matches:
            lines.append('30d open question (separate story, never evidence): '+encode({k:v for k,v in row.items() if v}))
    result = []
    remaining = min(1200,budget)
    for line in lines:
        size = len(line.encode()) + 1
        if size <= remaining:
            result.append(line)
            remaining -= size
    return result
