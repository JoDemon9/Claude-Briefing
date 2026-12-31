"""Explainable pre-fetch ranking, diversity-aware allocation and post-fetch reassessment.

Deterministic and offline. Topic keys and discovery groups diversify scarce article
requests only; they never assign or merge published story_id / story_identity values.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

POLICY = 'phase3-v1'
MAX_ARTICLE_REQUESTS = 24
CORE_FAVOURITES = ('omonoia', 'manutd', 'realmadrid', 'formula1')
SPORTS_LANES = ('omonoia', 'manutd', 'realmadrid', 'formula1', 'padel', 'football', 'other')

WIRE_GROUPS = frozenset({'reuters', 'afp', 'associated press', 'κυπε', 'απε-μπε'})

_STOP_WORDS = frozenset({
    'that', 'with', 'from', 'this', 'after', 'says', 'news', 'over', 'into', 'amid',
    'στην', 'στον', 'τους', 'στης', 'είναι', 'εχει', 'απο', 'για', 'και', 'μετα',
})

# Mutually exclusive topic buckets for diversification ONLY (never story identity).
_TOPIC_RULES = (
    ('ports_trade', r'λιμενεργατ|λιμεν\w*|λιμαν\w*|ναυτιλ\w*|εφοδιαστικ\w*|εισαγωγ\w*|εξαγωγ\w*|'
                    r'\bdockworkers?\b|\bport\s+strikes?\b|\bports?\b|\bshipping\b|\bmaritime\b|\bsupply\s+chains?\b|\bstrait\s+of\s+hormuz\b|\btankers?\b'),
    ('energy_grid', r'\bδσμκ\b|αποκοπ\w*\s+φορτι|ηλεκτρισ\w*|ρευμα\w*|βασιλικ\w*|φυσικ\w*\s+αερι\w*|'
                    r'διασυνδεσ\w*|καυσιμ\w*|πετρελ\w*|μαζουτ|\bpower\s+(?:cuts?|outages?|grid)\b|\bload[- ]shedding\b|'
                    r'\belectricity\b|\bblackouts?\b|\binterconnector\b|\bfuel\s+oil\b|\blng\b|\boil\s+prices?\b|\bcrude\b|\bbrent\b|\bnatural\s+gas\b'),
    ('housing_property', r'στεγασ\w*|κατοικι\w*|ακινητ\w*|πολεοδομ\w*|οικοδομ\w*|ενοικι\w*|'
                         r'\bhousing\b|\bmortgages?\b|\brentals?\b|\bbuilding\s+permits?\b|\bproperty\b'),
    ('cybersecurity', r'κυβερνοεπιθεσ|χακαρ|παραβιασ\w*\s+(?:δεδομεν|συστηματ|ασφαλει)|'
                      r'\bransomware\b|\bcyber[- ]?attacks?\b|\bdata\s+breach\w*\b|\bsecurity\s+breach\w*\b|\bmalware\b|\bphishing\b|'
                      r'\bzero[- ]day\b|\bhacked\b|\bhackers?\b|\bstolen\s+crypto\b|\bcritical\s+vulnerabilit\w*'),
    ('macro_rates', r'επιτοκι\w*|πληθωρισ\w*|\bεκτ\b|κεντρικ\w*\s+τραπεζ\w*|ομολογ\w*|προυπολογισμ\w*|δασμ\w*|\bαεπ\b|'
                    r'\binterest\s+rates?\b|\binflation\b|\beuribor\b|\becb\b|\bfed\b|\bfederal\s+reserve\b|\bboe\b|\bbank\s+of\s+england\b|'
                    r'\bboj\b|\bbank\s+of\s+japan\b|\bcentral\s+bank\b|\bbond\s+yields?\b|\btreasury\s+yields?\b|\bmonetary\s+policy\b|'
                    r'\bstate\s+budget\b|\beu\s+budget\b|\btariffs?\b|\bgdp\b|\bsovereign\s+debt\b|\bcredit\s+ratings?\b|\bfitch\b|\bmoody\w*|\bpayrolls\b'),
    ('company_earnings', r'κερδ\w*|εσοδ\w*|καθοδηγ\w*|προστιμ\w*|εξαγορ\w*|συγχωνευσ\w*|μετοχ\w*|'
                         r'\bearnings\b|\bquarterly\s+results?\b|\bq[1-4]\b|\bfy\d{2,4}\b|\bguidance\b|\boutlook\b|\brevenue\b|\bprofit\w*\b|'
                         r'\bcapex\b|\bcapital\s+expenditure\b|\bsettlement\b|\bantitrust\b|\bftc\b|\bsec\b|\bdoj\b|\bbuyback\b|\bdividend\b|\bipo\b|'
                         r'\bmergers?\b|\bacquisitions?\b|\bbankrupt\w*\b|\binsolv\w*\b|\blayoffs?\b|\bshares?\s+(?:rise|rose|fell|fall|drop|jump|surge|plunge|up|down)\b'),
    ('tax_grants', r'φορολ\w*|φοροι|\bφπα\b|χορηγι\w*|επιδοτη\w*|αποζημιωσ\w*|\bcysec\b|\bsafe\b|'
                   r'\btax(?:es|ation)?\b|\bvat\b|\bgrants?\b|\bsubsid(?:y|ies)\b|\beu\s+funds?\b|\bcash\s+rules\b'),
    ('ai_tech', r'τεχνητη\s+νοημοσυνη|\bai\s+models?\b|\bchatbot\b|\bsemiconductor\w*\b|\bchip\s+exports?\b|\bcloud\b|\boutage\w*\b|'
                r'\bplatform\b|\bsoftware\b|\bapple\b|\bgoogle\b|\bmicrosoft\b|\bamazon\b|\bnvidia\b|\bmeta\b|\bmicron\b|\btsmc\b'),
    ('diplomacy_conflict', r'πολεμ\w*|εκεχειρ\w*|κυανοκραν\w*|πυραυλ\w*|κυρωσ\w*|εισβολ\w*|νεκρ\w*|'
                           r'τριμερ\w*|εθνικ\w*\s+συμβουλ\w*|αμυντικ\w*|οδοφραγματ\w*|κατεχομεν\w*|εκλογ\w*|'
                           r'\bwar\b|\bceasefire\b|\bpeacekeepers?\b|\bundof\b|\bmissiles?\b|\bsanctions?\b|\binvasion\b|\bairstrikes?\b|'
                           r'\bnato\b|\bunited\s+nations\b|\bsummit\b|\btreaty\b|\bdefen[cs]e\s+agreement\b|\bfree\s+trade\b|\belection\w*\b|\brunoff\b|\bresigns?\b|\bcollapse\b'),
    ('local_incident', r'τροχαι\w*|ατυχημ\w*|πασσαλ\w*|μικροατυχημ|φεστιβαλ|εκδηλωσ|συναυλ|'
                       r'\btraffic\s+accident\b|\bminor\s+crash\b|\bpole\b|\bfender\b|\bfestival\b|\bconcert\b|\bcafe\s+opens\b|\bwallpaper\b|\btips\b'),
)

_RESTORED_OR_MINOR = (
    r'power\s+restored|service\s+restored|services?\s+resume[sd]?|back\s+online|back\s+to\s+normal|'
    r'road\s+reopens?|reopened\s+after|fully\s+restored|no\s+disruption|minor\s+crash|traffic\s+pole|'
    r'fender\s+bender|minor\s+delay|traffic\s+accident|pole\s+crash|'
    r'αποκατασταθ\w*\s+(?:πληρως|η\s+ηλεκτροδοτηση|το\s+ρευμα|η\s+κυκλοφορια|η\s+βλαβη)|'
    r'επανηλθ\w*\s+(?:στο\s+κανονικο|η\s+ηλεκτροδοτηση|το\s+ρευμα)|'
    r'τροχαι\w*\s+ατυχημ|πασσαλ\w*\s+(?:της\s+)?αηκ|μικροατυχημ|μικροκαθυστερησ'
)

_MINOR_TRAFFIC_ONLY = (
    r'τροχαι\w*|ατυχημ\w*|πασσαλ\w*|traffic|minor\s+crash|fender\s+bender|pole\b|roadwork|pothole|'
    r'delay(?:ed|s)?\s+(?:on|near)\s+road|lane\s+clos(?:ed|ure)'
)

_GOSSIP_OR_ROUTINE = (
    r'\b(?:rumou?rs?|gossip|speculat\w*|linked\s+with|eyes\s+move|could\s+sign|could\s+join|'
    r'reportedly\s+interested|monitoring|plot(?:s|ting)?\s+move|war\s+chest|transfer\s+talk|'
    r'tips\b|how\s+to|wallpaper|dark\s+theme|recap|opinion|editorial|commentary)\b|'
    r'φημ\w*|σεναρι\w*|μεταγραφολογ\w*|ενδιαφερεται\s+για|αποψη|σχολιο|παρασκηνιο'
)

_SPORTS_CONFIRMED = (
    r'\b(?:official(?:ly)?|confirms?|confirmed|signs?|signed|announces?|announced|appointed|sacked|'
    r'fired|ruled\s+out|injury\s+update|suspension|suspended|match\s+report|beats?|defeats?|'
    r'wins?|won|draws?|drew|loses?|lost|qualifying|pole\s+position|grand\s+prix\s+result|'
    r'race\s+result|starting\s+xi|squad\s+announced|line-?up\s+confirmed|contract\s+extension)\b|'
    r'επισημ\w*|επιβεβαι\w*|ανακοινωσ\w*|υπεγραψ\w*|απελυσ\w*|αποδεσμευσ\w*|εκτος\s+αποστολ\w*|'
    r'νικησ\w*|ισοπαλ\w*|ηττηθ\w*|αποστολ\w*|ενδεκαδ\w*|προκριθ\w*|ανανεωσ\w*'
)

_SPORTS_PREP = (
    r'\b(?:preview|press\s+conference|ahead\s+of|pre-?match|team\s+news|build-?up|'
    r'fixture|must-?win|training\s+update|ready\s+for)\b|'
    r'διασκεψ\w*|πριν\s+(?:τον|την|το)\s+αγων|προετοιμασ\w*|αναμετρησ\w*'
)

_SCALE_6 = (
    r'\b(?:kills?|killed|deadly|mass\s+casualt\w*|invasion|war(?![- ]torn\b)(?!\s+(?:laws?|movies?|films?|games?|books?|memorial|veteran\w*))\b|earthquake|tsunami|pandemic|'
    r'(?:strike[sd]?|attack(?:s|ed)?|bomb(?:s|ed)?)\b.{0,90}\b(?:power plant|refinery|hospital|power grid)|'
    r'bank\s+collapse|sovereign\s+default|nationwide\s+outage|global\s+outage|load[- ]shedding|'
    r'port\s+strikes?|dockworkers?\s+strikes?|tankers?\s+hit\s+mines|critical\s+infrastructure|'
    r'state\s+of\s+emergency|declares?\s+emergency|grid\s+risk|power\s+cuts?\s+warn|major\s+blackout|'
    r'freez(?:es|ing)\s+.*imports?)\b|'
    r'αποκοπ\w*\s+φορτι|εκτακτ\w*\s+αναγκ|σεισμ\w*|νεκρ\w*|εισβολ\w*|κυανοκραν\w*|'
    r'\bπολεμ(?:οσ|ου|ο|οι|ων)\b(?!\s+(?:δησυ|ακελ|δηκο|δηλωσεων|τιμων|λεξεων))|πολεμικ\w*\s+επιχειρησ\w*|'
    r'λιμενεργατ\w*.*απεργ|απεργι\w*.*λιμενεργατ|παγων\w*.*εισαγωγ|κινδυν\w*.*διακοπ\w*\s+ρευμα|'
    r'δσμκ.*διακοπ\w*\s+ρευμα|επαρκει\w*.*ηλεκτρ|μπλακ\s*αουτ|χωρις\s+ρευμα.*χιλιαδ'
)

_SCALE_4 = (
    r'μοναδ\w*\s+αφαλατωσ|desalination plants?|προοπτικ\w* αναπτυξησ|economic growth forecast|'
    r'αποσυρ\w*.{0,35}επικινδυν|product safety recall|'
    r'\b(?:military|navy|army)\b.{0,65}\b(?:strike|attack)s?\b|'
    r'σενγκεν|schengen|παραβαση νομοθεσιασ απο (?:την? )?(?:αηκ|αρχη ηλεκτρισμου)|'
    r'\b(?:tighten\w*|ease\w*)\b.{0,40}\b(?:credit|loan|lending)\b|'
    r'\b(?:sanctions?|ceasefire|peacekeepers?|mandate|strait\s+of\s+hormuz|ransomware|'
    r'data\s+breach\w*|security\s+breach\w*|cyber[- ]?attacks?|millions?|billions?|thousands?|'
    r'evacuat\w*|free\s+trade|central\s+bank|ecb\b|boj\b|boe\b|federal\s+reserve|fed\b|'
    r'interest\s+rates?|inflation|earnings|quarterly\s+results?|q[1-4]\b|guidance|settlement|'
    r'antitrust|chip\s+exports?|outage\w*|critical\s+vulnerabilit\w*|zero[- ]day|war\s+laws?|shipping\s+disrupt|'
    r'trade\s+agreement|defen[cs]e\s+agreement|diplomatic\s+breakthrough|nuclear)\b|'
    r'εκατομμυρ\w*|χιλιαδ\w*|κυρωσ\w*|εκεχειρ\w*|τριμερ\w*|διακοπ\w*\s+ρευμα|'
    r'δασμ\w*|πληθωρισ\w*|επιτοκι\w*|κερδ\w*|εσοδ\w*|προστιμ\w*|κυβερνοεπιθεσ'
)

_SCALE_2 = (
    r'\b(?:budget|tax(?:es|ation)?|vat\b|grants?|subsid(?:y|ies)|housing|mortgages?|'
    r'building\s+permits?|eu\s+funds?|safe\b|credit\s+rating|fitch|court|ruling|injunction|'
    r'elections?|runoff|vote\b|summit|ratif\w*|talks?|diplomacy|memorandum|agreement|resigns?|'
    r'strategy|framework|bill\b|law\b|regulator\w*)\b|'
    r'προυπολογισμ\w*|φορολ\w*|χορηγι\w*|επιδοτη\w*|στεγασ\w*|αδει\w*\s+οικοδομ|'
    r'δικαστ\w*|αποφασ\w*|εκλογ\w*|κυρωσ\w*|βουλη|νομοσχεδι\w*|συμφωνι\w*|αποζημιωσ\w*|δανει\w*'
)

_ROUTINE_TECH_LAUNCH = (
    r'\b(?:launches?|unveils?|introduces?|adds?|joins?\s+.*pact|feature|wallpaper|'
    r'dark\s+theme|ai\s+model|chatbot|tips\b)\b'
)

_CYPRUS_EMERGENCY = (
    r'\b(?:earthquake|load[- ]shedding|power\s+cuts?|grid\s+risk|port\s+strikes?|'
    r'dockworkers?\s+strikes?|freez(?:es|ing)\s+.*imports?|emergency|evacuat\w*|'
    r'water\s+crisis|wildfire|flood\w*)\b|'
    r'σεισμ\w*|αποκοπ\w*\s+φορτι|διακοπ\w*\s+ρευμα|επαρκει\w*.*ηλεκτρ|δσμκ.*(?:κινδυν|προειδοπ|αποκοπ)|'
    r'λιμενεργατ\w*.*απεργ|απεργι\w*.*λιμενεργατ|παγων\w*.*εισαγωγ|εκτακτ\w*\s+αναγκ|πυρκαγι\w*|πλημμυρ\w*'
)

_CYPRUS_WALLET = (
    r'αφαλατωσ|desalination|στηριξ\w*.{0,24}(?:€|εκατομμυρ)|'
    r'αποσυρ\w*.{0,35}επικινδυν|product safety recall|'
    r'\b(?:grants?|tax(?:es|ation)?|vat\b|mortgages?|interest\s+rates?|euribor|cysec|'
    r'bank(?:ing)?\s+(?:rules?|compensation|supervision)|housing|building\s+permits?|'
    r'rents?|rentals?|fuel\s+prices?|electricity\s+tariff|state\s+budget|safe\b|lng\b|'
    r'interconnector|water\s+infrastructure|household loans?|lending criteria|ypsonas|subsidy|deadline)\b|'
    r'χορηγι\w*|φορολ\w*|φπα\b|δανει\w*|επιτοκι\w*|euribor|cysec|επιτροπ\w*\s+κεφαλαιαγορ|'
    r'αποζημιωσ\w*|στεγασ\w*|αδει\w*\s+οικοδομ|ενοικι\w*|καυσιμ\w*|τιμολογ\w*|'
    r'προυπολογισμ\w*|βασιλικ\w*|διασυνδεσ\w*|υψωνα|επιδοτη\w*|προθεσμ\w*|'
    r'απεργι\w*.*λιμεν|λιμενεργατ\w*|εισαγωγ\w*'
)

_CYPRUS_INSTITUTIONAL = (
    r'\b(?:parliament|house\s+ratif|national\s+council|cabinet|ministry|defence\s+agreement|'
    r'crossings?|occupied\s+areas|president|eu\s+budget|trilateral)\b|'
    r'βουλη|εθνικ\w*\s+συμβουλ|υπουργικ|αμυντικ\w*|οδοφραγματ\w*|κατεχομεν\w*|τριμερ\w*|προεδρ\w*'
)

_WORLD_CYPRUS_SPILLOVER = (
    r'\b(?:ecb\b|european\s+central\s+bank|euribor|eu\s+budget|eurozone|safe\b\s+(?:defence|loan)|'
    r'cyprus|greece|turkey|eastmed|eastern\s+mediterranean|strait\s+of\s+hormuz|oil\s+prices?|'
    r'brent|22nd\s+sanctions?|russia\s+sanctions?)\b|'
    r'εκτ\b|ευρωζων\w*|ευρωπαικ\w*\s+προυπολογισμ|κυπρ\w*|ελλαδ\w*|τουρκ\w*|ορμουζ|πετρελ\w*'
)

_MATERIAL_NOVELTY = (
    r'\b(?:confirms?|confirmed|announces?|announced|approves?|approved|ratif(?:y|ied|ies)|'
    r'signs?|signed|imposes?|imposed|seeks?\s+\$|files?\s+(?:suit|charges)|reports?\s+q[1-4]|'
    r'raises?\s+(?:guidance|forecast|outlook|rates?)|cuts?\s+(?:guidance|forecast|rates?)|'
    r'lowers?\s+(?:rate|forecast)|hikes?\s+rates?|resigns?|collapses?|hits?\s+mines|'
    r'strike\s+begins|freezes?|issues?\s+warning|load[- ]shedding|enacts?|suspends?|'
    r'shuts?\s+down|halts?|disrupts?|cripples?|paralyz\w*|injunction|wins?|loses?|kills?|killed|intercept\w*|downed)\b|'
    r'επιβεβαι\w*|εγκριν\w*|κυρωσ\w*|υπογραφ\w*|παραιτ\w*|προθεσμ\w*|επιβαλλ\w*|'
    r'παγων\w*|σε\s+εξελιξ\w*|αποκοπ\w*|προειδοποι\w*|νεκρ\w*|κατερριψ|παραλυ\w*|διακοπτ\w*'
)

_ROUTINE_FOLLOWUP = (
    r'\b(?:reacts?|reaction|weighs?|discusses?|talks?\s+continue|renews?\s+pledge|'
    r'urges?|calls?\s+for|warns?\s+again|follow-?up|reiterates?|repeats?|vows?\s+to\s+continue|'
    r'comment(?:s|ed)?\s+on|remarks?\s+on|says?\s+committed)\b|'
    r'αντιδρα\w*|συζητ\w*|επαναλαμβαν\w*|καλει\s+σε|σχολιαζ\w*|επιμεν\w*|δεσμευεται\s+να\s+συνεχισ'
)

_URGENCY_ACTIVE = (
    r'\b(?:today|tonight|tomorrow|deadline|expires?|in\s+progress|underway|ongoing|'
    r'active|imminent|warning|alert|urgent|emergency|load[- ]shedding|this\s+week)\b|'
    r'σημερα|αυριο|προθεσμ\w*|ληγει|σε\s+εξελιξ\w*|εκτακτ\w*|συναγερμ\w*|επειγ\w*|'
    r'αποκοπ\w*\s+φορτι|31\s+δεκεμβρι'
)

_EVIDENCE_FIGURES = re.compile(
    r'(?:€|\$|£)\s*\d|\d+(?:[.,]\d+)?\s*(?:%|percent|million|billion|bn|m\b|mw\b|gw\b|bps|'
    r'basis\s+points|ποσοστια|εκατ\w*|δισ\w*|χιλιαδ\w*|ευρω|δολαρ|μοναδ\w*|ημερ\w*|ωρες|ωρων)',
    re.I,
)
_EVIDENCE_ACTION = re.compile(
    r'\b(?:approved|enacted|effective\s+from|deadline|eligible|confirmed|decree|ruling|'
    r'injunction|signed|ratified|imposed|filed|announced|guidance|earnings|revenue|'
    r'resigned|with\s+effect\s+from)\b|'
    r'εγκριθηκ\w*|τεθηκ\w*\s+σε\s+ισχυ|προθεσμ\w*|δικαιουχ\w*|επιβεβαιωθ\w*|αποφασ\w*|'
    r'διαταγμ\w*|κυρωθηκ\w*|υπεγραφ\w*|ανακοινωθ\w*|παραιτηθ\w*|κατεθεσ\w*',
    re.I,
)
_EVIDENCE_QUALIFICATION = re.compile(
    r'\b(?:however|although|remains?\s+unclear|not\s+(?:yet\s+)?confirmed|conditional|'
    r'pending|could\s+change|subject\s+to|uncertainty)\b|'
    r'ωστοσο|παροτι|παραμενει\s+(?:αβεβαι|ασαφ)|δεν\s+(?:εχει\s+)?επιβεβαιωθ|υπο\s+προϋποθεσ|εκκρεμ',
    re.I,
)
_EVIDENCE_DOWNGRADE = re.compile(
    r'\b(?:fully\s+restored|service\s+restored|power\s+restored|false\s+alarm|no\s+disruption|'
    r'unconfirmed\s+report|unsubstantiated|denied\s+by|just\s+a\s+rumou?r|no\s+impact|'
    r'minor\s+incident|back\s+to\s+normal)\b|'
    r'διαψευστ\w*|αποκατασταθ\w*\s+πληρως|χωρις\s+συνεπει|δεν\s+επηρεαζ|ψευδης\s+συναγερμ|'
    r'ανεπιβεβαιωτ\w*|φημη\s+μονο|μικροεπεισοδι',
    re.I,
)
_MAJOR_TECH_DISRUPTION = re.compile(
    r'\b(?:global\s+outage|worldwide\s+outage|nationwide\s+outage|critical\s+vulnerabilit\w*|'
    r'massive\s+breach|data\s+breach|ransomware|millions?\s+of\s+users|billions?\s+of|'
    r'major\s+outage|cloud\s+outage|payment\s+outage|shutdown|chip\s+export\s+ban|'
    r'antitrust\s+ruling|breakup|regulator\w*\s+orders?)\b|'
    r'παγκοσμι\w*\s+διακοπ|μαζικ\w*\s+παραβιασ|εκατομμυρι\w*\s+χρηστ|κυβερνοεπιθεσ',
    re.I,
)


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value or '').casefold()) if not unicodedata.combining(c))


def military_escalation(value):
    """Specific military action, including a diplomatic report about it."""
    return bool(re.search(
        r'\b(?:air\s?strikes?|invasion|(?:military|missile|drone|naval|us|u\.s\.)\s+'
        r'(?:operations?|attacks?|strikes?|bombings?))\b|'
        r'\b(?:αεροπορικ|στρατιωτικ|πυραυλικ|αμερικανικ)\w*\s+'
        r'(?:πληγμ|επιθεσ|επιχειρησ|βομβαρδισμ)\w*|\b(?:εισβολη|βομβαρδισμ)\w*',
        normalized(value)))


def current_action_passages(excerpt):
    """Keep the timing and attribution in the same sentence as the action."""
    # Look near the top of the report. Exclude the last unit if the
    # window ends inside it, so a quoted qualification cannot be cut off.
    units = re.split(r'\n|\[…\]|(?<=[.!?·])\s+', excerpt[:1200])
    if len(excerpt) > 1200:
        units.pop()
    for passage in units:
        text = normalized(passage)
        if not military_escalation(text) or re.search(
                r'\b(?:19\d\d|funeral|memorial|anniversary|κηδει\w*|επετει\w*)\b', text):
            continue
        if re.search(r'\b(?:today|yesterday|tonight|(?:mon|tues|wednes|thurs|fri|satur|sun)day|'
                     r'said|announced|confirmed|σημερα|χθεσ|χτεσ|αποψε|ξημερωματα|'
                     r'ανακοινωσε|επιβεβαιωσε|δηλωσε|δευτερασ?|τριτησ?|τεταρτησ?|'
                     r'πεμπτησ?|παρασκευησ?|σαββατο|κυριακησ?)\b', text):
            yield passage.strip()


def world_priority(candidate):
    """Prioritize current action over a secondary mention of a past event."""
    if candidate['section'] != 'world':
        return 0
    rank = candidate.get('ranking') or {}
    excerpts = [ev.get('excerpt') or '' for ev in candidate['evidence']
                if ev.get('access') == 'article_excerpt' and ev.get('source')]
    if not excerpts or rank.get('evidence_delta', 0) <= -2:
        return 0
    if any(passage for text in excerpts for passage in current_action_passages(text)):
        return 3
    if ((candidate.get('impact_hint') or 0) >= 8 or military_escalation(candidate.get('title', ''))):
        return 2
    return int(bool(rank.get('exceptional')))


def words(text):
    return set(re.findall(r'[^\W\d_]{4,}', normalized(text))) - _STOP_WORDS


def canonical_url(url):
    p = urlsplit(str(url or ''))
    query = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith(('utm_', 'fbclid', 'gclid'))]
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip('/'), urlencode(query), ''))


def _parse_iso(value):
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt if dt.tzinfo is not None else None
    except ValueError:
        return None


def _is_wire(group_name):
    return normalized(group_name).strip() in WIRE_GROUPS


def reporting_groups(items, *, use_fetched=False, fetched=None):
    """Count distinct reporting chains collapsing all syndicated wire reprints of one agency."""
    seen = set()
    wire_seen = set()
    syndicated = 0
    for item in items:
        ev = (fetched or {}).get(item.get('url'), {}) if use_fetched else item
        if use_fetched and ev.get('access') != 'article_excerpt':
            continue
        group_name = (
            ((ev.get('source') or {}).get('reporting_group'))
            or ev.get('reporting_group')
            or item.get('reporting_group')
            or item.get('publisher')
            or ''
        ).strip()
        if not group_name:
            continue
        norm_group = normalized(group_name)
        is_syn = bool(ev.get('syndicated') or _is_wire(group_name))
        if is_syn:
            syndicated += 1
            wire_seen.add(norm_group)
        seen.add(norm_group)
    return len(seen), syndicated, sorted(wire_seen)


def topic_key(item):
    """Single mutually exclusive topic label used strictly for diversification."""
    if item.get('section') == 'sports':
        return 'sports_' + (item.get('sports_lane') or 'other')
    text = normalized(item.get('title') or '')
    for key, pattern in _TOPIC_RULES:
        if re.search(pattern, text):
            return key
    return 'other'


def _lead_item(group):
    return group[0] if isinstance(group, (list, tuple)) else group


def score_discovery(group, stories=(), at=None):
    """Compute explainable, non-double-counted pre-fetch score across 6 capped dimensions."""
    items = list(group) if isinstance(group, (list, tuple)) else [group]
    lead = items[0]
    title = normalized(lead.get('title') or '')
    excerpt_hint = normalized((lead.get('feed_excerpt') or '')[:350])
    combined = (title + ' ' + excerpt_hint).strip()
    section = lead.get('section') or 'world'
    tk = topic_key(lead)
    missing = []
    if not lead.get('published_at'):
        missing.append('published_at')
    if not lead.get('publisher'):
        missing.append('publisher')
    if not lead.get('reporting_group'):
        missing.append('reporting_group')
    if not lead.get('feed_excerpt'):
        missing.append('feed_excerpt')

    restored_or_minor = bool(re.search(_RESTORED_OR_MINOR, title))
    minor_traffic = bool(re.search(_MINOR_TRAFFIC_ONLY, title)) and not re.search(
        r'λιμεν|λιμαν|port|dockworker|shipping|ferry|airport|flight|αεροδρομ|πτησ', title
    )
    retrospective = bool(re.search(
        r'ιστορικο γεγονοσ|σαν σημερα|αναδρομη στο|on this day in|retrospective|'
        r'\bremembered (?:at|in|by|as)\b|\btributes? (?:paid|pour in) (?:to|for)\b', title))
    # A death mentioned in a court report or an animal incident does not
    # establish an active mass casualty event.
    secondary_casualties = bool(re.search(
        r'\b(?:life sentence|jail terms?|sentenced to|convicted of)\b|'
        r'(?:σκυλια|ζωα|σκυλοι)\s+νεκρ\w*', title))
    routine_tech = bool(re.search(_ROUTINE_TECH_LAUNCH, title)) and not re.search(_MAJOR_TECH_DISRUPTION, title) and not re.search(r'\b(?:military|missiles?|airstrikes?|strikes?|attacks?|army|navy)\b', title)
    gossip_or_routine = bool(re.search(_GOSSIP_OR_ROUTINE, title))

    reasons = []

    # 1. Scale (0..6, single tier - never stacks)
    scale = 0
    if section != 'sports':
        escalation = section == 'world' and not retrospective and military_escalation(combined)
        if not restored_or_minor and not minor_traffic and not secondary_casualties and (re.search(_SCALE_6, title) or escalation):
            scale = 6
            reasons.append('scale:major_crisis_or_critical_disruption')
        elif not restored_or_minor and not routine_tech and re.search(_SCALE_4, title):
            scale = 4
            reasons.append('scale:cross_border_or_material_event')
        elif not restored_or_minor and re.search(_SCALE_2, title):
            scale = 2
            reasons.append('scale:institutional_or_economic_decision')
        elif minor_traffic or restored_or_minor:
            scale = 0
            reasons.append('scale:minor_or_restored')

    # 2. Local / personal consequence (0..5, Cyprus reader focused)
    local_personal = 0
    if section == 'cyprus':
        if not restored_or_minor and not minor_traffic and re.search(_CYPRUS_EMERGENCY, title):
            local_personal = 5
            reasons.append('local_personal:cyprus_emergency_or_infrastructure')
        elif not restored_or_minor and not minor_traffic and re.search(_CYPRUS_WALLET, title):
            if not (re.search(r'τραπεζικ\w*\s+λογαριασμ|απατ', title) and not re.search(r'αποζημιωσ|εποπτ|νομοθεσ|ρυθμισ|επιτοκι|δανει', title)):
                local_personal = 4
                reasons.append('local_personal:direct_reader_wallet_or_limassol')
        elif not minor_traffic and re.search(_CYPRUS_INSTITUTIONAL, title):
            local_personal = 2
            reasons.append('local_personal:cyprus_institutional')
        elif lead.get('local_topics') and not minor_traffic and not restored_or_minor:
            local_personal = 2
            reasons.append('local_personal:cyprus_local_topic')
    elif section == 'world' and not restored_or_minor and re.search(_WORLD_CYPRUS_SPILLOVER, title):
        local_personal = 2
        reasons.append('local_personal:cyprus_eu_spillover')

    if retrospective:
        scale = local_personal = 0
        reasons = ['retrospective:historical_context']
        gossip_or_routine = True

    # 3. Material novelty (-2..4, single tier)
    novelty = 0
    baseline_hit = False
    if stories:
        t_words = words(title)
        for s in stories:
            hw = words(s.get('headline') or '')
            if len(t_words & hw) >= 3 and len(t_words & hw) / max(1, len(t_words | hw)) >= 0.30:
                baseline_hit = True
                break
    if section == 'sports':
        # Keep sports confirmation/gossip strictly in sports_confirmation (no double counting).
        novelty = 0
    elif restored_or_minor or gossip_or_routine or (re.search(_ROUTINE_FOLLOWUP, title) and not re.search(_MATERIAL_NOVELTY, title)):
        novelty = -2 if (gossip_or_routine or restored_or_minor) else 0
        reasons.append('novelty:restored_gossip_or_routine_followup')
    elif re.search(_MATERIAL_NOVELTY, title):
        novelty = 4 if not baseline_hit else 3
        reasons.append('novelty:material_change_baseline_update' if baseline_hit else 'novelty:material_change')
    elif baseline_hit and not minor_traffic:
        novelty = 1
        reasons.append('novelty:possible_baseline_followup')
    elif routine_tech:
        novelty = 0
        reasons.append('novelty:routine_tech_launch')
    elif re.search(_MATERIAL_NOVELTY, combined) and not minor_traffic:
        novelty = 2
        reasons.append('novelty:material_change_in_feed_excerpt')

    # 4. Urgency (0..3: freshness + active disruption/deadline)
    urgency = 0
    cutoff = _parse_iso(at) if isinstance(at, str) else at
    pub_dt = _parse_iso(lead.get('published_at'))
    if cutoff and pub_dt and pub_dt <= cutoff:
        age_hours = (cutoff - pub_dt).total_seconds() / 3600.0
        if age_hours <= 6:
            urgency += 2
            reasons.append('urgency:fresh_under_6h')
        elif age_hours <= 18:
            urgency += 1
            reasons.append('urgency:fresh_under_18h')
    if not restored_or_minor and not minor_traffic and re.search(_URGENCY_ACTIVE, title):
        urgency += 1
        reasons.append('urgency:active_or_deadline')
    urgency = min(3, urgency)

    # 5. Distinct non-syndicated reporting coverage (0..3)
    n_groups, syn_count, wire_groups = reporting_groups(items)
    if n_groups >= 3:
        distinct_coverage = 3
        reasons.append('distinct_coverage:3plus_groups')
    elif n_groups == 2:
        distinct_coverage = 2
        reasons.append('distinct_coverage:2_groups')
    else:
        distinct_coverage = 0
        if syn_count and len(items) > 1:
            reasons.append('distinct_coverage:wire_syndication_collapsed')

    # 6. Sports confirmation (-2..4, sports only)
    sports_confirmation = 0
    if section == 'sports':
        if re.search(_GOSSIP_OR_ROUTINE, title):
            sports_confirmation = -2
            reasons.append('sports:gossip_or_rumour')
        elif re.search(_SPORTS_CONFIRMED, title):
            sports_confirmation = 4
            reasons.append('sports:confirmed_club_or_match_news')
        elif re.search(_SPORTS_PREP, title):
            sports_confirmation = 2
            reasons.append('sports:match_preparation')

    # Note: major tech/cyber disruption or local emergency qualifies as exceptional.
    major_tech_exceptional = (
        section == 'world'
        and tk in ('ai_tech', 'cybersecurity')
        and not restored_or_minor
        and bool(re.search(_MAJOR_TECH_DISRUPTION, title))
        and scale >= 4
        and novelty >= 3
    )
    cyprus_exceptional = section == 'cyprus' and ((scale >= 6 and local_personal >= 4) or (local_personal >= 5 and scale >= 4))
    world_exceptional = section == 'world' and (scale >= 6 or major_tech_exceptional)
    exceptional = bool(cyprus_exceptional or world_exceptional)
    if exceptional:
        reasons.append('exceptional:protected_high_consequence')

    # Small bonus only for midday-only carry-over recovery inside evening without double counting.
    midday_recovery = 1 if (any(i.get('midday_only') for i in items) and not minor_traffic and not restored_or_minor) else 0
    if midday_recovery:
        reasons.append('recovery:midday_only_link')

    dimensions = {
        'scale': scale,
        'local_personal': local_personal,
        'novelty': novelty,
        'urgency': urgency,
        'distinct_coverage': distinct_coverage,
        'sports_confirmation': sports_confirmation,
    }
    total = sum(dimensions.values()) + midday_recovery
    return {
        'policy': POLICY,
        'total': total,
        'pre_fetch_score': total,
        'dimensions': dimensions,
        'reasons': reasons,
        'topic_key': tk,
        'exceptional': exceptional,
        'missing_metadata': missing,
        'distinct_reporting_groups': n_groups,
        'syndicated_count': syn_count,
        'wire_groups': wire_groups,
        'syndicated_only': bool(items) and syn_count == len(items),
        'tie_key': (lead.get('published_at') or '', canonical_url(lead.get('url') or '')),
    }


def score_evidence(group, fetched, pre_score, at=None):
    """Reassess a fetched candidate cluster using readable excerpt evidence."""
    items = list(group) if isinstance(group, (list, tuple)) else [group]
    usable = [
        fetched[i['url']]
        for i in items
        if i.get('url') in fetched and fetched[i['url']].get('access') == 'article_excerpt'
    ]
    if not usable:
        return {
            **pre_score,
            'evidence_delta': 0,
            'post_fetch_score': pre_score['total'],
            'adjustment_reasons': ['evidence:no_readable_excerpt'],
        }
    lead = usable[0]
    title = lead.get('title') or items[0].get('title') or ''
    excerpt_text = lead.get('excerpt') or ''
    delta = 0
    adj_reasons = []

    if _EVIDENCE_FIGURES.search(excerpt_text):
        delta += 1
        adj_reasons.append('evidence:quantified_figures')
    if _EVIDENCE_ACTION.search(excerpt_text):
        delta += 1
        adj_reasons.append('evidence:official_action_or_deadline')
    if len(excerpt_text) >= 450 and _EVIDENCE_QUALIFICATION.search(excerpt_text):
        delta += 1
        adj_reasons.append('evidence:substantive_with_qualifications')

    t_words = words(title)
    b_words = words(excerpt_text)
    if len(t_words) >= 4 and len(t_words & b_words) < 2:
        delta -= 2
        adj_reasons.append('evidence:headline_body_mismatch')
    elif len(excerpt_text.strip()) < 250:
        delta -= 1
        adj_reasons.append('evidence:thin_excerpt')

    if _EVIDENCE_DOWNGRADE.search(excerpt_text[:1200]):
        delta -= 2
        adj_reasons.append('evidence:restored_denied_or_unconfirmed_in_body')
    if lead.get('publication_conflict'):
        delta -= 1
        adj_reasons.append('evidence:publication_date_conflict')

    # Recompute distinct reporting groups using post-fetch resolved wire attributions.
    n_groups, syn_count, wire_groups = reporting_groups(items, use_fetched=True, fetched=fetched)
    new_distinct = 3 if n_groups >= 3 else (2 if n_groups == 2 else 0)
    old_distinct = pre_score['dimensions']['distinct_coverage']
    distinct_delta = new_distinct - old_distinct
    if distinct_delta != 0:
        adj_reasons.append(
            'evidence:wire_syndication_collapsed' if distinct_delta < 0 else 'evidence:independent_corroboration_confirmed'
        )
    elif lead.get('syndicated') and not pre_score.get('syndicated_only') and pre_score['dimensions']['distinct_coverage'] == 0:
        delta -= 1
        adj_reasons.append('evidence:post_fetch_wire_attribution')

    delta = max(-5, min(5, delta))
    dims = dict(pre_score['dimensions'])
    dims['distinct_coverage'] = new_distinct
    post_total = pre_score['total'] + distinct_delta + delta
    exceptional = bool(pre_score.get('exceptional')) and not ('evidence:restored_denied_or_unconfirmed_in_body' in adj_reasons or 'evidence:headline_body_mismatch' in adj_reasons)
    return {
        **pre_score,
        'dimensions': dims,
        'evidence_delta': delta,
        'distinct_coverage_delta': distinct_delta,
        'post_fetch_score': post_total,
        'total': post_total,
        'exceptional': exceptional,
        'distinct_reporting_groups': n_groups,
        'syndicated_count': syn_count,
        'wire_groups': wire_groups,
        'adjustment_reasons': adj_reasons,
    }


def order_sports(candidates):
    # Keep news positions and score order within each favourite lane.
    slots = [i for i, c in enumerate(candidates) if c['section'] == 'sports']
    seen = set()
    def priority(c):
        lane = c.get('sports_lane')
        confirmation = c['ranking']['dimensions']['sports_confirmation']
        first = lane in CORE_FAVOURITES and lane not in seen and confirmation >= 0
        if first:
            seen.add(lane)
        return (confirmation < 0, CORE_FAVOURITES.index(lane) if first else len(CORE_FAVOURITES))
    for i, item in zip(slots, sorted((candidates[i] for i in slots), key=priority)):
        candidates[i] = item


def sort_key(group, score, prior_urls):
    """Deterministic descending key (higher tuple = higher priority)."""
    lead = _lead_item(group)
    url = canonical_url(lead.get('url') or '')
    return (
        url not in prior_urls,
        score['total'],
        1 if score.get('exceptional') else 0,
        score['dimensions']['scale'],
        score['dimensions']['local_personal'],
        score['dimensions']['novelty'],
        score['dimensions']['urgency'],
        score['dimensions']['distinct_coverage'],
        lead.get('published_at') or '',
        url,
    )


def diversify_queue(scored_groups, max_per_group=2, max_per_topic=2, *, order=None):
    """Soft-cap reporting_group and topic_key so one angle or outlet cannot monopolize reads."""
    group_counts = Counter()
    topic_counts = Counter()
    first = []
    deferred = []
    for group, score in scored_groups:
        lead = _lead_item(group)
        rg = normalized(lead.get('reporting_group') or lead.get('publisher') or 'unknown')
        tk = score['topic_key']
        topic_cap = max_per_topic + 1 if score.get('exceptional') else max_per_topic
        if group_counts[rg] < max_per_group and topic_counts[tk] < topic_cap:
            first.append((group, score))
            group_counts[rg] += 1
            topic_counts[tk] += 1
        else:
            deferred.append((group, score))
    if order:
        order(first)
        order(deferred)
    return first + deferred


def _lane_best(sports_scored, lane):
    matches = [(g, s) for g, s in sports_scored if _lead_item(g).get('sports_lane', 'other') == lane]
    return matches[0] if matches else None


def plan_initial_allocation(scored_groups, *, news_led=True, max_requests=MAX_ARTICLE_REQUESTS, local_order=None):
    """Select initial pre-fetch queue and record deterministic reasons within max_requests."""
    def in_finance_lane(pair):
        lead, score = _lead_item(pair[0]), pair[1]
        if not news_led or not lead.get('finance_candidate'):
            return False
        if lead.get('section') == 'world' and score.get('exceptional'):
            return False
        if lead.get('section') == 'cyprus' and (lead.get('local_topics') or score['dimensions']['local_personal'] >= 4):
            return False
        return True

    finance = diversify_queue([p for p in scored_groups if in_finance_lane(p)], max_per_group=1, max_per_topic=2)
    finance_ids = {id(p[0]) for p in finance}
    cyprus = diversify_queue([p for p in scored_groups if _lead_item(p[0]).get('section') == 'cyprus'
                              and id(p[0]) not in finance_ids], order=local_order)
    world = diversify_queue([p for p in scored_groups if _lead_item(p[0]).get('section') == 'world' and id(p[0]) not in finance_ids])
    sports = [p for p in scored_groups if _lead_item(p[0]).get('section') == 'sports']

    cyprus_exc = [p for p in cyprus if p[1]['exceptional']]
    cyprus_ordered = cyprus_exc + [p for p in cyprus if p not in cyprus_exc]

    # Keep ordinary rolling totals available for spare reads and shortages.
    followups = [p for p in world if p[1].get('tally_followup') and not p[1]['exceptional']]
    world = [p for p in world if p not in followups]
    world_exc = [p for p in world if p[1]['exceptional']][:10]
    world_broad = [p for p in world if p not in world_exc and _lead_item(p[0]).get('topic') not in ('security', 'technology', 'markets-tech')]
    world_spec = [p for p in world if p not in world_exc and p not in world_broad]
    world_ordered = world_exc + world_broad + world_spec + followups

    world_target = min(10, max(5, len(world_exc))) if news_led else min(10, max(6, len(world_exc)))
    cyprus_target = 6
    finance_target = 3 if news_led else 0

    # Reserve at least 1 corroboration/repair slot on normal days; exceptional events can take it.
    reserve_after_news = max(0, max_requests - cyprus_target - world_target - finance_target)
    selected_pairs = []
    reasons = {}

    def pick(pair, reason):
        url = canonical_url(_lead_item(pair[0]).get('url') or '')
        if len(selected_pairs) >= max_requests or url in reasons:
            return False
        selected_pairs.append(pair)
        reasons[url] = reason
        return True

    # 1. Exceptional Cyprus and World events first (so emergencies & major tech survive exhaustion).
    for p in cyprus_exc[:cyprus_target]:
        pick(p, 'exceptional_cyprus_priority')
    for p in world_exc[:world_target]:
        pick(p, 'exceptional_world_or_tech_priority')

    # 2. Remaining Cyprus target (diversified by topic & reporting_group).
    for p in cyprus_ordered:
        if sum(_lead_item(x[0]).get('section') == 'cyprus' for x in selected_pairs) >= cyprus_target:
            break
        pick(p, 'cyprus_desk_ranked')

    # 3. Remaining World target (protecting broad world reporting + 1 specialist slot when non-exceptional).
    world_selected_count = lambda: sum(
        _lead_item(x[0]).get('section') == 'world' and id(x[0]) not in finance_ids for x in selected_pairs
    )
    if world_selected_count() < world_target:
        for p in world_broad:
            if world_selected_count() >= min(world_target, max(3, world_target - 1)):
                break
            pick(p, 'world_broad_ranked')
        for p in world_spec:
            if world_selected_count() >= world_target:
                break
            pick(p, 'world_specialist_ranked')
        for p in world_ordered:
            if world_selected_count() >= world_target:
                break
            pick(p, 'world_desk_ranked')

    # 4. Finance lane (only when news_led, distinct reporting_groups & topics first).
    for p in finance:
        if sum(id(x[0]) in finance_ids for x in selected_pairs) >= finance_target:
            break
        pick(p, 'finance_catalyst_ranked')

    # 5. Sports lanes: confirmed club news & match prep outrank gossip; gossip yields if budget is tight.
    sports_budget = max(0, max_requests - len(selected_pairs))
    if sports_budget > 0:
        core_slots = min(len(CORE_FAVOURITES), max(0, reserve_after_news, sports_budget))
        # Prioritize non-gossip core favourites first; optional lanes fill remaining room.
        core_candidates = []
        for lane in CORE_FAVOURITES:
            best = _lane_best(sports, lane)
            if best:
                core_candidates.append((lane, best))
        for lane, best in core_candidates:
            if best[1]['dimensions']['sports_confirmation'] < 0:
                continue  # Defer sports gossip to final fill so substantive news and confirmed sports win.
            if sum(_lead_item(x[0]).get('section') == 'sports' for x in selected_pairs) >= core_slots and len(selected_pairs) >= max_requests - 1:
                continue
            pick(best, f'sports_core_{lane}')
        # Leave 2 reserve slots for corroboration/repair before filling optional sports lanes.
        for lane in ('padel', 'football', 'other'):
            if len(selected_pairs) >= max_requests - 2:
                break
            best = _lane_best(sports, lane)
            if best and best[1]['dimensions']['sports_confirmation'] >= 0:
                pick(best, f'sports_optional_{lane}')

    return {
        'selected_pairs': selected_pairs,
        'reasons': reasons,
        'queues': {
            'cyprus': cyprus_ordered,
            'world': world_ordered,
            'finance': finance,
            'sports': sports,
        },
        'targets': {
            'cyprus': cyprus_target,
            'world': world_target,
            'finance': finance_target,
        },
        'finance_ids': finance_ids,
    }


def simulate_allocation(discovery_inventory, at=None, *, news_led=True, max_requests=MAX_ARTICLE_REQUESTS, cluster_fn=None, prior_urls=(), stories=()):
    """Offline pre-fetch allocation simulation from saved discovery_inventory (never infers excerpts)."""
    unique = {}
    for r in (discovery_inventory or []):
        if isinstance(r, dict) and r.get('url'):
            canon = canonical_url(r['url'])
            unique.setdefault(canon, {**r, 'url': canon})
    rows = list(unique.values())
    if not rows:
        return {'available': False, 'reason': 'empty_discovery_inventory'}
    prior = {canonical_url(u) for u in (prior_urls or ()) if u}
    if cluster_fn is not None:
        groups = cluster_fn(rows)
        for group in groups:
            group.sort(
                key=lambda item: (
                    not item.get('syndicated', False),
                    int(item.get('market_priority') or 0),
                    item.get('published_at') or '',
                    item.get('url') or '',
                ),
                reverse=True,
            )
    else:
        groups = [[row] for row in rows]
    scored = [(group, score_discovery(group, stories, at)) for group in groups]
    scored.sort(key=lambda pair: sort_key(pair[0], pair[1], prior), reverse=True)
    plan = plan_initial_allocation(scored, news_led=news_led, max_requests=max_requests)
    selected_urls = [canonical_url(p[0][0]['url']) for p in plan['selected_pairs']]
    selected_set = set(selected_urls)
    # Fill remaining budget with top unchosen distinct events deterministically.
    for group, _ in scored:
        if len(selected_urls) >= max_requests:
            break
        u = canonical_url(group[0]['url'])
        if u not in selected_set:
            selected_urls.append(u)
            selected_set.add(u)
            plan['reasons'][u] = 'budget_fill_ranked'
    orig_selected = {canonical_url(r['url']) for r in rows if r.get('decision') == 'selected' or r.get('fetched')}
    gained = sorted(selected_set - orig_selected)
    dropped = sorted(orig_selected - selected_set)
    notes = ['Unfetched inventory URLs remain unknown_unfetched; no article body quality inferred.']
    if cluster_fn is None:
        notes.append('No clustering applied; each URL treated as a distinct event.')
    if not prior:
        notes.append('Baseline prior URLs unavailable or empty in sealed pack.')
    return {
        'available': True,
        'budget': max_requests,
        'clusters_count': len(groups),
        'clustering_applied': cluster_fn is not None,
        'prior_urls_applied': bool(prior),
        'selected_count': len(selected_urls),
        'selected_urls': selected_urls,
        'gained_vs_recorded': gained,
        'dropped_vs_recorded': dropped,
        'excerpt_note': ' '.join(notes),
        'selection_reasons': plan['reasons'],
    }
