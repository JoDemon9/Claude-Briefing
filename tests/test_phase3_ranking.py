"""Phase 3 deterministic tests: explainable ranking, diversity, scarcity and reassessment."""
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location('phase3_' + name, ROOT / 'scripts/v2' / f'{name}.py')
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


ranking, news, audit, handoff, finance, view, packmod = [
    load(n) for n in ('editorial_ranking', 'news_digest', 'audit_news_packs', 'prepare_run', 'financial_insights', 'context_view', 'research_pack')
]
AT = datetime(2026, 12, 18, 4, 30, tzinfo=timezone.utc)


def _item(title, url, section='world', publisher='Paper', rg=None, pub_at=None, topic=None, lane=None,
          feed_excerpt='Detailed summary text for discovery.', syndicated=False, finance_candidate=False, local_topics=None):
    return {
        'title': title,
        'url': url,
        'section': section,
        'publisher': publisher,
        'reporting_group': rg or publisher,
        'published_at': pub_at if pub_at is not None else (AT - timedelta(hours=2)).isoformat(),
        'topic': topic,
        'sports_lane': lane,
        'feed_excerpt': feed_excerpt,
        'syndicated': syndicated,
        'finance_candidate': finance_candidate,
        'local_topics': local_topics or [],
    }


def _rss(entries):
    items_xml = []
    for e in entries:
        author = f'<author>{e["author"]}</author>' if e.get('author') else ''
        desc = f'<description>{e.get("desc", "")}</description>'
        items_xml.append(
            f'<item><title>{e["title"]}</title><link>{e["url"]}</link>'
            f'<pubDate>{e.get("pubDate", "Fri, 18 Dec 2026 02:30:00 GMT")}</pubDate>{author}{desc}</item>'
        )
    return '<?xml version="1.0" encoding="UTF-8"?><rss><channel>' + ''.join(items_xml) + '</channel></rss>'


def _html(body, author=None):
    meta = f'<meta name="author" content="{author}">' if author else ''
    return f'<html><head>{meta}</head><body><article><p>{body}</p></article></body></html>'


class Phase3RankingTests(unittest.TestCase):
    def test_conflict_context_and_retrospectives(self):
        def score(title, section='world'):
            return ranking.score_discovery(_item(title, 'https://example.org/a', section))
        self.assertNotIn('novelty:routine_tech_launch', score('Military launches boat strike')['reasons'])
        self.assertTrue(score('Missiles strike a power plant')['exceptional'])
        self.assertFalse(score('Repatriation to war-torn region')['exceptional'])
        self.assertFalse(score('Πόλεμος δηλώσεων στη Βουλή')['exceptional'])
        self.assertTrue(score('Πόλεμος στην περιοχή')['exceptional'])
        self.assertFalse(score('Chef killed in attack remembered at memorial')['exceptional'])
        self.assertFalse(score('Driver sentenced to prison after deadly crash')['exceptional'])
        self.assertFalse(score('Τρία σκυλιά νεκρά στην πόλη')['exceptional'])
        self.assertTrue(score('Attack kills 12 at memorial')['exceptional'])
        self.assertLess(score('Ιστορικό γεγονός του 1974: ο Πρόεδρος', 'cyprus')['total'],
                        score('Διαβουλεύσεις για Σένγκεν', 'cyprus')['total'])

    def test_sports_order_keeps_news_slots_and_distinct_favourites(self):
        def sport(lane, rating=0):
            return dict(section='sports', sports_lane=lane,
                        ranking={'dimensions': {'sports_confirmation': rating}})
        rows = [sport('other'), dict(section='world'), sport('omonoia'),
                sport('omonoia'), sport('manutd'), sport('realmadrid', -2)]
        ranking.order_sports(rows)
        self.assertEqual([x.get('sports_lane') for x in rows],
                         ['omonoia', None, 'manutd', 'other', 'omonoia', 'realmadrid'])

    def test_policy_gate_requires_phase2_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'requires discovery_policy'):
                news.collect(ROOT, {'stories': []}, None, AT, Path(tmp), discovery_policy='legacy', ranking_policy='phase3-v1')
            with self.assertRaisesRegex(ValueError, 'requires discovery_policy'):
                handoff.prepare(ROOT, '2026-12-18', 'morning', AT.isoformat(), Path(tmp), discovery_policy='legacy', ranking_policy='phase3-v1')
            with self.assertRaisesRegex(ValueError, 'requires discovery_policy'):
                audit.replay({}, discovery_policy='legacy', ranking_policy='phase3-v1')
            with self.assertRaisesRegex(ValueError, 'Unsupported ranking_policy'):
                audit.audit(ROOT, Path(tmp), '2026-12-01', '2026-12-02', discovery_policy='phase2-v1', ranking_policy='unknown-v9')

    def test_ports_vs_minor_traffic_and_grid_risk_vs_restored_service(self):
        port_strike = _item('Απεργία λιμενεργατών: Παγώνουν οι εισαγωγές στη Λεμεσό', 'https://cy.example/port', 'cyprus')
        minor_traffic = _item('Τροχαίο ατύχημα στην Κάθηκα: Έπεσε πάσσαλος της ΑΗΚ', 'https://cy.example/pole', 'cyprus')
        grid_risk = _item('ΔΣΜΚ: Κίνδυνος για αποκοπή φορτίου και διακοπές ρεύματος απόψε', 'https://cy.example/grid', 'cyprus')
        restored = _item('Power restored to Limassol homes after brief fault', 'https://cy.example/restored', 'cyprus')

        s_port = ranking.score_discovery([port_strike], at=AT)
        s_traffic = ranking.score_discovery([minor_traffic], at=AT)
        s_grid = ranking.score_discovery([grid_risk], at=AT)
        s_restored = ranking.score_discovery([restored], at=AT)

        self.assertGreater(s_port['total'], s_traffic['total'] + 10)
        self.assertTrue(s_port['exceptional'])
        self.assertFalse(s_traffic['exceptional'])
        self.assertEqual(s_traffic['dimensions']['scale'], 0)
        self.assertEqual(s_traffic['dimensions']['local_personal'], 0)

        self.assertGreater(s_grid['total'], s_restored['total'] + 10)
        self.assertTrue(s_grid['exceptional'])
        self.assertFalse(s_restored['exceptional'])
        self.assertEqual(s_restored['dimensions']['novelty'], -2)

    def test_material_diplomacy_vs_routine_followup_and_sports_confirmed_vs_gossip(self):
        material_dip = _item('UN extends Syria UNDOF mandate after 4 peacekeepers killed', 'https://w.example/undof', 'world')
        routine_dip = _item('Leaders discuss follow-up talks and reiterate pledge on Syria peacekeepers', 'https://w.example/talks', 'world')
        s_mat = ranking.score_discovery([material_dip], at=AT)
        s_rou = ranking.score_discovery([routine_dip], at=AT)
        self.assertGreater(s_mat['total'], s_rou['total'])
        self.assertTrue(s_mat['exceptional'])
        self.assertFalse(s_rou['exceptional'])
        self.assertGreater(s_mat['dimensions']['novelty'], s_rou['dimensions']['novelty'])

        confirmed = _item('Omonoia officially announces contract extension for captain ahead of derby', 'https://s.example/om1', 'sports', lane='omonoia')
        gossip = _item('Omonoia transfer talk: reportedly interested in striker, rumour grows', 'https://s.example/om2', 'sports', lane='omonoia')
        s_conf = ranking.score_discovery([confirmed], at=AT)
        s_goss = ranking.score_discovery([gossip], at=AT)
        self.assertGreater(s_conf['total'], s_goss['total'])
        self.assertEqual(s_conf['dimensions']['sports_confirmation'], 4)
        self.assertEqual(s_conf['dimensions']['novelty'], 0)
        self.assertEqual(s_conf['total'], s_conf['dimensions']['sports_confirmation'] + s_conf['dimensions']['urgency'])
        self.assertEqual(s_goss['dimensions']['sports_confirmation'], -2)
        self.assertEqual(s_goss['dimensions']['novelty'], 0)
        self.assertEqual(s_goss['total'], s_goss['dimensions']['sports_confirmation'] + s_goss['dimensions']['urgency'])

    def test_counterexamples_local_emergency_and_major_tech_event_merit_protection(self):
        local_quake = _item('Earthquake strikes Cyprus, emergency declared in Limassol', 'https://cy.example/quake', 'cyprus')
        major_tech = _item('Global cloud outage disrupts millions of users and hospitals worldwide', 'https://w.example/outage', 'world', topic='technology')
        routine_ai = _item('Google launches its most powerful cyber AI model as rival labs weigh risks', 'https://w.example/ai', 'world', topic='technology')

        sq = ranking.score_discovery([local_quake], at=AT)
        st = ranking.score_discovery([major_tech], at=AT)
        sr = ranking.score_discovery([routine_ai], at=AT)

        self.assertTrue(sq['exceptional'])
        self.assertTrue(st['exceptional'])
        self.assertFalse(sr['exceptional'])
        self.assertGreater(st['total'], sr['total'] + 6)

        # Real-headline regression guards caught during Dec 18 / Nov 15 replay & audit:
        war_laws = _item("US ‘most likely’ broke war laws hiding troops in Gulf hotels: Report", 'https://w.example/war-laws', 'world')
        dsmk_risk = _item('ΔΣΜΚ: Δεν αποκλείονται νέες διακοπές ρεύματος λόγω βλάβης στα κατεχόμενα εδάφη', 'https://cy.example/dsmk', 'cyprus')
        zeroday = _item('Check Point warns of zero-day flaw exploited for root access', 'https://w.example/0day', 'world')
        wildfire = _item('Cyprus wildfire forces evacuation near Limassol hills', 'https://cy.example/fire', 'cyprus')
        s_wl = ranking.score_discovery([war_laws], at=AT)
        s_dsmk = ranking.score_discovery([dsmk_risk], at=AT)
        s_0day = ranking.score_discovery([zeroday], at=AT)
        s_wf = ranking.score_discovery([wildfire], at=AT)
        self.assertNotEqual(s_wl['topic_key'], 'ports_trade')
        self.assertFalse(s_wl['exceptional'])
        self.assertTrue(s_dsmk['exceptional'])
        self.assertEqual(s_dsmk['dimensions']['scale'], 6)
        self.assertEqual(s_0day['topic_key'], 'cybersecurity')
        self.assertEqual(s_0day['dimensions']['scale'], 4)
        self.assertTrue(s_wf['exceptional'])
        self.assertEqual(s_wf['dimensions']['local_personal'], 5)

    def test_budget_exhaustion_with_ten_emergencies_and_gossip_favourite(self):
        rows = [([_item('Cyprus earthquake emergency in Limassol', 'https://cy.example/eq', 'cyprus')], None)]
        rows += [([_item(f'Cyprus routine note {i} tok{i}a tok{i}b', f'https://cy.example/r{i}', 'cyprus')], None) for i in range(6)]
        rows += [([_item(f'War kills dozens in region {i} wtok{i}a', f'https://w.example/em{i}', 'world')], None) for i in range(10)]
        rows += [([_item('Global cloud outage disrupts millions of users', 'https://w.example/tech', 'world', topic='technology')], None)]
        rows += [([_item(f'Company Q{i} earnings beat revenue guidance', f'https://w.example/fin{i}', 'world', finance_candidate=True)], None) for i in range(1, 4)]
        rows += [
            ([_item('Omonoia officially announces new coach', 'https://s.example/om', 'sports', lane='omonoia')], None),
            ([_item('Manchester United transfer talk rumour eyes striker', 'https://s.example/mu', 'sports', lane='manutd')], None),
            ([_item('Real Madrid wins derby match report', 'https://s.example/rm', 'sports', lane='realmadrid')], None),
            ([_item('Formula 1 qualifying result sets grid', 'https://s.example/f1', 'sports', lane='formula1')], None),
            ([_item('Padel tournament final result announced', 'https://s.example/padel', 'sports', lane='padel')], None),
        ]
        scored = [(g, ranking.score_discovery(g, at=AT)) for g, _ in rows]
        scored.sort(key=lambda p: ranking.sort_key(p[0], p[1], set()), reverse=True)
        plan = ranking.plan_initial_allocation(scored, news_led=True, max_requests=24)
        urls = [p[0][0]['url'] for p in plan['selected_pairs']]
        self.assertLessEqual(len(urls), 24)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertIn('https://cy.example/eq', urls)
        self.assertIn('https://s.example/om', urls)
        # Transfer gossip favourite must be deferred when 24 slots are scarce.
        self.assertNotIn('https://s.example/mu', urls)

    def test_dimension_caps_wire_collapse_ties_and_missing_metadata(self):
        stuffed = _item(
            'Cyprus earthquake war default emergency port strike load-shedding inflation interest rate ECB Euribor tax grants housing budget billions millions today deadline',
            'https://cy.example/stuffed', 'cyprus',
        )
        sc = ranking.score_discovery([stuffed], at=AT)
        self.assertLessEqual(sc['dimensions']['scale'], 6)
        self.assertLessEqual(sc['dimensions']['local_personal'], 5)
        self.assertLessEqual(sc['dimensions']['novelty'], 4)
        self.assertLessEqual(sc['dimensions']['urgency'], 3)
        self.assertLessEqual(sc['dimensions']['distinct_coverage'], 3)
        self.assertEqual(sc['dimensions']['sports_confirmation'], 0)

        # Three publishers carrying the same Reuters wire copy collapse to 1 reporting group.
        wire_group = [
            _item('ECB lowers deposit rate by 25 bps', f'https://p{i}.example/ecb', 'world', publisher=f'Paper{i}', rg='Reuters', syndicated=True)
            for i in range(3)
        ]
        sw = ranking.score_discovery(wire_group, at=AT)
        self.assertEqual(sw['distinct_reporting_groups'], 1)
        self.assertEqual(sw['dimensions']['distinct_coverage'], 0)
        self.assertIn('distinct_coverage:wire_syndication_collapsed', sw['reasons'])

        # Missing metadata never crashes and records missing fields.
        sparse = {'title': 'Brief regional market update', 'url': 'https://x.example/sparse', 'section': 'world', 'published_at': ''}
        ss = ranking.score_discovery([sparse], at=AT)
        self.assertEqual(ss['missing_metadata'], ['published_at', 'publisher', 'reporting_group', 'feed_excerpt'])
        self.assertEqual(ss['dimensions']['urgency'], 0)

        # Deterministic tie-breaking ignores input permutation.
        a = _item('Regional trade meeting concluded', 'https://a.example/1', 'world', pub_at='2026-12-18T02:00:00+00:00')
        b = _item('Regional trade meeting concluded', 'https://b.example/2', 'world', pub_at='2026-12-18T02:00:00+00:00')
        order1 = sorted([([a], ranking.score_discovery([a], at=AT)), ([b], ranking.score_discovery([b], at=AT))],
                        key=lambda p: ranking.sort_key(p[0], p[1], set()), reverse=True)
        order2 = sorted([([b], ranking.score_discovery([b], at=AT)), ([a], ranking.score_discovery([a], at=AT))],
                        key=lambda p: ranking.sort_key(p[0], p[1], set()), reverse=True)
        self.assertEqual([p[0][0]['url'] for p in order1], [p[0][0]['url'] for p in order2])

    def test_topic_and_publisher_diversification_and_post_fetch_reassessment(self):
        # 6 cybersecurity stories from diverse outlets cannot crowd out ports, macro, energy.
        groups = [
            ([_item(f'Ransomware breach hits firm {i}', f'https://w.example/cyber-{i}', 'world', publisher=f'Cyber{i}', topic='security')], None)
            for i in range(6)
        ]
        groups.append(([_item('EU sanctions package approved today', 'https://w.example/eu', 'world', publisher='ReutersOrg')], None))
        groups.append(([_item('Japan inflation rises ahead of BoJ interest rate decision', 'https://w.example/boj', 'world', publisher='CNBC', finance_candidate=True)], None))
        groups.append(([_item('Strait of Hormuz tankers hit mines during transit', 'https://w.example/hormuz', 'world', publisher='CM')], None))
        scored = [(g, ranking.score_discovery(g, at=AT)) for g, _ in groups]
        scored.sort(key=lambda p: ranking.sort_key(p[0], p[1], set()), reverse=True)
        plan = ranking.plan_initial_allocation(scored, news_led=True, max_requests=24)
        selected_topics = [p[1]['topic_key'] for p in plan['selected_pairs']]
        self.assertLessEqual(selected_topics.count('cybersecurity'), 3)
        selected_urls = {p[0][0]['url'] for p in plan['selected_pairs']}
        self.assertIn('https://w.example/hormuz', selected_urls)

        # Post-fetch reassessment boosts quantified, official, qualified bodies and demotes clickbait/false alarm.
        substantive = _item('Cyprus grid operator warns of load-shedding tonight', 'https://cy.example/sub', 'cyprus')
        pre_sub = ranking.score_discovery([substantive], at=AT)
        ev_sub = {
            substantive['url']: {
                **substantive,
                'access': 'article_excerpt',
                'source': {'reporting_group': 'Philenews', 'kind': 'reporting'},
                'excerpt': (
                    'The Transmission Operator announced emergency load-shedding with effect from 18:00 today as reserve margins fell below 45 MW. '
                    'However, engineers noted the deficit remains conditional on peak evening demand and wind output across the grid. ' * 4
                ),
            }
        }
        post_sub = ranking.score_evidence([substantive], ev_sub, pre_sub, AT)
        self.assertGreaterEqual(post_sub['evidence_delta'], 2)

        clickbait = _item('Massive global bank collapse warning shocks markets', 'https://w.example/click', 'world')
        pre_click = ranking.score_discovery([clickbait], at=AT)
        ev_click = {
            clickbait['url']: {
                **clickbait,
                'access': 'article_excerpt',
                'source': {'reporting_group': 'Blog', 'kind': 'reporting'},
                'excerpt': 'Unconfirmed rumour turned out to be a false alarm with no disruption and fully restored trading operations. No impact occurred.',
            }
        }
        post_click = ranking.score_evidence([clickbait], ev_click, pre_click, AT)
        self.assertLessEqual(post_click['evidence_delta'], -2)
        self.assertFalse(post_click['exceptional'])

    def test_collect_budget_corroboration_wire_collapse_and_both_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'templates/v2').mkdir(parents=True)
            feeds = [
                {'publisher': 'PhileA', 'section': 'cyprus', 'url': 'https://cy1.example/rss', 'hosts': ['cy1.example']},
                {'publisher': 'CyMail', 'section': 'cyprus', 'url': 'https://cy2.example/rss', 'hosts': ['cy2.example']},
                {'publisher': 'WorldA', 'section': 'world', 'url': 'https://w1.example/rss', 'hosts': ['w1.example']},
                {'publisher': 'WorldB', 'section': 'world', 'url': 'https://w2.example/rss', 'hosts': ['w2.example']},
                {'publisher': 'WorldC', 'section': 'world', 'url': 'https://w3.example/rss', 'hosts': ['w3.example']},
                {'publisher': 'SportA', 'section': 'sports', 'url': 'https://s1.example/rss', 'hosts': ['s1.example']},
            ]
            (root / 'templates/v2/prefetch-feeds.json').write_text(json.dumps(feeds), encoding='utf-8')

            cy1 = [
                {'title': 'Limassol dockworkers strike freezes Christmas imports today', 'url': 'https://cy1.example/port', 'desc': 'Active port strike.'},
                {'title': 'Minor traffic accident knocks down EAC pole in village', 'url': 'https://cy1.example/pole', 'desc': 'Minor road delay.'},
            ] + [
                {'title': f'Cyprus local policy item {i} alpha{i} beta{i} gamma{i}', 'url': f'https://cy1.example/c{i}', 'desc': 'Local note.'}
                for i in range(8)
            ]
            cy2 = [
                {'title': 'Cyprus grid operator warns of load-shedding power cuts tonight', 'url': 'https://cy2.example/grid', 'desc': 'Reserve shortfall.'},
                {'title': 'Power restored after brief fault in district', 'url': 'https://cy2.example/restored', 'desc': 'Back to normal.'},
                {'title': 'Cyprus housing permits delayed in Limassol municipality', 'url': 'https://cy2.example/housing', 'desc': 'Permit queue.'},
            ]
            # Cluster with 3 outlets reporting same material event: WorldB is secretly Reuters on fetch; WorldC is independent.
            w1 = [
                {'title': 'Micron Q1 earnings surge and revenue guidance jumps 20%', 'url': 'https://w1.example/micron', 'desc': 'Earnings beat.'},
                {'title': 'Global cloud outage disrupts millions of users and hospitals worldwide', 'url': 'https://w1.example/outage', 'desc': 'Major outage.'},
                {'title': 'Google launches new cyber AI model feature for labs', 'url': 'https://w1.example/ai-launch', 'desc': 'Product launch.'},
            ] + [
                {'title': f'World diplomatic dispatch {i} x{i} y{i} z{i}', 'url': f'https://w1.example/w{i}', 'desc': 'World update.'}
                for i in range(10)
            ]
            w2 = [
                {'title': 'Micron Q1 earnings surge and revenue guidance jumps 20%', 'url': 'https://w2.example/micron-reprint', 'desc': 'Update.', 'pubDate': 'Fri, 18 Dec 2026 03:30:00 GMT'},
                {'title': 'Regional cybersecurity breach hits supplier omegaone', 'url': 'https://w2.example/cyber-fail', 'desc': 'Fails fetch.'},
            ]
            w3 = [
                {'title': 'Micron Q1 earnings surge and revenue guidance jumps 20%', 'url': 'https://w3.example/micron-indep', 'desc': 'Independent report.', 'pubDate': 'Fri, 18 Dec 2026 01:30:00 GMT'},
                {'title': 'UN extends Syria UNDOF mandate after 4 peacekeepers killed', 'url': 'https://w3.example/undof', 'desc': 'Mandate renewed.'},
            ]
            s1 = [
                {'title': 'Omonoia transfer talk: rumour links club with striker', 'url': 'https://s1.example/om-gossip', 'desc': 'Gossip.'},
                {'title': 'Omonoia officially confirms contract extension for captain', 'url': 'https://s1.example/om-official', 'desc': 'Official.'},
                {'title': 'Manchester United announces injury update ahead of derby', 'url': 'https://s1.example/mu', 'desc': 'Official.'},
                {'title': 'Real Madrid confirms starting XI for league fixture', 'url': 'https://s1.example/rm', 'desc': 'Official.'},
                {'title': 'Formula 1 qualifying result sets front row grid', 'url': 'https://s1.example/f1', 'desc': 'Result.'},
            ]
            rss_map = {
                'https://cy1.example/rss': _rss(cy1),
                'https://cy2.example/rss': _rss(cy2),
                'https://w1.example/rss': _rss(w1),
                'https://w2.example/rss': _rss(w2),
                'https://w3.example/rss': _rss(w3),
                'https://s1.example/rss': _rss(s1),
            }
            filler = 'Official details announced today with €12 million impact and effective from 2026-12-20. However final terms remain conditional. ' * 4

            class Client:
                def __init__(self):
                    self.requested = []

                def many(self, urls):
                    out = {}
                    for u in urls:
                        self.requested.append(u)
                        if u in rss_map:
                            out[u] = {'status': 'available', 'url': u, 'retrieved_at': AT.isoformat(), 'text': rss_map[u]}
                        elif u.endswith('/cyber-fail'):
                            out[u] = {'status': 'unavailable', 'url': u, 'reason': 'HTTP 403'}
                        elif u.endswith('/micron-reprint'):
                            # Secretly syndicated Reuters wire on fetch -> must collapse post-fetch!
                            out[u] = {'status': 'available', 'url': u, 'retrieved_at': AT.isoformat(), 'text': _html('Micron Q1 earnings surge and revenue guidance jumps 20%. ' + filler, author='Reuters')}
                        elif u.endswith('/micron'):
                            out[u] = {'status': 'available', 'url': u, 'retrieved_at': AT.isoformat(), 'text': _html('Micron Q1 earnings surge and revenue guidance jumps 20%. ' + filler, author='Reuters')}
                        else:
                            out[u] = {'status': 'available', 'url': u, 'retrieved_at': AT.isoformat(), 'text': _html(u.rsplit('/', 1)[-1] + ' report. ' + filler, author='Staff Writer')}
                    return out

            for news_led in (True, False):
                with self.subTest(news_led=news_led):
                    client = Client()
                    pkt = {'stories': [], 'financial_policy': finance.POLICY if news_led else None}
                    res = news.collect(root, pkt, client, AT, root / f'priv-{news_led}', discovery_policy='phase2-v1', ranking_policy='phase3-v1')
                    self.assertLessEqual(res['metrics']['article_requests'], 24)
                    self.assertEqual(res['metrics']['ranking_policy'], 'phase3-v1')
                    urls = {e['url'] for c in res['candidates'] for e in c['evidence']}
                    # Exceptional Cyprus port strike, grid risk, and major tech outage all survive.
                    self.assertIn('https://cy1.example/port', urls)
                    self.assertIn('https://cy2.example/grid', urls)
                    self.assertIn('https://w1.example/outage', urls)
                    # Confirmed Omonoia news beats Omonoia transfer gossip.
                    self.assertIn('https://s1.example/om-official', urls)
                    # No fuzzy story_id merged onto candidates.
                    self.assertTrue(all('story_id' not in c for c in res['candidates']))
                    # Private ranking report & enriched discovery_inventory present.
                    self.assertIn('ranking_report', res)
                    self.assertGreaterEqual(res['ranking_report']['corroborations']['attempted'], 1)
                    if news_led:
                        self.assertGreaterEqual(res['ranking_report']['corroborations']['wire_duplicates_detected'], 1)
                        self.assertGreaterEqual(res['ranking_report']['corroborations']['independent_confirmed'], 1)
                    self.assertTrue(all('pre_fetch_score' in r and 'topic_key' in r for r in res['discovery_inventory']))
                    # Digest projection stays <= 48000 bytes and keeps private ranking_report out.
                    ev_map = {}
                    for idx, c in enumerate(res['candidates'], 1):
                        for j, e in enumerate(c['evidence'], 1):
                            eid = f'e{idx}_{j}'
                            e['id'] = eid
                            ev_map[eid] = e
                    pack = packmod.seal({
                        'version': 1, 'edition_id': '2026-12-18-morning', 'prepared_at': AT.isoformat(),
                        'editorial_profile': 'oracle-v3', 'financial_policy': finance.POLICY,
                        'weather_status': 'unavailable', 'baseline': None, 'baseline_stories': [],
                        'candidates': res['candidates'], 'evidence': ev_map,
                        'discovery_inventory': res['discovery_inventory'], 'ranking_report': res['ranking_report'],
                        'data': {'markets': [], 'panels': [], 'sports': {'briefing_policy': 'intelligence-v1', 'coverage': {}}},
                        'metrics': res['metrics'],
                    })
                    digest = view.synthesis(pack)
                    self.assertLessEqual(len(digest.encode('utf-8')), 48000)
                    self.assertNotIn('ranking_report', digest)

    def test_audit_replay_inventory_simulation_and_incomplete_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / 'runs'
            (runs / '2026-12-18-morning').mkdir(parents=True)
            (runs / '2026-12-17-morning').mkdir(parents=True)
            base_pack = {
                'version': 1,
                'prepared_at': AT.isoformat(),
                'editorial_profile': 'oracle-v3',
                'financial_policy': finance.POLICY,
                'weather_status': 'unavailable',
                'data': {'markets': [], 'panels': [], 'sports': {'briefing_policy': 'intelligence-v1', 'coverage': {}}},
                'candidates': [
                    {
                        'id': 'c1', 'section': 'cyprus', 'title': 'Τροχαίο ατύχημα στην Κάθηκα: Έπεσε πάσσαλος της ΑΗΚ',
                        'evidence': [{
                            'id': 'e1', 'url': 'https://cy.example/pole', 'title': 'Τροχαίο ατύχημα στην Κάθηκα: Έπεσε πάσσαλος της ΑΗΚ',
                            'publisher': 'PaperA', 'section': 'cyprus', 'access': 'article_excerpt',
                            'published_at': AT.isoformat(), 'excerpt': 'Μικροατύχημα χωρίς τραυματισμούς και αποκαταστάθηκε η κυκλοφορία στο σημείο.',
                            'source': {'url': 'https://cy.example/pole', 'publisher': 'PaperA', 'reporting_group': 'PaperA', 'access': 'read', 'used_for_claims': True},
                        }],
                    }
                ],
                'metrics': {'unique_urls': 2, 'article_requests': 1, 'discovery_inventory_truncated': False, 'pipeline': {}},
            }
            p_with_inv = packmod.seal({
                **base_pack,
                'edition_id': '2026-12-18-morning',
                'discovery_inventory': [
                    {'url': 'https://cy.example/pole', 'title': 'Τροχαίο ατύχημα στην Κάθηκα: Έπεσε πάσσαλος της ΑΗΚ', 'section': 'cyprus', 'publisher': 'PaperA', 'decision': 'selected', 'fetched': True},
                    {'url': 'https://cy.example/port', 'title': 'Απεργία λιμενεργατών: Παγώνουν οι εισαγωγές στη Λεμεσό', 'section': 'cyprus', 'publisher': 'PaperB', 'decision': 'rejected_pre_fetch', 'fetched': False},
                    {'url': 'https://cy.example/port-dup', 'title': 'Απεργία λιμενεργατών: Παγώνουν οι εισαγωγές στη Λεμεσό', 'section': 'cyprus', 'publisher': 'PaperC', 'decision': 'rejected_pre_fetch', 'fetched': False},
                ],
                'metrics': {'unique_urls': 3, 'discovery_inventory_total': 3, 'article_requests': 1, 'discovery_inventory_truncated': False, 'pipeline': {}},
            })
            p_trunc_total = packmod.seal({
                **base_pack,
                'edition_id': '2026-12-16-morning',
                'discovery_inventory': [
                    {'url': 'https://cy.example/pole', 'title': 'Τροχαίο ατύχημα στην Κάθηκα', 'section': 'cyprus', 'publisher': 'PaperA', 'decision': 'selected', 'fetched': True},
                ],
                'metrics': {'discovery_inventory_total': 5, 'article_requests': 1, 'discovery_inventory_truncated': False, 'pipeline': {}},
            })
            p_no_inv = packmod.seal({**base_pack, 'edition_id': '2026-12-17-morning', 'discovery_inventory': []})
            (runs / '2026-12-16-morning').mkdir(parents=True)
            (runs / '2026-12-16-morning/research_pack.json').write_text(json.dumps(p_trunc_total), encoding='utf-8')
            (runs / '2026-12-18-morning/research_pack.json').write_text(json.dumps(p_with_inv), encoding='utf-8')
            (runs / '2026-12-17-morning/research_pack.json').write_text(json.dumps(p_no_inv), encoding='utf-8')

            rep1 = audit.audit(ROOT, runs, '2026-12-16', '2026-12-18', discovery_policy='phase2-v1', ranking_policy='phase3-v1')
            rep2 = audit.audit(ROOT, runs, '2026-12-16', '2026-12-18', discovery_policy='phase2-v1', ranking_policy='phase3-v1')
            self.assertEqual(json.dumps(rep1, sort_keys=True), json.dumps(rep2, sort_keys=True))

            by_id = {p['edition_id']: p for p in rep1['packs']}
            sim18 = by_id['2026-12-18-morning']['replayed_ranking']['allocation_replay']
            self.assertTrue(by_id['2026-12-18-morning']['replayed_ranking']['allocation_replay_available'])
            self.assertTrue(sim18['clustering_applied'])
            self.assertEqual(sim18['clusters_count'], 2)
            self.assertIn('unknown_unfetched', sim18['excerpt_note'])
            self.assertFalse(by_id['2026-12-16-morning']['replayed_ranking']['allocation_replay_available'])
            self.assertIn('discovery_inventory_truncated_at_capture_limit', by_id['2026-12-16-morning']['replayed_ranking']['unresolved_discovery_gaps'])
            self.assertFalse(by_id['2026-12-17-morning']['replayed_ranking']['allocation_replay_available'])
            self.assertIn('historical_pack_lacks_discovery_inventory', by_id['2026-12-17-morning']['replayed_ranking']['unresolved_discovery_gaps'])


if __name__ == '__main__':
    unittest.main()
