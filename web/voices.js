// Voice bank UI (Windows build), layered on the author's app.js without editing it, like windows.js.
//   1. "Who spoke" bar above a finished session's transcript: every speaker with its name (or
//      "Speaker N"), how long they spoke and a clip to listen to. Click one to name it: a person
//      the bank knows, a new person, "This is me", "same as Speaker M" or "don't know".
//   2. The transcript shows the names instead of "Speaker N" (the files keep the numbers).
//   3. "Project voices": the project's and the personal bank — listen, rename, merge, split,
//      delete, "this is me", and learn from the project's earlier meetings.
// Server side: voices_api.py (voicebank.py, voiceid.py from the author's voice bank).
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const ES = {
    'Who spoke': '¿Quién habló?', 'Voice': 'Voz','Speaker': 'Hablante', 'Voices': 'Voces', 'Project voices': 'Voces del proyecto',
    'Name this speaker': 'Nombrar a este hablante', 'New person': 'Persona nueva', 'Yes, it is': 'Sí, es', 'New person…': 'Persona nueva…',
    'This is me': 'Soy yo', 'Same person as': 'Es la misma persona que', "Don't know": 'No sé quién es',
    'Not this person': 'No es esta persona', 'Listen': 'Escuchar', 'Name': 'Nombre', 'Save': 'Guardar',
    'Cancel': 'Cancelar', 'Close': 'Cerrar', 'e.g. Ana López': 'p. ej. Ana López',
    'probably': 'probablemente', 'confirmed': 'confirmado', 'by voice': 'por voz', 'me': 'yo',
    'Unnamed voices': 'Voces sin nombre', 'People': 'Personas', 'Personal (every project)': 'Personales (todos los proyectos)',
    'This project': 'Este proyecto', 'meetings': 'reuniones', 'meeting': 'reunión', 'min': 'min',
    'Rename': 'Renombrar', 'Merge into…': 'Unir con…', 'Split in two': 'Separar en dos', 'Delete': 'Borrar',
    'Move to personal': 'Pasar a personales', 'Move to project': 'Pasar al proyecto',
    'Learn from earlier meetings': 'Aprender de reuniones anteriores',
    'Name again every meeting': 'Volver a nombrar todas las reuniones',
    'Goes through the recorded meetings of this project and keeps the voices it hears (meetings split into more than 12 speakers are skipped).':
      'Recorre las reuniones grabadas de este proyecto y guarda las voces que escucha (se omiten las reuniones con más de 12 hablantes).',
    'No speaker data for this session (it was recorded with Speakers off).':
      'Esta sesión no tiene datos de hablantes (se grabó con Hablantes apagado).',
    'Voices you name are recognized in the next meetings.': 'Las voces que nombres se reconocerán en las siguientes reuniones.',
    'Nobody yet': 'Nadie todavía', 'No recording of this voice': 'No hay grabación de esta voz',
    'Saved': 'Guardado', 'Working…': 'Trabajando…', 'Done': 'Listo', 'skipped': 'omitidas', 'errors': 'errores',
    'Delete this voice from the bank?': '¿Borrar esta voz del banco?', 'Merge into': 'Unir con',
    'Pick the person this voice belongs to': 'Elige a la persona a la que pertenece esta voz',
    'Voice bank': 'Banco de voces', 'Name the speakers by voice': 'Nombrar a los hablantes por su voz',
    'Learn the voices of each meeting': 'Aprender las voces de cada reunión',
    'Speakers are named at the end of the recording, from the voices you named before.':
      'Los hablantes se nombran al terminar la grabación, con las voces que nombraste antes.',
    'Accept all names': 'Aceptar todos los nombres',
  };
  const T = s => (window.I18N && I18N.lang === 'es' && ES[s]) || s;
  const H = s => esc(T(s));
  const cache = {};            // "project/sid" → speakers payload
  let loading = '';

  const key = () => (typeof st !== 'undefined' && st.project && st.sid) ? `${st.project}/${st.sid}` : '';
  const finished = () => typeof st !== 'undefined' && st.session && !st.session.live;
  const vUrl = (path, q = {}) => `/api/voices${path}?` + new URLSearchParams({ project: st.project, ...q });
  const mins = s => (s >= 90 ? `${Math.round(s / 60)} ${T('min')}` : `${Math.round(s)} s`);
  const color = n => (typeof speakerColor === 'function' ? speakerColor(n) : 'var(--accent)');

  // ── data ─────────────────────────────────────────────────────────────────
  async function load(force = false) {
    const k = key();
    if (!k || !finished() || (!force && (cache[k] || loading === k))) return;
    loading = k;
    try { cache[k] = await api('GET', sessUrl() + '/speakers'); }
    catch (_) { cache[k] = { available: false }; }
    loading = '';
    run();
  }

  function speakersOf(d) {
    const cl = (d && d.sidecar && d.sidecar.clusters) || {};
    return Object.keys(cl).map(c => ({ c, n: +c, e: cl[c], nm: (d.names || {})[c] || {} }))
      .sort((a, b) => (b.e.speech || 0) - (a.e.speech || 0));
  }

  function label(s) {
    if (s.nm.name) return s.nm.name;
    if (s.nm.guess) return `${s.nm.guess}?`;
    return `${T('Speaker')} ${s.n}`;
  }

  // ── 1. Who spoke bar ─────────────────────────────────────────────────────
  function renderBar() {
    const tab = $('#tab-live');
    if (!tab) return;
    let bar = $('#vbBar');
    const d = cache[key()];
    if (!finished() || !d || !d.available || !speakersOf(d).length) { if (bar) bar.remove(); return; }
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'vbBar';
      bar.className = 'vb vb-bar';
      tab.insertBefore(bar, $('#transcript', tab));
    }
    const sp = speakersOf(d).filter(s => !s.e.merged_into);
    const unsure = sp.some(s => s.nm.guess || (s.e.suggest_new || []).length);
    const html = `<span class="vb-title">${H('Who spoke')}</span>` + sp.map(s => {
      const lvl = s.nm.level === 'manual' ? '✓' : s.nm.guess ? '?' : '';
      const clip = (d.clips || {})[s.c];
      return `<button class="vb-chip${s.nm.name ? ' named' : ''}${s.nm.guess ? ' maybe' : ''}" data-c="${s.c}" title="${H('Name this speaker')}">
        <i style="background:${color(s.n)}"></i><span class="vb-name">${esc(label(s))}</span>${lvl ? `<b>${lvl}</b>` : ''}
        <small>${mins(s.e.speech || 0)}</small>${clip ? `<span class="vb-play" data-play="${esc(clip[0])}" title="${H('Listen')}">▶</span>` : ''}</button>`;
    }).join('') + (unsure ? `<button class="vb-link" data-all>${H('Accept all names')}</button>` : '')
      + `<button class="vb-link" data-bank>${H('Project voices')}</button>`;
    if (bar.dataset.html !== html) { bar.innerHTML = html; bar.dataset.html = html; }
  }

  let audio = null;
  function play(url) {
    if (audio) { audio.pause(); audio = null; }
    audio = new Audio(url);
    audio.play().catch(() => toast(T('No recording of this voice'), 'warn'));
  }

  document.addEventListener('click', e => {
    const p = e.target.closest('#vbBar [data-play]');
    if (p) { e.stopPropagation(); play(sessUrl() + '/speakers/clip/' + encodeURIComponent(p.dataset.play)); return; }
    const chip = e.target.closest('#vbBar .vb-chip');
    if (chip) { speakerMenu(chip.dataset.c, chip); return; }
    if (e.target.closest('#vbBar [data-bank]')) { bankDialog(); return; }
    if (e.target.closest('#vbBar [data-all]')) { op({ op: 'confirm_all' }); return; }
  }, true);

  async function op(body) {
    const k = key();
    try {
      cache[k] = await api('POST', sessUrl() + '/speakers', body);
      run();
      toast(T('Saved'), 'ok', 1800);
    } catch (e) { fail(e); }
  }

  function speakerMenu(c, anchor) {
    const d = cache[key()];
    const s = speakersOf(d).find(x => x.c === c);
    if (!s) return;
    let menu = $('#vbMenu');
    if (!menu) { menu = document.createElement('div'); menu.id = 'vbMenu'; menu.className = 'menu hidden vb'; document.body.appendChild(menu); }
    const people = (d.people || []).filter(p => p.kind === 'named');
    const others = speakersOf(d).filter(x => x.c !== c && !x.e.merged_into);
    const sug = (s.e.suggest_new || []).filter(x => !people.some(p => p.name === x.name));
    const item = (act, title, sub = '') => `<button class="mi" ${act}><span class="mi-main"><div class="mi-title">${title}</div>${sub ? `<div class="mi-sub">${sub}</div>` : ''}</span></button>`;
    menu.innerHTML =
      `<div class="group">${esc(label(s))} · ${mins(s.e.speech || 0)}</div>`
      + (s.nm.guess ? item(`data-op="confirm"`, `${H('Yes, it is')} ${esc(s.nm.guess)}`) : '')
      + (s.nm.name && s.nm.level !== 'manual' ? item(`data-op="confirm"`, `${H('Yes, it is')} ${esc(s.nm.name)}`) : '')
      + sug.map(x => item(`data-new="${esc(x.name)}"`, esc(x.name), H('New person'))).join('')
      + people.filter(p => p.name !== s.nm.name).map(p => item(`data-person="${esc(p.id)}"`, esc(p.name) + (p.me ? ` <small>(${H('me')})</small>` : ''))).join('')
      + item('data-op="new"', H('New person…'))
      + item('data-op="me"', H('This is me'))
      + (others.length ? `<div class="group">${H('Same person as')}</div>` + others.map(o => item(`data-into="${o.c}"`, esc(label(o)))).join('') : '')
      + (s.nm.name || s.nm.guess ? item('data-op="reject"', H('Not this person')) : '')
      + item('data-op="unknown"', H("Don't know"));
    openMenu(menu, anchor);
    menu.onclick = ev => {
      const b = ev.target.closest('.mi'); if (!b) return;
      closeMenus();
      if (b.dataset.person) return op({ op: 'assign', cluster: c, person: b.dataset.person });
      if (b.dataset.new) return op({ op: 'new_person', cluster: c, name: b.dataset.new });
      if (b.dataset.into) return op({ op: 'merge_clusters', cluster: c, into: b.dataset.into });
      if (b.dataset.op === 'new') return askName(T('New person…'), '', name => op({ op: 'new_person', cluster: c, name }));
      if (b.dataset.op === 'me') {
        const me = (d.people || []).find(p => p.me);
        return me ? op({ op: 'assign', cluster: c, person: me.id })
          : askName(T('This is me'), '', name => op({ op: 'me', cluster: c, name }));
      }
      op({ op: b.dataset.op, cluster: c });
    };
  }

  function askName(title, value, done) {
    openModal(`
      <div class="modal-head vb"><h2>${esc(title)}</h2><p>${H('Voices you name are recognized in the next meetings.')}</p></div>
      <div class="modal-body vb"><div class="frow"><label for="vbName">${H('Name')}</label><input class="field" id="vbName" maxlength="80" value="${esc(value)}" placeholder="${H('e.g. Ana López')}"></div></div>
      <div class="modal-foot vb"><button class="ghost-btn" data-close>${H('Cancel')}</button><button class="primary-btn" id="vbOk">${H('Save')}</button></div>`,
    root => {
      const inp = $('#vbName', root); inp.focus(); inp.select();
      const go = () => { const v = inp.value.trim(); if (!v) return; closeModal(); done(v); };
      $('#vbOk', root).onclick = go;
      inp.onkeydown = e => { if (e.key === 'Enter') go(); };
      $('[data-close]', root).onclick = closeModal;
    });
  }

  // ── 2. Names in the transcript ───────────────────────────────────────────
  function renderNames() {
    const d = cache[key()];
    const box = $('#transcript');
    if (!box || !finished() || !d || !d.names) return;
    for (const el of $$('.row.has-spk .spk', box)) {
      const n = el.dataset.vbN || (el.textContent.match(/(\d+)\s*$/) || [])[1];
      if (!n) continue;
      el.dataset.vbN = n;
      const nm = d.names[n] || {};
      const into = nm.merged_into && d.names[nm.merged_into];
      const src = into && (into.name || into.guess) ? into : nm;
      const want = src.name ? src.name : src.guess ? `${src.guess}?` : `${T('Speaker')} ${n}`;
      if (el.textContent !== want) el.textContent = want;
      el.classList.toggle('vb-maybe', !src.name && !!src.guess);
    }
  }

  // ── 3. Project voices ────────────────────────────────────────────────────
  let bankData = null;
  async function bankDialog() {
    try { bankData = await api('GET', vUrl('')); } catch (e) { fail(e); return; }
    openModal(`<div class="vb vb-bank" id="vbBank"></div>`, () => renderBank());
  }

  function personRow(p, bank) {
    const meet = p.sessions || 0;
    return `<div class="vb-person" data-id="${esc(p.id)}" data-bank="${bank}">
      <span class="vb-pn">${esc(p.kind === 'anonymous' ? p.name.replace(/^Voice /, T('Voice') + ' ') : p.name)}${p.me ? ` <em>${H('me')}</em>` : ''}</span>
      <small>${meet} ${H(meet === 1 ? 'meeting' : 'meetings')} · ${mins(p.seconds || 0)}</small>
      <span class="vb-acts">
        ${p.listen ? `<button class="icon-btn" data-a="listen" title="${H('Listen')}">▶</button>` : ''}
        <button class="ghost-btn sm" data-a="rename">${H(p.kind === 'anonymous' ? 'Name' : 'Rename')}</button>
        <button class="ghost-btn sm" data-a="more">⋯</button>
      </span></div>`;
  }

  function renderBank() {
    const box = $('#vbBank');
    if (!box || !bankData) return;
    const pr = bankData.project, pe = bankData.personal, job = bankData.job;
    const named = [...pe.people.map(p => [p, 'personal']), ...pr.people.map(p => [p, 'project'])];
    const anon = [...pr.anonymous.map(p => [p, 'project']), ...pe.anonymous.map(p => [p, 'personal'])];
    const jobTxt = job ? (job.status === 'running' ? `${T('Working…')} ${job.done}/${job.total}`
      : `${T('Done')} · ${job.total}${job.skipped ? ` · ${job.skipped} ${T('skipped')}` : ''}${(job.errors || []).length ? ` · ${job.errors.length} ${T('errors')}` : ''}`) : '';
    box.innerHTML = `
      <div class="modal-head"><h2>${H('Project voices')} · ${esc(bankData.project_name)}</h2>
        <p>${H('Voices you name are recognized in the next meetings.')}</p></div>
      <div class="modal-body">
        <h3>${H('People')}</h3>
        ${named.length ? named.map(([p, b]) => personRow(p, b)).join('') : `<p class="vb-empty">${H('Nobody yet')}</p>`}
        <h3>${H('Unnamed voices')} <small>(${anon.length})</small></h3>
        <div class="vb-anon">${anon.slice(0, 60).map(([p, b]) => personRow(p, b)).join('')}</div>
        <div class="vb-job">
          <button class="ghost-btn" data-rebuild="learn" ${job && job.status === 'running' ? 'disabled' : ''}>${H('Learn from earlier meetings')}</button>
          <span>${esc(jobTxt)}</span>
          <p>${H('Goes through the recorded meetings of this project and keeps the voices it hears (meetings split into more than 12 speakers are skipped).')}</p>
        </div>
      </div>
      <div class="modal-foot"><button class="primary-btn" data-close>${H('Close')}</button></div>`;
    $('[data-close]', box).onclick = () => { closeModal(); load(true); };
  }

  async function people(body) {
    try {
      const r = await api('POST', vUrl('/people'), body);
      bankData.project = r.project; bankData.personal = r.personal;
      bankData = await api('GET', vUrl(''));
      renderBank();
      delete cache[key()];
    } catch (e) { fail(e); }
  }

  document.addEventListener('click', async e => {
    const box = e.target.closest('#vbBank');
    if (!box) return;
    const rb = e.target.closest('[data-rebuild]');
    if (rb) {
      try { bankData.job = await api('POST', vUrl('/rebuild'), { mode: rb.dataset.rebuild }); renderBank(); pollJob(); }
      catch (err) { fail(err); }
      return;
    }
    const a = e.target.closest('[data-a]');
    if (!a) return;
    const row = a.closest('.vb-person');
    const id = row.dataset.id, bank = row.dataset.bank;
    const all = [...bankData.project.people, ...bankData.project.anonymous, ...bankData.personal.people, ...bankData.personal.anonymous];
    const p = all.find(x => x.id === id);
    if (a.dataset.a === 'listen') { play(vUrl('/clip', { bank, person: id })); return; }
    if (a.dataset.a === 'rename') {
      const cur = p && p.kind === 'named' ? p.name : '';
      return askName(p && p.kind === 'named' ? T('Rename') : T('Name'), cur, async name => {
        await people({ op: 'rename', bank, person: id, name });
        bankDialog();
      });
    }
    if (a.dataset.a === 'more') {
      let menu = $('#vbPMenu');
      if (!menu) { menu = document.createElement('div'); menu.id = 'vbPMenu'; menu.className = 'menu hidden vb'; document.body.appendChild(menu); }
      const targets = all.filter(x => x.id !== id && x.kind === 'named');
      const item = (act, title) => `<button class="mi" ${act}><span class="mi-main"><div class="mi-title">${title}</div></span></button>`;
      menu.innerHTML = item('data-o="me"', H('This is me'))
        + (targets.length ? `<div class="group">${H('Merge into')}</div>` + targets.map(t => item(`data-into="${esc(t.id)}"`, esc(t.name))).join('') : '')
        + item('data-o="split"', H('Split in two'))
        + item('data-o="move"', H(bank === 'project' ? 'Move to personal' : 'Move to project'))
        + item('data-o="delete"', H('Delete'));
      openMenu(menu, a, 'right');
      menu.onclick = async ev => {
        const b = ev.target.closest('.mi'); if (!b) return;
        closeMenus();
        if (b.dataset.into) {
          const tb = bankData.personal.people.some(x => x.id === b.dataset.into) ? 'personal' : 'project';
          if (tb !== bank) { await people({ op: 'move', bank, person: id }); }
          return people({ op: 'merge', bank: tb, person: id, into: b.dataset.into });
        }
        if (b.dataset.o === 'delete' && !confirm(T('Delete this voice from the bank?'))) return;
        people({ op: b.dataset.o, bank, person: id });
      };
    }
  });

  let polling = false;
  async function pollJob() {
    if (polling) return;
    polling = true;
    try {
      for (;;) {
        await new Promise(r => setTimeout(r, 1500));
        if (!$('#vbBank')) break;
        bankData = await api('GET', vUrl(''));
        renderBank();
        if (!bankData.job || bankData.job.status !== 'running') break;
      }
    } catch (_) { /* dialog closed */ }
    polling = false;
    Object.keys(cache).forEach(k => delete cache[k]);
  }

  // ── live updates: another tab named a speaker, Beautify found names ─────
  if (typeof handle === 'function') {
    const orig = handle;
    // eslint-disable-next-line no-global-assign
    handle = async m => {
      if (m && m.type === 'speakers') {
        delete cache[`${m.project}/${m.sid}`];
        if (`${m.project}/${m.sid}` === key()) load(true);
        return;
      }
      if (m && m.type === 'voices_job') return;
      if (m && m.type === 'session_changed' && `${m.project}/${m.sid}` === key()) delete cache[key()];
      return orig(m);
    };
  }

  // ── settings: Settings → Recording gets the two voice bank switches ─────
  function enhanceSettings() {
    const modal = $('.modal');
    if (!modal || $('#vbSet', modal)) return;
    // windows.js puts the settings in tabs: ours go at the end of "Recording"
    const pane = $('.win-pane[data-k="rec"]', modal);
    if (!pane || typeof st === 'undefined' || !st.settings) return;
    const s = st.settings;
    const div = document.createElement('div');
    div.className = 'frow vb';
    div.id = 'vbSet';
    div.innerHTML = `<label>${H('Voice bank')}</label><div>
      <label class="chk"><input type="checkbox" id="vbOn" ${s.voice_bank !== false ? 'checked' : ''}> ${H('Name the speakers by voice')}</label>
      <label class="chk"><input type="checkbox" id="vbLearn" ${s.voice_learn !== false ? 'checked' : ''}> ${H('Learn the voices of each meeting')}</label>
      <div class="hint">${H('Speakers are named at the end of the recording, from the voices you named before.')}</div></div>`;
    pane.appendChild(div);
    const save = async () => {
      try {
        st.settings = await api('POST', '/api/settings', { voice_bank: $('#vbOn', div).checked, voice_learn: $('#vbLearn', div).checked });
        toast(T('Saved'), 'ok', 1500);
      } catch (e) { fail(e); }
    };
    $('#vbOn', div).onchange = save;
    $('#vbLearn', div).onchange = save;
  }

  function run() {
    if (finished() && !cache[key()]) load();
    renderBar();
    renderNames();
    enhanceSettings();
  }

  const css = document.createElement('style');
  css.textContent = `
    .vb-bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:8px 14px;border-bottom:1px solid var(--line,#ddd)}
    .vb-title{font-size:12px;font-weight:600;opacity:.7;margin-right:4px}
    .vb-chip{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;border:1px solid var(--line,#ccc);background:var(--panel,transparent);color:inherit;font:inherit;font-size:13px;cursor:pointer}
    .vb-chip:hover{border-color:var(--accent,#5b8)}
    .vb-chip i{width:9px;height:9px;border-radius:50%;display:inline-block}
    .vb-chip.maybe .vb-name{font-style:italic}
    .vb-chip b{font-size:11px;opacity:.75}
    .vb-chip small{opacity:.6;font-size:11px}
    .vb-play{font-size:10px;opacity:.7;padding:0 2px}
    .vb-play:hover{opacity:1}
    .vb-link{border:0;background:none;color:var(--accent,#38c);font:inherit;font-size:12px;cursor:pointer;padding:3px 6px}
    .spk.vb-maybe{font-style:italic}
    .vb-bank h3{font-size:13px;margin:14px 0 6px}
    .vb-person{display:flex;align-items:center;gap:10px;padding:5px 0;border-bottom:1px solid var(--line,#eee)}
    .vb-pn{flex:1;font-weight:500}
    .vb-pn em{font-style:normal;font-size:11px;opacity:.7;border:1px solid currentColor;border-radius:6px;padding:0 4px;margin-left:4px}
    .vb-person small{opacity:.6;font-size:12px;white-space:nowrap}
    .vb-acts{display:flex;gap:4px}
    .vb-acts .sm{padding:2px 8px;font-size:12px}
    .vb-anon{max-height:260px;overflow:auto}
    .vb-job{margin-top:14px;display:flex;flex-wrap:wrap;align-items:center;gap:10px}
    .vb-job p{flex-basis:100%;margin:0;font-size:12px;opacity:.7}
    .vb-empty{opacity:.6;font-size:13px}
    #vbSet .chk{display:block;margin:2px 0}
    #vbSet .hint{font-size:12px;opacity:.7}`;
  document.head.appendChild(css);

  run();
  new MutationObserver(run).observe(document.body, { childList: true, subtree: true });
})();
