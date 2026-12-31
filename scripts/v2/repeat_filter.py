"""Local comparison of source text. Never assign story IDs or renew a source read."""
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import re
import unicodedata


def normalized(text):
    return ' '.join(unicodedata.normalize('NFC',text).casefold().split())


def split(text):
    return tuple(re.split(r'(?<=[.!?·])\s+',text))


def submitted(folder, edition, at, load):
    """Only evidence actually shown for an available edition with a matching submission."""
    run = folder/'runs'/edition
    draft = folder.parent/'sources'/'synthesis'/(edition+'.md')
    with draft.open(encoding='utf-8') as stream:
        header = stream.read(1024).splitlines()
    digest = (run/'digest.md').read_text(encoding='utf-8').splitlines()
    pack = load(run/'research_pack.json')
    ref = '@Pack sha256='+pack['sha256']
    when = datetime.fromisoformat(pack['prepared_at'])
    if pack['edition_id'] != edition or ref not in header or ref not in digest:
        raise ValueError('Submission does not match archived research')
    if not at-timedelta(days=30) <= when < at:
        return []
    # Historical digests predate sealed visibility. Never infer visibility from
    # discovery, private pack membership, or the current projection algorithm.
    shown = {match[1] for line in digest
             if (match := re.match(r'^\{"id":"(e\d+)","access":"article_excerpt",',line))}
    return [(ev,when) for key,ev in pack['evidence'].items() if key in shown
            and ev['access']=='article_excerpt' and ev.get('source')]


class RepeatFilter:
    def __init__(self, tallies):
        self.bodies = set()
        self.latest = {}
        self.passages = defaultdict(list)
        self.tallies = tallies
        self.totals = set()
        self.skipped = 0

    def restore(self, folder, history, at, load):
        editions = {change['edition'] for changes in history.values() for change in changes}
        for edition in sorted(editions,key=lambda e:(e[:10],e.endswith('-evening'))):
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}-(morning|evening)',edition):
                continue
            try:
                rows = submitted(Path(folder),edition,at,load)
                for ev,when in rows:
                    self.remember(ev, recent=when >= at-timedelta(days=7))
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                # Optional history must never take down the current edition.
                self.skipped += 1

    def remember(self, ev, *, recent=True):
        if ev.get('access') != 'article_excerpt' or not ev.get('excerpt'):
            return
        if ev.get('content_sha256'):
            self.bodies.add(ev['content_sha256'])
            if (url := (ev.get('source') or {}).get('url')):
                self.latest[url] = ev['content_sha256']
        if ev.get('excerpt_truncated',True):
            return
        text = normalized(ev['excerpt'])
        if len(text) >= 240:
            sentences = split(text)
            for sentence in set(sentences):
                if len(sentence) >= 70:
                    self.passages[sentence].append(sentences)
        key = self.tallies.total_key(ev) if recent else None
        if key:
            self.totals.add(key)

    def reason(self, ev):
        if ev.get('access') != 'article_excerpt' or not ev.get('excerpt'):
            return None
        if re.search(r'\b(?:correction|retract\w*|διορθω\w*|διαψευ\w*)\b',self.tallies.normal(ev['title'])):
            return None
        if ev.get('content_sha256') in self.bodies:
            # A rolling source that reverts to a previous version needs review.
            url = (ev.get('source') or {}).get('url')
            if url in self.latest and self.latest[url] != ev['content_sha256']:
                return None
            return 'repeat_body'
        if ev.get('excerpt_truncated',True):
            return None
        text = normalized(ev['excerpt'])
        if len(text) >= 240:
            sentences = split(text)
            anchor = max(sentences,key=len)
            for prior in self.passages.get(anchor,()):
                if all(sentence in prior for sentence in sentences):
                    return 'repeat_text'
        if self.totals and self.tallies.total_key(ev) in self.totals:
            return 'repeat_toll'
        return None
