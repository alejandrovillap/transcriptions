// Windows build: "Summary" and "Facts" tabs of a session (insights.py / insights_api.py),
// layered on the author's app.js without editing it: the tabs are added to #mainTabs,
// switchTab is wrapped, live progress comes over the hub as {"type": "insights"}.
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const T = s => (window.I18N ? I18N.tr(s) : s);
  const KINDS = ['summary', 'facts'];
  const S = { forKey: '', data: null, jobs: {}, filter: { who: '', tag: '', q: '' } };
  const k = () => (st.project && st.sid) ? `${st.project}/${st.sid}` : '';
  const url = kind => sessUrl() + '/insights' + (kind ? '/' + kind : '');
  let timer = null;

  // ── tiny Markdown renderer (headings, lists, tables, bold, italic, code, quotes) ──
  function inline(s) {
    return esc(s)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
      .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<i>$2</i>');
  }
  function md(text) {
    const lines = text.replace(/\r/g, '').replace(/^---\n[\s\S]*?\n---\n?/, '').split('\n');
    const out = [];
    let list = 0, table = null, para = [];
    const flushPara = () => { if (para.length) { out.push(`<p>${inline(para.join(' '))}</p>`); para = []; } };
    const closeLists = (to = 0) => { while (list > to) { out.push('</ul>'); list--; } };
    const flushTable = () => {
      if (!table) return;
      const rows = table.filter(r => !/^\|\s*-/.test(r)).map(r => r.replace(/^\||\|$/g, '').split('|').map(c => c.trim()));
      out.push('<table>' + rows.map((r, i) => `<tr>${r.map(c => i ? `<td>${inline(c)}</td>` : `<th>${inline(c)}</th>`).join('')}</tr>`).join('') + '</table>');
      table = null;
    };
    for (const raw of lines) {
      const line = raw.replace(/\s+$/, '');
      if (/^\|/.test(line)) { flushPara(); closeLists(); (table = table || []).push(line); continue; }
      flushTable();
      let m;
      if (!line.trim()) { flushPara(); closeLists(); continue; }
      if ((m = line.match(/^(#{1,4})\s+(.*)$/))) { flushPara(); closeLists(); out.push(`<h${m[1].length + 1}>${inline(m[2])}</h${m[1].length + 1}>`); continue; }
      if ((m = line.match(/^(\s*)[-*]\s+(.*)$/))) {
        flushPara();
        const depth = Math.floor(m[1].length / 2) + 1;
        while (list < depth) { out.push('<ul>'); list++; }
        closeLists(depth);
        out.push(`<li>${inline(m[2])}</li>`);
        continue;
      }
      if ((m = line.match(/^>\s?(.*)$/))) { flushPara(); closeLists(); out.push(`<blockquote>${inline(m[1])}</blockquote>`); continue; }
      closeLists();
      para.push(line.trim());
    }
    flushPara(); closeLists(); flushTable();
    return out.join('\n');
  }

  // ── facts: parse the sheet into cards ──
  window.InsMD = { md: s => md(s), inline: s => inline(s) };   // projectstate.js reuses it
  function parseFacts(text) {
    const body = text.replace(/^---\n[\s\S]*?\n---\n?/, '');
    const facts = [];
    let topic = '';
    const chunks = body.split(/^(?=## |### \[F\d+\])/m);
    for (const c of chunks) {
      const h2 = c.match(/^## (.*)/);
      if (h2) { topic = h2[1].replace(/^\d+\.\s*/, ''); continue; }
      const h3 = c.match(/^### \[(F\d+)\]\s*(.*)/);
      if (!h3) continue;
      const field = name => { const m = c.match(new RegExp(`^- \\*\\*(?:${name}):\\*\\*\\s*(.*)$`, 'mi')); return m ? m[1].trim() : ''; };
      facts.push({
        id: h3[1], title: h3[2].trim(), topic,
        speaker: field('Speaker|Hablante|Quién'), time: field('Timestamp|Momento|Hora').replace(/`/g, ''),
        context: field('Context|Contexto'), statement: field('Statement|Declaración|Qué dijo'),
        quote: field('Quote|Cita'), tags: [...c.matchAll(/#((?:type|topic)\/[a-z0-9][a-z0-9._-]*)/g)].map(m => m[1]),
      });
    }
    const overview = (body.match(/^## Overview[\s\S]*?(?=^## )/m) || [''])[0];
    const open = (body.match(/^## Open items[\s\S]*$/m) || [''])[0];
    return { facts, overview, open };
  }
  const who = f => f.speaker.replace(/\s*\(.*$/, '').trim();

  // ── data ──
  async function load(force) {
    const key = k();
    if (!key) { S.data = null; S.forKey = ''; return render(); }
    if (key !== S.forKey) { S.forKey = key; S.data = null; S.filter = { who: '', tag: '', q: '' }; }
    else if (S.data && !force) return render();
    try {
      const d = await api('GET', url());
      if (k() !== key) return;
      S.data = d;
      S.jobs = d.jobs || {};
    } catch (_) { S.data = null; }
    render();
  }

  async function run(kind) {
    try {
      S.jobs[kind] = await api('POST', url(kind));
      render();
    } catch (e) { fail(e); }
  }

  function edit(kind) {
    const cur = S.data && S.data[kind] ? S.data[kind].text : '';
    openModal(`<div class="modal-head"><h2>${esc(T(kind === 'facts' ? 'Edit the facts' : 'Edit the summary'))}</h2>
      <p>${esc(T('Markdown. Your edits are kept until you generate it again.'))}</p></div>
      <textarea class="field ins-edit" id="insText" spellcheck="true"></textarea>
      <div class="modal-foot"><button class="ghost-btn" data-close>${esc(T('Cancel'))}</button>
      <button class="primary-btn" id="insSave">${esc(T('Save'))}</button></div>`,
    root => {
      $('#insText', root).value = cur;
      $('[data-close]', root).onclick = closeModal;
      $('#insSave', root).onclick = async () => {
        try {
          S.data[kind] = await api('PUT', url(kind), { text: $('#insText', root).value });
          closeModal(); render(); toast(T('Saved'), 'ok', 1500);
        } catch (e) { fail(e); }
      };
    });
  }

  // ── tabs ──
  function ensureTabs() {
    const tabs = $('#mainTabs'), after = $('#tab-minutes');
    if (!tabs || !after || $('#tab-summary')) return;
    const minBtn = $('#mainTabs .tab[data-tab="minutes"]');
    for (const kind of [...KINDS].reverse()) {
      const b = document.createElement('button');
      b.className = 'tab';
      b.dataset.tab = kind;
      b.innerHTML = `${kind === 'facts' ? 'Facts' : 'Summary'} <span class="tab-badge" id="${kind}Badge"></span>`;
      b.onclick = () => switchTab(kind);
      minBtn ? minBtn.after(b) : tabs.appendChild(b);
      const body = document.createElement('div');
      body.className = 'tab-body hidden';
      body.id = `tab-${kind}`;
      body.innerHTML = `<div class="doc-toolbar" id="${kind}Toolbar"></div><div class="job-card hidden" id="${kind}Job"></div>
        <div class="ins-scroll hidden" id="${kind}Doc"></div><div class="empty hidden" id="${kind}Empty"></div>`;
      after.after(body);
    }
    if (typeof switchTab === 'function') {
      const orig = switchTab;
      // eslint-disable-next-line no-global-assign
      switchTab = tab => {
        orig(tab);
        $$('#mainTabs .tab').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
        KINDS.forEach(kind => $(`#tab-${kind}`)?.classList.toggle('hidden', tab !== kind));
        if (KINDS.includes(tab)) load();
      };
    }
  }
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  function badge(kind) {
    const b = $(`#${kind}Badge`);
    if (!b) return;
    const j = S.jobs[kind], d = S.data && S.data[kind];
    const want = j && j.status === 'running' ? '…' : d ? (kind === 'facts' ? String(d.count || 0) : '✓') : '';
    if (b.textContent !== want) b.textContent = want;
  }

  function render() {
    KINDS.forEach(badge);
    if (!KINDS.includes(st.tab)) return;
    const kind = st.tab;
    const tb = $(`#${kind}Toolbar`), job = $(`#${kind}Job`), doc = $(`#${kind}Doc`), empty = $(`#${kind}Empty`);
    if (!tb) return;
    const d = S.data && S.data[kind];
    const j = S.jobs[kind];
    const runningNow = j && j.status === 'running';
    const canRun = !!st.claude && !!st.session && !(st.session && st.session.live);
    const label = d ? T('Generate again') : T(kind === 'facts' ? 'Extract facts' : 'Write summary');
    const runBtn = `<button class="beautify-btn" id="${kind}Run" style="height:30px;border-radius:8px;font-size:12.5px" ${canRun && !runningNow ? '' : 'disabled'}>${ICON.sparkle}${esc(label)}</button>`;

    if (runningNow) {
      job.classList.remove('hidden');
      const steps = (j.steps || []).slice(-6);
      job.innerHTML = `<div class="jc-head"><div style="flex:1"><div class="jc-title">${esc(T(kind === 'facts' ? 'Extracting the facts' : 'Writing the summary'))}</div>
        <div class="jc-sub">${j.chars ? `${(j.chars / 1024).toFixed(1)} KB` : esc(T('Claude is reading the meeting'))}</div></div>
        <span class="mono" id="${kind}Elapsed" style="font-size:20px">${fmtDur(Date.now() / 1000 - j.started)}</span>
        <button class="cancel-x" id="${kind}Cancel" title="${esc(T('Cancel'))}">${ICON.x}</button></div>
        <div class="bar"><i></i></div>
        <ul class="steps">${steps.map((s, i) => `<li class="${i === steps.length - 1 ? 'cur' : ''}">${i === steps.length - 1 ? '<span class="spinner"></span>' : '<svg viewBox="0 0 12 12" class="ok"><path d="M2.5 6.2l2.2 2.2 4.8-4.8"/></svg>'}<span class="st mono">${fmtDur(s.t)}</span><span class="sx">${esc(T(s.text))}</span></li>`).join('')}</ul>`;
      $(`#${kind}Cancel`).onclick = () => api('DELETE', url(kind)).catch(fail);
      if (!timer) timer = setInterval(() => {
        const kk = st.tab, jj = S.jobs[kk], el = $(`#${kk}Elapsed`);
        if (el && jj && jj.status === 'running') el.textContent = fmtDur(Date.now() / 1000 - jj.started);
        else { clearInterval(timer); timer = null; }
      }, 1000);
    } else {
      job.classList.add('hidden');
    }

    if (!d) {
      tb.innerHTML = '';
      doc.classList.add('hidden');
      empty.classList.toggle('hidden', !!runningNow);
      const failed = j && j.status === 'failed' ? `<p style="color:var(--rec)">⚠ ${esc(T('It failed'))}: ${esc((j.error || '').slice(0, 240))}</p>` : '';
      empty.innerHTML = kind === 'facts'
        ? `<div class="art">${ICON.doc}</div><h3>${esc(T('No facts yet'))}</h3><p>${esc(T('Who said what, when and in what context: one card per fact, with its time and tags, to find later by person or topic.'))}</p>${failed}${st.session ? `<div style="margin-top:10px">${runBtn}</div>` : ''}`
        : `<div class="art">${ICON.doc}</div><h3>${esc(T('No summary yet'))}</h3><p>${esc(T('What was agreed, what is new, who said what and the next steps, in one page.'))}</p>${failed}${st.session ? `<div style="margin-top:10px">${runBtn}</div>` : ''}`;
      const b = $(`#${kind}Run`); if (b) b.onclick = () => run(kind);
      return;
    }

    empty.classList.add('hidden');
    doc.classList.remove('hidden');
    const meta = [
      d.at ? `<span>${esc(d.at)}</span>` : '',
      d.source ? `<span>${esc(T('from the'))} ${esc(d.source)}</span>` : '',
      d.edited ? `<span>${esc(T('edited'))}</span>` : '',
      d.stale ? `<span style="color:var(--warn, #c77700)" title="${esc(T('The meeting has new speech or a new annotated version since'))}">${esc(T('out of date'))}</span>` : '',
      d.cost != null ? `<span>$${Number(d.cost).toFixed(2)}</span>` : '',
    ].join('');

    if (kind === 'summary') {
      tb.innerHTML = `<div class="doc-meta">${meta}</div><div class="spacer"></div>${runBtn}
        <button class="ghost-btn small" id="summaryEdit">${esc(T('Edit'))}</button>`;
      const html = md(d.text);
      if (doc.dataset.src !== d.text) { doc.innerHTML = `<div class="ins-md">${html}</div>`; doc.dataset.src = d.text; }
    } else {
      const p = parseFacts(d.text);
      const people = [...new Set(p.facts.map(who).filter(Boolean))].sort();
      const tags = [...new Set(p.facts.flatMap(f => f.tags))].sort((a, b) => (a.startsWith('type/') ? 0 : 1) - (b.startsWith('type/') ? 0 : 1) || a.localeCompare(b));
      const F = S.filter;
      const q = F.q.toLowerCase();
      const shown = p.facts.filter(f => (!F.who || who(f) === F.who) && (!F.tag || f.tags.includes(F.tag))
        && (!q || [f.title, f.statement, f.context, f.quote, f.speaker].join(' ').toLowerCase().includes(q)));
      tb.innerHTML = `<div class="doc-meta"><span><b>${p.facts.length}</b> ${esc(T('facts'))}</span>${meta}</div><div class="spacer"></div>${runBtn}
        <button class="ghost-btn small" id="factsEdit">${esc(T('Edit'))}</button>`;
      const key = JSON.stringify([d.text, F]);
      if (doc.dataset.src !== key) {
        doc.dataset.src = key;
        doc.innerHTML = `<div class="ins-md ins-facts">
          ${p.overview ? `<div class="ins-overview">${md(p.overview)}</div>` : ''}
          <div class="ins-filters">
            <select class="field" id="insWho"><option value="">${esc(T('Everyone'))}</option>${people.map(n => `<option ${n === F.who ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>
            <select class="field" id="insTag"><option value="">${esc(T('All tags'))}</option>${tags.map(t => `<option value="${esc(t)}" ${t === F.tag ? 'selected' : ''}>#${esc(t)}</option>`).join('')}</select>
            <input class="field" id="insQ" placeholder="${esc(T('Search the facts'))}" value="${esc(F.q)}">
            <span class="ins-count">${shown.length} / ${p.facts.length}</span>
          </div>
          ${shown.map(f => `<div class="ins-fact">
            <div class="ins-fh"><span class="ins-id mono">${esc(f.id)}</span><b>${inline(f.title)}</b><span class="spacer"></span><span class="mono ins-time">${esc(f.time)}</span></div>
            <div class="ins-who">${inline(f.speaker)}${f.topic ? ` · <span class="ins-topic">${inline(f.topic)}</span>` : ''}</div>
            ${f.statement ? `<p>${inline(f.statement)}</p>` : ''}
            ${f.quote ? `<blockquote>${inline(f.quote.replace(/^\*|\*$/g, ''))}</blockquote>` : ''}
            ${f.context ? `<div class="ins-ctx"><b>${esc(T('Context'))}:</b> ${inline(f.context)}</div>` : ''}
            <div class="ins-tags">${f.tags.map(t => `<button class="ins-tag" data-tag="${esc(t)}">#${esc(t)}</button>`).join('')}</div>
          </div>`).join('') || `<p class="ins-none">${esc(T('No fact matches the filters.'))}</p>`}
          ${p.open ? `<div class="ins-open">${md(p.open)}</div>` : ''}
        </div>`;
        $('#insWho', doc).onchange = e => { F.who = e.target.value; render(); };
        $('#insTag', doc).onchange = e => { F.tag = e.target.value; render(); };
        const qi = $('#insQ', doc);
        qi.oninput = e => { F.q = e.target.value; clearTimeout(qi._t); qi._t = setTimeout(() => { render(); const n = $('#insQ'); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } }, 250); };
        doc.querySelectorAll('.ins-tag').forEach(b => b.onclick = () => { F.tag = F.tag === b.dataset.tag ? '' : b.dataset.tag; render(); });
      }
    }
    const b = $(`#${kind}Run`); if (b) b.onclick = () => run(kind);
    const e = $(`#${kind}Edit`); if (e) e.onclick = () => edit(kind);
  }

  // ── live updates ──
  if (typeof handle === 'function') {
    const orig = handle;
    // eslint-disable-next-line no-global-assign
    handle = async m => {
      if (m && m.type === 'insights') {
        const mine = `${m.project}/${m.sid}` === k();
        const was = mine && S.jobs[m.kind] && S.jobs[m.kind].status;
        if (mine) S.jobs[m.kind] = m;
        if (m.status !== 'running') {
          if (m.status === 'done') toast(`${T(m.kind === 'facts' ? 'Facts ready' : 'Summary ready')} · ${sidLabel(m.sid)}`, 'ok', 5000);
          else if (m.status === 'failed' && (was === 'running' || !mine)) toast(`${T(m.kind === 'facts' ? 'The facts failed' : 'The summary failed')}: ${m.error || ''}`, 'error', 8000);
          if (mine) return load(true);
        }
        if (mine) render();
        return;
      }
      return orig(m);
    };
  }

  // ── settings: Settings → AI gets the "after the final version" switch ──
  function enhanceSettings() {
    const modal = $('.modal');
    if (!modal || $('#insSet', modal) || typeof st === 'undefined' || !st.settings) return;
    const pane = $('.win-pane[data-k="ai"]', modal);
    if (!pane) return;
    const div = document.createElement('div');
    div.className = 'frow';
    div.id = 'insSet';
    div.innerHTML = `<label>${esc(T('Summary and facts'))}</label><div>
      <label class="chk"><input type="checkbox" id="insAuto" ${st.settings.auto_insights !== false ? 'checked' : ''}> ${esc(T('Write them on their own after the final version'))}</label>
      <div class="hint">${esc(T('Two more Claude calls per meeting. You can always generate them from their tabs.'))}</div></div>`;
    pane.appendChild(div);
    $('#insAuto', div).onchange = async e => {
      try { st.settings = await api('POST', '/api/settings', { auto_insights: e.target.checked }); toast(T('Saved'), 'ok', 1500); } catch (err) { fail(err); }
    };
  }

  const style = document.createElement('style');
  style.textContent = `
    .ins-scroll { flex: 1; min-height: 0; overflow: auto; }
    .panel-head:has(> #mainTabs) { flex-wrap: wrap; row-gap: 6px; height: auto; }
    #mainTabs { flex: 0 1 auto; min-width: 0; }
    #mainTabs .tab { flex-shrink: 0; }
    #beautifyCtl, #dlBtn { flex-shrink: 0; margin-left: auto; }
    #beautifyCtl + #dlBtn { margin-left: 0; }
    .ins-md { max-width: 900px; margin: 0 auto; padding: 18px 26px 40px; line-height: 1.55; font-size: 14px; }
    .ins-md h2 { font-size: 20px; margin: 6px 0 10px; } .ins-md h3 { font-size: 15.5px; margin: 20px 0 6px; }
    .ins-md h4, .ins-md h5 { font-size: 14px; margin: 14px 0 4px; }
    .ins-md ul { margin: 4px 0 8px; padding-left: 22px; } .ins-md li { margin: 2px 0; }
    .ins-md table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 13px; }
    .ins-md th, .ins-md td { border: 1px solid var(--line); padding: 5px 8px; text-align: left; vertical-align: top; }
    .ins-md th { background: var(--panel-2); }
    .ins-md code { font-size: 12px; background: var(--panel-2); padding: 1px 5px; border-radius: 5px; }
    .ins-md blockquote { margin: 6px 0; padding: 4px 12px; border-left: 3px solid var(--accent, #3b82f6); color: var(--muted); font-style: italic; }
    .ins-overview { background: var(--panel-2); border: 1px solid var(--line); border-radius: 10px; padding: 4px 16px 8px; margin-bottom: 14px; }
    .ins-filters { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; position: sticky; top: 0; background: var(--bg); padding: 8px 0; z-index: 1; }
    .ins-filters .field { height: 30px; } #insQ { flex: 1; min-width: 160px; }
    .ins-count { color: var(--muted); font-size: 12px; }
    .ins-fact { border: 1px solid var(--line); border-radius: 10px; padding: 10px 14px; margin: 10px 0; }
    .ins-fh { display: flex; gap: 8px; align-items: baseline; }
    .ins-id { font-size: 11.5px; color: var(--faint); } .ins-time { font-size: 12px; color: var(--muted); }
    .ins-who { font-size: 12.5px; color: var(--muted); margin: 2px 0 4px; }
    .ins-fact p { margin: 4px 0; } .ins-ctx { font-size: 12.5px; color: var(--muted); margin-top: 4px; }
    .ins-tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }
    .ins-tag { font: 11.5px var(--mono, monospace); border: 1px solid var(--line); background: var(--panel-2); color: var(--muted); border-radius: 20px; padding: 1px 8px; cursor: pointer; }
    .ins-tag:hover { color: var(--ink); }
    .ins-none { color: var(--muted); text-align: center; margin: 24px 0; }
    .ins-edit { width: 100%; min-height: 52vh; font: 12.5px/1.45 var(--mono, monospace); resize: vertical; }
  `;
  document.head.appendChild(style);

  function tick() {
    ensureTabs();
    enhanceSettings();
    if (k() !== S.forKey) load();
  }
  tick();
  new MutationObserver(tick).observe(document.body, { childList: true, subtree: true });
})();
