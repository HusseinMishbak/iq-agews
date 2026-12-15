(function () {
  // النشرة الزراعية الوطنية الشهرية غير الرسمية (المحور 11): ملخصات منسوبة يُعدّها إنسان (config/outlook)
  // مع حالة المنظومة في آخر تشغيل. لا يدخل شيء من الملخصات في حساب المستويات.
  const A = window.AGEWS, D = A.data, C = A.cfg || {}, O = A.outlook || { issues: [], errors: [] };
  const { t, tx, LANG } = window.AGEWS_I18N(A);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const L = LANG === 'ar' ? 'ar' : 'en';       // الملخصات مكتوبة بالعربية والإنجليزية؛ لغة أخرى تعرض الإنجليزية
  const pick = (o, k) => o[`${k}_${L}`] || o[`${k}_ar`] || '';
  const en = LANG === 'ar' ? '' : '&lang=en';
  const asked = new URLSearchParams(location.search).get('month');
  const I = O.issues.find((x) => x.month === asked) || O.issues[0];
  const conf = A.confidence || {};
  const lvlName = (l) => (l == null ? t('txt.ui.001') : esc(tx(C.levels[l].name)));
  const pill = (l) => `<span class="pill" style="background:${l == null ? 'var(--na)' : C.levels[l].color};color:#fff">${lvlName(l)}</span>`;
  const active = D.results.filter((r) => !r.skipped);
  const level = (r, k) => ((r.hazards || {})[k] || {}).level;
  document.title = `IQ-AgEWS – ${t('out.title')}`;
  const head = (sub) => `<section class="doc-head"><div class="doc-in"><p class="doc-crumbs"><a href="index.html">${t('res.back')}</a> · <a href="services.html${LANG === 'ar' ? '' : '?lang=en'}">${t('svc.title')}</a></p>
    <h1>${t('out.title')}</h1><p class="doc-lead">${sub}</p></div></section>`;
  if (!I) {
    document.getElementById('r').innerHTML = head(t('out.none')) + `<div class="doc-in doc-body">${O.errors.length ? `<p class="warn">${t('out.errors')}</p><ul>${O.errors.map((e) => `<li class="ltr">${esc(e)}</li>`).join('')}</ul>` : ''}</div>`;
    return;
  }
  // 1. حالة المنظومة في آخر تشغيل: الجفاف والحر والغبار، عدد المحافظات لكل مستوى، ومن بلغ "مراقبة" فأعلى
  const HZ = ['drought', 'heat', 'dust'].filter((k) => C.hazards && C.hazards[k]);
  const sys = HZ.map((k) => {
    const n = [0, 1, 2, 3].map((l) => active.filter((r) => level(r, k) === l).length);
    const up = active.filter((r) => level(r, k) >= 1).sort((a, b) => level(b, k) - level(a, k));
    const g = (conf[k] || {}).grade;
    return `<tr><td>${esc(tx(C.hazards[k].name))}${g ? `<br><span class="conf conf-${g}">${t('conf.label')}: ${t('conf.' + g)}</span>` : ''}</td>${n.map((x) => `<td class="ltr">${x}</td>`).join('')}
      <td>${up.length ? up.map((r) => `${esc(tx(r.name))} ${pill(level(r, k))}`).join(' ') : '—'}</td></tr>`;
  }).join('');
  // 2. المنتجات الدولية: ملخص منسوب، وحالة القراءة، والتاريخ، والرابط، والترخيص
  const ST = { checked: 'st-now', no_iraq_mention: 'st-partner', stale: 'st-req', not_checked: 'st-req' };
  const src = I.sources.map((s) => `<section class="svc"><h3>${esc(pick(s, 'name'))}</h3>
    <span class="st ${ST[s.status]}">${t('out.st_' + s.status)}</span>${s.issue_date ? ` <span class="muted ltr">${esc(s.issue_date)}</span>` : ''}
    ${pick(s, 'summary') ? `<p>${esc(pick(s, 'summary'))}</p>` : `<p class="muted">${t('out.not_read')}</p>`}
    <p class="svc-how"><a href="${esc(s.url)}" rel="noopener">${t('out.link')}</a> · <span class="muted">${esc(pick(s, 'licence'))}</span></p></section>`).join('');
  // 3. تحقق متقاطع لكل منطقة: نسبة المحافظات في "إنذار" فأعلى للجفاف مقابل إشارات المصادر، دون أن يدخل في الحساب
  const zones = A.zones || {};
  const SIG = { favourable: 'st-now', concern: 'st-req', no_mention: 'st-partner' };
  const byName = Object.fromEntries(I.sources.map((s) => [s.id, pick(s, 'name')]));
  const cross = (I.cross_check || []).map((c) => {
    const rs = active.filter((r) => r.zone === c.zone), hi = rs.filter((r) => level(r, 'drought') >= 2).length;
    const sigs = c.signals.map((g) => g.signal), share = rs.length ? hi / rs.length : 0;
    const differ = (share >= 0.5 && sigs.length && sigs.every((s) => s === 'favourable')) || (hi === 0 && sigs.includes('concern'));
    const verdict = !sigs.some((s) => s !== 'no_mention') ? t('out.v_none') : differ ? `<b class="warn-ink">${t('out.v_differ')}</b>` : t('out.v_agree');
    return `<tr><td>${esc(tx(zones[c.zone] || c.zone))}</td><td class="ltr">${hi}/${rs.length}</td>
      <td>${c.signals.map((g) => `<span class="st ${SIG[g.signal]}">${t('out.sig_' + g.signal)}</span> ${esc(byName[g.source] || g.source)}: <span class="muted">${esc(pick(g, 'note'))}</span>`).join('<br>')}</td><td>${verdict}</td></tr>`;
  }).join('');
  const iq = I.iraqi_data || {};
  const months = O.issues.map((x) => x.month);
  document.getElementById('r').innerHTML = head(t('out.intro')) + `<div class="doc-in doc-body">
    <p><span class="st st-req">${t('out.unofficial')}</span> <b class="ltr">${esc(I.month)}</b> · <span class="muted">${t('out.prepared', { d: `<span class="ltr">${esc(I.prepared)}</span>`, by: esc(pick(I, 'prepared_by')) })}</span></p>
    ${months.length > 1 ? `<p class="doc-crumbs">${t('out.archive')} ${months.map((m) => (m === I.month ? `<b class="ltr">${m}</b>` : `<a class="ltr" href="?month=${m}${en}">${m}</a>`)).join(' · ')}</p>` : ''}
    <section class="doc-cta"><h2>${t('out.summary')}</h2><p>${esc(pick(I, 'editor_note'))}</p></section>
    <h2>${t('out.s1')}</h2><p class="muted">${t('out.s1_note', { when: `<span class="ltr">${esc(D.generated.replace('T', ' '))}</span>` })}</p>
    <div class="tbl"><table class="proto"><tr><th>${t('out.c_hz')}</th>${[0, 1, 2, 3].map((l) => `<th>${pill(l)}</th>`).join('')}<th>${t('out.c_up')}</th></tr>${sys}</table></div>
    <h2>${t('out.s2')}</h2><p class="muted">${t('out.s2_note')}</p><div class="svc-grid">${src}</div>
    ${cross ? `<h2>${t('out.s3')}</h2><p class="muted">${t('out.s3_note')}</p><div class="tbl"><table class="proto"><tr><th>${t('out.c_zone')}</th><th>${t('out.c_sys')}</th><th>${t('out.c_sig')}</th><th>${t('out.c_verdict')}</th></tr>${cross}</table></div>` : ''}
    <h2>${t('out.s4')}</h2><p>${iq.reservoir_pct == null && iq.approved_plan_pct == null ? esc(pick(iq, 'note')) : `${t('out.reservoir')}: <b class="ltr">${iq.reservoir_pct ?? '—'}%</b> · ${t('out.plan')}: <b class="ltr">${iq.approved_plan_pct ?? '—'}%</b>`}</p>
    ${O.errors.length ? `<p class="warn">${t('out.errors')}</p><ul>${O.errors.map((e) => `<li class="ltr">${esc(e)}</li>`).join('')}</ul>` : ''}
    <p class="muted">${t('out.disclaimer')}</p></div>`;
})();
