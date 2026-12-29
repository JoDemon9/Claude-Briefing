"""Reconcile one compiled slot with two independent, synthetic Pages releases."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EDITION = '2030-01-01-evening'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/'scripts/v2'/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = load('release')
delivery = load('delivery')


def encode(value):
    return json.dumps(value, sort_keys=True).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fixture(root, *, later=False, include=True):
    """Return two served file maps. A pending candidate can postdate both releases."""
    def write(path, raw):
        target = root/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)

    def compile_edition(date, slot):
        key = date+'-'+slot
        published = date + ('T05:30:00+00:00' if slot == 'morning' else 'T17:30:00+00:00')
        row = dict(id=key, date=date, type=slot, status='published', published_at=published,
                   title=key, url=f'{slot}/{date}.html')
        article = f'articles/{key}/story.json'
        write('content/'+article, encode(dict(id='story', edition_id=key, title=key)))
        write(f'content/editions/{key}.json', encode(dict(row, articles=[article])))
        return row

    source, records, days = {}, [], []
    for date in (['2030-01-01', '2030-01-02'] if later else ['2030-01-01']):
        slots = ['morning', 'evening'] if include and date == '2030-01-01' else ['morning']
        editions = []
        for slot in slots:
            row = compile_edition(date, slot)
            records.insert(0, row)
            editions.append({k: row[k] for k in ('id', 'type', 'url', 'published_at')})
            source[row['url']] = f"<html>{row['id']}</html>".encode()
            source[f"articles/{row['id']}/story.html"] = f"<html>Story {row['id']}</html>".encode()
        day = dict(date=date, url=f'daily/{date}.html', missing_slots=[] if 'evening' in slots else ['evening'],
                   created_at=editions[0]['published_at'], updated_at=editions[-1]['published_at'])
        days.insert(0, day)
        source[f'data/days/{date}.json'] = encode(dict(day, schema_version=1, status='published', editions=editions))
        source[day['url']] = ('<html>'+','.join(e['id'] for e in editions)+'</html>').encode()
    source['index.html'] = ('<html>Archive '+records[0]['id']+'</html>').encode()
    source['data/editions.json'] = encode(records)
    source['data/days.json'] = encode(days)
    source['assets/latest-briefing.js'] = b'// reader'
    source['latest.html'] = b'<!-- latest -->'+source[records[0]['url']]
    source['today.html'] = f'<meta name="oracle-day-id" content="{days[0]["date"]}">'.encode()+source[days[0]['url']]
    source['data/latest.json'] = encode(dict(schema_version=1, status='published', edition_id=records[0]['id'],
                                             published_at=records[0]['published_at'], html_sha256=digest(source['latest.html'])))
    source['data/day-latest.json'] = encode(dict(schema_version=1, status='published', day_id=days[0]['date'],
                                                 updated_at=days[0]['updated_at'], html_sha256=digest(source['today.html']),
                                                 version=digest(source['today.html']), asset_sha256={}))
    for name, raw in source.items():
        write('docs/'+name, raw)
    release.record(root)
    source['data/release.json'] = (root/'docs/data/release.json').read_bytes()
    portal = {name: source[name] for name in ('assets/latest-briefing.js', 'data/latest.json', 'data/day-latest.json',
                                              'data/editions.json', 'data/days.json')}
    portal['index.html'] = b'<!-- portal -->'+source['today.html']
    portal['data/day-snapshot.html'] = source['today.html']
    portal['data/latest-snapshot.html'] = source['latest.html']
    files = {name: digest(raw) for name, raw in portal.items()}
    portal['data/release.json'] = encode(dict(schema_version=1, day_id=days[0]['date'], files=files,
                                             release_id=digest(encode(files))))
    if not include:
        compile_edition('2030-01-01', 'evening')
    return {'source': source, 'portal': portal}


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def inspect(self, sites, edition=EDITION, submitted=True):
        def get(site, relative):
            try:
                return sites[site][relative]
            except KeyError:
                raise OSError('Unavailable served file') from None
        return delivery.inspect_delivery(self.root, edition, submitted=submitted, get=get)

    def test_delivery_matches_both_snapshots_with_distinct_release_ids(self):
        sites = fixture(self.root)
        for slot in ('morning', 'evening'):
            with self.subTest(slot=slot):
                result = self.inspect(sites, '2030-01-01-'+slot)
                self.assertEqual(result['status'], 'delivered')
                self.assertEqual(result['latest'], EDITION)
                self.assertNotEqual(result['source_release'], result['portal_release'])
                for key in ('submitted', 'compiled', 'checked', 'source', 'portal'):
                    self.assertIs(result[key], True, key)

    def test_no_submission_is_not_inferred_from_a_published_backup(self):
        result = self.inspect(fixture(self.root), submitted=False)
        self.assertEqual(result['status'], 'delivered')
        self.assertIs(result['submitted'], False)

    def test_compiled_evening_absent_from_morning_release(self):
        result = self.inspect(fixture(self.root, include=False))
        self.assertEqual(result['status'], 'pending')
        self.assertTrue(result['compiled'])
        for key in ('checked', 'source', 'portal'):
            self.assertIs(result[key], False, key)

    def test_submission_alone_is_not_compilation(self):
        result = self.inspect({})
        self.assertEqual(result['status'], 'pending')
        self.assertTrue(result['submitted'])
        for key in ('compiled', 'checked', 'source', 'portal'):
            self.assertIs(result[key], False, key)

    def test_same_id_with_a_new_article_is_not_the_served_revision(self):
        sites = fixture(self.root)
        (self.root/f'content/articles/{EDITION}/story.json').write_bytes(encode(dict(id='story', title='Correction')))
        result = self.inspect(sites)
        self.assertEqual(result['status'], 'pending')
        self.assertFalse(result['checked'])
        self.assertFalse(result['source'])
        self.assertFalse(result['portal'])

    def test_portal_missing_or_stale_preserves_verified_source_only(self):
        sites = fixture(self.root)
        for name in ('data/release.json', 'data/day-snapshot.html', 'index.html'):
            with self.subTest(name=name):
                portal = sites['portal'].copy()
                if name == 'data/release.json':
                    del portal[name]
                else:
                    portal[name] = b'old newspaper'
                result = self.inspect(dict(sites, portal=portal))
                self.assertEqual(result['status'], 'unconfirmed')
                self.assertTrue(result['source'])
                self.assertFalse(result['portal'])

    def test_stale_dated_reader_blocks_delivery(self):
        sites = fixture(self.root)
        sites['source']['evening/2030-01-01.html'] = b'older edition'
        result = self.inspect(sites)
        self.assertEqual(result['status'], 'unconfirmed')
        self.assertTrue(result['checked'])
        self.assertFalse(result['source'])
        self.assertFalse(result['portal'])

    def test_valid_morning_portal_does_not_confirm_same_day_evening(self):
        sites = fixture(self.root)
        sites['portal'] = fixture(self.root/'morning', include=False)['portal']
        result = self.inspect(sites)
        self.assertEqual(result['status'], 'unconfirmed')
        self.assertTrue(result['source'])
        self.assertFalse(result['portal'])

    def test_consistent_file_hashes_cannot_override_contradictory_slot_data(self):
        sites = fixture(self.root, later=True)
        source = sites['source']
        for name, index, change in (
                ('data/days.json', 1, dict(missing_slots=['evening'])),
                ('data/latest.json', None, dict(published_at='2030-01-01T17:30:00+00:00'))):
            with self.subTest(name=name):
                path = self.root/'docs'/name
                original = source[name]
                data = json.loads(original)
                (data if index is None else data[index]).update(change)
                source[name] = encode(data)
                path.write_bytes(source[name])
                release.record(self.root)
                source['data/release.json'] = (self.root/'docs/data/release.json').read_bytes()
                result = self.inspect(sites)
                self.assertEqual(result['status'], 'unconfirmed')
                self.assertFalse(result['source'])
                self.assertFalse(result['portal'])
                path.write_bytes(original)
                source[name] = original

    def test_next_day_archive_does_not_prove_delivery_on_the_day(self):
        result = self.inspect(fixture(self.root, later=True))
        self.assertEqual(result['status'], 'archived')
        self.assertTrue(result['source'])
        self.assertTrue(result['portal'])

    def test_midday_is_never_a_recovery_target(self):
        with self.assertRaises(ValueError):
            self.inspect({}, '2030-01-01-midday')
