/* These clocks belong only to the current newspaper. No collection is started here. */
(() => {
  'use strict';
  const date = document.querySelector('meta[name="oracle-day-id"]')?.content;
  const slot = document.querySelector('[data-published-slot]')?.dataset.publishedSlot;
  const delay = document.querySelector('[data-edition-delay]');
  const wire = document.querySelector('.wire-clock');
  if (!date || !slot || !delay || !wire) return;
  const clock = new Intl.DateTimeFormat('en-GB', {
    timeZone:'Asia/Nicosia', year:'numeric', month:'2-digit', day:'2-digit',
    hour:'2-digit', minute:'2-digit', hourCycle:'h23'
  });
  const parts = at => Object.fromEntries(clock.formatToParts(at).map(p=>[p.type,p.value]));
  const minute = 60000;
  let checked, pending = false, report;

  function edition(now) {
    // Allow half an hour for the 07:30 and 19:30 editions to reach both sites.
    // Before 08:00 the expected issue is yesterday evening, including at a DST change.
    const {year,month,day,hour} = parts(now);
    const target = new Date(Date.UTC(+year,+month-1,+day-(+hour<8 ? 1 : 0))).toISOString().slice(0,10);
    const morning = +hour>=8 && +hour<20;
    const late = date < target || (date === target && !morning && slot === 'morning');
    const message = late ? 'Δεν εμφανίζεται ακόμη η ' + (morning ? 'πρωινή' : 'βραδινή') +
      ' έκδοση της ' + target.split('-').reverse().join('/') + '. Διαβάζεις την τελευταία διαθέσιμη έκδοση.' : '';
    if (delay.textContent !== message) delay.textContent = message;
    delay.hidden = !late;
  }

  function display(now) {
    const success = report?.last_success_at;
    const at = Date.parse(success);
    const valid = typeof success === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(success) &&
      Number.isFinite(at) && at <= now + 5*minute &&
      ['ok','degraded','failed'].includes(report.status);
    if (!valid) {
      wire.textContent = 'Ροή · Άγνωστη ώρα συλλογής';
      wire.dataset.health = 'unknown';
      wire.removeAttribute('aria-label');
      wire.removeAttribute('title');
      return;
    }
    const p = parts(at);
    const stale = now - at > 90*minute;
    const state = report.status;
    const note = (stale ? ' · καθυστέρηση' : '') + (state === 'failed' ? ' · αποτυχία ελέγχου' :
      state === 'degraded' ? ' · μερική κάλυψη' : '');
    const time = document.createElement('time');
    time.dateTime = success;
    time.textContent = p.day+'/'+p.month+' '+p.hour+':'+p.minute;
    wire.replaceChildren('Ροή · ',time,note);
    const label = 'Ροή ειδήσεων · Τελευταία επιτυχής συλλογή ' + p.day+'/'+p.month+'/'+p.year+
      ' '+p.hour+':'+p.minute+' Κύπρου'+note;
    wire.title = label;
    wire.setAttribute('aria-label',label);
    wire.dataset.health = stale ? 'late' : state;
  }

  async function update() {
    if (!wire.isConnected) { clearInterval(timer); return; }
    const now = Date.now();
    edition(now);
    if (checked && !pending) display(now);
    if (document.hidden || pending || (checked && now-checked < 30*minute)) return;
    checked = now;
    pending = true;
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),6000);
    try {
      const result = await fetch('https://raw.githubusercontent.com/JoDemon9/oracle-briefing/main/docs/wire-health.json',
        {cache:'no-store', signal:controller.signal, credentials:'omit', referrerPolicy:'no-referrer'});
      report = result.ok ? await result.json() : null;
    } catch { report = null; }
    finally {
      clearTimeout(timeout);
      pending = false;
      display(Date.now());
    }
  }
  const timer = setInterval(update,minute);
  document.addEventListener('visibilitychange',update);
  window.addEventListener('pageshow',update);
  update();
})();
