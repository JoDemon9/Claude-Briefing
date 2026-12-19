"""Synthetic Phase 4 tests: digest alignment, Greek byte pressure, compilation, carries and prompts."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location('phase4_' + name, ROOT / 'scripts/v2' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


view = load('context_view')
md = load('markdown_input')
packmod = load('research_pack')
compose = load('compose')
selection = load('selection')
finance = load('financial_insights')
sports_briefing = load('sports_briefing')
audit = load('audit_news_packs')
prompts = load('task_prompts')
baseline = load('baseline')

AT = '2026-12-18T05:30:00+00:00'
EVENING_AT = '2026-12-18T17:30:00+00:00'


def _source(url, publisher='Paper A', group='Group A', published=AT, retrieved=AT):
    return {
        'publisher': publisher,
        'url': url,
        'published_at': published,
        'retrieved_at': retrieved,
        'reporting_group': group,
        'kind': 'reporting',
        'access': 'read',
        'used_for_claims': True,
    }


def _cand(cid, section, title, excerpt, *, score=5, exc=False, fin=False, pri=False, lane=None, topic='other', groups=1, delta=0):
    eid = f'e-{cid}'
    url = f'https://example.com/{section}/{cid}'
    src = _source(url, publisher=f'Pub-{cid}', group=f'Grp-{cid}')
    ev = {
        'id': eid,
        'url': url,
        'title': title,
        'publisher': src['publisher'],
        'reporting_group': src['reporting_group'],
        'published_at': AT,
        'retrieved_at': AT,
        'access': 'article_excerpt',
        'source': src,
        'excerpt': excerpt,
        'sports_lane': lane,
    }
    return {
        'id': cid,
        'section': section,
        'title': title,
        'sports_lane': lane,
        'finance_candidate': fin,
        'priority_required': pri,
        'baseline_matches': [],
        'evidence': [ev],
        'ranking': {
            'policy': 'phase3-v1',
            'pre_fetch_score': score - delta,
            'post_fetch_score': score,
            'evidence_delta': delta,
            'distinct_reporting_groups': groups,
            'dimensions': {'scale': 4 if exc else 2, 'local_personal': 4 if section == 'cyprus' else 0, 'novelty': 3, 'urgency': 1, 'distinct_coverage': 2 if groups >= 2 else 0, 'sports_confirmation': 4 if lane else 0},
            'topic_key': topic,
            'exceptional': exc,
            'reasons': [],
            'adjustment_reasons': [],
        },
    }


def _base_pack(edition_id='2026-12-18-morning', prepared_at=AT, *, ranking_policy='phase3-v1', candidates=None, baseline_ref=None, baseline_stories=None, ecb_announcements=None):
    cands = candidates if candidates is not None else []
    ev_map = {e['id']: e for c in cands for e in c.get('evidence', []) if e.get('id')}
    markets = [
        {'instrument': q['instrument'], 'name': q['name'], 'value': 2.0 if q['instrument'] == 'ecb-deposit' else 100.0,
         'change_pct': 0.5, 'quoted_at': prepared_at, 'status': 'delayed', 'session': 'regular',
         'asset_class': q['asset_class'], 'currency': q.get('currency'), 'unit': q.get('unit'),
         'sources': [_source(f'https://quotes.example/{q["instrument"]}', 'Quotes', 'Quotes', None, prepared_at)]}
        for q in json.loads((ROOT / 'templates/v2/market-instruments.json').read_text(encoding='utf-8'))
    ]
    data = {
        'markets': markets,
        'panels': [],
        'freshness': [],
        'opportunities': [],
        'sports': {
            'briefing_policy': 'intelligence-v1',
            'briefings': {},
            'major_stories': [],
            'major_stories_reason': '',
            'coverage': {
                lane: {'analysis': 'Διαθέσιμα μόνο βασικά δεδομένα αγώνα.', 'just_played': False, 'next_fixture': None}
                for lane in ('omonoia', 'manutd', 'realmadrid', 'formula1')
            },
        },
    }
    if ecb_announcements is not None:
        data['ecb_announcements'] = ecb_announcements
    body = {
        'version': 1,
        'protocol': 'oracle-synthesis/1',
        'selection_policy': 'balanced-v1',
        'coverage_policy': 'auditable-v1',
        'briefing_policy': 'depth-markets-v1',
        'editorial_profile': 'oracle-v3',
        'authoring_preflight': 'scope-and-length-v1',
        'projection_policy': 'evidence-first-v1',
        'financial_policy': finance.POLICY,
        'edition_id': edition_id,
        'prepared_at': prepared_at,
        'baseline': baseline_ref,
        'baseline_stories': baseline_stories or [],
        'baseline_financial': [],
        'market_context': [],
        'weather_status': 'unavailable',
        'candidates': cands,
        'evidence': ev_map,
        'data': data,
        'metrics': {'pipeline': {d: {'discovered': 0, 'fetched': 0, 'readable': 0, 'rejected': []} for d in ('cyprus', 'world', 'sports')}},
        'ranking_report': {'private_only_marker': 'DO_NOT_LEAK_RANKING_REPORT'},
    }
    if ranking_policy is not None:
        body['ranking_policy'] = ranking_policy
    return packmod.seal(body)


def _morning_candidates():
    greek_long = 'Η απόφαση επιφέρει συγκεκριμένες αλλαγές για νοικοκυριά και επιχειρήσεις στη Λεμεσό. ' * 2
    return [
        _cand('c1', 'cyprus', 'ΔΣΜΚ: Προειδοποίηση για αποκοπές φορτίου απόψε', greek_long + 'Εκκρεμεί η τελική αξιολόγηση εφεδρείας 45 MW στις 19:00.', score=12, exc=True, topic='energy_grid'),
        _cand('c2', 'cyprus', 'Απεργία λιμενεργατών: Παγώνουν οι εισαγωγές στη Λεμεσό', greek_long + 'Προθεσμία διαμεσολάβησης 20 Δεκεμβρίου 2026.', score=10, exc=True, topic='ports_trade'),
        _cand('c3', 'cyprus', 'Πολεοδομία: Νέα σύμβαση συντήρησης προσφυγικών οικισμών', greek_long + 'Προϋπολογισμός €2,4 εκατ. για 120 κατοικίες.', score=6, topic='housing_property'),
        _cand('c4', 'cyprus', 'Υπουργικό: Τροποποίηση χορηγιών ενεργειακής αναβάθμισης', greek_long + 'Δικαιούχοι αιτούνται έως 31 Ιανουαρίου 2027.', score=6, topic='tax_grants'),
        _cand('c5', 'world', 'ΕΕ: Εγκρίθηκε νέο πακέτο κυρώσεων με άμεση ισχύ', greek_long + 'Καλύπτει 14 ναυτιλιακές οντότητες από 22 Δεκεμβρίου 2026.', score=11, exc=True, topic='diplomacy_conflict', groups=2),
        _cand('c6', 'world', 'ΕΚΤ: Απόφαση διατήρησης επιτοκίων, νέο χρονοδιάγραμμα ισχύος', greek_long + 'Η ανακοίνωση αναφέρει ισχύ από 23 Δεκεμβρίου 2026, με παρατήρηση 2,00%.', score=10, fin=True, pri=True, topic='macro_rates'),
        _cand('c7', 'world', 'Google FTC: Προκαταρκτική συμφωνία $1 δισ.', greek_long + 'Εκκρεμεί δικαστική έγκριση στις ΗΠΑ.', score=9, fin=True, topic='company_earnings'),
        _cand('c8', 'world', 'Εκεχειρία σε περιφερειακή σύγκρουση με διεθνή εποπτεία', greek_long + 'Η πρώτη επιθεώρηση ορίστηκε σε 72 ώρες.', score=8, topic='diplomacy_conflict'),
        _cand('c9', 'sports', 'Ομόνοια: Επίσημη ανακοίνωση αποστολής ενόψει ντέρμπι', 'Επιβεβαιωμένη αποστολή με δύο επιστροφές βασικών παικτών για το κυριακάτικο ντέρμπι.', score=4, lane='omonoia', topic='sports_omonoia'),
    ]


class Phase4EditorialTests(unittest.TestCase):
    def test_phase3_digest_respects_ranking_ecb_dates_and_missing_favourites(self):
        ecb = [{'title': 'Monetary policy decisions', 'url': 'https://www.ecb.europa.eu/press/pr/date/2026/html/pr.html',
                'announcement_date': '2026-12-17', 'effective_date': '2026-12-23', 'status': 'pending_effective',
                'announced_rates': {'deposit_facility': 2.0}}]
        pack = _base_pack(candidates=_morning_candidates(), ecb_announcements=ecb)
        digest = view.synthesis(pack)
        self.assertLessEqual(len(digest.encode('utf-8')), 48000)
        self.assertNotIn('DO_NOT_LEAK_RANKING_REPORT', digest)
        self.assertIn('Phase 4 editorial check', digest)
        self.assertIn('strongest omitted readable candidate', digest)
        self.assertIn('ECB announcements (distinct from ecb-deposit observation_date/quoted_at):', digest)
        self.assertIn('"announcement_date":"2026-12-17"', digest)
        self.assertIn('"effective_date":"2026-12-23"', digest)
        self.assertIn('Missing readable favourites: manutd, realmadrid, formula1', digest)
        headers = [json.loads(line) for line in digest.splitlines() if line.startswith('{"id":') and '"section":' in line]
        self.assertTrue(headers)
        self.assertTrue(all('rank' in h and 'post' in h['rank'] for h in headers))
        # Legacy pack stays strictly free of Phase 4 additions.
        legacy_pack = _base_pack(candidates=_morning_candidates(), ecb_announcements=ecb, ranking_policy=None)
        legacy_digest = view.synthesis(legacy_pack)
        self.assertNotIn('Phase 4 editorial check', legacy_digest)
        self.assertNotIn('Missing readable favourites:', legacy_digest)
        self.assertNotIn('ECB announcements', legacy_digest)
        legacy_headers = [json.loads(line) for line in legacy_digest.splitlines() if line.startswith('{"id":') and '"section":' in line]
        self.assertTrue(all('rank' not in h for h in legacy_headers))

    def test_byte_pressure_preserves_competing_leads_decisive_numbers_and_fails_closed(self):
        filler = 'Γενική περιγραφή πλαισίου χωρίς νέα μέτρα ή ποσοτικά δεδομένα για το θέμα. ' * 25
        decisive = 'Η προθεσμία υποβολής λήγει 30 Ιανουαρίου 2027 και μόνο 42 νοικοκυριά είναι δικαιούχα· εκκρεμεί επιβεβαίωση.'
        cands = []
        for i in range(7):
            cands.append(_cand(f'cy{i}', 'cyprus', f'Κύπρος θέμα {i}', filler + decisive + filler, score=10 - i, exc=(i == 0), topic='energy_grid' if i == 0 else 'other'))
        for i in range(8):
            cands.append(_cand(f'w{i}', 'world', f'Διεθνές θέμα {i}', filler + decisive + filler, score=12 - i, exc=(i < 2), fin=(i in (2, 3, 4, 5)), pri=(i == 2), topic='macro_rates' if i == 2 else 'other'))
        for lane, score in (('omonoia', 4), ('manutd', 3), ('realmadrid', 2), ('formula1', 2), ('padel', 1), ('football', 1), ('other', 0)):
            cands.append(_cand(f's-{lane}', 'sports', f'Αθλητικό {lane}', filler, score=score, lane=lane, topic=f'sports_{lane}'))
        ecb = [{'title': 'Monetary policy decisions', 'url': 'https://www.ecb.europa.eu/press/pr/date/2026/html/pr.html',
                'announcement_date': '2026-12-17', 'effective_date': '2026-12-23', 'observation_date': '2026-12-16',
                'status': 'pending_effective', 'announced_rates': {'deposit_facility': 2.0}}]
        pack = _base_pack(candidates=cands, ecb_announcements=ecb)
        digest = view.synthesis(pack)
        self.assertLessEqual(len(digest.encode('utf-8')), 48000)
        self.assertNotIn('DO_NOT_LEAK_RANKING_REPORT', digest)
        self.assertIn('μόνο 42 νοικοκυριά είναι δικαιούχα', digest)
        self.assertEqual(digest.count('ECB announcements (distinct from ecb-deposit observation_date/quoted_at):'), 1)
        self.assertIn('"announcement_date":"2026-12-17"', digest)
        self.assertIn('"effective_date":"2026-12-23"', digest)
        self.assertIn('"observation_date":"2026-12-16"', digest)
        self.assertIn('ecb-deposit |', digest)
        # Force routine compaction via large routine panel and verify single ECB line + observation_date survive.
        compact_pack = copy.deepcopy(pack)
        compact_pack['data']['panels'] = [{'paragraphs': ['Routine table context detail. ' * 450]}]
        compact_pack = packmod.seal(compact_pack)
        compact_digest = view.synthesis(compact_pack, max_bytes=36000)
        self.assertIn('## Compact routine context', compact_digest)
        self.assertEqual(compact_digest.count('ECB announcements (distinct from ecb-deposit observation_date/quoted_at):'), 1)
        self.assertIn('ecb-deposit observation:', compact_digest)
        self.assertIn('observation_date=', compact_digest)
        vis, by_desk, _ = audit._parse_visible_digest(digest)
        self.assertGreaterEqual(by_desk.get('cyprus', 0), 5)
        self.assertGreaterEqual(by_desk.get('world', 0), 5)
        for fav in ('s-omonoia', 's-manutd', 's-realmadrid', 's-formula1'):
            self.assertIn(fav, vis)
        # Negative fail-closed check: impossible byte ceiling must raise.
        with self.assertRaisesRegex(ValueError, 'Reserved news/sports evidence exceeds single-read budget'):
            view.synthesis(pack, max_bytes=20000)

    def test_legacy_key_order_tie_break_and_excess_exceptional_protection(self):
        # Legacy pack with 'section' before 'id' must not have keys reordered.
        c_reordered = _cand('c1', 'world', 'Legacy order check', 'Substantive report body.', score=5)
        c_reordered = {k: c_reordered[k] for k in ('section', 'id', 'title', 'evidence')}
        legacy_pack = _base_pack(candidates=[c_reordered], ranking_policy=None)
        legacy_digest = view.synthesis(legacy_pack)
        legacy_header = next(line for line in legacy_digest.splitlines() if line.startswith('{"section":"world","id":"c1"'))
        self.assertTrue(legacy_header.startswith('{"section":"world","id":"c1"'))
        # Deterministic tie-breaking: identical post_fetch_score breaks on exceptional, scale, local_personal, novelty, published_at, url.
        t1 = _cand('c1', 'world', 'Tie non-exc', 'Report A.', score=8, exc=False)
        t2 = _cand('c2', 'world', 'Tie exc', 'Report B.', score=8, exc=True)
        tie_pack = _base_pack(candidates=[t1, t2])
        tie_digest = view.synthesis(tie_pack)
        tie_ids = [json.loads(line)['id'] for line in tie_digest.splitlines() if line.startswith('{"id":') and '"section":' in line]
        self.assertEqual(tie_ids, ['c2', 'c1'])
        # >10 world exceptional + >5 cyprus exceptional must ALL be protected and fail closed if they cannot fit.
        exc_body = 'Εξαιρετική είδηση με κρίσιμα δεδομένα και εκτεταμένη επίπτωση. ' * 20
        many_exc = [_cand(f'c{i}', 'world', f'World exc {i}', exc_body, score=12, exc=True) for i in range(1, 13)]
        many_exc += [_cand(f'c{i}', 'cyprus', f'Cyprus exc {i}', exc_body, score=12, exc=True) for i in range(13, 19)]
        exc_pack = _base_pack(candidates=many_exc)
        with self.assertRaisesRegex(ValueError, 'Reserved news/sports evidence exceeds single-read budget'):
            view.synthesis(exc_pack, max_bytes=19500)

    def test_morning_and_evening_greek_lineups_compile_with_aliases_carries_and_quiet_day(self):
        cands = _morning_candidates()
        pack = _base_pack(edition_id='2026-12-18-morning', prepared_at=AT, candidates=cands)
        morning_md = f"""@Edition v=1 id=2026-12-18-morning published=auto completed=auto baseline=none
@Pack sha256={pack['sha256']}
@Review version=2 completed=auto
@Tools searches=0 reads=0
@Executive axis=geopolitics_macro stories=eu-sanctions,dsmk-grid | Η ΕΕ ενέκρινε κυρώσεις και ο ΔΣΜΚ προειδοποιεί για αποκοπές φορτίου 45 MW στη Λεμεσό. Επόμενο τεστ η αξιολόγηση στις 19:00.
## world
### eu-sanctions | story=eu-sanctions identity=eu-sanctions status=NEW lead=true
@Headline Νέο πακέτο κυρώσεων της ΕΕ με ισχύ από 22 Δεκεμβρίου
@Fact Η Ευρωπαϊκή Ένωση ενέκρινε νέο πακέτο κυρώσεων που καλύπτει 14 ναυτιλιακές οντότητες από τις 22 Δεκεμβρίου 2026.[e-c5]
@Delta Έγκριση νέων κυρώσεων με συγκεκριμένη ημερομηνία εφαρμογής.[e-c5]
@Mechanism Ο περιορισμός στόλου αυξάνει το κόστος ασφάλισης και ναύλωσης.[e-c5]
@Effects Επηρεάζει εμπορικές ροές και εισαγωγές καυσίμων στην Ευρώπη.[e-c5]
@Watch Η δημοσίευση των οριστικών λιστών στις 22 Δεκεμβρίου 2026.[e-c5]
@AnalysisSources e-c5
@Evidence e-c5
@Tags geopolitics,sanctions
### ecb-policy | story=ecb-policy identity=ecb-policy status=NEW lead=false
@Headline Απόφαση ΕΚΤ με διακριτή ημερομηνία ισχύος
@Fact Η ΕΚΤ ανακοίνωσε διατήρηση επιτοκίων με παρατήρηση 2,00% και ημερομηνία ισχύος 23 Δεκεμβρίου 2026.[e-c6]
@Evidence e-c6
@Tags finance,ecb
### ftc-google | story=ftc-google identity=ftc-google status=NEW lead=false
@Headline Προκαταρκτική συμφωνία Google και FTC ύψους $1 δισ.
@Fact Η FTC και η Google προχώρησαν σε προκαταρκτική συμφωνία $1 δισ., εν αναμονή δικαστικής έγκρισης στις ΗΠΑ.[e-c7]
@Evidence e-c7
@Tags finance,technology
### regional-ceasefire | story=regional-ceasefire identity=regional-ceasefire status=NEW lead=false
@Headline Εκεχειρία με διεθνή εποπτεία σε 72 ώρες
@Fact Συμφωνήθηκε εκεχειρία με διεθνή εποπτεία και πρώτη επιθεώρηση εντός 72 ωρών.[e-c8]
@Evidence e-c8
@Tags geopolitics
## cyprus
### dsmk-grid | story=dsmk-grid identity=dsmk-grid status=NEW lead=false
@Headline Προειδοποίηση ΔΣΜΚ για αποκοπές φορτίου απόψε
@Fact Ο ΔΣΜΚ προειδοποίησε για πιθανές αποκοπές φορτίου καθώς εκκρεμεί εφεδρεία 45 MW στις 19:00.[e-c1]
@Delta Νέα προειδοποίηση επάρκειας ισχύος για το απόγευμα.[e-c1]
@Mechanism Η χαμηλή διαθεσιμότητα εφεδρείας περιορίζει τα περιθώρια κάλυψης αιχμής.[e-c1]
@Effects Κίνδυνος προσωρινών διακοπών για νοικοκυριά και επιχειρήσεις.[e-c1]
@Watch Η αξιολόγηση εφεδρείας 45 MW στις 19:00.[e-c1]
@AnalysisSources e-c1
@Evidence e-c1
@Tags energy,cyprus
### limassol-port | story=limassol-port identity=limassol-port status=NEW lead=false
@Headline Απεργία λιμενεργατών στη Λεμεσό
@Fact Απεργία λιμενεργατών παγώνει τις εισαγωγές στη Λεμεσό με προθεσμία διαμεσολάβησης 20 Δεκεμβρίου 2026.[e-c2]
@Evidence e-c2
@Tags ports,cyprus
### housing-maintenance | story=housing-maintenance identity=housing-maintenance status=NEW lead=false
@Headline Σύμβαση συντήρησης προσφυγικών οικισμών €2,4 εκατ.
@Fact Το Τμήμα Πολεοδομίας υπέγραψε σύμβαση €2,4 εκατ. για συντήρηση 120 προσφυγικών κατοικιών.[e-c3]
@Evidence e-c3
@Tags housing,cyprus
### energy-grants | story=energy-grants identity=energy-grants status=NEW lead=false
@Headline Αιτήσεις χορηγιών ενεργειακής αναβάθμισης έως 31 Ιανουαρίου
@Fact Το Υπουργικό τροποποίησε τις χορηγίες ενεργειακής αναβάθμισης με προθεσμία 31 Ιανουαρίου 2027.[e-c4]
@Evidence e-c4
@Tags grants,cyprus
@SportBrief interest=omonoia evidence=e-c9 changed="Επιβεβαιώθηκε η αποστολή της Ομόνοιας με δύο επιστροφές βασικών." meaning="Περισσότερες επιλογές για το κυριακάτικο ντέρμπι." watch="Η τελική ενδεκάδα πριν από τη σέντρα."
@Insight instruments=ecb-deposit evidence=e-c6 stats=none reported="Η ΕΚΤ ανακοίνωσε διατήρηση επιτοκίων με ισχύ από 23 Δεκεμβρίου 2026." meaning="Η απόφαση διαχωρίζεται από το τρέχον επιτόκιο παρατήρησης 2,00% και επηρεάζει μελλοντικές εκτιμήσεις δανεισμού." watch="Η εφαρμογή στις 23 Δεκεμβρίου 2026." | Διαχωρισμός ημερομηνίας ανακοίνωσης και ισχύος ΕΚΤ
@FinanceReason Μόνο ένα επιπλέον οικονομικό γεγονός χωρίς επικάλυψη με τα διεθνή άρθρα της ημέρας.
@SportsReason Απουσιάζουν τεκμηριωμένες πηγές για ευρύτερα αθλητικά πέραν των αγαπημένων ομάδων.
"""
        parsed = md.parse(morning_md, ROOT, pack=pack)
        hydrated = packmod.hydrate(parsed, pack, ROOT, AT)
        ed_m, aa_m, _ = compose.compile_payload(hydrated, ROOT)
        selection.validate(ed_m, aa_m)
        finance.validate(ed_m)
        sports_briefing.validate(ed_m['sports'], aa_m)
        # No leaked evidence aliases in compiled prose.
        for a in aa_m:
            self.assertNotIn('[e-', a['summary'])
            self.assertNotIn('[e-', a.get('headline', ''))

        # Invalid alias rejected.
        bad_md = morning_md.replace('[e-c5]', '[e-c5,e-missing]')
        with self.assertRaisesRegex(ValueError, 'source reference'):
            md.parse(bad_md, ROOT, pack=pack)

        # Evening quiet-day / delta compile with @CarryOver + @Omit + shortfall explanations.
        from unittest import mock
        b_ref = {'edition_id': ed_m['id'], 'fingerprint': baseline.fingerprint(ed_m, aa_m)}
        b_stories = [
            {'story_id': a['story_id'], 'identity': a['story_identity'], 'headline': a['headline'],
             'finding': a['summary'], 'section': a['daily']['section'], 'published_at': a['published_at']}
            for a in aa_m
        ]
        ev_cands = [
            _cand('cy-ev', 'cyprus', 'Νεότερη ενημέρωση ΔΣΜΚ: Ολοκληρώθηκε ο έλεγχος εφεδρείας', 'Ο ΔΣΜΚ επιβεβαίωσε κάλυψη 45 MW χωρίς προγραμματισμένες αποκοπές για απόψε.', score=10, exc=True, topic='energy_grid'),
            _cand('w-ev', 'world', 'Μικρή διπλωματική δήλωση χωρίς νέα απόφαση', 'Επανάληψη γνωστής θέσης χωρίς νέα μέτρα ή ημερομηνίες.', score=1, topic='diplomacy_conflict'),
        ]
        ev_pack = _base_pack(edition_id='2026-12-18-evening', prepared_at=EVENING_AT, candidates=ev_cands, baseline_ref=b_ref, baseline_stories=b_stories)
        ev_md = f"""@Edition v=1 id=2026-12-18-evening published=auto completed=auto baseline={b_ref['edition_id']}@{b_ref['fingerprint']}
@Pack sha256={ev_pack['sha256']}
@Review version=2 completed=auto
@Tools searches=0 reads=0
@Executive axis=cyprus_institutions stories=dsmk-grid | Η κάλυψη 45 MW από τον ΔΣΜΚ αποτελεί τη βασική αλλαγή από το πρωί, ενώ οι πρωινές εξελίξεις παραμένουν αμετάβλητες.
## cyprus
### dsmk-grid | story=dsmk-grid identity=dsmk-grid status=UPDATED lead=true
@Headline Ολοκληρώθηκε ο έλεγχος εφεδρείας 45 MW του ΔΣΜΚ
@Fact Ο ΔΣΜΚ επιβεβαίωσε το απόγευμα κάλυψη εφεδρείας 45 MW χωρίς προγραμματισμένες αποκοπές.[e-cy-ev]
@Delta Απομακρύνθηκε ο άμεσος βραδινός κίνδυνος αποκοπών σε σχέση με το πρωί.[e-cy-ev]
@Evidence e-cy-ev
@Tags energy,cyprus
@Omit id=energy-grants reason="Αποσύρεται από το βραδινό στιγμιότυπο καθώς παραμένει αμετάβλητο χωρίς νέο ορόσημο."
@FinanceReason Δεν υπάρχει νέα οικονομική εξέλιξη από το πρωί πέραν των πρωινών δεδομένων.
@SportsReason Δεν υπάρχουν νέα τεκμηριωμένα ευρύτερα αθλητικά στιγμιότυπα από το πρωί.
"""
        ev_parsed = md.parse(ev_md, ROOT, pack=ev_pack)
        with mock.patch.object(packmod, 'module', side_effect=lambda n: type('B', (), {'load': staticmethod(lambda r, ref: (ed_m, aa_m))})() if n == 'baseline' else load(n)):
            ev_hydrated = packmod.hydrate(ev_parsed, ev_pack, ROOT, EVENING_AT)
        # Original morning published_at preserved on UPDATED story, and eligible morning stories auto-carried.
        upd = next(a for a in ev_hydrated['articles'] if a['story_id'] == 'dsmk-grid')
        orig_dsmk = next(a for a in aa_m if a['story_id'] == 'dsmk-grid')
        self.assertEqual(upd['published_at'], orig_dsmk['published_at'])
        self.assertIn('eu-sanctions', ev_hydrated['carry_story_ids'])
        self.assertNotIn('energy-grants', ev_hydrated['carry_story_ids'])
        self.assertNotIn('dsmk-grid', ev_hydrated['carry_story_ids'])

    def test_quiet_day_shortfall_requires_coverage_and_exclude(self):
        cands = [_cand('c1', 'cyprus', 'Μοναδικό κυπριακό θέμα', 'Τεκμηριωμένη εξέλιξη χωρίς εναλλακτική.', score=4),
                 _cand('c2', 'cyprus', 'Ασθενές κυπριακό θέμα', 'Χωρίς επαρκή ουσία για έκδοση.', score=1)]
        pack = _base_pack(candidates=cands)
        quiet_md = f"""@Edition v=1 id=2026-12-18-morning published=auto completed=auto baseline=none
@Pack sha256={pack['sha256']}
@Review version=2 completed=auto
@Tools searches=0 reads=0
@Executive axis=cyprus_institutions stories=only-cy-event | Μία τεκμηριωμένη είδηση σε ήσυχη ημέρα με σαφή καταγραφή ελλείψεων.
## cyprus
### only-cy-event | story=only-cy-event identity=only-cy-event status=NEW lead=true
@Headline Μοναδικό τεκμηριωμένο θέμα ημέρας
@Fact Καταγράφηκε μία τεκμηριωμένη τοπική εξέλιξη χωρίς άλλες αξιόπιστες επιλογές.[e-c1]
@Evidence e-c1
@Tags cyprus
@Coverage section=cyprus reason="Μόνο ένα διακριτό υποστηριζόμενο κυπριακό γεγονός υπήρχε στην ήσυχη ημέρα."
@Coverage section=world reason="Δεν υπήρχαν προσβάσιμα διεθνή αποσπάσματα για τη συγκεκριμένη δοκιμή."
@FinanceReason Καμία διακριτή οικονομική είδηση δεν τεκμηριώνεται στην ήσυχη ημέρα.
@SportsReason Καμία τεκμηριωμένη είδηση ευρύτερων αθλημάτων δεν διατίθεται.
"""
        # Missing @Exclude for c2 must fail closed.
        with self.assertRaisesRegex(ValueError, '@Exclude candidate=c2'):
            packmod.hydrate(md.parse(quiet_md, ROOT, pack=pack), pack, ROOT, AT)
        quiet_ok = quiet_md + '@Exclude candidate=c2 reason="Δεν διαθέτει επαρκές ουσιαστικό γεγονός για τη σύντομη έκδοση."\n'
        hydrated = packmod.hydrate(md.parse(quiet_ok, ROOT, pack=pack), pack, ROOT, AT)
        ed, aa, _ = compose.compile_payload(hydrated, ROOT)
        selection.validate(ed, aa)
        self.assertIn('c2', ed['selection_review']['candidate_exclusions'])

    def test_prompts_stay_copy_safe_versioned_and_within_budgets(self):
        prompts.generate(ROOT, check=True)
        for slot, max_chars in (('morning', 6000), ('evening', 6000)):
            text = (ROOT / 'prompts' / f'{slot}.md').read_text(encoding='utf-8')
            self.assertIn('prompt_version: v2.1-no-poll', text)
            self.assertNotIn('<', text)
            self.assertNotIn('|', text)
            self.assertEqual(BeautifulSoup(text, 'html.parser').get_text(), text)
            self.assertLessEqual(len(text), max_chars)
            self.assertIn('strongest omitted readable candidate', text)
            self.assertIn('ranking hints', text)

    def test_audit_replay_propagates_ranking_policy_and_digest_metrics(self):
        ecb = [{'title': 'Monetary policy decisions', 'url': 'https://www.ecb.europa.eu/press/pr/date/2026/html/pr.html',
                'announcement_date': '2026-12-17', 'effective_date': '2026-12-23', 'status': 'pending_effective'}]
        pack = _base_pack(candidates=_morning_candidates(), ecb_announcements=ecb, ranking_policy=None)
        proj, _ = audit.replay(pack, discovery_policy='phase2-v1', ranking_policy='phase3-v1')
        self.assertEqual(proj.get('ranking_policy'), 'phase3-v1')
        digest = view.synthesis(proj)
        self.assertIn('Phase 4 editorial check', digest)
        self.assertIn('ECB announcements', digest)
        proj_legacy, _ = audit.replay(pack, discovery_policy='legacy', ranking_policy='legacy')
        self.assertNotIn('ranking_policy', proj_legacy)
        # Even if source pack already has ranking_policy='phase3-v1', legacy replay strips it.
        p3_pack = _base_pack(candidates=_morning_candidates(), ecb_announcements=ecb, ranking_policy='phase3-v1')
        proj_stripped, _ = audit.replay(p3_pack, discovery_policy='legacy', ranking_policy='legacy')
        self.assertNotIn('ranking_policy', proj_stripped)
        # Real digest metric reflects actual digest content (True when rendered, False when absent).
        row_with_ecb = audit._audit_one(ROOT, p3_pack, discovery_policy='phase2-v1', ranking_policy='phase3-v1')
        self.assertTrue(row_with_ecb['replayed_ranking']['digest_ecb_announcements_present'])
        no_ecb_pack = _base_pack(candidates=_morning_candidates(), ecb_announcements=[], ranking_policy='phase3-v1')
        row_no_ecb = audit._audit_one(ROOT, no_ecb_pack, discovery_policy='phase2-v1', ranking_policy='phase3-v1')
        self.assertFalse(row_no_ecb['replayed_ranking']['digest_ecb_announcements_present'])
        # Untrusted article prose containing "ECB announcements" must not spoof the header metric.
        spoof_cands = [_cand('c1', 'world', 'Article about ECB announcements', 'Analysts discussed ECB announcements in detail.', score=6)]
        spoof_pack = _base_pack(candidates=spoof_cands, ecb_announcements=[], ranking_policy='phase3-v1')
        row_spoof = audit._audit_one(ROOT, spoof_pack, discovery_policy='phase2-v1', ranking_policy='phase3-v1')
        self.assertFalse(row_spoof['replayed_ranking']['digest_ecb_announcements_present'])


if __name__ == '__main__':
    unittest.main()
