"""Phase 2 fixture tests: financial classification, ECB rate separation, syndication, Cyprus topics, sports & fallbacks."""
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
    spec = importlib.util.spec_from_file_location('phase2_' + name, ROOT / 'scripts/v2' / f'{name}.py')
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


finance, markets, news, prefetch, sports_news, handoff, audit = [
    load(n) for n in ('financial_insights', 'market_briefing', 'news_digest', 'prefetch', 'sports_news', 'prepare_run', 'audit_news_packs')
]
AT = datetime(2026, 12, 18, 4, 30, tzinfo=timezone.utc)


def _article_html(text, author=None):
    meta = f'<meta name="author" content="{author}">' if author else ''
    return f'<html><head>{meta}</head><body><article><p>{text}</p></article></body></html>'


class Phase2DiscoveryTests(unittest.TestCase):
    def test_derby_has_two_distinct_clubs(self):
        for title, expected in [('Ομόνοια 29Μ – Ομόνοια', True),
                                ('Oμόνοια: αποστολή για Ομόνοια 29Μ', True),
                                ('Ομόνοια Αραδίππου – Ομόνοια 29Μ', False)]:
            self.assertEqual(news.sports_lane(title, policy='phase2-v1') == 'omonoia', expected)
            self.assertEqual(sports_news._relevant_headline('omonoia', title, 'phase2-v1'), expected)

    def test_financial_events_require_a_catalyst(self):
        for title, expected in [('ΥΠΔΙ ΗΠΑ: έρευνα για την Nvidia', True),
                                ('Bitcoin drops 12%', True), ('Bitcoin tips', False),
                                ('Nvidia: έρευνα για νέα προϊόντα', False)]:
            self.assertEqual(finance.candidate(title, None, markets, policy='phase2-v1'), expected)

    def test_routine_ai_launch_separated_from_material_earnings_and_macro(self):
        # Legacy preserves existing behavior; phase2-v1 separates issuer mentions from catalysts.
        ai_launch = 'Google launches its most powerful cyber AI model as rival labs weigh hacking risks'
        ai_pact = "Microsoft and Amazon join Trump's AI pact as tech boss warns of mounting cyber-attacks"
        apple_tips = 'Apple shares tips for better photos on your phone'
        apple_fall_tips = 'Apple shares fall prevention tips for seniors'
        apple_stock = 'Apple shares jump 5% after strong quarterly earnings'
        apple_fall = 'Apple shares fall 12%'
        apple_down = 'Apple shares down 10%'
        earnings = 'Micron (MU) reports Q1 earnings surge and raises revenue guidance'
        macro = 'Japan November inflation cools ahead of BoJ rate decision'
        ftc_fine = 'FTC seeks $1 billion Google settlement over privacy'
        crypto_hack = 'Binance investigates stolen crypto wallets'
        crypto_ui = 'Binance launches new wallet dark theme'

        self.assertTrue(finance.candidate(ai_launch, 'technology', markets, policy='legacy'))
        self.assertFalse(finance.candidate(ai_launch, 'technology', markets, policy='phase2-v1'))
        self.assertFalse(finance.candidate(ai_pact, 'technology', markets, policy='phase2-v1'))
        self.assertFalse(finance.candidate(apple_tips, 'technology', markets, policy='phase2-v1'))
        self.assertFalse(finance.candidate(apple_fall_tips, 'technology', markets, policy='phase2-v1'))
        self.assertFalse(finance.candidate(crypto_ui, None, markets, policy='phase2-v1'))

        for title in (apple_stock, apple_fall, apple_down, earnings, macro, ftc_fine, crypto_hack):
            with self.subTest(title=title):
                self.assertTrue(finance.candidate(title, None, markets, policy='phase2-v1'))

        alerts = [{'instrument': 'GOOGL'}, {'instrument': 'MU'}]
        self.assertLess(markets.discovery_score(ai_launch, 'technology', alerts, policy='phase2-v1'), 6)
        self.assertGreaterEqual(markets.discovery_score(earnings, 'technology', alerts, policy='phase2-v1'), 6)
        self.assertGreaterEqual(markets.discovery_score(crypto_hack, None, alerts, policy='phase2-v1'), 6)

    def test_ecb_announcement_keeps_announcement_effective_and_observation_dates_distinct(self):
        inventory = json.loads((ROOT / 'templates/v2/market-instruments.json').read_text(encoding='utf-8'))
        ecb_rss = (
            '<?xml version="1.0" encoding="UTF-8"?><rss><channel>'
            '<item>'
            '<title>Monetary policy decisions: Governing Council cuts key ECB interest rates</title>'
            '<link>https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261217.en.html</link>'
            '<pubDate>Thu, 17 Dec 2026 13:15:00 GMT</pubDate>'
            '<description>The Governing Council lowered the deposit facility rate to 2.25%, '
            'the main refinancing operations rate to 2.40%, and the marginal lending facility rate to 2.65%, '
            'with effect from 23 December 2026.</description>'
            '</item>'
            '<item>'
            '<title>Future fake press release</title>'
            '<link>https://www.ecb.europa.eu/press/pr/date/2026/html/future.en.html</link>'
            '<pubDate>Sat, 19 Dec 2026 13:15:00 GMT</pubDate>'
            '<description>Deposit facility 1.00% effective from 2026-12-20.</description>'
            '</item>'
            '</channel></rss>'
        )
        today_csv = 'TIME_PERIOD,OBS_VALUE\n2026-12-18,2.5\n'
        future_multi_csv = 'TIME_PERIOD,OBS_VALUE\n2026-12-18,2.5\n2026-12-23,2.25\n'

        class Client:
            def get(self, url):
                if 'lastNObservations=5' in url:
                    return dict(status='available', url=url, retrieved_at=AT.isoformat(), text=future_multi_csv)
                return dict(status='unavailable', url=url, reason='offline')

            def many(self, urls):
                out = {}
                for u in urls:
                    if u == prefetch.ECB_RSS:
                        out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=ecb_rss)
                    elif 'KR.DFR.LEV' in u:
                        out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=today_csv)
                    elif 'KR.MRR_FR.LEV' in u:
                        # Primary ECB endpoint fails; fallback lastNObservations=5 with future row must pick 2026-12-18.
                        out[u] = dict(status='unavailable', url=u, reason='TimeoutError')
                    else:
                        out[u] = dict(status='unavailable', url=u, reason='offline')
                return out

        collected = prefetch.collect(ROOT, Client(), AT, discovery_policy='phase2-v1')
        by_inst = {q['instrument']: q for q in collected['markets']}
        self.assertEqual(by_inst['ecb-deposit']['value'], 2.5)
        self.assertEqual(by_inst['ecb-deposit']['quoted_at'], '2026-12-18')
        self.assertEqual(by_inst['ecb-mro']['value'], 2.5)
        self.assertEqual(by_inst['ecb-mro']['quoted_at'], '2026-12-18')

        anns = collected['ecb_announcements']
        self.assertEqual(len(anns), 1)
        self.assertEqual(anns[0]['announcement_date'], '2026-12-17')
        self.assertEqual(anns[0]['effective_date'], '2026-12-23')
        self.assertEqual(anns[0]['status'], 'pending_effective')
        self.assertEqual(anns[0]['announced_rates']['ecb-deposit'], 2.25)
        self.assertEqual(anns[0]['announced_rates']['ecb-mro'], 2.40)
        self.assertEqual(anns[0]['announced_rates']['ecb-mlf'], 2.65)
        # Parallel list phrasing must map 2.00%, 2.15%, 2.40% in order rather than repeating 2.00%.
        parallel_rates = prefetch._extract_announced_rates(
            'The interest rates on the deposit facility, the main refinancing operations and the marginal lending facility '
            'will be decreased to 2.00%, 2.15% and 2.40% respectively, with effect from 23 December 2026.'
        )
        self.assertEqual(parallel_rates, {'ecb-deposit': 2.0, 'ecb-mro': 2.15, 'ecb-mlf': 2.4})
        # Sentence ending in a year (e.g. "2026.") must split before subsequent inflation numbers.
        year_split_rates = prefetch._extract_announced_rates(
            'The Governing Council kept the deposit facility unchanged in December 2026. Inflation reached 3.1%.'
        )
        self.assertEqual(year_split_rates, {})
        # Future effective announcement never alters today's observed rate.
        self.assertNotEqual(by_inst['ecb-deposit']['quoted_at'], anns[0]['effective_date'])
        self.assertNotEqual(by_inst['ecb-deposit']['value'], 2.25)

        # Single future-dated CSV row still fails closed as future_observation.
        ecb_item = next(q for q in inventory if q['instrument'] == 'ecb-deposit')
        issues = {}
        future_row = dict(status='available', url=prefetch.endpoint('ecb-deposit'),
                          retrieved_at=AT.isoformat(), text='TIME_PERIOD,OBS_VALUE\n2026-12-23,2.25\n')
        self.assertEqual(prefetch.parse_quote(ecb_item, future_row, AT, issues)['status'], 'unavailable')
        self.assertEqual(issues['ecb-deposit'], 'future_observation')

        # When announcement feed is unavailable, valid observation is still preserved.
        class NoRssClient(Client):
            def many(self, urls):
                res = super().many(urls)
                if prefetch.ECB_RSS in res:
                    res[prefetch.ECB_RSS] = dict(status='unavailable', url=prefetch.ECB_RSS, reason='HTTP 503')
                return res
        no_rss = prefetch.collect(ROOT, NoRssClient(), AT, discovery_policy='phase2-v1')
        self.assertEqual(no_rss['ecb_announcements'], [])
        self.assertEqual(next(q for q in no_rss['markets'] if q['instrument'] == 'ecb-deposit')['value'], 2.5)

    def test_cyprus_local_topics_reject_table_and_pole_crash_and_catch_port_strike(self):
        negatives = [
            'Φυτοφάρμακα στο τραπέζι μας: Καμπανάκι για τα υπολείμματα στην Κύπρο',
            'Μακαρίου: Νέα κίνητρα στο τραπέζι του Δήμου Λευκωσίας',
            'Ξετυλίγουν το κουβάρι εκμετάλλευσης 70χρονης: Ελέγχονται τραπεζικοί λογαριασμοί',
            'Τροχαίο ατύχημα στον Κάθηκα: Αποκόπηκε πάσσαλος της ΑΗΚ - Κλειστός ο δρόμος',
            'Teachers strike over school curriculum changes',
            'Απεργία εκπαιδευτικών για το ωρολόγιο πρόγραμμα',
            'Απεργία πείνας για το κλίμα',
        ]
        for title in negatives:
            with self.subTest(negative=title):
                self.assertEqual(news.local_topics(title, policy='phase2-v1'), [])

        self.assertIn('Λιμάνια, εμπόριο και μεταφορές',
                      news.local_topics('Σε εξέλιξη απεργία λιμενεργατών: παγώνουν οι εισαγωγές στην Κύπρο', policy='phase2-v1'))
        self.assertIn('Ενέργεια και κόστος ζωής',
                      news.local_topics('ΔΣΜΚ: Δεν αποκλείονται νέες διακοπές ρεύματος', policy='phase2-v1'))
        self.assertIn('Δάνεια και επιτόκια',
                      news.local_topics('Κεντρική Τράπεζα: Νέοι κανόνες για στεγαστικά δάνεια και επιτόκια', policy='phase2-v1'))
        self.assertIn('Δάνεια και επιτόκια',
                      news.local_topics('CySEC seeks consultants for five-year strategy', policy='phase2-v1'))

    def test_original_reporting_beats_syndication_and_prevents_double_wire_confirmation(self):
        # 1) Pre-fetch sorting prefers original reporting over wire-syndicated copy in the same cluster.
        rss_orig = (
            '<rss><channel><item>'
            '<title>Central bank keeps deposit rate unchanged amid trade tensions</title>'
            '<link>https://orig.example/ecb-rate-hold</link>'
            '<pubDate>Fri, 18 Dec 2026 03:30:00 GMT</pubDate>'
            '<author>Staff Economics Desk</author>'
            '<description>Original reporting referencing an earlier Reuters survey on inflation expectations.</description>'
            '</item></channel></rss>'
        )
        rss_wire = (
            '<rss><channel><item>'
            '<title>Central bank keeps deposit rate unchanged amid trade tensions</title>'
            '<link>https://wire.example/ecb-rate-hold</link>'
            '<pubDate>Fri, 18 Dec 2026 04:00:00 GMT</pubDate>'
            '<author>Reuters</author>'
            '<description>FRANKFURT (Reuters) - The central bank kept rates steady.</description>'
            '</item></channel></rss>'
        )
        body = ('Central bank officials kept interest rates unchanged while assessing inflation and growth risks. ' * 4)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'pub'
            priv = Path(td) / 'priv'
            (root / 'templates/v2').mkdir(parents=True)
            (root / 'content/editions').mkdir(parents=True)
            for name in ('research-policy.json', 'source-photo-policy.json', 'market-instruments.json'):
                (root / 'templates/v2' / name).write_text((ROOT / 'templates/v2' / name).read_text(encoding='utf-8'), encoding='utf-8')
            feeds = [
                {'publisher': 'WirePaper', 'section': 'world', 'topic': 'finance', 'url': 'https://wire.example/rss', 'hosts': ['wire.example']},
                {'publisher': 'OriginalPaper', 'section': 'world', 'topic': 'finance', 'url': 'https://orig.example/rss', 'hosts': ['orig.example']},
            ]
            (root / 'templates/v2/prefetch-feeds.json').write_text(json.dumps(feeds), encoding='utf-8')
            fetched_urls = []

            class Client:
                def many(self, urls):
                    out = {}
                    for u in urls:
                        if u == 'https://wire.example/rss':
                            out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=rss_wire)
                        elif u == 'https://orig.example/rss':
                            out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=rss_orig)
                        else:
                            fetched_urls.append(u)
                            out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=_article_html(body))
                    return out

            packet = dict(edition_id='2026-12-18-morning', as_of=AT.isoformat(), stories=[],
                          financial_policy=finance.POLICY, market_alerts=[], discovery_policy='phase2-v1')
            res = news.collect(root, packet, Client(), AT, priv)
            self.assertEqual(fetched_urls[0], 'https://orig.example/ecb-rate-hold')
            self.assertEqual(res['candidates'][0]['evidence'][0]['source']['kind'], 'reporting')

        # 2) Post-fetch reporting_group re-evaluation prevents spending a confirmation read on the same wire.
        item_masked_wire = dict(
            title='Eurozone bank capital rules tightened', url='https://paper-a.example/rules',
            publisher='PaperA', reporting_group='PaperA', section='world',
            published_at=AT.isoformat(), feed_excerpt='', finance_candidate=True,
        )
        item_second_wire = dict(
            title='Eurozone bank capital rules tightened', url='https://paper-b.example/rules',
            publisher='PaperB', reporting_group='PaperB', section='world',
            published_at=AT.isoformat(), feed_excerpt='', finance_candidate=True,
        )
        item_known_wire = dict(
            title='Eurozone bank capital rules tightened', url='https://paper-w.example/rules',
            publisher='PaperW', reporting_group='Reuters', section='world',
            published_at=AT.isoformat(), feed_excerpt='', finance_candidate=True, syndicated=True,
        )
        item_independent = dict(
            title='Eurozone bank capital rules tightened', url='https://paper-c.example/rules',
            publisher='PaperC', reporting_group='PaperC', section='world',
            published_at=AT.isoformat(), feed_excerpt='', finance_candidate=True,
        )

        class ConfirmClient:
            def many(self, urls):
                out = {}
                for u in urls:
                    author = 'Reuters' if ('paper-a' in u or 'paper-b' in u or 'paper-w' in u) else 'Staff Reporter'
                    out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=_article_html(body, author=author))
                return out

        chosen_no_dup, pages_no_dup, fetched_no_dup = news.financial_collection(
            [[item_masked_wire, item_known_wire]], ConfirmClient(), AT, policy='phase2-v1'
        )
        self.assertEqual([i['url'] for i in chosen_no_dup], ['https://paper-a.example/rules'])
        self.assertEqual(fetched_no_dup['https://paper-a.example/rules']['source']['reporting_group'], 'Reuters')
        self.assertEqual(fetched_no_dup['https://paper-a.example/rules']['source']['kind'], 'wire')
        self.assertEqual(len(pages_no_dup), 1)

        # If paper-b looked independent pre-fetch but reveals Reuters post-fetch, keep trying next independent paper-c.
        chosen_indep, _, fetched_indep = news.financial_collection(
            [[item_masked_wire, item_known_wire, item_second_wire, item_independent]], ConfirmClient(), AT, policy='phase2-v1'
        )
        self.assertEqual([i['url'] for i in chosen_indep],
                         ['https://paper-a.example/rules', 'https://paper-b.example/rules', 'https://paper-c.example/rules'])
        self.assertTrue(fetched_indep['https://paper-b.example/rules'].get('duplicate_wire_after_fetch'))
        self.assertEqual(fetched_indep['https://paper-c.example/rules']['source']['kind'], 'reporting')

        # Prose denial/contrast mention of Reuters ("By contrast, Reuters reported...") does not mark original as wire,
        # and Goal/Philenews preserves its declared Philenews reporting_group under phase2-v1.
        orig_mention = news.evidence(
            dict(title='Bank outlook', url='https://orig.example/a', publisher='Goal/Philenews',
                 reporting_group='Philenews', feed_reporting_group='Philenews',
                 section='world', published_at=AT.isoformat()),
            dict(status='available', url='https://orig.example/a', retrieved_at=AT.isoformat(),
                 text=_article_html('By contrast, Reuters reported a decline in its survey today while local data stayed stable. ' * 4)),
            policy='phase2-v1',
        )
        self.assertEqual(orig_mention['source']['kind'], 'reporting')
        self.assertEqual(orig_mention['source']['reporting_group'], 'Philenews')

    def test_sports_identities_and_feed_fallbacks_preserve_24_read_cap(self):
        self.assertEqual(news.sports_lane('Νιούκαστλ Γιουνάιτεντ - Άρσεναλ 2-1', 'manutd', policy='phase2-v1'), 'football')
        self.assertEqual(news.sports_lane('Ρεάλ Σοσιεδάδ: νέα μεταγραφή', 'realmadrid', policy='phase2-v1'), 'football')
        self.assertEqual(news.sports_lane('Ομόνοια Αραδίππου: προετοιμασία', 'omonoia', policy='phase2-v1'), 'football')
        self.assertEqual(news.sports_lane('Omonia Aradippou transfer update', 'omonoia', policy='phase2-v1'), 'football')
        self.assertEqual(news.sports_lane('Omonia 29M squad announcement', 'omonoia', policy='phase2-v1'), 'football')
        self.assertEqual(news.sports_lane('Μάντσεστερ Γιουνάιτεντ: επιστρέφει ο αρχηγός', 'other', policy='phase2-v1'), 'manutd')
        self.assertEqual(news.sports_lane('Ρεάλ Μαδρίτης: έτοιμη για το ντέρμπι', 'other', policy='phase2-v1'), 'realmadrid')

        # Fallback feeds in news_digest when primary returns HTTP 403.
        bbc_euro_rss = (
            '<rss><channel>'
            '<item><title>Real Madrid midfielder returns to training</title><link>https://www.bbc.com/sport/football/rm1</link><pubDate>Fri, 18 Dec 2026 03:00:00 GMT</pubDate></item>'
            '<item><title>Barcelona extend lead in La Liga</title><link>https://www.bbc.com/sport/football/fcb1</link><pubDate>Fri, 18 Dec 2026 03:00:00 GMT</pubDate></item>'
            '</channel></rss>'
        )
        body = ('Real Madrid confirmed squad availability ahead of the weekend league fixture with full medical updates. ' * 4)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'pub'
            priv = Path(td) / 'priv'
            (root / 'templates/v2').mkdir(parents=True)
            (root / 'content/editions').mkdir(parents=True)
            for name in ('research-policy.json', 'source-photo-policy.json', 'market-instruments.json'):
                (root / 'templates/v2' / name).write_text((ROOT / 'templates/v2' / name).read_text(encoding='utf-8'), encoding='utf-8')
            feeds = [{
                'publisher': 'The Guardian', 'section': 'sports', 'sports_lane': 'realmadrid',
                'url': 'https://www.theguardian.com/football/realmadrid/rss', 'hosts': ['www.theguardian.com'],
                'fallback_feeds': [{'publisher': 'BBC', 'url': 'https://feeds.bbci.co.uk/sport/football/european/rss.xml',
                                    'title_filter': r'real madrid|ρεαλ\s+μαδρι', 'hosts': ['feeds.bbci.co.uk', 'www.bbc.com']}],
            }]
            (root / 'templates/v2/prefetch-feeds.json').write_text(json.dumps(feeds), encoding='utf-8')

            class FallbackClient:
                def many(self, urls):
                    out = {}
                    for u in urls:
                        if u == 'https://www.theguardian.com/football/realmadrid/rss':
                            out[u] = dict(status='unavailable', url=u, reason='HTTP 403')
                        elif u == 'https://feeds.bbci.co.uk/sport/football/european/rss.xml':
                            out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=bbc_euro_rss)
                        else:
                            out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=_article_html(body))
                    return out

            legacy_res = news.collect(root, dict(edition_id='2026-12-18-morning', as_of=AT.isoformat(), stories=[], market_alerts=[]), FallbackClient(), AT, priv)
            self.assertEqual(legacy_res['candidates'], [])

            p2_res = news.collect(root, dict(edition_id='2026-12-18-morning', as_of=AT.isoformat(), stories=[], market_alerts=[], discovery_policy='phase2-v1'), FallbackClient(), AT, priv)
            self.assertEqual(len(p2_res['candidates']), 1)
            self.assertEqual(p2_res['candidates'][0]['sports_lane'], 'realmadrid')
            self.assertEqual(p2_res['candidates'][0]['evidence'][0]['url'], 'https://www.bbc.com/sport/football/rm1')
            self.assertEqual(len(p2_res['metrics']['feed_fallbacks_used']), 1)
            self.assertLessEqual(p2_res['metrics']['article_requests'], 24)

        # sports_news fallback when Google News returns 429 and precision filter excludes Real Sociedad.
        class SportsClient:
            def many(self, urls):
                out = {}
                for u in urls:
                    if 'news.google.com' in u:
                        out[u] = dict(status='unavailable', url=u, reason='HTTP 429')
                    elif 'european/rss.xml' in u:
                        out[u] = dict(status='available', url=u, retrieved_at=AT.isoformat(), text=(
                            '<rss><channel>'
                            '<item><title>Ρεάλ Σοσιεδάδ: νίκη στο κύπελλο</title><link>https://www.bbc.com/sport/football/rs1</link><pubDate>Fri, 18 Dec 2026 03:00:00 GMT</pubDate></item>'
                            '<item><title>Real Madrid beat Valencia 2-0</title><link>https://www.bbc.com/sport/football/rm2</link><pubDate>Fri, 18 Dec 2026 03:00:00 GMT</pubDate></item>'
                            '</channel></rss>'
                        ))
                    else:
                        out[u] = dict(status='unavailable', url=u, reason='offline')
                return out

        links = sports_news.prefetch(SportsClient(), AT, discovery_policy='phase2-v1')
        self.assertEqual(links['realmadrid']['status'], 'available')
        self.assertEqual([i['url'] for i in links['realmadrid']['items']], ['https://www.bbc.com/sport/football/rm2'])

    def test_differential_replay_and_reversible_switch_leave_legacy_unchanged(self):
        sample_pack = dict(
            version=1, edition_id='2026-12-18-morning', prepared_at=AT.isoformat(), sha256='0' * 64,
            financial_policy=finance.POLICY, briefing_policy='depth-markets-v1',
            data=dict(markets=[], panels=[], sports=dict(briefing_policy='intelligence-v1', coverage={})),
            candidates=[
                dict(id='c1', section='cyprus', title='Φυτοφάρμακα στο τραπέζι μας', finance_candidate=False,
                     evidence=[dict(id='e1', access='article_excerpt', title='Φυτοφάρμακα στο τραπέζι μας',
                                    excerpt='Αναλυτικά αποτελέσματα ελέγχων σε λαχανικά και φρούτα στην κυπριακή αγορά. ' * 4,
                                    source=dict(publisher='Philenews', reporting_group='Philenews', url='https://www.philenews.com/a',
                                                published_at=AT.isoformat(), retrieved_at=AT.isoformat(), kind='reporting', access='read', used_for_claims=True))]),
                dict(id='c2', section='world', title='Google launches new cyber AI model', finance_candidate=True, market_priority=11,
                     priority_required=True,
                     evidence=[dict(id='e2', access='article_excerpt', title='Google launches new cyber AI model',
                                    excerpt='Google launched a new cybersecurity assistant model for developers today. ' * 4,
                                    source=dict(publisher='CNBC', reporting_group='CNBC', url='https://www.cnbc.com/a',
                                                published_at=AT.isoformat(), retrieved_at=AT.isoformat(), kind='reporting', access='read', used_for_claims=True))]),
            ],
        )
        before = copy.deepcopy(sample_pack)
        legacy_proj, _ = audit.replay(sample_pack, discovery_policy='legacy')
        p2_proj, _ = audit.replay(sample_pack, discovery_policy='phase2-v1')
        self.assertEqual(sample_pack, before)
        self.assertTrue(legacy_proj['candidates'][1]['finance_candidate'])
        self.assertTrue(legacy_proj['candidates'][1]['priority_required'])
        self.assertFalse(p2_proj['candidates'][1]['finance_candidate'])
        self.assertNotIn('priority_required', p2_proj['candidates'][1])
        self.assertEqual(p2_proj['candidates'][0]['local_topics'], [])

        # Reversible switch on prepare_run: default is legacy (no ecb_announcements in pack).
        class Offline:
            def __init__(self): self.records = []
            def get(self, url):
                row = dict(url=url, status='unavailable', reason='offline')
                self.records.append(row); return row
            def many(self, urls): return {u: self.get(u) for u in sorted(set(urls))}

        with tempfile.TemporaryDirectory() as priv:
            res_default = handoff.prepare(ROOT, '2026-10-20', 'evening', '2026-10-20T18:00:00+03:00', priv, client=Offline())
            pack_default = json.loads(Path(res_default['research_pack']).read_text(encoding='utf-8'))
            self.assertNotIn('ecb_announcements', pack_default['data'])
            self.assertNotIn('discovery_policy', pack_default['metrics'])


if __name__ == '__main__':
    unittest.main()
