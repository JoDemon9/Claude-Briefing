"""Synthetic offline tests for Phase 1 baseline replay, incomplete records, and bounded capture."""
import copy
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location('baseline_test_' + name, ROOT / 'scripts/v2' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


audit = load('audit_news_packs')
news = load('news_digest')
packmod = load('research_pack')
prepare_run = load('prepare_run')
view = load('context_view')

AT = '2026-12-18T05:00:00+00:00'
BODY = 'The authority published the new regulatory schedule on Thursday with clear eligibility rules for households and local councils. '


def make_pack(eid='2026-12-18-morning', *, complete=True):
    candidates = []
    for idx, (desk, title) in enumerate((
        ('cyprus', 'Πολεοδομία: νέο σχέδιο χορηγιών στη Λεμεσό'),
        ('world', 'European central bank updates policy guidance'),
        ('sports', 'Omonoia prepares for Sunday derby'),
    ), 1):
        url = f'https://example.com/{desk}/{idx}'
        ev = {
            'id': f'e{idx}',
            'url': url,
            'title': title,
            'section': desk,
            'sports_lane': 'omonoia' if desk == 'sports' else None,
            'published_at': AT if idx != 2 else None,
            'access': 'article_excerpt',
            'excerpt': BODY * 3,
            'source': {'url': url, 'publisher': 'Fixture', 'published_at': AT if idx != 2 else None, 'retrieved_at': AT},
        }
        candidates.append({
            'id': f'c{idx}',
            'section': desk,
            'title': title,
            'sports_lane': 'omonoia' if desk == 'sports' else None,
            'finance_candidate': desk == 'world',
            'market_priority': 5 if desk == 'world' else 0,
            'evidence': [ev],
        })
    base = {
        'version': 1,
        'protocol': 'oracle-synthesis/1',
        'edition_id': eid,
        'prepared_at': AT,
        'baseline': None,
        'baseline_stories': [],
        'candidates': candidates,
        'evidence': {c['evidence'][0]['id']: c['evidence'][0] for c in candidates},
        'data': {
            'markets': [],
            'panels': [],
            'freshness': {},
            'opportunities': [],
            'sports': {'briefing_policy': 'intelligence-v1', 'coverage': {}},
        },
        'weather_status': 'unavailable',
        'metrics': {
            'feed_requests': 3,
            'feed_items': 10,
            'unique_urls': 8,
            'article_requests': 3,
            'financial_articles': 1,
            'clusters': 3,
            'pipeline': {
                'cyprus': {'discovered': 3, 'fetched': 1, 'readable': 1, 'rejected': [{'url': 'https://example.com/cyprus/99', 'reason': 'collection_budget'}]},
                'world': {'discovered': 3, 'fetched': 1, 'readable': 1, 'rejected': [{'url': 'https://example.com/world/99', 'reason': 'collection_budget'}]},
                'sports': {'discovered': 2, 'fetched': 1, 'readable': 1, 'rejected': [{'url': 'https://example.com/sports/99', 'reason': 'collection_budget'}]},
            },
        },
        'failures': [],
    }
    if not complete:
        base.pop('data')
        base['metrics'].pop('pipeline')
        return base
    return packmod.seal(base)


class BaselineReplayTests(unittest.TestCase):
    def test_repeated_offline_runs_produce_identical_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            runs = tmp_path / 'runs'
            (runs / '2026-12-18-morning').mkdir(parents=True)
            sealed = make_pack()
            (runs / '2026-12-18-morning/research_pack.json').write_text(json.dumps(sealed), encoding='utf-8')
            # Saved digest.md that only exposes c1 and c3 (simulating a historical byte-cap drop of c2).
            (runs / '2026-12-18-morning/digest.md').write_text(
                '{"id":"c1","section":"cyprus","title":"Limassol"}\n'
                '{"id":"c3","section":"sports","title":"Omonoia"}\n',
                encoding='utf-8',
                newline='\n',
            )
            synth_dir = tmp_path / 'synthesis'
            synth_dir.mkdir()
            (synth_dir / '2026-12-18-morning.md').write_text(
                f"@Edition v=1 id=2026-12-18-morning published=auto completed=auto baseline=none\n"
                f"@Pack sha256={sealed['sha256']}\n@Review version=2 completed=auto\n@Tools searches=1 reads=0\n"
                "@Executive axis=cyprus_institutions stories=cyprus-grants | Τοπικές εξελίξεις.\n"
                "## cyprus\n### cyprus-grants | story=cyprus-grants identity=cyprus-grants status=NEW lead=true\n"
                "@Headline Σχέδιο χορηγιών\n@Fact Νέο σχέδιο στη Λεμεσό. [e1]\n@Evidence e1\n@Tags cyprus\n"
                "## sports\n@SportBrief interest=omonoia evidence=e3 changed=\"Προετοιμασία\" meaning=\"Ντέρμπι\" watch=\"Ενδεκάδα\"\n",
                encoding='utf-8',
            )
            mc_path = tmp_path / 'must_cover.json'
            mc_path.write_text(json.dumps([
                {'id': 'mc1', 'edition_id': '2026-12-18-morning', 'desk': 'cyprus', 'label': 'Limassol grants', 'urls': ['https://example.com/cyprus/1']},
                {'id': 'mc2', 'edition_id': '2026-12-18-morning', 'desk': 'cyprus', 'label': 'Missing without inventory', 'urls': ['https://example.com/cyprus/absent']},
                {'id': 'mc3', 'edition_id': '2026-12-18-morning', 'desk': 'world', 'label': 'Saved digest drop', 'urls': ['https://example.com/world/2']},
            ]), encoding='utf-8')

            first = audit.audit(ROOT, runs, '2026-12-18', '2026-12-18', synthesis_dir=synth_dir, must_cover=mc_path)
            second = audit.audit(ROOT, runs, '2026-12-18', '2026-12-18', synthesis_dir=synth_dir, must_cover=mc_path)
            self.assertEqual(
                json.dumps(first, ensure_ascii=False, sort_keys=True),
                json.dumps(second, ensure_ascii=False, sort_keys=True),
            )
            self.assertEqual(audit.format_markdown(first), audit.format_markdown(second))
            pack_report = first['packs'][0]
            self.assertEqual(pack_report['pack_integrity'], 'verified')
            self.assertEqual(pack_report['discovery']['unique_urls'], 8)
            self.assertEqual(pack_report['freshness']['pack_readable_evidence']['unknown_published_at_count'], 1)
            self.assertEqual(pack_report['visibility_source'], 'saved_digest')
            self.assertEqual(pack_report['saved_digest_bytes'], len((runs / '2026-12-18-morning/digest.md').read_bytes()))
            self.assertEqual(pack_report['dropped_by_byte_cap_ids'], ['c2'])
            self.assertEqual(pack_report['replayed_dropped_by_byte_cap_ids'], [])
            self.assertEqual(pack_report['synthesis']['sport_briefs_lanes'], ['omonoia'])
            self.assertEqual(pack_report['synthesis']['tool_usage'], {'searches': 1, 'reads': 0})
            self.assertEqual([m['stage_reached'] for m in pack_report['must_cover']], ['visible_in_digest', 'unknown', 'readable_in_pack'])

            # If replay() merges two pack candidates, saved_digest still evaluates against original pack candidates.
            merged_pack = copy.deepcopy(sealed)
            dup = copy.deepcopy(merged_pack['candidates'][0])
            dup['id'] = 'c99'
            dup['evidence'][0]['id'] = 'e99'
            dup['evidence'][0]['url'] = 'https://other.example.com/cyprus/99'
            dup['evidence'][0]['source']['url'] = 'https://other.example.com/cyprus/99'
            merged_pack['candidates'].append(dup)
            merged_pack['evidence']['e99'] = dup['evidence'][0]
            merged_pack = packmod.seal(merged_pack)
            (runs / '2026-12-18-morning/research_pack.json').write_text(json.dumps(merged_pack), encoding='utf-8')
            merged_rep = audit.audit(ROOT, runs, '2026-12-18', '2026-12-18')['packs'][0]
            self.assertIn('c99', merged_rep['dropped_by_byte_cap_ids'])
            self.assertNotIn('c99', merged_rep['replayed_dropped_by_byte_cap_ids'])

    def test_incomplete_and_malformed_records_do_not_crash_or_invent_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            runs = tmp_path / 'runs'
            (runs / '2026-10-25-morning').mkdir(parents=True)
            incomplete = make_pack('2026-10-25-morning', complete=False)
            incomplete['metrics'] = None
            incomplete['candidates'].append({'id': 'broken', 'evidence': [{'id': 'e_bad'}]})
            (runs / '2026-10-25-morning/research_pack.json').write_text(json.dumps(incomplete), encoding='utf-8')

            report = audit.audit(
                ROOT,
                runs,
                '2026-10-25',
                '2026-10-25',
                synthesis_dir=tmp_path / 'missing_synth',
                portal_root=tmp_path / 'missing_portal',
            )
            row = report['packs'][0]
            self.assertEqual(row['pack_integrity'], 'unsealed_or_incomplete')
            self.assertEqual(row['digest_error'], 'incomplete_pack_header')
            self.assertIsNone(row['digest_bytes'])
            self.assertEqual(row['visibility_source'], 'unavailable')
            self.assertIsNone(row['visible_candidates_by_desk'])
            self.assertIsNone(row['dropped_by_byte_cap_ids'])
            self.assertFalse(row['synthesis']['present'])
            self.assertFalse(row['published_present'])
            self.assertTrue(row['portal']['checked'])
            self.assertFalse(row['portal']['present'])
            self.assertIsNone(row['discovery']['discovered_by_desk']['cyprus'])
            self.assertGreaterEqual(row['freshness']['pack_readable_evidence']['unknown_published_at_count'], 1)

    def test_bounded_discovery_inventory_captures_drops_without_digest_leak(self):
        rss_xml = (
            '<?xml version="1.0" encoding="UTF-8"?><rss><channel>'
            '<item><title>Major Cyprus port strike freezes imports</title>'
            '<link>https://www.philenews.com/oikonomia/kypros/article/100/port-strike</link>'
            '<pubDate>Fri, 18 Dec 2026 04:00:00 +0000</pubDate></item>'
            '<item><title>Traffic accident in Limassol hits electricity pole</title>'
            '<link>https://www.philenews.com/kipros/koinonia/article/101/pole</link>'
            '<pubDate>Fri, 18 Dec 2026 04:10:00 +0000</pubDate></item>'
            '</channel></rss>'
        )
        article_html = '<article><p>' + (BODY * 3) + '</p></article>'
        feeds = [{'publisher': 'Philenews', 'section': 'cyprus', 'url': 'https://www.philenews.com/feed/', 'hosts': ['www.philenews.com']}]

        class Client:
            def many(self, urls):
                out = {}
                for u in urls:
                    if u.endswith('/feed/'):
                        out[u] = {'status': 'available', 'url': u, 'retrieved_at': AT, 'text': rss_xml}
                    else:
                        out[u] = {'status': 'available', 'url': u, 'retrieved_at': AT, 'text': article_html}
                return out

        packet = {'edition_id': '2026-12-18-morning', 'as_of': AT, 'stories': [], 'financial_policy': 'news-insights-v1', 'market_alerts': []}
        orig_read_text = Path.read_text
        with tempfile.TemporaryDirectory() as priv:
            with mock.patch.object(Path, 'read_text', autospec=True, side_effect=lambda self, *a, **kw: json.dumps(feeds) if self.name == 'prefetch-feeds.json' else orig_read_text(self, *a, **kw)):
                res = news.collect(ROOT, packet, Client(), datetime.fromisoformat(AT), Path(priv))
        inv = res['discovery_inventory']
        self.assertEqual(len(inv), 2)
        self.assertTrue(all('title' in row and 'decision' in row for row in inv))
        self.assertEqual({row['url'] for row in inv}, {
            'https://www.philenews.com/oikonomia/kypros/article/100/port-strike',
            'https://www.philenews.com/kipros/koinonia/article/101/pole',
        })
        evidence = {}
        for idx, c in enumerate(res['candidates'], 1):
            for ev in c['evidence']:
                ev['id'] = f'e{len(evidence) + 1}'
                evidence[ev['id']] = ev
        # Verify 500-item bound, truncation flags, and no leak of private dropped items into digest.
        sentinel_url = 'https://www.philenews.com/oikonomia/kypros/article/999/private-dropped-sentinel'
        sentinel_title = 'PRIVATE_SENTINEL_DROPPED_DISCOVERY_TITLE'
        unique_many = {
            f'https://example.com/item/{i}': {
                'url': f'https://example.com/item/{i}',
                'title': f'Synthetic headline number {i}',
                'publisher': 'Paper',
                'section': 'world',
                'published_at': AT,
            }
            for i in range(520)
        }
        truncated = news._discovery_inventory(unique_many, [], set(), {}, [], [])
        self.assertEqual(len(truncated), 500)

        sealed = packmod.seal({
            'version': 1, 'edition_id': '2026-12-18-morning', 'prepared_at': AT,
            'baseline': None, 'baseline_stories': [], 'candidates': res['candidates'],
            'evidence': evidence,
            'discovery_inventory': inv + [{'url': sentinel_url, 'title': sentinel_title, 'section': 'cyprus', 'decision': 'rejected_pre_fetch', 'reason': 'collection_budget'}],
            'data': {'markets': [], 'panels': [], 'sports': {'briefing_policy': 'intelligence-v1', 'coverage': {}}},
            'weather_status': 'unavailable',
            'metrics': {**res['metrics'], 'unique_urls': 520, 'discovery_inventory_total': 520, 'discovery_inventory_truncated': True},
            'failures': [],
        })
        digest = view.synthesis(sealed)
        self.assertLessEqual(len(digest.encode('utf-8')), 48000)
        self.assertNotIn('discovery_inventory', digest)
        self.assertNotIn(sentinel_url, digest)
        self.assertNotIn(sentinel_title, digest)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            runs = tmp_path / 'runs'
            (runs / '2026-12-18-morning').mkdir(parents=True)
            (runs / '2026-12-18-morning/research_pack.json').write_text(json.dumps(sealed), encoding='utf-8')
            mc_path = tmp_path / 'mc.json'
            mc_path.write_text(json.dumps([
                {'id': 'mc_abs', 'edition_id': '2026-12-18-morning', 'desk': 'world', 'label': 'Truncated unknown', 'urls': ['https://example.com/absent']},
            ]), encoding='utf-8')
            rep = audit.audit(ROOT, runs, '2026-12-18', '2026-12-18', must_cover=mc_path)['packs'][0]
            self.assertTrue(rep['discovery']['discovery_inventory_truncated'])
            self.assertFalse(rep['discovery']['discovery_metadata_complete'])
            self.assertEqual(rep['discovery']['discovery_inventory_total'], 520)
            self.assertEqual(rep['must_cover'][0]['stage_reached'], 'unknown')


if __name__ == '__main__':
    unittest.main()
