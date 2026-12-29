(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const form = byId('search-form'), query = byId('query'), out = byId('results');
  const status = byId('search-status'), savedOnly = byId('saved-only'), changes = byId('changes-only');
  const desk = byId('desk'), from = byId('from'), to = byId('to');
  const view = byId('view'), sort = byId('sort'), filters = byId('filters');
  const heading = document.querySelector('.search-shell h1');
  const searchHeading = heading.textContent, searchTitle = document.title;
  const desks = {world: 'Διεθνή', cyprus: 'Κύπρος', sports: 'Αθλητικά', lead: 'Πρώτο θέμα'};
  const slots = {morning: 'Πρωινή', midday: 'Μεσημεριανή', evening: 'Βραδινή'};
  const labels = {NEW: 'Νέο', UPDATED: 'Ενημέρωση', CORRECTION: 'Διόρθωση', REVERSAL: 'Ανατροπή'};
  const date = value => value.split('-').reverse().join('/');
  let worker, ready = false, serial = 0, page = 1, tag = '', queued;
  let bookmarks = new Set(), restore, focusResults = false;
  let revisionState = 'idle';
  let savedFocus;
  history.scrollRestoration = 'manual';

  function element(name, text, cls) {
    const node = document.createElement(name);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }

  function showFilters(open) {
    filters.hidden = !open;
    byId('filters-toggle').setAttribute('aria-expanded', String(open));
  }

  function readLocation() {
    const params = new URLSearchParams(location.search);
    query.value = (params.get('q') || '').slice(0, query.maxLength);
    tag = params.get('tag') || '';
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(tag) || tag.length > 48) tag = '';
    for (const field of [desk, from, to, view, sort]) {
      field.value = params.get(field.id) || '';
      if (field.selectedIndex === -1) field.selectedIndex = 0;
    }
    savedOnly.checked = params.get('saved') === '1';
    changes.checked = params.get('changes') === '1';
    page = Math.max(1, Number(params.get('page')) || 1);
    if (!Number.isSafeInteger(page)) page = 1;
    restore = history.state;
    showFilters(Boolean(restore?.filters));
  }

  function writeLocation(push = false) {
    const params = new URLSearchParams();
    const values = {q: query.value.trim(), tag, desk: desk.value, from: from.value, to: to.value,
      changes: changes.checked && '1', saved: savedOnly.checked && '1',
      view: view.selectedIndex && view.value, sort: sort.selectedIndex && sort.value, page: page > 1 && page};
    for (const [k, v] of Object.entries(values)) if (v) params.set(k, v);
    const url = location.pathname + (params.size ? '?' + params : '');
    if (push) history.pushState(null, '', url);
    else if (url !== location.pathname + location.search) history.replaceState(null, '', url);
  }

  // Several saved articles may point to the same corrected edition.
  const linkKey = link => link?.dataset.revisionFor ? 'revision:' + link.dataset.revisionFor : link?.getAttribute('href');

  // Restore only the history entry the reader left. Never change a dated article URL.
  function remember() {
    settle();
    const open = [...out.querySelectorAll('details[open]')].map(d => d.dataset.url);
    const target = document.activeElement;
    history.replaceState({y: scrollY, open, filters: !filters.hidden,
      link: linkKey(target.closest('.search-result a'))}, '');
  }

  function storageError() {
    byId('storage-note').textContent = 'Η αποθήκευση δεν είναι διαθέσιμη σε αυτό το πρόγραμμα περιήγησης.';
  }

  function refreshBookmarks() {
    bookmarks = new Set();
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        const match = /^oracle:article:([\w-]+\/[\w-]+):bookmark$/.exec(key);
        if (match && localStorage.getItem(key) === 'true') bookmarks.add('articles/' + match[1] + '.html');
      }
    } catch {
      storageError();
      savedOnly.disabled = true;
    }
    byId('saved-count').textContent = bookmarks.size || '';
  }

  function refreshSavedResults(target) {
    const card = target?.closest('.search-result');
    if (card && out.contains(card)) {
      savedFocus = {index: [...out.children].indexOf(card),
        url: target.dataset.save || linkKey(target), button: target.matches('[data-save]')};
    }
    request();
  }

  function toggleBookmark(button) {
    const url = button.dataset.save;
    const key = 'oracle:article:' + url.slice('articles/'.length, -'.html'.length) + ':bookmark';
    const save = !bookmarks.has(url);
    try { localStorage.setItem(key, String(save)); } catch { storageError(); return; }
    if (save) bookmarks.add(url);
    else bookmarks.delete(url);
    button.setAttribute('aria-pressed', String(save));
    byId('saved-count').textContent = bookmarks.size || '';
    byId('storage-note').textContent = save ? 'Το άρθρο αποθηκεύτηκε.' : 'Το άρθρο αφαιρέθηκε από τα αποθηκευμένα.';
    if (savedOnly.checked) refreshSavedResults(button);
  }

  const saveButton = element('button', '', 'save');
  saveButton.innerHTML = '<svg aria-hidden="true" width="18" height="22" viewBox="0 0 18 22"><path d="M2 2h14v18l-7-5-7 5z" stroke="currentColor" stroke-width="1.7"/></svg>';

  function entry(row, nested = false) {
    const box = element(nested ? 'li' : 'article', '', nested ? 'earlier' : 'search-result');
    const slot = slots[row.edition_id.split('-').at(-1)];
    const day = date(row.date);
    const meta = element('div', [desks[row.desk], day, slot].filter(Boolean).join(' · '), 'result-meta');
    if (row.previous) meta.append(element('span', 'Προηγούμενη έκδοση'));
    else if (labels[row.change_status]) meta.append(element('span', labels[row.change_status]));
    const title = element(nested ? 'h3' : 'h2');
    const link = element('a', row.headline);
    link.href = row.url;
    title.append(link);
    const button = saveButton.cloneNode(true);
    button.dataset.save = row.url;
    button.disabled = savedOnly.disabled;
    button.setAttribute('aria-label', 'Αποθήκευση · ' + row.headline + ' · ' + day + ' · ' + slot);
    button.setAttribute('aria-pressed', String(bookmarks.has(row.url)));
    box.append(meta, title, button);
    if (!nested) box.append(element('p', row.excerpt));
    if (row.previous) {
      const edition = element('a', 'Διορθωμένο φύλλο', 'revision-link');
      edition.dataset.revisionFor = row.url;
      edition.href = row.edition_id.split('-').at(-1) + '/' + row.date + '.html';
      edition.setAttribute('aria-label', 'Διορθωμένο φύλλο · ' + day + ' · ' + slot);
      box.append(edition);
    }
    if (row.earlier?.length) {
      const details = element('details');
      details.dataset.url = row.url;
      details.append(element('summary', 'Προηγούμενες αναφορές (' + row.earlier.length + ')'));
      function populate() {
        if (details.open && !details.querySelector('ol')) {
          const list = element('ol');
          list.append(...row.earlier.map(item => entry(item, true)));
          details.append(list);
        }
      }
      details.addEventListener('toggle', populate);
      if (restore?.open?.includes(row.url)) {
        details.open = true;
        populate();
      }
      box.append(details);
    }
    return box;
  }

  function finish() {
    out.setAttribute('aria-busy', 'false');
    const prior = savedFocus;
    savedFocus = null;
    if (restore) {
      const state = restore;
      restore = null;
      requestAnimationFrame(() => {
        if (out.getAttribute('aria-busy') === 'true') return;
        if (state.link) [...out.querySelectorAll('a')].find(a => linkKey(a) === state.link)?.focus({preventScroll:true});
        window.scrollTo(0, state.y);
      });
    } else if (prior && savedOnly.checked && document.activeElement === document.body) {
      // Keep the same dated entry on external updates. After removal focus
      // a nearby link, so a second Enter cannot remove another article.
      const same = [...out.querySelectorAll(prior.button ? '[data-save]' : 'a')]
        .find(node => (node.dataset.save || linkKey(node)) === prior.url);
      const nearby = out.children[Math.min(prior.index, out.children.length - 1)];
      (same || nearby?.querySelector('a') || savedOnly).focus();
    } else if (focusResults) {
      const first = out.querySelector('a');
      if (first) {
        first.focus({preventScroll: true});
        status.scrollIntoView();
      } else query.focus();
    }
    focusResults = false;
  }

  // During typing, lay out the first screen immediately. Always use real
  // heights for navigation, including Back to an expanded report.
  let settleTimer, typedSerial;
  function settle() {
    typedSerial = null;
    clearTimeout(settleTimer);
    out.classList.remove('typing');
    window.removeEventListener('scroll', settle);
  }
  out.addEventListener('focusin', settle);
  out.addEventListener('pointerdown', settle);

  function revisionsFinished(success) {
    revisionState = success ? 'ready' : 'failed';
    if (savedOnly.checked) request();
  }

  // One shared public file. A bookmark URL never becomes part of a request.
  async function loadRevisions() {
    revisionState = 'loading';
    const active = worker, controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 6000);
    try {
      const response = await fetch('data/saved-revisions.json', {
        signal: controller.signal, cache: 'no-cache', referrerPolicy: 'no-referrer'
      });
      if (!response.ok) throw Error('Revisions unavailable');
      const bytes = await response.arrayBuffer();
      if (ready && worker === active) active.postMessage({type: 'revisions', bytes}, [bytes]);
    } catch {
      if (ready && worker === active) revisionsFinished(false);
    } finally { clearTimeout(timeout); }
  }

  function display(data) {
    if (data.serial !== serial) return;
    if (data.needsRevisions && revisionState !== 'failed') {
      status.textContent = 'Αναζήτηση σε προηγούμενες εκδόσεις…';
      if (revisionState === 'idle') loadRevisions();
      return;
    }
    if (serial === typedSerial && !restore && !focusResults && data.results.length > 2) {
      clearTimeout(settleTimer);
      out.classList.add('typing');
      window.addEventListener('scroll', settle, {passive: true, once: true});
      settleTimer = setTimeout(settle, 250);
    } else settle();
    page = data.page;
    writeLocation();
    const articles = data.articles === 1 ? '1 άρθρο' : data.articles + ' άρθρα';
    const count = view.value === 'stories' ? (data.total === 1 ? '1 θέμα' : data.total + ' θέματα') + ' · ' + articles : articles;
    const range = data.pages > 1 ? ' · ' + (data.offset + 1) + '–' + (data.offset + data.results.length) + ' από ' + data.total : '';
    status.textContent = data.total ? count + range
      : savedOnly.checked && savedOnly.disabled ? 'Άνοιξε την αναζήτηση χωρίς το φίλτρο αποθηκευμένων.'
      : savedOnly.checked && !bookmarks.size ? 'Δεν έχεις αποθηκεύσει άρθρα σε αυτό το πρόγραμμα περιήγησης.'
      : 'Δεν βρέθηκαν άρθρα. Δοκίμασε άλλες λέξεις ή άλλαξε τα φίλτρα.';
    if (data.missing) {
      const note = data.needsRevisions ? 'Δεν φορτώθηκαν οι προηγούμενες εκδόσεις. Δοκίμασε ξανά.'
        : 'Αποθηκευμένοι σύνδεσμοι εκτός ευρετηρίου (' + data.missing + ').';
      status.textContent = (data.total ? status.textContent + ' · ' : '') + note;
      byId('retry').hidden = !data.needsRevisions;
    }
    out.replaceChildren(...data.results.map(row => entry(row)));
    byId('pagination').hidden = data.pages < 2;
    byId('page-count').textContent = page + ' / ' + data.pages;
    byId('prev').disabled = page === 1;
    byId('next').disabled = page >= data.pages;
    finish();
  }

  function request() {
    serial++;
    clearTimeout(queued);
    const title = savedOnly.checked ? 'Αποθηκευμένα άρθρα' : searchHeading;
    if (heading.textContent !== title) {
      heading.textContent = title;
      document.title = savedOnly.checked ? title + ' · The Oracle Sovereign' : searchTitle;
    }
    const q = query.value.trim();
    const active = [desks[desk.value], from.value && 'Από ' + date(from.value),
      to.value && 'Έως ' + date(to.value), changes.checked && 'Νέα και μεταβολές'].filter(Boolean);
    byId('filter-description').textContent = active.join(' · ');
    byId('clear-tag').hidden = !tag;
    byId('clear-tag').textContent = '#' + tag + ' ×';
    byId('active-filters').hidden = !(tag || savedOnly.checked || active.length);
    if (!ready) return;
    byId('retry').hidden = true;
    const blank = !(q || tag || savedOnly.checked || active.length);
    byId('explore').hidden = !blank;
    form.querySelector('.presentation').hidden = blank;
    const invalid = from.value && to.value && from.value > to.value;
    if (invalid || blank || (q && q.replace(/["«»“”\s#]/g, '').length < 2)) {
      status.textContent = invalid ? 'Η αρχική ημερομηνία πρέπει να προηγείται της τελικής.'
        : 'Γράψε τουλάχιστον δύο χαρακτήρες ή επίλεξε φίλτρα.';
      worker.postMessage({type: 'cancel', serial});
      settle();
      out.replaceChildren();
      byId('pagination').hidden = true;
      finish();
      return;
    }
    out.setAttribute('aria-busy', 'true');
    queued = setTimeout(() => worker.postMessage({type: 'search', serial, q, page, tag,
      view: view.value, sort: sort.value, desk: desk.value, from: from.value, to: to.value,
      changes: changes.checked, saved: savedOnly.checked ? Array.from(bookmarks) : null}));
  }

  function update() {
    page = 1;
    restore = null;
    savedFocus = null;
    writeLocation();
    request();
  }

  function turn(delta) {
    remember();
    page += delta;
    writeLocation(true);
    focusResults = true;
    request();
  }

  function load() {
    revisionState = 'idle';
    const controller = new AbortController();
    const timer = setTimeout(fail, 15000);
    function fail() {
      clearTimeout(timer);
      clearTimeout(queued);
      controller.abort();
      worker?.terminate();
      ready = false;
      status.textContent = 'Η αναζήτηση δεν φορτώθηκε. Δοκίμασε ξανά ή άνοιξε το αρχείο εκδόσεων.';
      byId('retry').hidden = false;
      out.setAttribute('aria-busy', 'false');
      out.replaceChildren();
      byId('pagination').hidden = true;
    }
    status.textContent = 'Φόρτωση ευρετηρίου…';
    byId('retry').hidden = true;
    try {
      worker = new Worker('assets/search-worker.js?v=2');
      worker.onerror = fail;
      worker.onmessage = ({data}) => {
        if (data.type === 'ready') {
          clearTimeout(timer);
          ready = true;
          byId('coverage').textContent = data.size.toLocaleString('el-GR') + ' άρθρα · ' + date(data.first) + ' – ' + date(data.last);
          // During rollout a cache can still contain the previous text-only index.
          if (!data.classified) {
            byId('coverage').textContent += ' · Προσωρινά χωρίς φίλτρα ενότητας και μεταβολών.';
            desk.value = '';
            changes.checked = false;
            desk.disabled = changes.disabled = true;
            byId('explore').querySelector('.topics').hidden = true;
            byId('explore').querySelector('h2').hidden = true;
          }
          request();
        } else if (data.type === 'revisions') revisionsFinished(true);
        else if (data.type === 'revisions-error') revisionsFinished(false);
        else if (data.type === 'results') display(data);
        else fail();
      };
      fetch('search-index.json', {signal: controller.signal, cache: 'no-cache'})
        .then(response => {
          if (!response.ok) throw Error('Index unavailable');
          return response.arrayBuffer();
        })
        .then(bytes => worker.postMessage({type: 'load', bytes}, [bytes]))
        .catch(() => { if (!controller.signal.aborted) fail(); });
    } catch { fail(); }
  }

  form.hidden = false;
  form.addEventListener('submit', event => {
    event.preventDefault();
    focusResults = true;
    request();
  });
  query.addEventListener('input', () => {
    update();
    typedSerial = serial;
  });
  form.addEventListener('change', event => { if (event.target !== query) update(); });
  byId('filters-toggle').onclick = () => showFilters(filters.hidden);
  byId('clear-tag').onclick = () => { tag = ''; update(); query.focus(); };
  byId('reset').onclick = () => {
    HTMLFormElement.prototype.reset.call(form);
    tag = '';
    showFilters(false);
    update();
    query.focus();
  };
  byId('explore').onclick = event => {
    if (event.target.dataset.desk) {
      desk.value = event.target.dataset.desk;
      focusResults = true;
      update();
    }
  };
  out.onclick = event => {
    const button = event.target.closest('[data-save]');
    if (button) toggleBookmark(button);
    if (event.target.closest('a')) remember();
  };
  byId('prev').onclick = () => turn(-1);
  byId('next').onclick = () => turn(1);
  byId('retry').onclick = () => {
    if (!ready) return load();
    revisionState = 'idle';
    focusResults = true;
    request();
  };
  document.addEventListener('keydown', event => {
    if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey &&
        !event.target.matches('input,select,textarea')) {
      event.preventDefault();
      query.focus();
    }
  });
  window.addEventListener('pagehide', remember);
  window.addEventListener('popstate', () => { readLocation(); request(); });
  window.addEventListener('pageshow', event => {
    if (event.persisted) { readLocation(); refreshBookmarks(); request(); }
  });
  window.addEventListener('storage', event => {
    if (event.key && !event.key.endsWith(':bookmark')) return;
    byId('storage-note').textContent = '';
    refreshBookmarks();
    if (savedOnly.checked) refreshSavedResults(document.activeElement);
    else for (const button of out.querySelectorAll('[data-save]')) {
      button.setAttribute('aria-pressed', String(bookmarks.has(button.dataset.save)));
    }
  });
  readLocation();
  refreshBookmarks();
  request();
  load();
})();
