// Windows build: "Project status" and "Briefing" (project_state.py / state_api.py), layered on
// the author's app.js without editing it. A button in the top bar opens a wide dialog with two
// views; /?briefing=<project> (opened by the call watcher when a call starts) opens the briefing.
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const T = s => (window.I18N ? I18N.tr(s) : s);
  const MD = s => (window.InsMD ? InsMD.md(s) : `<pre>${esc(s)}</pre>`);
  const IN = s => (window.InsMD ? InsMD.inline(s) : esc(s));
  const V = { view: 'state', data: null, brief: null, job: null, open: false };
  const url = p => `/api/projects/${encodeURIComponent(p || st.project)}`;
  let timer = null;

  function addButton() {
    const bar = $('.top-actions');
    if (!bar || $('#psBtn')) return;
    const b = document.createElement('button');
    b.className = 'ghost-btn small';
    b.id = 'psBtn';
    b.title = T('Status of the project and briefing for the next call');
    b.innerHTML = `${ICON.doc}<span>${esc(T('Project status'))}</span>`;
    b.onclick = () => open('state');
    bar.prepend(b);
  }

  async function load() {
    if (!st.project) return;
    try {
      const [d, br] = await Promise.all([api('GET', url() + '/state'), api('GET', url() + '/briefing' + (V.view === 'brief' ? '' : '?title='))]);
      V.data = d; V.job = d.job; if (V.view === 'brief' || !V.brief) V.brief = br;
    } catch (e) { fail(e); }
    render();
  }

  async function run(mode) {
    try { V.job = await api('POST', url() + '/state', { mode }); render(); } catch (e) { fail(e); }
  }

  function edit() {
    const cur = V.data ? V.data.text : '';
    openModal(`<div class="modal-head"><h2>${esc(T('Edit the project status'))}</h2>
      <p>${esc(T('Markdown. The next meeting is added on top of your version.'))}</p></div>
      <textarea class="field ins-edit" id="psText"></textarea>
      <div class="modal-foot"><button class="ghost-btn" data-close>${esc(T('Cancel'))}</button>
      <button class="primary-btn" id="psSave">${esc(T('Save'))}</button></div>`,
    root => {
      $('#psText', root).value = cur;
      $('[data-close]', root).onclick = () => open('state');
      $('#psSave', root).onclick = async () => {
        try { V.data = { ...V.data, ...(await api('PUT', url() + '/state', { text: $('#psText', root).value })) }; open('state'); toast(T('Saved'), 'ok', 1500); }
        catch (e) { fail(e); }
      };
    });
  }

  // #modalBody is shared by every dialog: only ours is wide
  if (typeof openModal === 'function') {
    const origOpen = openModal;
    // eslint-disable-next-line no-global-assign
    openModal = (html, onMount) => { $('#modalBody').classList.remove('ps-modal'); V.open = false; return origOpen(html, onMount); };
  }

  function open(view) {
    V.view = view; V.open = true; V.brief = null;
    openModal(`<div class="ps-wrap"><div class="modal-head ps-head">
        <div class="tabs ps-tabs"><button class="tab" data-v="state">${esc(T('Project status'))}</button><button class="tab" data-v="brief">${esc(T('Briefing'))}</button></div>
        <span class="ps-proj">${esc(st.project || '')}</span><button class="cancel-x" data-close title="${esc(T('Close'))}">${ICON.x}</button></div>
        <div class="ps-tool" id="psTool"></div><div class="ps-body" id="psBody"><div class="empty"><span class="spinner"></span></div></div></div>`,
    root => {
      $('[data-close]', root).onclick = () => { V.open = false; closeModal(); };
      root.querySelectorAll('.ps-tabs .tab').forEach(b => b.onclick = () => { V.view = b.dataset.v; if (V.view === 'brief') V.brief = null; render(); load(); });
    });
    V.open = true; $('#modalBody').classList.add('ps-modal');
    load();
  }

  function list(md) { return md ? `<div class="ins-md">${MD(md)}</div>` : ''; }

  function render() {
    const body = $('#psBody'), tool = $('#psTool');
    if (!body || !V.open) return;
    document.querySelectorAll('.ps-tabs .tab').forEach(b => b.classList.toggle('active', b.dataset.v === V.view));
    const d = V.data, j = V.job, running = j && j.status === 'running';
    if (V.view === 'state') {
      const pend = d ? d.pending.length : 0;
      tool.innerHTML = `<div class="doc-meta">${d && d.at ? `<span>${esc(T('Updated'))} ${esc(d.at)}</span><span>${d.applied.length} ${esc(T(d.applied.length === 1 ? 'meeting' : 'meetings'))}</span>` : ''}
          ${pend ? `<span style="color:var(--warn,#c77700)">${pend} ${esc(T(pend === 1 ? 'meeting not added yet' : 'meetings not added yet'))}</span>` : ''}
          ${d && d.cost != null ? `<span>$${Number(d.cost).toFixed(2)}</span>` : ''}</div><div class="spacer"></div>
        ${running ? `<span class="ps-run"><span class="spinner"></span>${esc(T((j.steps || []).slice(-1)[0]?.text || 'Writing'))} · <span class="mono" id="psEl">${fmtDur(Date.now() / 1000 - j.started)}</span></span><button class="ghost-btn small" id="psCancel">${esc(T('Cancel'))}</button>` : `
        ${pend && d.text ? `<button class="beautify-btn" id="psUpd" style="height:30px;border-radius:8px;font-size:12.5px">${ICON.sparkle}${esc(T('Add the new meetings'))}</button>` : ''}
        <button class="ghost-btn small" id="psRebuild" ${d && (d.applied.length || pend) ? '' : 'disabled'}>${esc(T(d && d.text ? 'Rebuild from all meetings' : 'Write the status'))}</button>
        ${d && d.text ? `<button class="ghost-btn small" id="psEdit">${esc(T('Edit'))}</button>` : ''}`}`;
      if (j && j.status === 'failed') tool.insertAdjacentHTML('beforeend', `<div class="ps-err">⚠ ${esc((j.error || '').slice(0, 240))}</div>`);
      body.innerHTML = d && d.text ? `<div class="ins-md">${MD(d.text)}</div>`
        : `<div class="empty"><div class="art">${ICON.doc}</div><h3>${esc(T('No project status yet'))}</h3>
           <p>${esc(T('It is written after each meeting from its summary and facts: decisions in force, open commitments, risks, open questions and next steps.'))}</p></div>`;
      const on = (id, fn) => { const b = $('#' + id); if (b) b.onclick = fn; };
      on('psUpd', () => run('update')); on('psRebuild', () => run('rebuild')); on('psEdit', edit);
      on('psCancel', () => api('DELETE', url() + '/state').catch(fail));
      if (running && !timer) timer = setInterval(() => {
        const el = $('#psEl');
        if (el && V.job && V.job.status === 'running') el.textContent = fmtDur(Date.now() / 1000 - V.job.started);
        else { clearInterval(timer); timer = null; }
      }, 1000);
    } else {
      const b = V.brief;
      tool.innerHTML = b ? `<div class="doc-meta">${b.title ? `<span>${esc(T('Meeting window'))}: <b>${esc(b.title)}</b></span>` : `<span>${esc(T('No meeting window on screen'))}</span>`}
        ${b.state_at ? `<span>${esc(T('Status of'))} ${esc(b.state_at)}</span>` : ''}</div>` : '';
      if (!b) { body.innerHTML = '<div class="empty"><span class="spinner"></span></div>'; return; }
      const sec = (title, html) => html ? `<section class="ps-sec"><h3>${esc(T(title))}</h3>${html}</section>` : '';
      const rel = b.related.map(r => `<div class="ps-rel"><div class="ps-cite">${esc(r.cite)}</div><div>${IN(r.text)}</div>${r.quote ? `<blockquote>${esc(r.quote)}</blockquote>` : ''}</div>`).join('');
      const html = [
        sec('In short', b.short ? `<p>${IN(b.short)}</p>` : ''),
        sec('Open commitments', list(b.open)),
        sec('Open questions', list(b.questions)),
        sec('Risks and blockers', list(b.risks)),
        sec('Last meeting', b.last ? `<p><b>${esc(b.last.title)}</b> · ${esc(b.last.when)}</p>${b.last.short ? `<p>${IN(b.last.short)}</p>` : ''}` : ''),
        sec(b.title ? 'What the project memory has about this meeting' : '', rel),
      ].join('');
      body.innerHTML = html ? `<div class="ins-md ps-brief">${html}</div>`
        : `<div class="empty"><div class="art">${ICON.doc}</div><h3>${esc(T('Nothing to brief yet'))}</h3><p>${esc(T('The briefing comes from the project status and its memory, which fill up with each recorded meeting.'))}</p></div>`;
    }
  }

  if (typeof handle === 'function') {
    const orig = handle;
    // eslint-disable-next-line no-global-assign
    handle = async m => {
      if (m && m.type === 'project_state') {
        if (m.project === st.project) {
          V.job = m;
          if (m.status === 'done') { toast(`${T('Project status updated')} · ${m.project}`, 'ok', 5000); if (V.open) return load(); }
          else if (m.status === 'failed') toast(`${T('The project status failed')}: ${m.error || ''}`, 'error', 8000);
          render();
        }
        return;
      }
      return orig(m);
    };
  }

  // /?briefing=<project>: the call watcher opens the app this way when a call starts
  async function fromUrl() {
    const q = new URLSearchParams(location.search);
    const p = q.get('briefing');
    if (!p) return;
    history.replaceState(null, '', location.pathname);
    for (let i = 0; i < 40 && typeof st === 'undefined'; i++) await new Promise(r => setTimeout(r, 100));
    for (let i = 0; i < 40 && !st.project; i++) await new Promise(r => setTimeout(r, 100));
    if (p !== st.project && typeof selectProject === 'function') { try { await selectProject(p); } catch (_) { /* */ } }
    open('brief');
  }

  const style = document.createElement('style');
  style.textContent = `
    .modal.ps-modal { width: min(980px, 96vw); height: 86vh; max-height: 86vh; display: flex; flex-direction: column; overflow: hidden; }
    .ps-wrap { display: flex; flex-direction: column; min-height: 0; flex: 1; }
    .ps-head { display: flex; align-items: center; gap: 12px; padding-bottom: 0; }
    .ps-tabs { flex: 1; } .ps-proj { color: var(--muted); font-size: 12.5px; }
    .ps-tool { display: flex; align-items: center; gap: 10px; padding: 8px 20px; border-bottom: 1px solid var(--line); flex-wrap: wrap; min-height: 46px; }
    .ps-body { flex: 1; min-height: 0; overflow: auto; }
    .ps-run { display: inline-flex; gap: 8px; align-items: center; font-size: 12.5px; color: var(--muted); }
    .ps-err { width: 100%; color: var(--rec); font-size: 12.5px; }
    .ps-sec { border: 1px solid var(--line); border-radius: 10px; padding: 2px 16px 8px; margin: 12px 0; }
    .ps-sec h3 { margin-top: 12px; }
    .ps-rel { border-top: 1px solid var(--line); padding: 8px 0; } .ps-rel:first-of-type { border-top: 0; }
    .ps-cite { font-size: 12px; color: var(--muted); margin-bottom: 2px; }
    #psBtn { gap: 6px; } #psBtn .ico { width: 15px; height: 15px; }
  `;
  document.head.appendChild(style);

  function tick() { addButton(); }
  tick();
  new MutationObserver(tick).observe(document.body, { childList: true, subtree: true });
  fromUrl();
})();
