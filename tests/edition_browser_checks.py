"""Small daily preview: edition/day at mobile JS-on and desktop JS-off."""
import argparse
import functools
import importlib.util
from datetime import datetime
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
import re
from pathlib import Path
import threading
from urllib.parse import urljoin,urlsplit
from bs4 import BeautifulSoup
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ORIGIN='https://jodemon9.github.io/Claude-Briefing/'
CASES=((390,True),(1440,False))
ALIAS_PATTERN=r'\[\s*[es]\d+(?:\s*[,;]\s*[es]\d+)*\s*\]'


def public_summary(value):
    """Expected display text; immutable legacy sources can retain authoring refs."""
    # innerText collapses ordinary HTML whitespace, including gaps left by
    # removed citations. Preserve non-breaking spaces and all visible text.
    return re.sub(r'[ \t\r\n]+',' ',re.sub(ALIAS_PATTERN,'',value)).strip(' ')


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass


def preview_plan(root,edition_ids=()):
    root=Path(root).resolve()
    spec=importlib.util.spec_from_file_location('preview_checks',root/'scripts/v2/checks.py')
    checks=importlib.util.module_from_spec(spec);spec.loader.exec_module(checks)
    editions=checks.selected_editions(root,edition_ids);pages={}
    def article(e,aid):
        return json.loads((root/'content/articles'/e/(aid+'.json')).read_text())
    for e in editions:
        articles=[json.loads((root/'content'/p).read_text()) for p in e['articles']]
        lead=next((a for a in articles if a['story_id']==e.get('daily',{}).get('lead_story_id')),articles[0])
        pages[e['url']]=lead
        day_path=root/'docs/data/days'/(e['date']+'.json')
        if not day_path.exists() and e.get('preserve_legacy_html') and not e.get('published_at'):
            continue  # Unknown original publication time: preview its repaired edition only.
        day=json.loads(day_path.read_text())
        selected=next(s['selected'] for s in day['stories'] if s['story_id']==day['lead_story_id'])
        pages[day['url']]=article(selected['edition_id'],selected['article_id'])
    return editions,pages


def check_local_links(root,relative):
    """Check current-page local links/assets once without opening every reader."""
    docs=Path(root)/'docs';path=docs/relative
    doc=BeautifulSoup(path.read_text(),'html.parser')
    if not doc.select_one('main'):raise ValueError('Preview has no main content: '+relative)
    for node in doc.select('a[href],img[src],link[href],script[src]'):
        value=node.get('href') or node.get('src');resolved=urljoin(ORIGIN+relative,value)
        if not resolved.startswith(ORIGIN):continue
        parsed=urlsplit(resolved);target=(docs/parsed.path.removeprefix('/Claude-Briefing/')).resolve()
        if not target.is_relative_to(docs.resolve()) or not target.is_file():
            raise ValueError('Missing/unsafe local preview link: '+relative+' -> '+value)
        if len(value)>1 and value.startswith('#') and not doc.find(id=parsed.fragment):
            raise ValueError('Missing preview anchor: '+relative+' -> '+value)


def check_day_filters(page, root, relative):
    """Derive expected IDs from the reviewed records, independently of card attributes."""
    day=json.loads((root/'docs/data/days'/(Path(relative).stem+'.json')).read_text(encoding='utf-8'))
    records={e['id']:e for e in day['editions']}
    latest=json.loads((root/'content/editions'/(day['editions'][-1]['id']+'.json')).read_text(encoding='utf-8'))
    if latest.get('intelligence_contract')!=1:
        return
    toggle=page.locator('.intelligence-filters > summary')
    delta=page.locator('[data-delta-only]')
    select=page.locator('[data-delta-baseline]')
    cards=page.locator('[data-intelligence-story]')
    def visible():
        return page.locator('[data-intelligence-story]:visible').evaluate_all('(nodes)=>nodes.map(n=>n.dataset.storyId)')
    original=visible()
    assert len(set(original))==len(original)==cards.count() and original, relative
    assert day['lead_story_id'] in original
    toggle.click()
    if len(records)==1:
        assert delta.is_disabled() and select.is_disabled()
        toggle.click()
        return
    cutoff=day['editions'][0]['published_at']
    assert select.input_value()==cutoff
    baseline=datetime.fromisoformat(cutoff)
    expected={event['story_id'] for event in day['updates']
              if event['kind'] in ('new','correction','substantive_update') and datetime.fromisoformat(event['at'])>baseline}
    tags={}
    for story in day['stories']:
        sid=story['story_id']
        if sid not in original:continue  # Compact sports briefs are outside this control.
        for ref in story['references']:
            edition=records[ref['edition_id']]
            article=json.loads((root/'content/articles'/edition['id']/(ref['article_id']+'.json')).read_text(encoding='utf-8'))
            if ref==story['selected']:tags[sid]=article.get('driver_tags',[])
            if (article.get('change_status') in ('NEW','UPDATED','REVERSAL','CORRECTION')
                    and datetime.fromisoformat(edition['published_at'])>baseline):
                expected.add(sid)
    delta.check()
    changed=[sid for sid in original if sid in expected]
    assert visible()==changed, (relative,changed,visible())
    if not changed:
        assert 'Καμία μεταβολή' in page.locator('[data-filter-status]').inner_text()
    tag=next((tag for sid in changed for tag in tags[sid]), None)
    if tag:
        toggle.click()
        page.locator(f'[data-driver-tag="{tag}"]:visible').first.click()
        assert visible()==[sid for sid in changed if tag in tags[sid]]
        toggle.click()
    page.locator('[data-clear-filters]').click()
    assert visible()==original and not delta.is_checked()
    toggle.click()


def run(root,edition_ids=(),output=None):
    root=Path(root).resolve();editions,pages=preview_plan(root,edition_ids)
    output=Path(output) if output else None
    if output:output.mkdir(parents=True,exist_ok=True)
    for relative in pages:check_local_links(root,relative)
    if sync_playwright is None:
        raise ValueError('Playwright is required for the blocking preview gate; local links alone are insufficient')
    server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(root/'docs')))
    threading.Thread(target=server.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{server.server_port}/';count=0
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            for width,js in CASES:
                context=browser.new_context(java_script_enabled=js,reduced_motion='reduce',viewport={'width':width,'height':950})
                def route(request):
                    value=request.request.url
                    if value.startswith(base):return request.continue_()
                    if value.startswith(ORIGIN):
                        path=root/'docs'/urlsplit(value).path.removeprefix('/Claude-Briefing/')
                        if path.is_file():return request.fulfill(path=str(path))
                    return request.abort()
                context.route('**/*',route);page=context.new_page();errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                for relative,lead in sorted(pages.items()):
                    print(json.dumps({'preview':relative,'width':width,'javascript':js}),flush=True)
                    response=page.goto(urljoin(base,relative),wait_until='load')
                    assert response and response.status==200,relative
                    assert page.locator('main').is_visible(),relative
                    # Legacy full reports can contain further h2 headings inside the lead.
                    assert page.locator('.hero h2').first.inner_text()==lead['headline'],relative
                    if page.locator('html[data-opening]').count():
                        headline=page.locator('.front-lead h2 a.lead-reader')
                        bounds=headline.bounding_box()
                        assert bounds and 0 <= bounds['y'] and bounds['y']+bounds['height'] <= 844,relative
                        assert headline.get_attribute('href').split('?')[0]=='../'+lead['url']
                        assert page.locator('.opening-summary').count()==1
                        assert page.locator('.front-lead .eyebrow time').is_visible()
                    findings=page.locator('.hero .story-findings')
                    if findings.count():
                        interactive=bool(page.locator('html[data-intelligence="1"]').count())
                        initially_open=interactive and not (js and width<700)
                        if interactive and js:
                            assert page.locator('[data-compact-cards]').get_attribute('aria-pressed')==('true' if width<700 else 'false')
                        assert findings.evaluate('(x)=>x.open')==initially_open
                        toggle=findings.locator('summary');toggle.focus();page.keyboard.press('Enter')
                        if initially_open:page.keyboard.press('Enter')
                        assert findings.locator('.abstract').is_visible()
                        assert findings.locator('.abstract').inner_text()==public_summary(lead['summary'])
                        assert toggle.bounding_box()['height']>=44
                        toggle.click();assert not findings.locator('.abstract').is_visible()
                    else:
                        assert page.locator('.hero .abstract').inner_text()==public_summary(lead['summary'])
                    assert not re.search(ALIAS_PATTERN,page.locator('body').inner_text())
                    if lead.get('image'):
                        image=page.locator('.hero img').first;image.scroll_into_view_if_needed()
                        image.evaluate('(x)=>x.decode()')
                        assert image.evaluate('(x)=>x.naturalWidth>0&&x.naturalHeight>0')
                    assert not errors,(relative,errors)
                    assert not page.evaluate('document.documentElement.scrollWidth>innerWidth+1'),relative
                    count+=1
                    if output:page.screenshot(path=str(output/(str(width)+'-'+relative.replace('/','-')+'.png')))
                    if js and relative.startswith('daily/'):
                        check_day_filters(page,root,relative)
                        assert not errors,(relative,errors)
                context.close()
            browser.close()
    finally:server.shutdown();server.server_close()
    print(json.dumps({'status':'passed','browser_cases':count,'pages':list(pages),'editions':[e['id'] for e in editions],
        'configurations':[{'width':width,'javascript':js} for width,js in CASES]}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--edition',action='append',default=[]);parser.add_argument('--screenshots',type=Path);args=parser.parse_args()
    run(args.root,args.edition,args.screenshots)
