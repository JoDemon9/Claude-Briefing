"""Opt-in Cyprus morning read allocation. No article text or publication decisions."""
from collections import Counter
from datetime import datetime, timedelta
import re
import unicodedata
from urllib.parse import urlsplit


def fold(value):
    text = unicodedata.normalize('NFD', (value or '').casefold())
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def instant(value):
    try:
        stamp = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None
    return stamp if stamp.tzinfo else None


def official(url):
    host = urlsplit(url).hostname or ''
    return host == 'gov.cy' or host.endswith('.gov.cy')


def low_value(item):
    title = fold(item['title'])
    path = urlsplit(item['url']).path.casefold()
    if official(item['url']) or re.search(
            r'προειδοποι|εκτακτ|ανακοινωσ|αποφαση|ψηφισ|warning|official|emergency|evacuat', title):
        return None
    if re.search(r'διαβασατε περισσοτερο|most read|most popular stories', title):
        return 'recap'
    if (re.search(r'\b\d+[-–]\d+\b', title)
            and re.search(r'\b(win|defeat|draw|beat|victory)\b', title)
            and not re.search(r'cypr|omonoia|apoel|limassol|lemesos|larnaca|paphos|anorthosis|apollon|aek\b', title)):
        return 'match'
    if title.startswith(('our view:', 'opinion:')) or re.search(r'/(kafti-grammi|opinions?)/', path):
        return 'commentary'
    return None


def priority(item, at):
    """Rank possible reads only. A location or source alone is insufficient."""
    when = instant(item.get('published_at'))
    observed = instant(item.get('feed_retrieved_at'))
    if not when or not observed or when > observed or not timedelta() <= at - when <= timedelta(hours=18):
        return None
    title = fold(item['title'])
    if re.search(r'ελλαδα|αθην|θεσσαλονικ|greece|athens|τουρκια|israel|ukraine|london|united states', title):
        return None
    if re.search(r'αποκατασταθηκε|αρθηκε|επαναλειτουργ|reopened|service restored|warning lifted', title):
        return None
    if re.search(r'προειδοποι|κλειστ.*δρομ|οδηγοι προσοχη|διακοπη.*(νερου|υδρευ|ρευμα)|water cut|road closure|προθεσμι|deadline', title):
        tier = 3
    elif re.search(r'συνταξιοδοτ|επιδομα|στεγαστικ|ηλεκτρισμ|εγκρι.*(εργ|σχεδ)|μαθητικ.*λεωφορ|ελεγχ.*λεωφορει|road safety|mortgage|\bpension', title):
        tier = 2
    elif (re.search(r'αδεια|νομοσχεδι|ψηφισ|εγκρι|διαβουλευσ|approved|permit|legislation|consultation', title)
          and re.search(r'κατοικ|ακινητ|ενοικ|φορολογ|επιχειρησ|υποδομ|housing|\brent\b|property|\btax\b|business|infrastructure', title)):
        tier = 2
    elif re.search(r'φαρμακεια|αναπλαση|master plan|public transport|διασυνδεση', title):
        tier = 1
    else:
        return None
    nearby = bool(re.search(r'λεμεσ|limassol|lemesos|υψωνα|ypsonas', title))
    return tier, nearby, official(item['url'])


def revise(plan, at, stories, canonical):
    """Return a new initial plan. Only singleton, ordinary local slots can move."""
    selected = list(plan['selected_pairs'])
    reasons = dict(plan['reasons'])
    urls = set(reasons)
    titles = {fold(group[0]['title']) for group, _ in selected}
    for story in stories:
        titles.add(fold(story.get('headline')))
        urls.update(canonical(s['url']) for s in story.get('sources', ()) if s.get('url'))

    def ordinary(pair):
        group, score = pair
        item = group[0]
        return (len(group) == 1 and item['section'] == 'cyprus' and not score['exceptional']
                and not any(item.get(k) for k in ('finance_candidate', 'midday_only', 'sports_lane')))

    def origin(pair):
        item = pair[0][0]
        return fold(item.get('reporting_group') or item.get('publisher'))

    groups = Counter(origin(p) for p in selected if p[0][0]['section'] == 'cyprus')
    drops = []
    pool = []
    for rank, pair in enumerate(plan['queues']['cyprus']):
        if not ordinary(pair) or not origin(pair):
            continue
        item = pair[0][0]
        url = canonical(item['url'])
        reason = low_value(item)
        if reason and reasons.get(url) == 'cyprus_desk_ranked':
            drops.append((reason == 'commentary', -rank, pair))
        elif not reason and url not in urls and fold(item['title']) not in titles:
            score = priority(item, at)
            if score:
                pool.append((score, pair))
    pool.sort(key=lambda row: row[0], reverse=True)
    changes = []
    for _, _, old in sorted(drops):
        if len(changes) == 2:
            break
        for score, new in pool:
            item = new[0][0]
            key = canonical(item['url'])
            if key in urls or fold(item['title']) in titles:
                continue
            # Never lose an independent origin or increase the leading outlet's share.
            after = groups.copy()
            after[origin(old)] -= 1
            after[origin(new)] += 1
            if len(+after) < len(+groups) or max(after.values()) > max(groups.values()):
                continue
            before = canonical(old[0][0]['url'])
            selected[selected.index(old)] = new
            del reasons[before]
            reasons[key] = 'cyprus_service_priority'
            groups = after
            titles.add(fold(item['title']))
            urls.add(key)
            changes.append(dict(outgoing=before, incoming=key, reason=low_value(old[0][0]),
                                tier=score[0], limassol=score[1], official=score[2]))
            break
    return dict(plan, selected_pairs=selected, reasons=reasons, cyprus_changes=changes)
