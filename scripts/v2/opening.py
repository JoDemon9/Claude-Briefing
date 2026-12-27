"""One linked opening for V3 editions and the cumulative newspaper."""
from collections import defaultdict

EMPTY_AXIS = 'Δεν υπάρχει νεότερη επαληθευμένη ενημέρωση για αυτόν τον άξονα.'
DESKS = {'world': 'Διεθνή', 'cyprus': 'Κύπρος', 'sports': 'Αθλητικά'}


def desk(article):
    return DESKS.get(article.get('daily', {}).get('section'), article['category'])


def edition_points(edition):
    daily = edition.get('daily', {})
    texts = daily.get('summary_60s') or edition.get('summary_60s', [])
    groups = daily.get('summary_story_ids', [])
    return [{'text': text, 'story_ids': groups[i] if i < len(groups) else []}
            for i, text in enumerate(texts)]


def extras(b, edition, points):
    """Retain independent notes and remove only known projections of the overview."""
    scan = dict(edition.get('executive_scan') or {})
    texts = [p['text'] for p in points]
    for key in ('geopolitics_macro', 'cyprus_institutions', 'markets_tech'):
        value = scan.get(key)
        if not value or value == EMPTY_AXIS:
            scan.pop(key, None)
        elif isinstance(value, str):
            # Old packs joined points by axis in submission order, including
            # non-adjacent points. Only discard an exact reconstruction.
            rest = value
            for text in texts:
                if rest == text:
                    scan.pop(key)
                    break
                if rest.startswith(text + ' '):
                    rest = rest[len(text)+1:]
    if not any(scan.values()):
        scan = {}
    return b.edition_scan(dict(edition, executive_scan=scan, delta_log=[]))


def link(b, target, label=None):
    article, url = target
    return '<a class="opening-link" href="' + b.esc(url) + '">' + b.esc(label or article['headline']) + '</a>'


def overview(b, points, targets):
    if not points:
        return ''
    rows = []
    for point in points:
        links = []
        linked_text = False
        for sid in dict.fromkeys(point['story_ids']):
            if sid in targets:
                article, url = targets[sid]
                linked_text |= article['headline'] == point['text']
                links.append('<a class="opening-link" href="' + b.esc(url) + '">' +
                             '<span>' + b.esc(desk(article)) + '</span> ' + b.esc(article['headline']) + '</a>')
        # Some archived points are the headline itself. Keep it as a single link.
        prose = '' if linked_text else '<p>' + b.esc(point['text']) + '</p>'
        rows.append('<li class="summary-point">' + prose +
                    '<div class="summary-story-links">' + ''.join(links) + '</div></li>')
    return ('<details class="day-summary opening-summary" id="summary"><summary>Με μια ματιά</summary>'
            '<ol>' + ''.join(rows) + '</ol></details>')


def changes(edition, articles):
    """Old delta logs contain strings. Link only an exact, unambiguous original."""
    by_text = defaultdict(list)
    for article in articles:
        if article.get('change_status') in ('NEW','UPDATED','REVERSAL','CORRECTION'):
            by_text[article.get('delta_update') or article['summary']].append(article)
    for text in edition.get('delta_log') or []:
        matches = by_text[text]
        yield text, matches[0] if len(matches) == 1 else None


def developments(b, edition, articles, lead, targets, points):
    updates = list(changes(edition, articles))
    preferred = [sid for point in points for sid in point['story_ids']]
    if not updates:
        # A morning edition needs links into the other stories, never a
        # fabricated "since morning" comparison.
        ids = dict.fromkeys(preferred + [a['story_id'] for a in articles])
        picks = [targets[sid] for sid in ids if sid in targets and targets[sid][0] != lead
                 and targets[sid][0].get('change_status') != 'UNCHANGED'][:3]
        if not picks:
            return ''
        items = ''.join('<li><span class="opening-desk">' + b.esc(desk(a)) + '</span>' +
                        link(b, (a,url)) + '</li>' for a,url in picks)
        return ('<section class="opening-updates"><h2>Στην έκδοση</h2>'
                '<ol class="opening-list">' + items + '</ol></section>')

    baseline = edition.get('baseline')
    previous = {}
    title = 'Τελευταίες εξελίξεις'
    if baseline:
        earlier, prior = b.load_module('baseline').load(b.ROOT, baseline, edition['published_at'])
        previous = {a['story_id']: a for a in prior}
        if earlier['date'] == edition['date'] and earlier['type'] == 'morning':
            title = 'Τι άλλαξε από το πρωί'

    def row(text, a):
        if not a or a['story_id'] not in targets:
            return '<li><p>' + b.esc(text) + '</p></li>'
        sid = a['story_id']
        target = targets[sid]
        url = target[1]
        evidence = '#sources-' + url[1:] if url.startswith('#') else url
        label = 'Πρώτο θέμα' if a == lead else None
        html = ('<li data-update-story="' + b.esc(sid) + '"><span class="opening-desk">' +
                b.esc(desk(a)) + '</span>' + link(b, target, label) + '<p>' + b.esc(text) + '</p>')
        before = previous.get(sid)
        if before and a.get('change_status') in ('UPDATED', 'REVERSAL', 'CORRECTION'):
            html += ('<details class="opening-before"><summary>Προηγούμενη αναφορά</summary>' +
                     link(b, (before, '../' + before['url'])) + '<p>' + b.esc(before['summary']) + '</p></details>')
        return (html + '<a class="opening-evidence" href="' + b.esc(evidence) + '" aria-label="' +
                b.esc('Πηγές · ' + a['headline']) + '">Πηγές ' + b.icon('arrow') + '</a></li>')

    def rank(pair):
        _, article = pair
        if not article:
            return 4
        if article == lead:
            return 0
        if article['story_id'] in preferred:
            return 1
        return 2 if article['change_status'] in ('UPDATED', 'REVERSAL') else 3

    corrections, items = [], []
    for text, article in sorted(updates, key=rank):
        group = corrections if article and article['change_status']=='CORRECTION' else items
        group.append(row(text, article))
    output = '<section class="opening-updates" id="latest-changes">'
    if corrections:
        output += '<h2>Διορθώσεις</h2><ol class="opening-list">' + ''.join(corrections) + '</ol>'
    if items:
        output += '<h2>' + title + '</h2><ol class="opening-list">' + ''.join(items[:3]) + '</ol>'
    if len(items) > 3:
        output += ('<details class="opening-more"><summary>Περισσότερες εξελίξεις (' +
                   str(len(items)-3) + ')</summary><ol class="opening-list">' + ''.join(items[3:]) + '</ol></details>')
    return output + '</section>'


def render(b, edition, articles, lead, targets, points):
    return (developments(b, edition, articles, lead, targets, points) +
            overview(b, points, targets) + extras(b, edition, points))
