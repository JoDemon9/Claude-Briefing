"""Editorial comparisons only. No candidate identity or source is changed."""
from datetime import datetime, timedelta
import re
import unicodedata


def normal(text):
    return ''.join(ch for ch in unicodedata.normalize('NFD',text.casefold())
                   if not unicodedata.combining(ch))


_TOLL = re.compile(r'\b(?:νεκρ(?:οι|οσ|ο|ουσ|ων|η|εσ)|σκοτωθηκ\w*|θανατ(?:οι|ων|ουσ)|'
                   r'θυματ(?:α|ων)|kills?|killed|dead|deaths?|death toll|fatalities|casualties)\b')
_NUMBER = re.compile(r'\b(?:\d+(?:[.,]\d+)*|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|'
                     r'ενασ|εναν|μια|δυο|τρεισ|τεσσερισ|πεντε|εξι|επτα|εφτα|οκτω|οχτω|εννεα|δεκα)\b')
_REVISION = re.compile(r'\b(?:death toll|toll (?:climbs|hits|rises)|has risen to|now stands at|'
                       r'νεοτερ\w* απολογισμ\w*|αναθεωρη\w*|ανηλθ\w*|ανεβαζ\w*|αυξηθηκ\w*|'
                       r'στ(?:ουσ|ισ) \d+ (?:οι |πλεον οι )?νεκρ\w*)\b')
_ACTION = re.compile(
    r'\b(?:new|fresh|another|second|νε[αοε]\w*|δευτερ\w*)\s+(?:(?:ρωσικ|ισραηλιν)\w* )?'
    r'(?:attacks?|strikes?|airstrikes?|blast|slide|mudslide|landslide|earthquake|'
    r'επιθεσ\w*|πληγμ\w*|κατολισθησ\w*|σεισμ\w*|εκρηξ\w*)\b|'
    r'\b(?:evacuat\w*|warning\w*|arrest\w*|investigat\w*|deliberate\w*|ceasefire|'
    r'blackout\w*|shutdown\w*|emergency|survivors?|rescued|correction|retract\w*|'
    r'εκκενω\w*|προειδοποι\w*|συλληψ\w*|συνελαβ\w*|ερευν\w*|εμπρησ\w*|'
    r'εκεχειρι\w*|διακοπ\w*|επιζων\w*|διασωθηκ\w*|διορθω\w*|διαψευ\w*)\b')
_EVENTS = [re.compile(r'\b(?:'+pattern+r')\b') for pattern in (
    r'κατολισθησ\w*|landslides?|mudslides?', r'σεισμ\w*|earthquakes?|quakes?',
    r'πλημμυρ\w*|flood\w*', r'καταρρευσ\w*|collapse\w*',
    r'πληγμ\w*|βομβαρδισμ\w*|αεροπορικ\w*|(?:air)?strikes?|bombing\w*',
    r'εκρηξ\w*|explosion\w*|blasts?', r'πυρκαγι\w*|φωτια|(?:wild)?fires?',
    r'ναυαγι\w*|βυθισ\w*|shipwreck\w*|sinking', r'συνωστισμ\w*|stampede\w*|crush')]


def signature(title):
    """Mask a single casualty count only. Preserve dates and all other figures."""
    toll = _TOLL.search(title)
    if not toll:
        return None
    for n in _NUMBER.finditer(title):
        between = title[min(n.end(),toll.end()):max(n.start(),toll.start())].strip()
        if between in ('','οι','ανθρωποι','people','at least','rises to','has risen to'):
            return title[:n.start()]+'#'+title[n.end():]
    return None


def places(title):
    result = set()
    for m in re.finditer(r'\b(?:in|near|στην?|στον?|στο|σε|λιμανι τησ|πολη τησ|city of) '
                         r'(?:(?:νοτι|βορει|ανατολικ|δυτικ)\w+ )?([^\W\d_]{4,})\b',normal(title)):
        if title[m.start(1):m.end(1)].istitle():
            result.add(m[1])
    first, sep, _ = title.partition(':')
    if sep and first.istitle() and first.isalpha():
        result.add(normal(first))
    return result


def total_key(ev):
    """Match only when the headline and complete report differ by a toll alone."""
    title = ev['title']
    if not _TOLL.search(normal(title)) or not places(title):
        return None
    headline = signature(normal(title))
    body = normal(' '.join(ev['excerpt'].split()))
    if not headline or _ACTION.search(normal(title)+' '+body):
        return None
    masked = signature(body)
    return (headline,masked) if masked else None


def recent(stories, at):
    result = []
    for sid, changes in stories.items():
        for change in reversed(changes):
            stamp = datetime.fromisoformat(change['at'])
            title = normal(change['headline'])
            if not at-timedelta(days=7) <= stamp <= at or not _TOLL.search(title):
                continue
            result.append((stamp,change['section'],title,change['headline'],sid))
            break
    return sorted(result,reverse=True)


def comparison(item, history, excerpt=''):
    """An exact count template can affect ordering. Related reports are hints only."""
    if not history or item['section'] not in ('world','cyprus'):
        return None
    title = normal(item['title'])
    revision = _REVISION.search(title)
    if not (_TOLL.search(title) or (revision and 'απολογισμ' in title)) or not _NUMBER.search(title):
        return None
    lead = normal(excerpt[:600])
    if _ACTION.search(title+' '+normal(excerpt)) or (len(_TOLL.findall(title))>1 and ' as ' in title):
        return None
    location = places(item['title'])
    masked = signature(title)
    for stamp, section, old, headline, sid in history:
        if section != item['section']:
            continue
        shared = location & places(headline)
        same = bool(shared and masked and masked==signature(old))
        if not same:
            if not (revision or _REVISION.search(lead[:280])):
                continue
            if not any(p.search(title) and p.search(old) for p in _EVENTS):
                continue
            # A named city in a source's opening sentence can cue a comparison
            # with an English slug for a Greek report. Never infer identity.
            city = re.search(r'\bcity of ([a-z]{4,})\b',lead[:240])
            if not shared and not (city and city[1] in sid.split('-')):
                continue
        return dict(date=stamp.date().isoformat(), headline=headline, same_wording=same)
    return None


def agreed(reports, history):
    matches = [comparison(item,history,body) for item,body in reports]
    if matches and matches[0] and all(m==matches[0] for m in matches):
        return matches[0]
    return None


def checks(candidates, history):
    results = {}
    for c in candidates:
        reports = [(dict(title=e.get('title') or c['title'],section=c['section']),e.get('excerpt') or '')
                   for e in c['evidence'] if e.get('access')=='article_excerpt']
        match = agreed(reports,history)
        if match:
            results[c['id']] = match
    return results
