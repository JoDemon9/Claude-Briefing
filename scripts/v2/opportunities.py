"""DEC-007: evidence-backed opportunities, with explicit application stages/dates."""
from datetime import datetime,date
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ZONE=ZoneInfo('Asia/Nicosia')
STATUS={'open':'Δέχεται αιτήσεις','upcoming':'Ανοίγει σύντομα','closed':'Έκλεισε','proposed':'Πρόταση · δεν ισχύει ακόμη','needs_verification':'Χρειάζεται επιβεβαίωση'}
KIND={'grant':'Χρηματοδότηση','benefit':'Παροχή','legal_right':'Δικαίωμα / φορολογικό όφελος'}
GREEK_MONTHS={
    'ιανουαριου':1,'ιανουαριος':1,'φεβρουαριου':2,'φεβρουαριος':2,
    'μαρτιου':3,'μαρτιος':3,'απριλιου':4,'απριλιος':4,
    'μαιου':5,'μαιος':5,'μαϊου':5,'μαϊος':5,
    'ιουνιου':6,'ιουνιος':6,'ιουλιου':7,'ιουλιος':7,
    'αυγουστου':8,'αυγουστος':8,'σεπτεμβριου':9,'σεπτεμβριος':9,
    'οκτωβριου':10,'οκτωβριος':10,'νοεμβριου':11,'νοεμβριος':11,
    'δεκεμβριου':12,'δεκεμβριος':12,
}
_ACCENTS=str.maketrans('άέήίόύώΐΰΆΈΉΊΌΎΏ','αεηιουωιυΑΕΗΙΟΥΩ')


def _strip_accents(text):
    return (text or '').translate(_ACCENTS).casefold()


def parse_greek_dates(text, default_year):
    """Extract (date, raw_span) pairs for Greek day-month phrases like '4 Νοεμβρίου'."""
    norm=_strip_accents(text)
    results=[]
    for m in re.finditer(r'\b(\d{1,2})\s+([α-ω]+)(?:\s+(\d{4}))?\b', norm):
        month=GREEK_MONTHS.get(m.group(2))
        if not month:
            continue
        day=int(m.group(1))
        year=int(m.group(3)) if m.group(3) else default_year
        try:
            results.append((date(year, month, day), m.group(0)))
        except ValueError:
            continue
    return results


def expired_at(record, edition_date):
    """Return True if a record's ISO deadline or Greek 'next deadline' text is before edition_date."""
    if not edition_date:
        return False
    ref=date.fromisoformat(edition_date[:10])
    due=record.get('deadline')
    if due:
        due_date=date.fromisoformat(due[:10]) if len(due)==10 else instant(due).astimezone(ZONE).date()
        if due_date<ref:
            return True
    # Check Greek 'επόμενη ... <day> <month>' or deadline_note phrases against edition_date
    verified_year=ref.year
    if record.get('verified_at'):
        try:
            verified_year=instant(record['verified_at']).astimezone(ZONE).year
        except ValueError:
            pass
    for field in ('title','deadline_note'):
        txt=record.get(field) or ''
        if field=='title' or 'επομενη' in _strip_accents(txt):
            for dt_val,_ in parse_greek_dates(txt, verified_year):
                if dt_val<ref:
                    return True
    return False


def demote_expired(record, edition_date):
    """Demote an expired open/upcoming opportunity to non-actionable needs_verification."""
    if expired_at(record, edition_date) and record.get('status') in ('open','upcoming'):
        record['status']='needs_verification'
        record['review_due']=True
        title=record.get('title') or ''
        if 'επομενη' in _strip_accents(title):
            cleaned=re.sub(r'\s*[:·-]\s*επόμενη[^·|]*$','',title,flags=re.I).strip()
            if cleaned:
                record['title']=cleaned
        record['action']='Η προθεσμία του καταχωρισμένου γύρου έχει παρέλθει· απαιτείται επανέλεγχος της επίσημης σελίδας πριν από οποιαδήποτε ενέργεια.'
        record['deadline_note']='Η καταχωρισμένη προθεσμία έχει παρέλθει· απαιτείται επιβεβαίωση νέου γύρου από την επίσημη πηγή.'
        if 'change_note' in record:
            record['change_note']='Απαιτείται επανέλεγχος της επίσημης σελίδας· η προηγούμενη καταχωρισμένη προθεσμία έχει παρέλθει.'
    return record

def instant(value):
    moment=datetime.fromisoformat(value.replace('Z','+00:00'))
    if moment.tzinfo is None:raise ValueError('Opportunity times require an explicit UTC offset')
    return moment

def validate(records, edition_date=None):
    if len({r['id'] for r in records})!=len(records):raise ValueError('Duplicate opportunity ID')
    for r in records:
        checked=instant(r['verified_at'])
        if not any(s['kind']=='primary' and s['access']=='read' and s.get('used_for_claims') and s.get('retrieved_at') for s in r['sources']):
            raise ValueError('Opportunity requires a read primary source with retrieval time')
        for source in r['sources']:
            if source.get('retrieved_at') and instant(source['retrieved_at'])>checked:raise ValueError('Verification cannot predate source retrieval')
        deadline=r['deadline']
        if (r['deadline_type']=='fixed')!=bool(deadline):raise ValueError('Fixed deadlines require a date; rolling/unknown must not invent one')
        if deadline:
            expired=(instant(deadline)<checked) if len(deadline)>10 else (date.fromisoformat(deadline)<checked.astimezone(ZONE).date())
            if expired and r['status'] in ('open','upcoming'):raise ValueError('Expired call cannot be open at verification')
        if edition_date and r['status'] in ('open','upcoming') and expired_at(r, edition_date):
            raise ValueError('Expired opportunity cannot remain open/upcoming for edition date')
        opens=r['opens_at']
        if opens:
            future=(instant(opens)>checked) if len(opens)>10 else (date.fromisoformat(opens)>checked.astimezone(ZONE).date())
            if future and r['status']=='open':raise ValueError('Future call is not yet open')
            if not future and r['status']=='upcoming':raise ValueError('Opening date has passed; verify status')
            if deadline:
                if len(opens)==len(deadline)==10:
                    if opens>deadline:raise ValueError('Opening is after deadline')
                elif len(opens)>10 and len(deadline)>10 and instant(opens)>instant(deadline):raise ValueError('Opening is after deadline')
        url=r['application_url']
        if url and (urlsplit(url).scheme!='https' or not urlsplit(url).hostname or urlsplit(url).username):raise ValueError('Unsafe application URL')
        if bool(url)!=(r['application_kind']!='none'):raise ValueError('Application link kind mismatch')
        if r['status'] in ('open','upcoming') and not url:raise ValueError('Actionable calls need an official form or instructions')

OFFICIAL_HOSTS={'www.industry.gov.cy','www.businessincyprus.gov.cy','eic.ec.europa.eu',
                'sme-vat-rules.ec.europa.eu','www.erasmus-entrepreneurs.eu'}


def review_queue(items,client):
    """Keep a private change signal. HTTP availability can never renew an award."""
    import hashlib
    from bs4 import BeautifulSoup
    pending={}
    for item in items:
        record=item['record']
        if not item['review']['due'] or record['status']=='closed':
            continue
        url=next((s['url'] for s in record['sources'] if s.get('kind')=='primary'
                  and urlsplit(s['url']).scheme=='https' and urlsplit(s['url']).hostname in OFFICIAL_HOSTS),None)
        if url:pending[record['id']]=url
    pages=client.many(list(dict.fromkeys(pending.values()))[:5]) if pending else {}
    results=[]
    for key,url in pending.items():
        page=pages.get(url,{})
        text=BeautifulSoup(page.get('text') or '','html.parser').get_text(' ',strip=True)
        readable=page.get('status')=='available' and bool(text)
        results.append(dict(id=key,url=url,checked_at=page.get('retrieved_at'),
                            status='review_required' if readable else 'unavailable',
                            text_sha256=hashlib.sha256(text.encode()).hexdigest() if readable else None))
    return results


def collect(bundles):
    records={}
    for e,_ in bundles:
        for r in (e.get('opportunities') or []):
            previous=records.get(r['id'])
            if previous is None or instant(r['verified_at'])>=instant(previous['verified_at']):records[r['id']]=r
    return sorted(records.values(),key=lambda r:(r['deadline'] or '9999',r['id']))

def dossier(b,edition,articles,records,day=False):
    """Index the reviewed stories. Only verified open calls can prompt action."""
    news=b.load_module('news_digest')
    articles=articles or []
    records=records or []
    links=[]
    for article in articles:
        section=(article.get('daily') or {}).get('section')
        if not section:
            cat=article.get('category','')
            section='cyprus' if cat in ('Κύπρος','Πρώτο θέμα') else 'world' if cat=='Διεθνή' else 'other'
        if section!='cyprus':
            continue
        headline=article.get('headline') or ''
        url=article.get('url') or ''
        topics=news.local_topics(headline)
        if not topics or (not day and article.get('change_status')=='UNCHANGED') or not url:
            continue
        label=topics[0]
        links.append('<li><span class="dossier-topic-tag">'+b.esc(label)+'</span> <a href="../'+b.esc(url)+'">'+b.esc(headline)+'</a></li>')
    if records:
        validate(records)
    published_at=edition.get('published_at')
    at=instant(published_at) if published_at else None
    deadlines=[]
    watch=[]
    for r in records:
        if (at and not r.get('review_due') and r.get('status')=='open' and r.get('deadline')
                and not expired_at(r, edition.get('date')) and instant(r['verified_at'])<=at):
            due=r['deadline']
            expired=(date.fromisoformat(due)<at.astimezone(ZONE).date() if len(due)==10 else instant(due)<=at)
            if not expired:
                deadlines.append(r)
                continue
        watch.append(r)
    badge_text=f'{len(deadlines)} ενεργές προθεσμίες' if len(deadlines)!=1 else '1 ενεργή προθεσμία'
    badge='<span class="dossier-badge'+(' dossier-badge-muted' if not deadlines else '')+'">'+badge_text+'</span>'
    weather_summary=''
    for panel in (edition.get('panels') or []):
        if panel.get('id')=='weather' and panel.get('paragraphs'):
            weather_summary='<div class="dossier-weather"><strong>Λεμεσός · Καιρός:</strong> '+b.esc(panel['paragraphs'][0])+'</div>'
            break
    html='<section class="edition-panel opportunities personal-dossier" id="opportunities"><div class="sectionhead"><h2>'+b.emblem('info')+'Ο φάκελός μου</h2>'+badge+'</div>'
    html+=('<div data-follow-panel hidden><details class="follow-choices"><summary>Επιλογή θεμάτων και προγραμμάτων</summary>'
           '<p>Οι επιλογές αποθηκεύονται μόνο σε αυτό το πρόγραμμα περιήγησης. Δεν στέλνονται ειδοποιήσεις.</p>'
           '<div data-follow-options></div><button type="button" data-follow-clear>Διαγραφή επιλογών</button></details>'
           '<p role="status" data-follow-status></p><div data-follow-list hidden></div></div>')
    if weather_summary:
        html+=weather_summary
    html+='<div class="dossier-layout"><div class="dossier-topics"><h3>Κυπριακές εξελίξεις που σε αφορούν</h3>'
    if links:
        html+='<ul class="dossier-topic-list">'+''.join(links)+'</ul>'
    else:
        html+='<p class="muted">Δεν υπάρχουν νέες τοπικές αναφορές στα θέματα του φακέλου σε αυτή την έκδοση.</p>'
    html+='</div><div class="dossier-deadlines"><h3>Τι να κάνω · ενεργές προθεσμίες</h3>'
    if deadlines:
        html+=render(b,deadlines,cards_only=True)
    else:
        html+='<p class="muted">Δεν έχει επιβεβαιωθεί ενεργή προθεσμία για αυτή την έκδοση.</p>'
    html+='</div></div>'
    if watch:
        def _watch_row(r):
            title=r.get('title','')
            due=r['deadline']
            is_exp=expired_at(r, edition.get('date')) or (at and due and len(due)>10 and instant(due)<=at)
            if is_exp and 'επομενη' in _strip_accents(title):
                cleaned=re.sub(r'\s*[:·-]\s*επόμενη[^·|]*$','',title,flags=re.I).strip()
                if cleaned:
                    title=cleaned
            status_label=('Έληξε · απαιτείται επανέλεγχος' if is_exp else
                          'Απαιτείται επανέλεγχος' if r.get('review_due') and r.get('status') in ('open','upcoming') else
                          STATUS.get(r.get('status',''),'Προς έλεγχο'))
            if r['status']=='closed':
                status_label=STATUS['closed']
            elif r.get('status')=='open' and not r.get('review_due') and not is_exp:
                status_label='Χωρίς επιβεβαιωμένη ενεργή προθεσμία'
            source=next(s for s in r['sources'] if s['kind']=='primary' and s['access']=='read' and s.get('used_for_claims'))
            check=b.stamp(r['verified_at'], 'Asia/Nicosia')
            key=b.esc(r['id'])
            return (f'<li id="opportunity-{key}" data-follow-program="{key}"><strong data-program-title>'+b.esc(title)+
                    '</strong> · <span data-program-status>'+b.esc(status_label)+'</span>'
                    '<p>Τελευταίος έλεγχος <time datetime="'+b.esc(r['verified_at'])+'">'+check+'</time></p>'
                    '<p>Κατά τον έλεγχο · '+b.esc(r['eligibility'])+'</p>'
                    '<p>Η σημερινή επιλεξιμότητα δεν έχει επιβεβαιωθεί.</p>'
                    '<a href="'+b.esc(source['url'])+'" rel="noopener noreferrer">Επίσημη πηγή · '+b.esc(source['publisher'])+' ↗</a></li>')
        watch_items=''.join(_watch_row(r) for r in watch)
        html+='<details class="opportunity-watch"><summary>Παρακολούθηση προγραμμάτων και αρχείο ('+str(len(watch))+')</summary><ul class="dossier-watch-list">'+watch_items+'</ul></details>'
    return html+'</section>'


def render(b, records, cards_only=False):
    if not records:return ''
    validate(records)
    def card(r):
        def timing(value):
            if len(value)==10:return date.fromisoformat(value).strftime('%d/%m/%Y')+' · ώρα μη δημοσιευμένη'
            return instant(value).astimezone(ZONE).strftime('%d/%m/%Y · %H:%M')+' Κύπρου'
        due=timing(r['deadline']) if r['deadline'] else 'Συνεχής υποβολή' if r['deadline_type']=='rolling' else 'Δεν έχει επιβεβαιωθεί ημερομηνία'
        link=('<a class="opportunity-apply" href="'+b.esc(r['application_url'])+'" rel="noopener noreferrer">'+('Επίσημη αίτηση ↗' if r['application_kind']=='form' else 'Επίσημη διαδικασία ↗')+'</a>') if r['application_url'] and not r.get('review_due') else ''
        rows=[('Ποιον αφορά',r['eligibility']),('Τι προσφέρει',r['support'])]
        if r['opens_at']:rows.append(('Έναρξη',timing(r['opens_at'])))
        rows.extend([('Προθεσμία αίτησης',due),('Όροι προθεσμίας',r['deadline_note']),('Επόμενο βήμα',r['action'])])
        status = 'Παλιότερη ενημέρωση · απαιτείται επανέλεγχος' if r.get('review_due') else STATUS[r['status']]
        follow=' data-follow-program="'+b.esc(r['id'])+'" data-current-call' if cards_only else ''
        return '<article class="opportunity-card" id="opportunity-'+b.esc(r['id'])+'"'+follow+'><p class="opportunity-type">'+b.esc(KIND[r['kind']])+' · '+b.esc(r['jurisdiction'])+'</p><h3>'+b.esc(r['title'])+'</h3><p class="opportunity-status">'+b.esc(status)+' <small>κατά τον έλεγχο '+b.stamp(r['verified_at'],'Asia/Nicosia')+'</small></p><p>'+b.esc(r['summary'])+'</p><dl>'+''.join('<div><dt>'+label+'</dt><dd>'+b.esc(value)+'</dd></div>' for label,value in rows)+'</dl>'+link+b.source_disclosure(r['sources'],'Επίσημες πηγές')+'</article>'
    if cards_only:
        return '<div class="opportunities-grid">'+''.join(card(r) for r in sorted(records,key=lambda r:r['deadline']))+'</div>'
    active=[r for r in records if r['status'] in ('open','upcoming') and not r.get('review_due')]
    watch=[r for r in records if r not in active]
    html='<section class="edition-panel opportunities" id="opportunities"><div class="sectionhead"><h2>Πραγματική Οικονομία, Ακίνητα &amp; Θεσμικό Ραντάρ</h2></div><p>Χρηματοδότηση για επιχειρήσεις, παροχές για νοικοκυριά, ακίνητα και δικαιώματα από Κύπρο και ΕΕ. Δες κριτήρια, επίσημη διαδικασία και προθεσμίες· η επιλεξιμότητά σου δεν έχει αξιολογηθεί.</p><div class="opportunities-grid">'+''.join(card(r) for r in active[:3])+'</div>'
    if len(active)>3:html+='<details class="more-opportunities"><summary>Περισσότερες ενεργές δυνατότητες ('+str(len(active)-3)+')</summary><div class="opportunities-grid">'+''.join(card(r) for r in active[3:])+'</div></details>'
    if watch:html+='<details class="opportunity-watch"><summary>Παρακολούθηση: κλειστές προσκλήσεις και προτάσεις ('+str(len(watch))+')</summary><div class="opportunities-grid">'+''.join(card(r) for r in watch)+'</div></details>'
    return html+'</section>'
