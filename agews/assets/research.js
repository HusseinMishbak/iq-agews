(function () {
  // صفحة الباحثين: تقرأ بيان الحزمة A.research (agews/research.py) ولا تحسب شيئاً.
  const A = window.AGEWS, R = A.research;
  const { t, tx, LANG, SEP } = window.AGEWS_I18N(A);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ltr = (s) => `<span class="ltr">${esc(s)}</span>`;
  const size = (b) => (b < 1e6 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1048576).toFixed(1)} MB`);
  const pick = (o, k) => o[`${k}_${LANG}`] || o[`${k}_en`];
  const link = (f, text) => `<a href="${esc(f.file)}" download>${text || ltr(f.file.split('/').pop())}</a>`;
  const ABOUT = { 'monthly_indicators.csv': t('res.f.monthly'), 'levels_current.csv': t('res.f.levels'), 'indicators_current.csv': t('res.f.current'),
    'alerts_log.csv': t('res.f.log'), 'governorates.csv': t('res.f.gov'), 'data_dictionary.csv': t('res.f.dic') };
  const table = (head, rows) => `<div class="scroll" tabindex="0"><table><tr>${head.map((h) => `<th>${h}</th>`).join('')}</tr>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</table></div>`;
  // المصادر الداخلة فعلاً في الحساب أو السياق؛ المرشحة وغير المتاحة لا تُعرض هنا
  const IN_USE = ['operational_prototype', 'context', 'reference', 'needs_verification'];
  const SRC = ((A.data.agri_sources || {}).sources || []).filter((x) => IN_USE.includes(x.operational_status));
  document.title = `IQ-AgEWS – ${t('res.title')}`;

  const date = R.generated.replace('T', ' '), c = R.citation;
  // ترويسة ملوّنة بعرض الصفحة، ثم المحتوى في عمود مقروء (style.css: الصفحات المستقلة)
  let h = `<section class="doc-head"><div class="doc-in"><p class="doc-crumbs"><a href="index.html">${t('res.back')}</a> · <a href="services.html${LANG === 'ar' ? '' : '?lang=en'}">${t('svc.title')}</a></p><h1>${t('res.title')}</h1><p class="doc-lead">${t('res.intro')}</p>
    <p class="doc-meta">${t('res.built', { d: ltr(date) })}</p></div></section><div class="doc-in doc-body">
    <p class="warn">${R.synthetic ? t('res.synthetic') : R.data_licence ? t('res.licensed', { p: ltr(R.data_licence) }) : t('res.draft', { p: ltr(R.data_licence_proposed) })}</p>
    ${t('page.unofficial') ? `<p class="muted">${t('page.unofficial')}</p>` : ''}
    <h2>${t('res.limits')}</h2><ul><li>${t('res.l1')}</li><li>${t('res.l2')}</li><li>${t('res.l3')}</li><li>${t('res.l4')}</li><li>${t('res.l5')}</li></ul>
    <h2>${t('res.review')}</h2><p>${t('res.review_note')}</p>
    <p><a href="${esc(R.repository)}/blob/main/docs/REVIEWER_GUIDE.md${LANG === 'ar' ? '' : '#reviewer-guide-how-to-audit-iq-agews'}">${t('res.review_guide')}</a> · <a href="${esc(R.repository)}/issues/new/choose">${t('res.review_report')}</a></p>`;

  if (!R.synthetic) {
    const csv = R.files.filter((f) => f.kind === 'csv'), rest = R.files.filter((f) => f.kind !== 'csv');
    h += `<h2>${t('res.files')}</h2><p>${link(R.archive, t('res.zip', { s: ltr(size(R.archive.bytes)) }))}</p>
      ${table([t('res.file'), t('res.content'), t('res.rows'), t('res.size')], csv.map((f) => [link(f), ABOUT[f.file.split('/').pop()] || '', f.rows, ltr(size(f.bytes))]))}
      <details><summary>${t('res.other')}</summary><ul>${rest.map((f) => `<li>${link(f)} <span class="muted">${ltr(size(f.bytes))}</span></li>`).join('')}</ul></details>
      <details><summary>${t('res.hash')}</summary><ul class="hash">${[R.archive, ...R.files].map((f) => `<li>${esc(f.file.split('/').pop())}<br>${esc(f.sha256)}</li>`).join('')}</ul></details>`;
    if (!R.synthetic) h += `<h3>${t('res.archive')}</h3><p>${t('res.archive_note')} <a href="archive/">${t('res.archive_open')}</a> · <a href="archive/index.json" class="ltr">index.json</a></p>`;
  }

  h += `<h2>${t('res.dic')}</h2>${table([t('res.col'), t('res.meaning'), t('res.unit'), t('res.source'), t('res.licence')],
    R.dictionary.filter((d) => d.in_monthly === 'yes').map((d) => [`<code>${esc(d.name)}</code>`, esc(pick(d, 'name')), esc(LANG === 'ar' ? d.unit_ar : d.unit), ltr(d.source_ids), d.licences.map((x) => esc(tx(x))).join('<br>')]))}
    <h2>${t('res.excluded')}</h2><ul>${R.excluded.map((g) => `<li>${esc(pick(g, 'reason'))} ${ltr(g.ids.join(', '))}</li>`).join('')}
      <li>${t('res.withheld', { h: R.withheld.map((k) => esc(tx(A.cfg.hazards[k].name))).join(SEP) })}</li></ul>
    <h2>${t('res.src')}</h2><p>${t('res.src_note')}</p>${table([t('res.src_name'), t('res.src_provider'), t('res.licence'), t('res.src_attr')],
      SRC.map((x) => [x.documentation_url ? `<a href="${esc(x.documentation_url)}">${esc(tx(x.source_name))}</a>` : esc(tx(x.source_name)), esc(tx(x.provider)), esc(tx(x.license)), ltr(tx(x.attribution))]))}
    <h2>${t('res.ver')}</h2><p>${t('res.ver_note')} <a href="index.html#reference:verification">${t('glo.what')}</a></p>${table([t('res.hazard'), t('conf.label'), t('res.measured'), t('res.evidence')],
      Object.entries(A.confidence || {}).map(([k, v]) => [esc(tx(A.cfg.hazards[k] ? A.cfg.hazards[k].name : k)), `<small class="conf conf-${esc(v.grade)}">${t('conf.' + v.grade)}</small>`, esc(tx(v.note)),
        v.evidence ? `<a href="${esc(`${R.repository}/blob/main/${v.evidence}`)}">${ltr(v.evidence.split('/').pop())}</a>` : '']))}
    <h2>${t('res.cite')}</h2><pre>${esc(`${c.authors.join('; ')} (${R.generated.slice(0, 4)}). ${c.title}. Built ${R.generated.slice(0, 10)}. ${c.doi || R.repository}`)}</pre>
    <p class="muted">${t('res.cite_note')}</p><p><a href="${esc(R.repository)}">${t('res.code', { l: ltr(R.code_licence) })}</a></p>`;
  document.getElementById('r').innerHTML = h + '</div>';
})();
