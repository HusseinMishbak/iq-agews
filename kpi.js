(function () {
  // أداء المنظومة نفسها (المحور 10): انتظام التشغيل، وحداثة البيانات، وسرعة المهام، وسجل التفعيلات، والتحقق العلمي.
  // الأهداف يضعها الشريك لا المبرمج، فتبقى "لم تُحدَّد" حتى يصل قرار مكتوب.
  const A = window.AGEWS, D = A.data, C = A.cfg || {}, K = A.kpi;
  const { t, tx, LANG } = window.AGEWS_I18N(A);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const n = (v, suf = '') => (v == null ? '—' : `<span class="ltr">${v}${suf}</span>`);
  const pct = (v) => (v == null ? '—' : `<span class="ltr">${Math.round(v * 100)}%</span>`);
  const pill = (l) => `<span class="pill" style="background:${C.levels[l].color};color:#fff">${esc(tx(C.levels[l].name))}</span>`;
  document.title = `IQ-AgEWS – ${t('kpi.title')}`;
  const head = `<section class="doc-head"><div class="doc-in"><p class="doc-crumbs"><a href="index.html">${t('res.back')}</a> · <a href="outlook.html${LANG === 'ar' ? '' : '?lang=en'}">${t('out.title')}</a></p>
    <h1>${t('kpi.title')}</h1><p class="doc-lead">${t('kpi.intro')}</p>`;
  if (!K) { document.getElementById('r').innerHTML = head + '</div></section>'; return; }
  const O = K.operations, F = K.freshness, R = K.response, S = K.science, T = K.targets;
  const stat = (v, l, cls = '') => `<li class="${cls}"><b>${v}</b><span>${l}</span></li>`;
  const row = (k, v) => `<tr><td>${k}</td><td>${v}</td></tr>`;
  const table = (rows) => `<div class="tbl"><table class="proto">${rows.join('')}</table></div>`;
  const FS = { fresh: 'st-now', stale: 'st-partner', expired: 'st-req', missing: 'st-req' };
  const act = K.activations.slice(0, 30).map((a) => `<tr><td class="ltr">${esc(a.time.replace('T', ' '))}</td><td>${esc(tx(a.gov))}</td><td>${esc(tx(a.hazard))}</td><td>${pill(a.level)}</td>
    <td>${a.confirm ? `${esc(tx(a.confirm))}${a.overdue ? ` <b class="warn-ink">${t('kpi.overdue')}</b>` : ''}` : `<span class="muted">${t('kpi.no_task')}</span>`}</td></tr>`).join('');
  document.getElementById('r').innerHTML = head + `<ul class="doc-stats">
      ${stat(O.runs ? `${O.ok}/${O.runs}` : '—', t('kpi.k_runs', { d: O.window_days }))}
      ${stat(F.counts.fresh + '/' + Object.keys(F.by_kind).length, t('kpi.k_fresh'))}
      ${stat(R.on_time_pct == null ? '—' : R.on_time_pct + '%', t('kpi.k_ontime'))}
      ${stat(K.activations.length, t('kpi.k_acts'), K.activations.length ? 'st-req' : '')}</ul></div></section>
    <div class="doc-in doc-body">
    <p class="warn">${t('kpi.targets', { set: T.set, total: T.total })}</p>
    <h2>${t('kpi.s_ops')}</h2>${O.runs ? table([
      row(t('kpi.runs'), `${n(O.ok)} / ${n(O.runs)}`), row(t('kpi.days_ok'), n(O.days_with_ok_run)),
      row(t('kpi.last_ok'), n(O.last_ok && O.last_ok.replace('T', ' '))), row(t('kpi.median_min'), n(O.median_minutes)), row(t('kpi.since'), n(O.since))]) : `<p class="muted">${t('kpi.no_history')}</p>`}
    <h2>${t('kpi.s_fresh')}</h2><p class="muted">${t('kpi.fresh_note')}</p>
    <p>${Object.entries(F.by_kind).map(([k, s]) => `<span class="st ${FS[s] || 'st-req'}"><span class="ltr">${esc(k)}</span>: ${t('kpi.f_' + s)}</span>`).join(' ')}</p>
    <h2>${t('kpi.s_resp')}</h2>${table([row(t('kpi.tasks_total'), n(R.total)), row(t('kpi.tasks_open'), n(R.open)), row(t('kpi.tasks_overdue'), n(R.overdue)),
      row(t('kpi.tasks_done'), n(R.done)), row(t('kpi.ontime'), n(R.on_time_pct, '%')), row(t('kpi.median_h'), n(R.median_hours_to_done)), row(t('kpi.confirm_open'), n(R.confirm_open))])}
    <h2>${t('kpi.s_acts')}</h2><p class="muted">${t('kpi.acts_note')}</p>
    ${act ? `<div class="tbl"><table class="proto"><tr><th>${t('kpi.c_time')}</th><th>${t('kpi.c_gov')}</th><th>${t('kpi.c_hz')}</th><th>${t('kpi.c_level')}</th><th>${t('kpi.c_confirm')}</th></tr>${act}</table></div>` : `<p class="muted">${t('kpi.no_acts')}</p>`}
    ${S ? `<h2>${t('kpi.s_sci')}</h2><p class="muted">${t('kpi.sci_note')}</p>${table([
      `<tr><th></th><th>POD</th><th>FAR</th><th>CSI</th></tr>`,
      `<tr><td>${t('kpi.sci_all')}</td><td>${pct(S.drought_all.pod)}</td><td>${pct(S.drought_all.far)}</td><td>${n(S.drought_all.csi)}</td></tr>`,
      `<tr><td>${t('kpi.sci_recent')}</td><td>${pct(S.drought_recent.pod)}</td><td>${pct(S.drought_recent.far)}</td><td>${n(S.drought_recent.csi)}</td></tr>`])}` : ''}
    <p class="muted">${t('kpi.review')}</p></div>`;
})();
