"""Conservative dependency cache. Missing, corrupt or altered outputs force a full build."""
import hashlib
import json
import re
from pathlib import Path


def hashes(directory):
    return {p.relative_to(directory).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob('*')) if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def inputs(root, scripts):
    common = {'templates':hashes(root/'templates/v2'), 'scripts':hashes(scripts),
              'assets':hashes(root/'docs/assets')}
    common['runtime_policy']=(root/'BRIEFING_SPEC.md').read_text(encoding='utf-8') if (root/'BRIEFING_SPEC.md').exists() else None
    common['policies'] = {p.name:p.read_text(encoding='utf-8') for p in (root/'content').glob('*.json')}
    editions = {}
    photos = {}
    revisions = root/'content/edition-revisions'
    common['revisions'] = {}
    for path in sorted((root/'content/editions').glob('*.json')) + sorted(revisions.glob('*.json')):
        edition = json.loads(path.read_text(encoding='utf-8'))
        if any(not re.fullmatch(r'articles/[a-z0-9-]+/[a-z0-9-]+\.json',relative) for relative in edition['articles']):
            raise ValueError('Unsafe article path')
        articles = [(root/'content'/relative).read_text(encoding='utf-8') for relative in edition['articles']]
        if path.parent == revisions:
            # Multiple versions can have the same ID. Never replace the live edition's cache key.
            common['revisions'][path.name] = fingerprint([edition, articles])
            continue
        dependencies = {}
        for article in articles:
            image = json.loads(article).get('image') or {}
            for url in (image.get('url'), (image.get('reuse_review') or {}).get('source_asset')):
                if not url or not re.fullmatch(r'assets/editorial/source/[a-f0-9]{64}\.webp', url):
                    continue
                relative = url.removeprefix('assets/')
                sha = common['assets'].get(relative)
                if sha and sha == Path(url).stem:
                    dependencies[url] = photos[url] = sha
        editions[edition['id']] = {'date':edition['date'], 'type':edition['type'],
            'history':edition.get('editorial_profile') == 'oracle-v3',
            'published':edition['status']=='published' and bool(edition.get('published_at')),
            'fingerprint':fingerprint([edition,articles,dependencies])}
    # Keep library, legacy, unowned and malformed assets in the global key.
    for url in photos:
        del common['assets'][url.removeprefix('assets/')]
    return {'common':fingerprint(common),'editions':editions,'photos':photos}


def affected(root, scripts, enabled, *, current=None, report=None):
    def full(reason):
        if report is not None:
            report.update(reason=reason)
        return None

    if not enabled:
        return full('requested_full')
    if current is None:
        current = inputs(root,scripts)
    try:
        saved = json.loads((root/'.work/build-cache.json').read_text(encoding='utf-8'))
        if saved['inputs']['common'] != current['common']:
            return full('shared_inputs_changed')
        outputs = hashes(root/'docs'); outputs.pop('data/release.json',None)
        # Never ignore a modified or missing cached output. Only a new,
        # referenced, content-addressed image can be an additive input.
        old_photos = saved['inputs'].get('photos', {})
        photos = current.get('photos', {})
        if not old_photos.items() <= photos.items():
            return full('photo_removed_or_changed')
        additions = {k:v for k,v in photos.items() if k not in old_photos}
        if additions.keys() & saved['outputs'].keys() or {**saved['outputs'], **additions} != outputs:
            return full('output_mismatch')
        prior = saved['inputs']['editions']
        changed_dates = {item['date'] for key,item in {**prior,**current['editions']}.items()
                         if prior.get(key) != current['editions'].get(key)}
        # A new day closes an unfinished previous day. Complete days have no
        # pending slot to update and need no extra work on the morning run.
        def latest_day(records):
            return max((e['date'] for e in records.values() if e['published']), default=None)
        old, new = latest_day(prior), latest_day(current['editions'])
        # A corrected or removed edition can change all later story histories.
        # A normal append still rebuilds only the affected day.
        if old and changed_dates and min(changed_dates) < old:
            earliest = min(changed_dates)
            changed_dates.update(e['date'] for e in current['editions'].values()
                                 if e['date'] >= earliest and e['history'])
        if old != new:
            for date in (old, new):
                if date and not any(e['date']==date and e['published'] and e['type']=='evening'
                                    for e in current['editions'].values()):
                    changed_dates.add(date)
        # All slots of a changed day depend on its edition navigation and selected stories.
        affected_ids = {key for key,value in current['editions'].items() if value['date'] in changed_dates}
        if report is not None:
            report.update(reason='editions_changed' if changed_dates else 'unchanged',
                          added_photos=len(additions))
        return affected_ids
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return full('cache_missing_or_invalid')


def save(root, scripts, atomic):
    outputs = hashes(root/'docs'); outputs.pop('data/release.json',None)
    atomic.write_json(root/'.work/build-cache.json', {'inputs':inputs(root,scripts),'outputs':outputs})
