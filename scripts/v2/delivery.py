"""Read-only, per-edition delivery evidence for the private synthesis workflow."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request


ORIGINS = {'source': 'https://jodemon9.github.io/Claude-Briefing/',
           'portal': 'https://jodemon9.github.io/oracle-briefing/'}
SHARED = ('data/editions.json', 'data/days.json', 'data/day-latest.json', 'data/latest.json')
SNAPSHOTS = {'today.html': 'data/day-snapshot.html', 'latest.html': 'data/latest-snapshot.html'}
RECEIPT = 'data/release.json'
LIMIT = 4_000_000


def slot_parts(edition):
    if not re.fullmatch(r'\d{4}-\d\d-\d\d-(morning|evening)', edition):
        raise ValueError('Expected an active publication slot')
    day, slot = edition.rsplit('-', 1)
    date.fromisoformat(day)
    return day, slot


def previous_slot(edition):
    day, slot = slot_parts(edition)
    if slot == 'morning':
        return (date.fromisoformat(day) - timedelta(days=1)).isoformat() + '-evening'
    return day + '-morning'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition):
    if not condition:
        raise ValueError('Inconsistent delivery evidence')


def receipt_id(receipt, site):
    files = receipt['files']
    identity = dict(sources=receipt['sources'], files=files) if site == 'source' else files
    expected = sha(json.dumps(identity, sort_keys=True).encode())
    require(receipt['schema_version'] == 1 and receipt['release_id'] == expected)
    return expected


def candidate(root, edition, day, slot, result):
    name = f'content/editions/{edition}.json'
    if not (root / name).is_file():
        return None
    raw = (root / name).read_bytes()
    item = json.loads(raw)
    require((item['id'], item['date'], item['type'], item['status']) ==
            (edition, day, slot, 'published'))
    result['compiled'] = True
    receipt = json.loads((root / 'docs' / RECEIPT).read_bytes())
    identity = receipt_id(receipt, 'source')
    if edition not in receipt['edition_ids'] or receipt['sources'].get(name) != sha(raw):
        return None
    for article in item['articles']:
        require(re.fullmatch(r'articles/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+\.json', article))
        path = 'content/' + article
        if receipt['sources'].get(path) != sha((root / path).read_bytes()):
            return None
    result.update(checked=True, source_release=identity)
    return receipt, item


def read_site(get, site, receipt, names):
    def fetch(name):
        raw = get(site, name)
        require(sha(raw) == receipt['files'][name])
        return json.loads(raw) if name.endswith('.json') else None
    with ThreadPoolExecutor(max_workers=5) as pool:
        return dict(zip(names, pool.map(fetch, names)))


def verify_source(get, receipt, item, day, slot):
    require(json.loads(get('source', RECEIPT)) == receipt)
    model = f'data/days/{day}.json'
    url = f'{slot}/{day}.html'
    names = (*SHARED, *SNAPSHOTS, model, url, f'daily/{day}.html')
    data = read_site(get, 'source', receipt, names)
    rows = data['data/editions.json']
    require([r['id'] for r in rows] == receipt['edition_ids'])
    entry, = [r for r in rows if r['id'] == item['id']]
    require(entry['date'] == day and entry['status'] == 'published')
    paper = data[model]
    require(paper['date'] == day and paper['status'] == 'published' and slot not in paper['missing_slots'])
    appearance, = [r for r in paper['editions'] if r['id'] == item['id']]
    for row in (entry, appearance):
        require((row['type'], row['url'], row['published_at']) == (slot, url, item['published_at']))
    day_info, latest = data['data/day-latest.json'], data['data/latest.json']
    require(day_info['status'] == latest['status'] == 'published')
    days = data['data/days.json']
    dated, = [r for r in days if r['date'] == day]
    require(dated['missing_slots'] == paper['missing_slots'])
    require(day_info['day_id'] == rows[0]['date'] == days[0]['date'] >= day)
    require(latest['edition_id'] == rows[0]['id'] and latest['published_at'] == rows[0]['published_at'])
    if day_info['day_id'] == day:
        require(latest['edition_id'] == paper['editions'][-1]['id'])
    require(day_info['html_sha256'] == receipt['files']['today.html'])
    require(latest['html_sha256'] == receipt['files']['latest.html'])
    return day_info['day_id'], latest['edition_id']


def verify_portal(get, source, current_day):
    portal = json.loads(get('portal', RECEIPT))
    identity = receipt_id(portal, 'portal')
    require(portal['day_id'] == current_day)
    for name in (*SHARED, *SNAPSHOTS):
        require(portal['files'][SNAPSHOTS.get(name, name)] == source['files'][name])
    read_site(get, 'portal', portal, (*SHARED, *SNAPSHOTS.values(), 'index.html'))
    return identity


def inspect_delivery(root, edition, *, submitted, get):
    """A later archive entry cannot establish that the slot led or arrived on time."""
    day, slot = slot_parts(edition)
    result = dict(edition=edition, submitted=submitted, compiled=False, checked=False,
                  source=False, portal=False, status='pending')
    try:
        checked = candidate(Path(root), edition, day, slot, result)
        if not checked:
            return result
        receipt, item = checked
        current_day, latest = verify_source(get, receipt, item, day, slot)
        result.update(source=True, latest=latest)
        identity = verify_portal(get, receipt, current_day)
        result.update(portal=True, portal_release=identity,
                      status='delivered' if current_day == day else 'archived')
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, IndexError):
        result['status'] = 'unconfirmed'
    return result


def download(url):
    """Only transport failures get one more read. Never retry a content mismatch."""
    request = urllib.request.Request(url, headers={'Cache-Control': 'no-cache',
                                                  'User-Agent': 'OracleDelivery/1.0'})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=4) as response:
                body = response.read(LIMIT + 1)
                require(len(body) <= LIMIT)
                return body
        except urllib.error.HTTPError as error:
            if attempt or error.code not in (502, 503, 504):
                raise
        except (OSError, http.client.IncompleteRead):
            if attempt:
                raise
        time.sleep(0.25)


def live(site, relative):
    return download(ORIGINS[site] + relative + '?delivery=' + str(int(time.time() // 60)))


def check_run(root):
    """Optional diagnostic for an unpublished commit. A job alone never proves delivery."""
    repo = 'JoDemon9/Claude-Briefing'
    base = 'https://api.github.com/repos/' + repo + '/actions/'
    try:
        head = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'],
                                       text=True, timeout=3, stderr=subprocess.DEVNULL).strip()
        require(re.fullmatch('[a-f0-9]{40}', head))
        url = base + 'workflows/content-checks.yml/runs?event=push&branch=main&per_page=5&head_sha=' + head
        runs = json.loads(download(url))['workflow_runs']
        run, = [r for r in runs if r['head_sha'] == head and r['event'] == 'push'
                and r['path'] == '.github/workflows/content-checks.yml' and r['head_branch'] == 'main'
                and r['repository']['full_name'] == r['head_repository']['full_name'] == repo]
        number = int(run['id'])
        jobs = json.loads(download(base + f'runs/{number}/jobs'))['jobs']
        job, = [j for j in jobs if j['name'] == 'checks' and j['head_sha'] == head
                and j['run_id'] == number and j['run_attempt'] == run['run_attempt']]
        state = job['conclusion'] or job['status']
        require(state in ('success', 'failure', 'cancelled', 'timed_out', 'in_progress', 'queued', 'skipped'))
        return f'[CI {state}](https://github.com/{repo}/actions/runs/{number})'
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, http.client.HTTPException):
        return 'CI άγνωστο'


def summary(root, result):
    states = {'pending': 'Εκκρεμεί η δημοσίευση', 'unconfirmed': 'Δεν επιβεβαιώθηκε',
              'archived': 'Μόνο στο αρχείο', 'delivered': 'Στο τρέχον φύλλο'}
    lines = [f"### {result['edition']} · {states[result['status']]}",
             '', '| Υποβολή Markdown | Σύνθεση | Σε ελεγμένο πακέτο | Πηγή | Portal |',
             '|---|---|---|---|---|',
             '| ' + ' | '.join('Ναι' if result[k] else '—' for k in
                              ('submitted', 'compiled', 'checked', 'source', 'portal')) + ' |', '',
             'Η παύλα σημαίνει ότι το στάδιο δεν επιβεβαιώθηκε.']
    for key, label in [('source_release', 'Πακέτο πηγής'), ('portal_release', 'Portal')]:
        if key in result:
            lines.append(f"- {label} `{result[key][:12]}`")
    if result['compiled'] and not result['checked']:
        lines.append('- ' + check_run(root) + ' · Ελέγξτε την υποψήφια έκδοση και το στάδιο δημοσίευσης.')
    elif result['status'] == 'unconfirmed':
        site = 'portal' if result['source'] else 'πηγής'
        lines.append(f'- Ελέγξτε την επαλήθευση {site} για την ίδια έκδοση.')
    elif result['status'] == 'archived':
        lines.append('- Η εγγραφή στο αρχείο δεν τεκμηριώνει έγκαιρη παράδοση.')
    return '\n'.join(lines)


def monitor(root, private, edition, *, previous=False):
    """Run only in the private job. A look back must never prevent a new pack."""
    if os.getenv('GITHUB_REPOSITORY') != 'JoDemon9/Claude-Briefing-Private':
        return
    target = previous_slot(edition) if previous else edition
    slot_parts(target)
    try:
        completed = subprocess.run([sys.executable, '-X', 'utf8', str(Path(__file__).resolve()), str(root),
                                    str(private), target], capture_output=True, encoding='utf-8',
                                   timeout=15 if previous else 40)
        ok = completed.returncode == 0
        report = completed.stdout if completed.returncode in (0, 2) else ''
    except (OSError, subprocess.TimeoutExpired):
        ok, report = False, ''
    report = report or f'### {target} · Ο έλεγχος παράδοσης δεν ολοκληρώθηκε.'
    path = os.getenv('GITHUB_STEP_SUMMARY')
    if path:
        try:
            with open(path, 'a', encoding='utf-8') as stream:
                print(report, file=stream)
        except OSError:
            print('::warning::Could not save delivery summary. See the private job log.')
            print(report)
    else:
        print(report)
    if not ok:
        if previous:
            print(f'::warning::Delivery of {target} not confirmed. See the private job summary.')
        else:
            raise SystemExit(f'Delivery of {target} not confirmed. See the private job summary.')


if __name__ == '__main__':
    root, private, edition = sys.argv[1:]
    slot_parts(edition)
    submitted = (Path(private) / 'sources/synthesis' / (edition + '.md')).is_file()
    result = inspect_delivery(root, edition, submitted=submitted, get=live)
    print(summary(root, result))
    sys.exit(0 if result['status'] == 'delivered' else 2)
