/* Keep parsing, normalization and full-text matching off the reader's thread. */
'use strict';

const PAGE_SIZE = 24;
const changed = new Set(['NEW', 'UPDATED', 'REVERSAL', 'CORRECTION']);
const fold = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  .toLowerCase().replace(/ς/g, 'σ').replace(/\s+/g, ' ').trim();

let index;
let byUrl, revisions;
let current;

function prepare(bytes, previous = false) {
  const rows = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes));
  if (!Array.isArray(rows) || (!previous && !rows.length)) throw Error('Empty index');
  for (const row of rows) {
    if (!row.id || !row.headline || !row.edition_id || !Array.isArray(row.driver_tags) ||
        !/^articles\/[\w-]+\/[\w-]+\.html$/.test(row.url) || !/^\d{4}-\d\d-\d\d$/.test(row.date))
      throw Error('Invalid article');
    if (previous && (!/^\d{4}-\d\d-\d\d-(morning|midday|evening)$/.test(row.edition_id)
        || row.date !== row.edition_id.slice(0, 10) || row.url.split('/')[1] !== row.edition_id))
      throw Error('Mismatched revision');
    row.previous = previous;
    row.title = fold(row.headline);
    row.tags = fold(row.driver_tags.join(' '));
    row.intro = fold(row.summary);
    row.text = fold(row.body);
    row.time = Date.parse(row.edition_at || row.date);
    if (!Number.isFinite(row.time)) throw Error('Invalid date');
  }
  // Sorting once also keeps history newest-first regardless of the result sort.
  rows.sort((a, b) => b.time - a.time);
  return rows;
}

function terms(query) {
  const words = fold(query).replace(/[«»“”]/g, '"').match(/"[^"]+"|[^\s"]+/g) || [];
  return [...new Set(words.map(word => word.replace(/^"|"$/g, '').replace(/^#/, '').trim()).filter(Boolean))];
}

function rank(row, words) {
  let score = 0;
  for (const word of words) {
    if (row.title === word) score += 12;
    else if (row.title.includes(word)) score += 8;
    else if (row.tags.includes(word)) score += 6;
    else if (row.intro.includes(word)) score += 2;
    else if (!row.text.includes(word)) return -1;
  }
  return score;
}

function excerpt(row, words) {
  const term = words.find(word => !row.title.includes(word) && !row.intro.includes(word)
    && row.text.includes(word));
  const text = term ? row.body.replace(/\s+/g, ' ').trim() : row.summary;
  const start = term ? Math.max(0, row.text.indexOf(term) - 48) : 0;
  const end = start + 176;
  return (start ? '…' : '') + text.slice(start, end).trim() + (text.length > end ? '…' : '');
}

function reference(row) {
  const {url, headline, date, edition_id, desk, change_status} = row;
  return {url, headline, date, edition_id, desk, change_status, previous: row.previous};
}

async function search(request) {
  const {q, tag, desk, from, to, saved, changes, view, sort, serial} = request;
  const words = terms(q);
  let rows = index, missing = 0;
  if (saved) {
    // Keep retired articles out of ordinary results, including grouped history.
    byUrl ??= new Map(index.map(row => [row.url, row]));
    rows = [];
    for (const url of new Set(saved)) {
      const row = byUrl.get(url) || revisions?.get(url);
      if (row) rows.push(row);
      else missing++;
    }
    rows.sort((a, b) => b.time - a.time);
  }
  const matches = new Map();
  let articles = 0;
  let start = performance.now();

  for (let i = 0; i < rows.length; i++) {
    // Let newer queries supersede a slow scan on a busy or low-power device.
    if (i % 128 === 0 && performance.now() - start > 8) {
      await new Promise(resolve => setTimeout(resolve, 0));
      if (serial !== current) return;
      start = performance.now();
    }
    const row = rows[i];
    if ((desk && desk !== row.desk) || (from && row.date < from) || (to && row.date > to)
        || (changes && !changed.has(row.change_status)) || (tag && !row.driver_tags.includes(tag))) continue;
    const score = rank(row, words);
    if (score < 0) continue;
    articles++;
    const key = view === 'editions' ? row.url : row.id;
    const group = matches.get(key);
    if (group) {
      group.earlier.push(row);
      group.score = Math.max(group.score, score);
    } else {
      matches.set(key, {row, score, earlier: []});
    }
  }

  const groups = Array.from(matches.values());
  // Map iteration already gives newest first. Stable ties retain that order.
  if (sort === 'relevance' && words.length) groups.sort((a, b) => b.score - a.score);
  if (sort === 'oldest') groups.sort((a, b) => a.row.time - b.row.time);
  const pages = Math.ceil(groups.length / PAGE_SIZE);
  const page = Math.max(1, Math.min(request.page, pages));
  const offset = (page - 1) * PAGE_SIZE;
  const results = groups.slice(offset, offset + PAGE_SIZE).map(({row, earlier}) => ({
    ...reference(row), excerpt: excerpt(row, words), earlier: earlier.map(reference)
  }));
  postMessage({type: 'results', serial, page, pages, offset, total: matches.size, articles, results,
    missing, needsRevisions: missing > 0 && !revisions});
}

self.onmessage = async ({data}) => {
  try {
    if (data.type === 'load') {
      index = prepare(data.bytes);
      byUrl = revisions = undefined;
      postMessage({type: 'ready', size: index.length, first: index.at(-1).date, last: index[0].date,
        classified: index.every(row => row.desk && 'change_status' in row)});
    } else if (data.type === 'revisions') {
      revisions = new Map(prepare(data.bytes, true).map(row => [row.url, row]));
      postMessage({type: 'revisions', size: revisions.size});
    } else {
      current = data.serial;
      if (data.type === 'search') await search(data);
    }
  } catch {
    postMessage({type: data.type === 'revisions' ? 'revisions-error' : 'error'});
  }
};
