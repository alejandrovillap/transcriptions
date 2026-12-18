// Windows build: "Correct a term" (corrections_api.py): fix a name or term everywhere it was
// already written in the project, and remember it for the next calls. Layered on app.js.
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const T = s => (window.I18N ? I18N.tr(s) : s);

  function addButton() {
    const bar = $('.top-actions');
    if (!bar || $('#corrBtn')) return;
    const b = document.createElement('button');
    b.className = 'ghost-btn small';
    b.id = 'corrBtn';
    b.title = T('Fix a misheard name or term in everything already written in this project');
    b.innerHTML = `<span>${esc(T('Correct'))}</span>`;
    b.onclick = () => open();
    const ps = $('#psBtn');
    if (ps) ps.after(b); else bar.prepend(b);
  }

  function open(wrong = '') {
    const sess = st.session || '';
    openModal(`<div class="modal-head"><h2>${esc(T('Correct a name or term'))}</h2>
        <p>${esc(T('Replaces it in the transcripts, annotated versions, minutes, summary, facts, chat and project status. Whole words only; capitals are kept.'))}</p></div>
      <div class="corr-form">
        <label>${esc(T('It says'))}<input class="field" id="corrWrong" placeholder="Hayat"></label>
        <label>${esc(T('It should say'))}<input class="field" id="corrRight" placeholder="Hyatt"></label>
        <label>${esc(T('Where'))}<select class="field" id="corrScope">
          <option value="">${esc(T('The whole project'))} · ${esc(st.project || '')}</option>
          ${sess ? `<option value="${esc(sess)}">${esc(T('Only this session'))}</option>` : ''}</select></label>
        <label class="corr-check"><input type="checkbox" id="corrRemember" checked> ${esc(T('Remember it for the next calls (Notes)'))}</label>
      </div>
      <div id="corrOut" class="corr-out"></div>
      <div class="modal-foot"><button class="ghost-btn" data-close>${esc(T('Close'))}</button>
        <button class="ghost-btn" id="corrFind">${esc(T('Find'))}</button>
        <button class="primary-btn" id="corrApply" disabled>${esc(T('Replace'))}</button></div>`,
    root => {
      $('#corrWrong', root).value = wrong;
      $('[data-close]', root).onclick = closeModal;
      const body = () => ({ wrong: $('#corrWrong', root).value, right: $('#corrRight', root).value,
        sid: $('#corrScope', root).value, remember: $('#corrRemember', root).checked });
      const show = (r, done) => {
        const out = $('#corrOut', root);
        if (!r.files.length) { out.innerHTML = `<p class="muted">${esc(T('Not found'))}: «${esc(r.wrong)}»</p>`; $('#corrApply', root).disabled = true; return; }
        out.innerHTML = `<p><b>${done ? esc(T('Replaced')) : esc(T('Found'))}: ${r.total}</b> · ${r.files.length} ${esc(T(r.files.length === 1 ? 'file' : 'files'))}
            ${done && r.remembered ? ` · ${esc(T('saved in Notes'))}` : ''}</p>
          <div class="corr-list">${r.files.map(f => `<div><span class="mono">${esc(f.file)}</span> <b>×${f.count}</b><div class="muted">…${esc(f.sample)}…</div></div>`).join('')}</div>
          ${r.not_changed && r.not_changed.length ? `<p class="corr-warn">⚠ ${esc(T('Not changed (different length; it can come back if you continue that recording)'))}: ${esc(r.not_changed.join(', '))}</p>` : ''}
          ${r.skipped && r.skipped.length ? `<p class="corr-warn">⚠ ${esc(T('Skipped (in use)'))}: ${r.skipped.map(s => esc(s.sid + ' — ' + s.reason)).join('; ')}</p>` : ''}`;
        $('#corrApply', root).disabled = done;
      };
      const go = async apply => {
        try {
          const r = await api('POST', `/api/projects/${encodeURIComponent(st.project)}/correct`, { ...body(), apply });
          show(r, apply);
          if (apply) {
            toast(`${T('Replaced')}: ${r.total}`, 'ok', 4000);
            if (typeof selectSession === 'function' && st.session) { try { await selectSession(st.session); } catch (_) { /* */ } }
          }
        } catch (e) { fail(e); }
      };
      $('#corrFind', root).onclick = () => go(false);
      $('#corrApply', root).onclick = () => go(true);
      ['#corrWrong', '#corrRight', '#corrScope'].forEach(s => $(s, root).addEventListener('input', () => { $('#corrApply', root).disabled = true; }));
      $('#corrWrong', root).focus();
    });
  }
  window.openCorrection = open;

  const style = document.createElement('style');
  style.textContent = `
    .corr-form { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 14px; padding: 4px 20px 8px; }
    .corr-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12.5px; color: var(--muted); }
    .corr-form label:nth-child(3), .corr-form .corr-check { grid-column: 1 / -1; }
    .corr-form .corr-check { flex-direction: row; align-items: center; gap: 8px; }
    .corr-out { padding: 0 20px; }
    .corr-list { max-height: 240px; overflow: auto; border: 1px solid var(--line); border-radius: 8px; padding: 6px 10px; font-size: 12.5px; }
    .corr-list > div { padding: 4px 0; border-top: 1px solid var(--line); } .corr-list > div:first-child { border-top: 0; }
    .corr-list .muted, .corr-out .muted { color: var(--muted); }
    .corr-warn { color: var(--rec); font-size: 12.5px; }
  `;
  document.head.appendChild(style);
  addButton();
  new MutationObserver(addButton).observe(document.body, { childList: true, subtree: true });
})();
