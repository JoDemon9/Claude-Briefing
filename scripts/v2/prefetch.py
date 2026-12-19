"""Full instrument inventory and Limassol weather, without model inference."""
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import importlib.util
import io
import json
import math
from pathlib import Path
import re
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup


def module(name):
    spec=importlib.util.spec_from_file_location('prefetch_'+name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


HTTP=module('prefetch_http')
US=module('us_session')
ALIASES={'eurusd':'EURUSD=X','brent':'BZ=F'}
ECB={'ecb-deposit':'DFR','ecb-mro':'MRR_FR','ecb-mlf':'MLFR'}
ECB_RSS='https://www.ecb.europa.eu/rss/press.html'
EURIBOR={'euribor-3m':('2','3'), 'euribor-6m':('3','6'), 'euribor-12m':('4','12')}
CSE='https://www.cse.com.cy/en-GB/regulated-market/market-indices/'
CSE_FALLBACK='https://www.stockwatch.com.cy/en/stockexchange/cse'
WEATHER='https://api.open-meteo.com/v1/forecast?latitude=34.68&longitude=33.04&current=temperature_2m,precipitation,weather_code,wind_speed_10m&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=UTC&timeformat=unixtime&forecast_days=2'
WEATHER_FALLBACK='https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=34.68&lon=33.04'
HOSTS={'query1.finance.yahoo.com','data-api.ecb.europa.eu','www.ecb.europa.eu','www.euribor-rates.eu','www.cse.com.cy','www.stockwatch.com.cy','api.open-meteo.com','api.met.no'}


def ecb_fallback_endpoint(instrument):
    return 'https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.'+ECB[instrument]+'.LEV?lastNObservations=5&format=csvdata'


def endpoint(instrument):
    if instrument in ECB:
        return 'https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.'+ECB[instrument]+'.LEV?lastNObservations=1&format=csvdata'
    if instrument in EURIBOR:
        number, months=EURIBOR[instrument]
        return f'https://www.euribor-rates.eu/en/current-euribor-rates/{number}/euribor-rate-{months}-months/'
    if instrument == 'cse':
        return CSE
    return 'https://query1.finance.yahoo.com/v8/finance/chart/'+quote(ALIASES.get(instrument,instrument),safe='')+'?interval=1d&range=5d'


def finite(value):
    return type(value) in (int,float) and math.isfinite(value)


def euribor_fixing(html, instrument):
    """The English provider's daily table uses day/month/year, then percent."""
    soup=BeautifulSoup(html,'html.parser')
    heading=soup.find('h1')
    months=EURIBOR[instrument][1]
    if heading and not re.search(rf'\b{months}\s+months?\b',heading.get_text(' ',strip=True),re.I):
        raise ValueError('tenor_mismatch')
    table=soup.find('table')
    if not table:
        raise ValueError('missing_table')
    points={}
    for tr in table.select('tr'):
        cells=[' '.join(c.stripped_strings) for c in tr.select('td')]
        if not cells:
            continue
        if len(cells)!=2:
            raise ValueError('invalid_row')
        date,rate=cells
        try:
            if not re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}',date):
                raise ValueError
            day=datetime.strptime(date,'%d/%m/%Y').date()
        except ValueError:
            raise ValueError('invalid_fixing_date') from None
        match=re.fullmatch(r'([+-]?\d+[.,]\d+)\s*%',rate)
        if not match:
            raise ValueError('invalid_rate')
        value=float(match[1].replace(',','.'))
        if day in points and points[day]!=value:
            raise ValueError('conflicting_fixing')
        points[day]=value
    if not points:
        raise ValueError('missing_fixing')
    day=max(points)
    return day.isoformat(),points[day]


def parse_quote(item,row,at,diagnostics=None):
    result={**item,'value':None,'change_pct':None,'quoted_at':None,'status':'unavailable','sources':[]}
    instrument=item['instrument']

    def unavailable(reason):
        if diagnostics is not None:
            diagnostics[instrument]=reason
        return {**result,'change_pct':None}

    try:
        if row.get('status') != 'available':
            return unavailable('transport: '+row.get('reason','unavailable'))
        if instrument in ECB:
            rows=list(csv.DictReader(io.StringIO(row['text'])))
            retrieved_dt=datetime.fromisoformat(row['retrieved_at'].replace('Z','+00:00'))
            limit_date=min(at,retrieved_dt).date().isoformat()
            eligible=[r for r in rows if r.get('TIME_PERIOD') and r['TIME_PERIOD']<=limit_date]
            point=max(eligible,key=lambda r:r['TIME_PERIOD']) if (len(rows)>1 and eligible) else (rows[0] if len(rows)>1 else rows[-1])
            value=float(point['OBS_VALUE']); stamp=point['TIME_PERIOD']
            publisher='ECB Data Portal'; status='reference'
        elif instrument == 'cse' and row['url']==CSE_FALLBACK:
            text=BeautifulSoup(row['text'],'html.parser').get_text(' ',strip=True)
            index=re.search(r'GENERAL INDEX CSE:\s*([\d,]+\.\d+)\s*\(([+-]?[\d.]+)%\)',text)
            dated=re.search(r'Last Update:\s*(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2})',text)
            if not index or not dated:
                return result
            value=float(index[1].replace(',',''));result['change_pct']=float(index[2])
            stamp=datetime.strptime(dated[1],'%d/%m/%Y %H:%M').replace(tzinfo=ZoneInfo(item['market_timezone'])).isoformat()
            publisher='StockWatch · ΧΑΚ (καθυστέρηση 15 λεπτών)';status='delayed'
        elif instrument in EURIBOR:
            if row['url']!=endpoint(instrument):
                return unavailable('tenor_mismatch')
            try:
                stamp,value=euribor_fixing(row['text'],instrument)
            except ValueError as error:
                return unavailable(str(error))
            publisher='Euribor Rates'; status='reference'
        elif instrument == 'cse':
            soup=BeautifulSoup(row['text'],'html.parser'); found=[]
            for tr in soup.select('tr'):
                cells=[' '.join(c.get_text(' ',strip=True).split()) for c in tr.select('td')]
                if not cells:
                    continue
                dates=re.findall(r'\b(20\d{2}-\d{2}-\d{2})\b',' '.join(cells))
                if not dates:
                    dates=[datetime.strptime(d,'%m/%d/%Y').date().isoformat() for d in re.findall(r'\b\d{1,2}/\d{1,2}/20\d{2}\b',' '.join(cells))]
                if re.search(r'general index|γενικ', ' '.join(cells),re.I) and dates:
                    # A number without the provider's observation date is never a quote.
                    numbers=re.findall(r'(?<![\d-])(\d+[.,]\d+)(?![\d-])',' '.join(cells[1:]))
                    if numbers:
                        found.append((dates[0],float(numbers[0].replace(',','.'))))
            day,value=sorted(found)[-1]; stamp=day
            publisher='Cyprus Stock Exchange'; status='reference'
        else:
            chart=HTTP.data(row)['chart']['result'][0]
            meta=chart['meta']
            if meta['symbol'] != ALIASES.get(instrument,instrument) or meta['currency'] != item['currency']:
                return result
            value=meta['regularMarketPrice']; timestamp=meta['regularMarketTime']
            if not finite(timestamp):
                return result
            stamp=datetime.fromtimestamp(timestamp,timezone.utc).isoformat(); publisher='Yahoo Finance'; status='delayed'
            previous=meta.get('regularMarketPreviousClose',meta.get('previousClose'))
            reported_change=meta.get('regularMarketChangePercent')
            if finite(reported_change):
                result['change_pct']=reported_change
            elif finite(previous) and previous>0 and finite(value):
                result['change_pct']=round((value/previous-1)*100,4)
            if item['asset_class']=='equity':
                result['session']='regular'
                # Compare like-for-like. A chart-window baseline or an unadjusted
                # split cannot establish a large daily move.
                if finite(previous) and previous>0 and finite(reported_change) and finite(value):
                    calculated=(value/previous-1)*100
                    if abs(calculated-reported_change)>.1:
                        result['change_pct']=None
                splits=chart.get('events',{}).get('splits',{})
                if not finite(reported_change) and any(finite(s.get('date')) and abs(timestamp-s['date'])<86400 for s in splits.values()):
                    result['change_pct']=None
                period=meta.get('currentTradingPeriod',{}).get('regular',{})
                if (finite(period.get('start')) and finite(period.get('end')) and
                        period['start']<=timestamp<=period['end']+900 and at.timestamp()>period['end']+900):
                    # A finished provider period can still contain a stale intraday trade.
                    if item.get('market_timezone') == 'America/New_York':
                        try:
                            close=US.closing_time(datetime.fromtimestamp(timestamp,US.NY).date())
                        except US.CalendarUnavailable as error:
                            return unavailable(str(error))
                        if close and period['end']==close.timestamp() and timestamp>=period['end']:
                            status='previous_close'
                    else:
                        status='previous_close'
                # Some providers return extended-session fields in the same response.
                # Prefer only a real newer, non-future observation; never infer one.
                extended=[]
                for key in ('pre','post'):
                    price,when=meta.get(key+'MarketPrice'),meta.get(key+'MarketTime')
                    if (finite(price) and price>0 and finite(when) and timestamp<when<=at.timestamp()
                            and when<=datetime.fromisoformat(row['retrieved_at']).timestamp()):
                        extended.append((when,price,key))
                if extended and finite(value) and value>0:
                    when,price,session=max(extended)
                    result['change_pct']=round((price/value-1)*100,4)
                    result['session']=session
                    value=price;stamp=datetime.fromtimestamp(when,timezone.utc).isoformat();status='delayed'
        if not finite(value) or (item['asset_class']!='rate' and value<=0):
            return unavailable('invalid_value')
        observed=datetime.fromisoformat(stamp)
        if observed.tzinfo is None:
            observed=observed.replace(tzinfo=timezone.utc)  # Ordering anchor only; public value stays date-only.
        retrieved=datetime.fromisoformat(row['retrieved_at'])
        # Missing/stale providers never trigger an AI price search. Historical snapshots stay dated.
        max_age=timedelta(days=10 if instrument in ECB else 5)
        if observed>at or observed>retrieved:
            return unavailable('future_observation')
        if at-observed>max_age:
            return unavailable('stale_observation')
        # Public schema calls rate/index observations 'delayed'; date is the observation, never retrieval.
        result.update(value=value,quoted_at=stamp,status='delayed' if status=='reference' else status,sources=[HTTP.source(publisher,row['url'],row['retrieved_at'],kind='reporting' if instrument in EURIBOR or row['url']==CSE_FALLBACK else 'primary')])
    except (ValueError,KeyError,IndexError,TypeError,OverflowError,AttributeError):
        result.update(value=None,change_pct=None,quoted_at=None,status='unavailable',sources=[])
    return result


def weather(row,at):
    result={'status':'unavailable','location':'Λεμεσός','panels':[],'freshness':[],'warnings':'Δεν συλλέχθηκαν επίσημες προειδοποιήσεις.'}
    try:
        data=HTTP.data(row); current=data['current']; daily=data['daily']; units=data['current_units']
        if units['temperature_2m']!='°C' or units['wind_speed_10m']!='km/h':
            return result
        stamp=datetime.fromtimestamp(current['time'],timezone.utc)
        if stamp>at or at-stamp>timedelta(hours=2):
            return result
        values=[current[k] for k in ('temperature_2m','wind_speed_10m','precipitation')]
        values += [daily['temperature_2m_min'][0],daily['temperature_2m_max'][0],daily['precipitation_probability_max'][0]]
        if not all(finite(v) for v in values):
            return result
        temp,wind,rain,low,high,prob=values
        evidence=HTTP.source('Open-Meteo · μοντέλο πρόγνωσης',row['url'],row['retrieved_at'])
        until=stamp+timedelta(hours=2)
        result.update(status='available',observed_at=stamp.isoformat(),retrieved_at=row['retrieved_at'],
            panels=[dict(id='weather',heading='Καιρός · Λεμεσός',paragraphs=[f'Μοντέλο Open-Meteo: {temp:g} °C, άνεμος {wind:g} km/h, υετός {rain:g} mm. Ημερήσιο εύρος {low:g}–{high:g} °C, πιθανότητα υετού {prob:g}%. Δεν αποτελεί έλεγχο επίσημων προειδοποιήσεων.'],sources=[evidence])],
            freshness=[dict(id='weather-limassol',kind='weather',label='Μοντέλο καιρού · Λεμεσός',checked_at=row['checked_at'],valid_from=stamp.isoformat(),valid_until=until.isoformat(),recheck_at=until.isoformat(),sources=[row['url']])])
    except (ValueError,KeyError,IndexError,TypeError,OverflowError):
        pass
    return result


_EN_MONTHS={name:idx for idx,name in enumerate(
    ('january','february','march','april','may','june','july','august','september','october','november','december'),1)}
_EL_MONTHS={'ιανουαριου':1,'φεβρουαριου':2,'μαρτιου':3,'απριλιου':4,'μαιου':5,'μαϊου':5,
            'ιουνιου':6,'ιουλιου':7,'αυγουστου':8,'σεπτεμβριου':9,'οκτωβριου':10,'νοεμβριου':11,'δεκεμβριου':12}


def _extract_effective_date(text):
    iso=re.search(r'(?:with effect from|effective(?: from)?|takes effect(?: on)?|applicable from)\s+(\d{4}-\d{2}-\d{2})\b',text,re.I)
    if iso:
        try:return datetime.strptime(iso[1],'%Y-%m-%d').date().isoformat()
        except ValueError:return None
    en=re.search(r'(?:with effect from|effective(?: from)?|takes effect(?: on)?|applicable from)\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b',text,re.I)
    if en and en[2].casefold() in _EN_MONTHS:
        try:return datetime(int(en[3]),_EN_MONTHS[en[2].casefold()],int(en[1])).date().isoformat()
        except ValueError:return None
    el=re.search(r'(?:από(?:\s+τις)?|με\s+ισχύ(?:\s+από(?:\s+τις)?)?)\s+(\d{1,2})\s+([Α-Ωα-ωάέήίόύώΐΰ]+)\s+(\d{4})\b',text,re.I)
    if el and el[2].casefold() in _EL_MONTHS:
        try:return datetime(int(el[3]),_EL_MONTHS[el[2].casefold()],int(el[1])).date().isoformat()
        except ValueError:return None
    return None


def _extract_announced_rates(text):
    rates={}
    facilities=(
        ('ecb-deposit',r'deposit facility'),
        ('ecb-mro',r'main refinancing operations?'),
        ('ecb-mlf',r'marginal lending facility'),
    )
    for sentence in re.split(r'(?<!\d)\.|(?<=\d)\.(?!\d)|[;\n]+',text or ''):
        found_facs=[]
        for key,pat in facilities:
            for m in re.finditer(pat,sentence,re.I):
                found_facs.append((m.start(),m.end(),key))
        found_facs.sort()
        if not found_facs:
            continue
        pcts=[(m.start(),float(m[1].replace(',','.'))) for m in re.finditer(r'(\d+(?:[.,]\d+)?)\s*%',sentence)]
        if not pcts:
            continue
        # Parallel list: "...deposit facility, main refinancing operations and marginal lending facility... 2.00%, 2.15% and 2.40%".
        if len(found_facs)>1 and len(pcts)>=len(found_facs) and pcts[0][0]>found_facs[-1][1]:
            for (_,_,key),(_,val) in zip(found_facs,pcts):
                rates.setdefault(key,val)
            continue
        for idx,(start,end,key) in enumerate(found_facs):
            next_start=found_facs[idx+1][0] if idx+1<len(found_facs) else len(sentence)
            val=next((v for p,v in pcts if end<=p<next_start),None)
            if val is not None:
                rates.setdefault(key,val)
    return rates


def parse_ecb_announcements(row,at):
    """Extract official ECB rate announcements without altering today's observed rate."""
    if row.get('status')!='available' or not row.get('text'):
        return []
    try:
        retrieved=datetime.fromisoformat(row['retrieved_at'].replace('Z','+00:00'))
        if not retrieved.tzinfo or retrieved>at:
            return []
        doc=ET.fromstring(row['text'].lstrip())
    except (ValueError,KeyError,TypeError,ET.ParseError):
        return []
    at_brussels=at.astimezone(ZoneInfo('Europe/Brussels')).date().isoformat()
    announcements=[]
    for item in list(doc.findall('.//item'))+list(doc.findall('.//{http://www.w3.org/2005/Atom}entry')):
        def field(names):
            return next((e.text for e in item if e.tag.rsplit('}',1)[-1] in names and e.text),'')
        title=' '.join(BeautifulSoup(field(('title',)),'html.parser').get_text(' ',strip=True).split())
        desc=' '.join(BeautifulSoup(field(('description','summary','content')),'html.parser').get_text(' ',strip=True).split())
        link=(field(('link',)) or next((e.get('href') for e in item if e.tag.endswith('link') and e.get('href')),'')).strip()
        if not HTTP.safe(link,{'www.ecb.europa.eu'}):
            continue
        raw_date=field(('pubDate','published','date','updated'))
        pub_dt=None
        try:
            pub_dt=datetime.fromisoformat(raw_date.replace('Z','+00:00'))
        except (ValueError,AttributeError):
            try:pub_dt=parsedate_to_datetime(raw_date)
            except (ValueError,TypeError,AttributeError):pub_dt=None
        if not pub_dt or not pub_dt.tzinfo or pub_dt>at or pub_dt>retrieved:
            continue
        combined=f'{title}. {desc}'
        if not re.search(r'\b(?:governing council|monetary policy|key ecb interest rates?|deposit facility|main refinancing|marginal lending)\b|επιτοκι.*εκτ|εκτ.*επιτοκι',combined,re.I):
            continue
        announcement_date=pub_dt.astimezone(ZoneInfo('Europe/Brussels')).date().isoformat()
        effective_date=_extract_effective_date(combined)
        status=('pending_effective' if effective_date and effective_date>at_brussels
                else 'effective' if effective_date else 'effective_date_unknown')
        announcements.append({
            'title':title[:240],
            'url':link,
            'announcement_date':announcement_date,
            'effective_date':effective_date,
            'status':status,
            'announced_rates':_extract_announced_rates(combined),
            'source':HTTP.source('European Central Bank',link,row['retrieved_at'],pub_dt.astimezone(timezone.utc).isoformat(),kind='primary'),
        })
    return announcements


def collect(root,client,at,*,discovery_policy='legacy'):
    inventory=json.loads((Path(root)/'templates/v2/market-instruments.json').read_text(encoding='utf-8'))
    urls=[endpoint(q['instrument']) for q in inventory]
    extra=[ECB_RSS] if discovery_policy!='legacy' else []
    rows=client.many(urls+[WEATHER]+extra)
    diagnostics={}
    quotes=[]
    for item in inventory:
        row=rows[endpoint(item['instrument'])]
        cutoff=max(at,datetime.fromisoformat(row.get('retrieved_at',at.isoformat())))
        quotes.append(parse_quote(item,row,cutoff,diagnostics))
    for index,q in enumerate(quotes):
        if q['instrument']=='cse' and q['status']=='unavailable':
            fallback=client.get(CSE_FALLBACK)
            quotes[index]=parse_quote(inventory[index],fallback,max(at,datetime.fromisoformat(fallback.get('retrieved_at',at.isoformat()))),diagnostics)
        elif discovery_policy!='legacy' and q['instrument'] in ECB and q['status']=='unavailable':
            fallback=client.get(ecb_fallback_endpoint(q['instrument']))
            quotes[index]=parse_quote(inventory[index],fallback,max(at,datetime.fromisoformat(fallback.get('retrieved_at',at.isoformat()))),diagnostics)
    forecast=weather(rows[WEATHER],max(at,datetime.fromisoformat(rows[WEATHER].get('retrieved_at',at.isoformat()))))
    if forecast['status']=='unavailable':
        forecast=met_weather(client.get(WEATHER_FALLBACK),at)
    context_at=max([at]+[datetime.fromisoformat(r['retrieved_at']) for r in rows.values() if r.get('retrieved_at')])
    failures={q['instrument']:diagnostics.get(q['instrument'],'invalid_provider_data')
              for q in quotes if q['status']=='unavailable'}
    result={'markets':quotes,'weather':forecast,'market_failures':failures,
            'market_context':module('financial_insights').context(inventory,rows,context_at,endpoint),
            'availability':{q['instrument']:q['status'] for q in quotes}}
    if discovery_policy!='legacy':
        ecb_row=rows.get(ECB_RSS,{})
        result['ecb_announcements']=parse_ecb_announcements(ecb_row,context_at)
    return result


def met_weather(row,at):
    result={'status':'unavailable','location':'Λεμεσός','panels':[],'freshness':[]}
    try:
        data=HTTP.data(row)['properties']; times=data['timeseries']
        current=min((r for r in times if datetime.fromisoformat(r['time'].replace('Z','+00:00'))>=at-timedelta(hours=1)),key=lambda r:r['time'])
        start=datetime.fromisoformat(current['time'].replace('Z','+00:00'))
        if not at-timedelta(hours=1)<=start<=at+timedelta(hours=1):
            return result
        details=current['data']['instant']['details']; temp=details['air_temperature']; wind=details['wind_speed']
        if not finite(temp) or not finite(wind):
            return result
        evidence=HTTP.source('MET Norway · μοντέλο πρόγνωσης',row['url'],row['retrieved_at'])
        until=start+timedelta(hours=2)
        result.update(status='available',panels=[dict(id='weather',heading='Καιρός · Λεμεσός',paragraphs=[f'Μοντέλο MET Norway: {temp:g} °C, άνεμος {wind:g} m/s. Ώρα πρόγνωσης {start.isoformat()}. Δεν αποτελεί έλεγχο επίσημων προειδοποιήσεων.'],sources=[evidence])],
            freshness=[dict(id='weather-limassol',kind='weather',label='Μοντέλο καιρού · Λεμεσός',checked_at=row['checked_at'],valid_from=start.isoformat(),valid_until=until.isoformat(),recheck_at=until.isoformat(),sources=[row['url']])])
    except (ValueError,KeyError,IndexError,TypeError):
        pass
    return result
