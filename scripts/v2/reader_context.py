"""Show reviewed evidence and the dated history available at publication."""
from datetime import datetime, timezone


def evidence(article, ranking, esc, watch_id=None):
    """Count reporting chains, never the number of people confirming a fact."""
    used = [s for s in article['sources'] if s.get('access') == 'read'
            and s.get('used_for_claims') and s.get('kind') != 'context']
    known = [s for s in used if (s.get('reporting_group') or '').strip()]
    groups = {}
    for source in known:
        name = source['reporting_group'].strip()
        key = ranking.normalized(name)
        groups.setdefault(key, []).append(source)
    count, _, wires = ranking.reporting_groups(known)
    label = ('Μία αλυσίδα αναφοράς' if count == 1 else
             f'{count} αλυσίδες αναφοράς' if count else 'Χωρίς καταγεγραμμένη αλυσίδα αναφοράς')
    rows = []
    for key, records in groups.items():
        name = records[0]['reporting_group'].strip()
        publishers = list(dict.fromkeys(r['publisher'] for r in records))
        kinds = {r['kind'] for r in records}
        kind = 'Πρωτογενής πηγή' if 'primary' in kinds else (
            'Πρακτορείο' if 'wire' in kinds or key in wires else 'Ρεπορτάζ')
        names = name
        other = [publisher for publisher in publishers if ranking.normalized(publisher.strip()) != key]
        if other:
            names += ' μέσω ' + ', '.join(other)
        if len(publishers) > 1:
            names += ' · κοινή προέλευση'
        rows.append('<li><strong>' + kind + '</strong> · ' + esc(names) + '</li>')
    if len(known) < len(used):
        rows.append('<li>Δεν έχει καταγραφεί η προέλευση όλων των αναφορών.</li>')
    limit = ('Δεν τεκμηριώνεται δεύτερη ανεξάρτητη επιβεβαίωση.' if count <= 1 else
             'Οι διαφορετικές πηγές μπορεί να βασίζονται στην ίδια δήλωση. Δεν επιβεβαιώνουν απαραίτητα κάθε λεπτομέρεια.')
    note = article.get('evidence_note')
    panel = ('<section class="evidence-guide"><h4>Πού στηρίζεται η είδηση</h4>' +
             ('<ul>' + ''.join(rows) + '</ul>' if rows else '') +
             '<p>' + limit + '</p>' + ('<p>' + esc(note) + '</p>' if note else ''))
    if watch_id:
        panel += '<a class="evidence-watch" href="#' + esc(watch_id) + '">Τι παρακολουθούμε στην ανάλυση</a>'
    return label, panel + '</section>'


def _instant(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(timezone.utc)


class Archive:
    """Resolve registry references once per build. Later issues cannot enter an earlier snapshot."""

    def __init__(self, registry, bundles):
        self.aliases = registry['aliases']
        lookup = {(e['id'], a['id']): (e, a) for e, articles in bundles for a in articles}
        self.stories = {}
        for sid, refs in registry['stories'].items():
            records = [lookup[(ref['edition_id'], ref['article_id'])] for ref in refs]
            self.stories[sid] = sorted(
                records, key=lambda pair: _instant(pair[0]['published_at']) if pair[0]['published_at']
                else _instant(pair[0]['date'] + 'T00:00:00Z'))

    def visible(self, sid, through):
        sid = self.aliases.get(sid, sid)
        cutoff = _instant(through['published_at'])
        return [(e, a) for e, a in self.stories.get(sid, ())
                if (_instant(e['published_at']) <= cutoff if e['published_at']
                    else e['date'] < through['date'])]

    def render(self, b, sid, through):
        versions = self.visible(sid, through)
        if not versions:
            return ''
        sid = self.aliases.get(sid, sid)
        corrections = set()
        changes = {}
        for i, (edition, article) in enumerate(versions):
            events = list(article.get('daily', {}).get('events', []))
            for change in edition.get('changes', []):
                key = change.get('story_id')
                if self.aliases.get(key, key) == sid and change.get('kind') in ('Εξέλιξη', 'Διόρθωση'):
                    events.append({'at': edition['published_at'],
                                   'kind': 'correction' if change['kind'] == 'Διόρθωση' else 'substantive_update',
                                   'source_urls': [s['url'] for s in article['sources']
                                                   if s.get('used_for_claims') and s.get('access') == 'read']})
            if article.get('change_status') == 'CORRECTION' or any(e['kind'] == 'correction' for e in events):
                corrections.add(i)
            for at in b.change_times([(edition, article)], events):
                if at and _instant(at) <= _instant(through['published_at']):
                    changes.setdefault(_instant(at), i)
        latest = changes[max(changes)] if changes else None
        rows = []
        for i, (edition, article) in enumerate(versions):
            tags = []
            if i == 0:
                tags.append('Πρώτη αναφορά')
            if i in corrections:
                tags.append('Διόρθωση')
            if i == latest and i > 0:
                tags.append('Τελευταία μεταβολή')
            if article.get('change_status') == 'UNCHANGED':
                tags.append('Χωρίς αλλαγή')
            stamp = b.stamp(edition['published_at'] or edition['date'], edition['timezone'])
            label = ' · '.join([*tags, b.TYPES[edition['type']], stamp])
            rows.append('<li><a href="../' + b.esc(article['url']) + '">' + b.esc(label) + '</a></li>')
        related = []
        for other in dict.fromkeys(versions[-1][1].get('related_story_ids', [])):
            earlier = self.visible(other, through)
            if earlier and self.aliases.get(other, other) != sid:
                article = earlier[-1][1]
                related.append('<li><a href="../' + b.esc(article['url']) + '">' +
                               b.esc(article['headline']) + '</a></li>')
        return ('<section class="coverage-history"><h4>Πορεία του θέματος</h4><ol>' +
                ''.join(rows) + '</ol>' + ('<h4>Σχετικές αναφορές</h4><ul>' + ''.join(related) +
                '</ul>' if related else '') + '</section>')
