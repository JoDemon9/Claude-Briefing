/* This list is a local view of the current, already published newspaper. */
(() => {
  'use strict';
  const panel = document.querySelector('[data-follow-panel]');
  if (!panel) return;
  const key = 'oracle:follows:v1';
  const choices = panel.querySelector('[data-follow-options]');
  const list = panel.querySelector('[data-follow-list]');
  const clear = panel.querySelector('[data-follow-clear]');
  const status = panel.querySelector('[data-follow-status]');
  const tags = new Map(), programmes = new Map();
  const localTags = new Map([['tag:cyprus', 'Κύπρος'], ['tag:limassol', 'Λεμεσός']]);
  // The initial comparison time belongs to this edition, independent of later filter changes.
  const cutoff = Date.parse(document.querySelector('[data-delta-baseline]')?.value);
  const stories = [];
  let selected = new Set();

  function node(name, text) {
    const item = document.createElement(name);
    if (text) item.textContent = text;
    return item;
  }

  for (const article of document.querySelectorAll('article[data-intelligence-story][data-driver-tags]')) {
    if (!article.id || !article.querySelector('h2,h3')) continue;
    const tokens = article.dataset.driverTags.split(/\s+/).filter(Boolean);
    for (const tag of tokens) tags.set('tag:' + tag, '#' + tag);
    const updated = !Number.isFinite(cutoff) ||
      JSON.parse(article.dataset.changeTimes || '[]').some(at => Date.parse(at) > cutoff);
    stories.push({article, tokens, updated});
  }
  const calls = [...document.querySelectorAll('[data-follow-program]')];
  for (const call of calls) {
    const title = call.querySelector('[data-program-title],h3').textContent;
    programmes.set('call:' + call.dataset.followProgram, title);
  }

  function options(legend, items) {
    if (!items.size) return;
    const group = node('fieldset');
    group.append(node('legend', legend));
    for (const [value, name] of items) {
      const label = node('label');
      const input = node('input');
      input.type = 'checkbox';
      input.value = value;
      input.checked = selected.has(value);
      label.append(input, node('span', name));
      group.append(label);
    }
    choices.append(group);
  }

  function render() {
    clear.hidden = !selected.size;
    list.replaceChildren();
    list.hidden = !selected.size;
    if (!selected.size) return;
    const matches = [];
    function add(target, label, title, priority) {
      const link = node('a', title);
      link.href = '#' + target.id;
      const item = node('li');
      item.append(node('span', label), link);
      matches.push({priority, item});
    }
    for (const call of calls) {
      const id = 'call:' + call.dataset.followProgram;
      if (!selected.has(id)) continue;
      const current = call.hasAttribute('data-current-call');
      const text = current ? 'Με ενεργή προθεσμία στην έκδοση' : call.querySelector('[data-program-status]').textContent;
      add(call, text, programmes.get(id), current ? 0 : 3);
    }
    const labels = {CORRECTION: 'Διόρθωση', REVERSAL: 'Ανατροπή', UPDATED: 'Ενημέρωση', NEW: 'Νέο'};
    for (const {article, tokens, updated} of stories) {
      if (!tokens.some(tag => selected.has('tag:' + tag))) continue;
      const label = updated && labels[article.dataset.changeStatus];
      if (!label && document.documentElement.dataset.edition === 'evening') continue;
      add(article, label || 'Στην έκδοση', article.querySelector('h2,h3').textContent, label ? 1 : 2);
    }
    list.append(node('h3', 'Από τις επιλογές μου'));
    if (!matches.length) {
      list.append(node('p', 'Δεν υπάρχουν αντίστοιχες αναφορές σε αυτή την έκδοση.'));
      return;
    }
    const ul = node('ul');
    ul.append(...matches.sort((a, b) => a.priority - b.priority).map(m => m.item));
    list.append(ul);
  }

  function load() {
    try {
      const raw = JSON.parse(localStorage.getItem(key) || '[]');
      selected = new Set(Array.isArray(raw) ? raw.filter(v => typeof v === 'string'
        && /^(tag|call):[a-z0-9_-]{1,120}$/.test(v)) : []);
    } catch {
      selected.clear();
      status.textContent = 'Οι επιλογές είναι διαθέσιμες μόνο για αυτή την προβολή.';
    }
    choices.replaceChildren();
    const topics = new Map();
    for (const [id, label] of localTags) if (tags.has(id)) topics.set(id, label);
    for (const [id, label] of tags) if (!topics.has(id)) topics.set(id, label);
    options('Θέματα', topics);
    options('Προγράμματα', programmes);
    options('Εκτός αυτής της έκδοσης', new Map([...selected]
      .filter(id => !tags.has(id) && !programmes.has(id))
      .map(id => [id, id.replace(/^tag:/, '#').replace(/^call:/, '')])));
    render();
  }

  function save() {
    try {
      if (selected.size) localStorage.setItem(key, JSON.stringify([...selected]));
      else localStorage.removeItem(key);
      status.textContent = selected.size ? 'Οι επιλογές αποθηκεύτηκαν.' : 'Οι επιλογές διαγράφηκαν.';
    } catch {
      status.textContent = 'Η αποθήκευση δεν είναι διαθέσιμη. Οι επιλογές ισχύουν μόνο για αυτή την προβολή.';
    }
    render();
  }

  choices.addEventListener('change', event => {
    const input = event.target;
    if (input.checked) selected.add(input.value);
    else selected.delete(input.value);
    save();
  });
  clear.addEventListener('click', () => {
    selected.clear();
    for (const input of choices.querySelectorAll('input')) input.checked = false;
    save();
    panel.querySelector('summary').focus();
  });
  window.addEventListener('storage', event => { if (!event.key || event.key === key) load(); });
  window.addEventListener('pageshow', event => { if (event.persisted) load(); });
  load();
  panel.hidden = false;
})();
