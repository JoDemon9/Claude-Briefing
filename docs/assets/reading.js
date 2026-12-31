(()=>{'use strict';
const doc=document.documentElement;
const missingPhoto=img=>{const f=img.closest('[data-editorial-image]');if(f){img.hidden=true;const note=f.querySelector('[data-image-fallback]');if(note)note.hidden=false;f.classList.add('image-unavailable')}};
document.addEventListener('error',event=>{if(event.target.tagName==='IMG')missingPhoto(event.target)},true);
document.querySelectorAll('[data-editorial-image] img').forEach(img=>{if(img.complete&&!img.naturalWidth)missingPhoto(img)});
const get=k=>{try{return localStorage.getItem(k)}catch{return null}};
const set=(k,v)=>{try{localStorage.setItem(k,v);return true}catch{return false}};
doc.dataset.theme=get('oracle-black-label-theme')||'light';
// Add visual breathing room only at sentence boundaries in long plain text.
// Leave link markup, short extracts and the original text untouched.
if(typeof Intl.Segmenter==='function'){
 const sentences=new Intl.Segmenter('el',{granularity:'sentence'});
 for(const p of document.querySelectorAll('.story-findings .abstract p,main.shell>.lede')){
   const text=p.textContent;
   if(text.length<240 || p.childElementCount || p.childNodes.length!==1)continue;
   let start=0;
   const fragment=document.createDocumentFragment();
   for(const {index} of sentences.segment(text)){
     if(index-start<100 || text.length-index<70)continue;
     fragment.append(text.slice(start,index));
     const gap=document.createElement('span');
     gap.className='sentence-gap';
     gap.setAttribute('aria-hidden','true');
     fragment.append(gap);
     start=index;
   }
   if(start){
     fragment.append(text.slice(start));
     p.replaceChildren(fragment);
   }
 }
}
const sticky=document.querySelector('.stickybar,.top');if(sticky){const resize=()=>doc.style.setProperty('--sticky-height',sticky.getBoundingClientRect().height+'px');resize();if('ResizeObserver' in window)new ResizeObserver(resize).observe(sticky)}
document.querySelectorAll('[data-theme-toggle]').forEach(b=>b.addEventListener('click',()=>{doc.dataset.theme=doc.dataset.theme==='dark'?'light':'dark';set('oracle-black-label-theme',doc.dataset.theme)}));
document.querySelectorAll('[data-print]').forEach(b=>b.addEventListener('click',()=>print()));
const calc=document.querySelector('[data-calculator]');if(calc){const update=()=>{const p=Number(document.querySelector('#principal').value),years=Number(document.querySelector('#years').value),rate=Number(document.querySelector('#interest').value),out=document.querySelector('#payment');if(p<=0||years<1||years>40||rate<0||rate>30){out.textContent='Συμπλήρωσε έγκυρα στοιχεία.';return}const months=years*12,r=rate/1200,v=r?p*r/(1-(1+r)**(-months)):p/months;out.textContent=new Intl.NumberFormat('el-CY',{style:'currency',currency:'EUR'}).format(v)+' / μήνα'};calc.addEventListener('input',update);update()}
// Share the reader's existing type preference with the newspaper.
const utility=document.querySelector('.utility-list');
const readerTitle=document.querySelector('main[data-article-key] > .kicker');
if(utility || readerTitle){
 const sizes=document.createElement('div');
 sizes.className='type-sizes';
 sizes.setAttribute('role','group');
 sizes.setAttribute('aria-label','Μέγεθος κειμένου');
 if(utility){
   const label=document.createElement('span');
   label.textContent='Κείμενο';
   sizes.append(label);
   for(const step of [-1,1]){
     const button=document.createElement('button');
     button.type='button';
     button.dataset.fontStep=step;
     button.textContent=step===1?'Α+':'Α−';
     button.setAttribute('aria-label',step===1?'Μεγαλύτερο κείμενο':'Μικρότερο κείμενο');
     sizes.append(button);
   }
   utility.prepend(sizes);
 }else{
   const buttons=document.querySelectorAll('.actions [data-font-step]');
   if(buttons.length){sizes.append(...buttons);readerTitle.append(sizes)}
 }
}
let fontSize=Math.max(16,Math.min(24,Number(get('oracle:reader-font-size'))||19));
const applyFont=()=>doc.style.setProperty('--reader-font-size',fontSize+'px');applyFont();
document.querySelectorAll('[data-font-step]').forEach(b=>b.addEventListener('click',()=>{fontSize=Math.max(16,Math.min(24,fontSize+Number(b.dataset.fontStep)));applyFont();set('oracle:reader-font-size',String(fontSize))}));
const links=[...document.querySelectorAll('.navs a[href^="#"]')];
if('IntersectionObserver' in window){const observer=new IntersectionObserver(entries=>{for(const entry of entries)if(entry.isIntersecting)links.forEach(a=>a.classList.toggle('is-active',a.hash==='#'+entry.target.id))},{rootMargin:'-15% 0px -65% 0px'});links.forEach(a=>{const target=document.querySelector(a.hash);if(target)observer.observe(target)})}
const menus=[...document.querySelectorAll('.section-menu,.utility-menu,.edition-status,.intelligence-filters,.mobile-editions')];
document.addEventListener('focusin',event=>{
 const target=event.target;
 menus.forEach(menu=>{if(menu.open&&!menu.contains(target))menu.open=false});
 if(!sticky||sticky.contains(target)||!target.matches(':focus-visible'))return;
 requestAnimationFrame(()=>{
   if(target!==document.activeElement||!['sticky','fixed'].includes(getComputedStyle(sticky).position))return;
   const bar=sticky.getBoundingClientRect(),box=target.getBoundingClientRect();
   if(bar.top<=1&&box.top<bar.bottom+6)window.scrollBy({top:box.top-bar.bottom-8,behavior:'instant'});
 });
});
document.addEventListener('click',event=>menus.forEach(menu=>{if(menu.open&&(!menu.contains(event.target)||event.target.closest('a')))menu.open=false}));
document.addEventListener('keydown',event=>{if(event.key==='Escape')menus.forEach(menu=>{if(menu.open){menu.open=false;menu.querySelector('summary').focus()}})});
let printClosed=[];
window.addEventListener('beforeprint',()=>{printClosed=[...document.querySelectorAll('details:not([open])')];printClosed.forEach(x=>x.open=true)});
window.addEventListener('afterprint',()=>{printClosed.forEach(x=>x.open=false);printClosed=[]});
// Scenario content starts fully readable; JavaScript adds keyboard-accessible tabs.
document.querySelectorAll('[data-scenarios]').forEach(group=>{
 const buttons=[...group.querySelectorAll('[data-scenario]')],panels=[...group.querySelectorAll('[data-scenario-panel]')],bar=group.querySelector('[data-scenario-buttons]');
 if(buttons.length<2)return;
 bar.hidden=false;
 const choose=(button,focus=false)=>{buttons.forEach(b=>{const active=b===button;b.setAttribute('role','tab');b.setAttribute('aria-selected',String(active));b.tabIndex=active?0:-1});panels.forEach(p=>{p.setAttribute('role','tabpanel');p.setAttribute('aria-labelledby',buttons.find(b=>b.dataset.scenario===p.dataset.scenarioPanel).id);p.hidden=p.dataset.scenarioPanel!==button.dataset.scenario});if(focus)button.focus()};
 buttons.forEach((button,i)=>{button.addEventListener('click',()=>choose(button));button.addEventListener('keydown',event=>{let next;if(event.key==='ArrowRight')next=(i+1)%buttons.length;if(event.key==='ArrowLeft')next=(i+buttons.length-1)%buttons.length;if(event.key==='Home')next=0;if(event.key==='End')next=buttons.length-1;if(next!==undefined){event.preventDefault();choose(buttons[next],true)}})});choose(buttons[0]);
});
const controls=document.querySelector('[data-intelligence-controls]');
if(controls){
 controls.hidden=false;const stories=[...document.querySelectorAll('[data-intelligence-story]')],delta=controls.querySelector('[data-delta-only]'),baseline=controls.querySelector('[data-delta-baseline]'),status=controls.querySelector('[data-filter-status]');let selectedTag='';
 const filter=()=>{const cutoff=Date.parse(baseline.value);let shown=0,unclassified=0;stories.forEach(story=>{let times=[];try{times=JSON.parse(story.dataset.changeTimes)}catch{}const changed=times.some(at=>Date.parse(at)>cutoff);if(delta.checked&&!changed&&story.dataset.changeStatus==='UNKNOWN')unclassified++;const visible=(!selectedTag||story.dataset.driverTags.split(' ').includes(selectedTag))&&(!delta.checked||changed);story.hidden=!visible;if(visible)shown++});document.querySelectorAll('[data-driver-tag]').forEach(a=>a.setAttribute('aria-pressed',String(a.dataset.driverTag===selectedTag)));
 doc.toggleAttribute('data-filter-active',delta.checked||!!selectedTag);
 const result=shown ? (shown===1?'1 θέμα':shown+' θέματα')
    : selectedTag?'Κανένα θέμα με αυτά τα φίλτρα.':delta.checked?'Καμία μεταβολή μετά την επιλεγμένη έκδοση.':'Δεν υπάρχουν θέματα.';
 status.textContent=result+(unclassified?' · '+unclassified+' χωρίς ταξινόμηση μεταβολής':'');const archive=controls.querySelector('[data-tag-archive]');archive.hidden=!selectedTag;if(selectedTag){archive.href='https://jodemon9.github.io/Claude-Briefing/search.html?tag='+encodeURIComponent(selectedTag);archive.textContent='#'+selectedTag+' στο αρχείο ↗'}};
 const overview=document.querySelector('.opening-summary');
 // Keep keyboard and visual order together. The original source and time
 // stay with their own story, below the report rather than in its first lines.
 if(doc.hasAttribute('data-opening')){
   const phone=matchMedia('(max-width:699px)');
   const rows=[];
   for(const story of stories){
     const body=story.querySelector('.lead-copy') || story.querySelector('.story-content');
     const facts=body?.querySelector(':scope > .story-findings');
     const actions=body?.querySelector(':scope > .article-actions');
     if(!facts || !actions)continue;
     const heading=body.querySelector(':scope > h2, :scope > h3');
     if(heading)heading.after(facts);
     for(const name of ['story-origin','driver-tags','evidence-count']){
       const note=body.querySelector(':scope > .'+name);
       if(note)actions.before(note);
     }
     // Keep the entire report visible. Collect only secondary context on phones.
     const change=body.querySelector(':scope > .article-delta-callout');
     if(!change)continue;
     const row=document.createElement('div');
     row.className='mobile-notes';
     const more=document.createElement('details');
     more.className='mobile-change';
     const label=document.createElement('summary');
     label.textContent=body.querySelector(':scope > .lead-impact')?'Τι άλλαξε και γιατί':'Τι άλλαξε';
     more.append(label);
     row.append(more);
     // Move the existing nodes, retaining filter listeners and their desktop order.
     const items=[...body.children].filter(n=>n.matches('.article-delta-callout,.lead-impact,.story-origin,.evidence-count,.driver-tags'));
     const places=items.map(()=>document.createComment(''));
     rows.push(mobile=>{
       if(mobile){
         items.forEach((node,i)=>{
           node.replaceWith(places[i]);
           (node.matches('.driver-tags')?row:more).append(node);
         });
         more.open=doc.dataset.readingMode==='full';
         actions.before(row);
       }else{
         row.remove();
         places.forEach((place,i)=>place.replaceWith(items[i]));
       }
     });
   }
   if(phone.matches)rows.forEach(render=>render(true));
   phone.addEventListener('change',e=>rows.forEach(render=>render(e.matches)));
 }
 const cards=[...document.querySelectorAll(':is(.hero,.newscard) .story-findings')];
 const compact=document.createElement('button');
 compact.type='button';
 compact.dataset.compactCards='';
 compact.setAttribute('aria-label','Μικρές κάρτες');
 compact.title='Μικρές κάρτες';
 compact.innerHTML='<svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M2 4h3m3 0h10M2 10h3m3 0h10M2 16h3m3 0h10"/></svg><span>Μικρές κάρτες</span>';
 let preferSmall=get('oracle:compact-cards')==='true';
 const density=value=>{
   const small=value==='standard' && preferSmall;
   doc.toggleAttribute('data-small-cards',small);
   compact.setAttribute('aria-pressed',String(small));
   if(value==='standard')cards.forEach(d=>d.open=!small);
 };
 if(cards.length){
   controls.querySelector('.intelligence-filters').before(compact);
   density(doc.dataset.readingMode);
   compact.addEventListener('click',()=>{
     // Keep the first visible card in view when preceding rows shrink.
     const edge=sticky?.getBoundingClientRect().bottom || 0;
     const card=cards.map(d=>d.closest('.newscard,.hero')).find(node=>{
       const rect=node.getBoundingClientRect();
       return rect.top<innerHeight && rect.bottom>edge;
     });
     const top=card?.getBoundingClientRect().top;
     preferSmall=!doc.hasAttribute('data-small-cards');
     set('oracle:compact-cards',String(preferSmall));
     if(doc.dataset.readingMode!=='standard')mode('standard');
     else density('standard');
     if(card && top<innerHeight){
       const rect=card.getBoundingClientRect();
       const destination=rect.height<=innerHeight-edge && top<edge ? edge+6 : Math.max(top,edge+60-rect.height);
       window.scrollBy({top:rect.top-destination,behavior:'instant'});
     }
   });
 }
 const mode=value=>{
   doc.dataset.readingMode=value;
   controls.querySelectorAll('button[data-reading-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.readingMode===value)));
   if(overview)overview.open=value==='executive';
   stories.forEach(story=>{
     story.querySelectorAll('.story-findings').forEach(d=>d.open=value!=='executive');
     story.querySelectorAll('.card-analysis,.story-more,.mobile-change').forEach(d=>d.open=value==='full');
   });
   if(cards.length)density(value);
 };
 if(overview){
   const reveal=hash=>{
     const target=document.getElementById(hash.slice(1));
     if(!target)return;
     if(doc.dataset.readingMode==='executive'&&target!==overview)mode('standard');
     if(target.closest('article[hidden]')||target.matches('.opening-summary,.opening-updates')){
       selectedTag='';delta.checked=false;filter();
     }
     for(let node=target;node;node=node.parentElement){
       if(node.tagName==='DETAILS')node.open=true;
     }
     target.tabIndex=-1;
     target.focus({preventScroll:true});
     target.scrollIntoView({block:'start'});
   };
   document.addEventListener('click',event=>{
     const link=event.target.closest('a[href^="#"]');
     if(!link||event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
     requestAnimationFrame(()=>reveal(link.hash));
   });
   if(location.hash)reveal(location.hash);
   window.addEventListener('hashchange',()=>reveal(location.hash));
   // Opening all disclosures for print must not count as a reader action.
   controls.querySelector('.intelligence-filters > summary').addEventListener('click',()=>{
     if(doc.dataset.readingMode==='executive')mode('standard');
   });
 }
 controls.querySelectorAll('button[data-reading-mode]').forEach(button=>button.addEventListener('click',()=>mode(button.dataset.readingMode)));
 document.querySelectorAll('[data-driver-tag]').forEach(a=>{
   a.setAttribute('role','button');
   a.addEventListener('keydown',event=>{if(event.key===' '){event.preventDefault();a.click()}});
   a.addEventListener('click',event=>{event.preventDefault();selectedTag=selectedTag===a.dataset.driverTag?'':a.dataset.driverTag;filter()});
 });
 delta.addEventListener('change',filter);baseline.addEventListener('change',filter);controls.querySelector('[data-clear-filters]').addEventListener('click',()=>{selectedTag='';delta.checked=false;filter()});filter();
}
// The skip link comes first. At high zoom the return link sits after the text.
const backTop=document.querySelector('.back-top');
if(backTop)document.body.append(backTop);
doc.dataset.readerReady='';
const main=document.querySelector('[data-article-key]');
const key=main && 'oracle:article:'+main.dataset.articleKey;
const bookmark=document.querySelector('[data-bookmark]');
const status=document.querySelector('[data-storage-status]');
const search=document.querySelector('.stickybar .tools > a[href$="search.html"], .navlinks a[href$="search.html"]');
if(search || bookmark){
  // Use the paper's existing archive address, including on the separate portal.
  // The URL contains only view settings. The dated article keys stay local.
  const shortcut=document.createElement('a');
  shortcut.className='saved-shortcut';
  shortcut.hidden=true;
  shortcut.innerHTML='<svg aria-hidden="true" width="16" height="19" viewBox="0 0 18 22" fill="currentColor"><path d="M2 2h14v18l-7-5-7 5z"/></svg><span>Αποθηκευμένα</span><b aria-hidden="true"></b>';
  if(search){
    shortcut.href=search.href+'?saved=1&view=editions';
    (bookmark || search).after(shortcut);
    if(!bookmark && search.querySelector('svg')){
      // On very narrow screens keep the search name available to assistive technology.
      for(const node of [...search.childNodes]){
        if(node.nodeType!==Node.TEXT_NODE || !node.textContent.trim())continue;
        const label=document.createElement('span');
        label.className='search-caption';
        node.replaceWith(label);
        label.append(node);
      }
    }
  }
  function syncSaved(){
    const saved=bookmark && get(key+':bookmark')==='true';
    if(bookmark){
      bookmark.setAttribute('aria-pressed',String(saved));
      bookmark.textContent=saved?'Αποθηκευμένο άρθρο':'Αποθήκευση άρθρου';
    }
    if(!search)return;
    let count=0;
    try{
      for(const name of Object.keys(localStorage)){
        if(/^oracle:article:[\w-]+\/[\w-]+:bookmark$/.test(name) && localStorage.getItem(name)==='true')count++;
      }
    }catch{count=0}
    if(!count && document.activeElement===shortcut)(bookmark || search).focus();
    shortcut.hidden=!count;
    shortcut.querySelector('b').textContent=count>99?'99+':String(count);
    const label='Αποθηκευμένα άρθρα ('+count+')';
    shortcut.setAttribute('aria-label',label);
    shortcut.title=label;
    if(!bookmark)search.parentElement.classList.toggle('has-saved',count>0);
  }
  syncSaved();
  window.addEventListener('pageshow',event=>{if(event.persisted)syncSaved()});
  window.addEventListener('storage',event=>{
    if(event.key && !event.key.endsWith(':bookmark'))return;
    syncSaved();
    if(status && (!event.key || event.key===key+':bookmark'))status.textContent='';
  });
  if(bookmark)bookmark.addEventListener('click',()=>{
    const next=get(key+':bookmark')!=='true';
    if(!set(key+':bookmark',String(next))){
      status.textContent='Η αποθήκευση δεν είναι διαθέσιμη σε αυτό το πρόγραμμα περιήγησης.';
      return;
    }
    syncSaved();
    status.textContent=next?'Το άρθρο αποθηκεύτηκε μόνο σε αυτό το πρόγραμμα περιήγησης.':'Το άρθρο αφαιρέθηκε από τα αποθηκευμένα.';
  });
}
if(!main)return;
const resume=document.querySelector('[data-resume]');
const previous=Number(get(key+':progress'));if(previous>0.03&&previous<0.98){resume.hidden=false;resume.addEventListener('click',()=>window.scrollTo({top:previous*Math.max(0,doc.scrollHeight-innerHeight),behavior:'auto'}))}
let timer;function progress(persist=false){const amount=Math.max(0,Math.min(1,scrollY/Math.max(1,doc.scrollHeight-innerHeight)));document.querySelector('#reading-progress').value=amount*100;clearTimeout(timer);if(persist)timer=setTimeout(()=>set(key+':progress',String(amount)),250)}
document.addEventListener('scroll',()=>progress(true),{passive:true});progress();
})();
