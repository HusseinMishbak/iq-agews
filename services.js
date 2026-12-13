(function () {
  // صفحة الخدمات التجريبية: نص ثابت من ملفات الترجمة وروابط إلى ما هو قائم فعلاً، ولا تحسب شيئاً.
  const A = window.AGEWS, R = A.research || {};
  const { t, LANG } = window.AGEWS_I18N(A);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const repo = R.repository || 'https://github.com/HusseinMishbak/iq-agews';
  const en = LANG === 'ar' ? '' : '?lang=en';
  const a = (href, text) => `<a href="${esc(href)}">${text}</a>`;
  const ST = { now: t('svc.st_now'), req: t('svc.st_req'), partner: t('svc.st_partner') };
  // كل خدمة: حالتها، وما تحصل عليه، وكيف، مع روابط إلى ما هو منشور اليوم
  const S = [
    { st: 'now', h: t('svc.data'), p: t('svc.data_p'), how: [a('research.html' + en, t('svc.data_l1')), R.synthetic ? '' : a('archive/', t('svc.data_l2')), a('data.json', 'data.json')].filter(Boolean).join(' · ') },
    { st: 'now', h: t('svc.reports'), p: t('svc.reports_p'), how: `${a('bulletin.html?period=weekly&sector=crops&gov=all', t('svc.reports_l1'))} · ${a('bulletin.html?period=monthly&sector=livestock&gov=all', t('svc.reports_l2'))}` },
    { st: 'req', h: t('svc.mail'), p: t('svc.mail_p') },
    { st: 'req', h: t('svc.input'), p: t('svc.input_p'), how: ['observations_template.csv', 'station_observations_template.csv', 'reporters_template.csv', 'action_status_template.csv'].map((f) => a(f, `<span class="ltr">${f}</span>`)).join(' · ') },
    { st: 'req', h: t('svc.analysis'), p: t('svc.analysis_p'), how: a(`${repo}/blob/main/docs/REVIEWER_GUIDE.md${LANG === 'ar' ? '' : '#reviewer-guide-how-to-audit-iq-agews'}`, t('svc.analysis_l')) },
    { st: 'partner', h: t('svc.cap'), p: t('svc.cap_p') },
    { st: 'partner', h: t('svc.shadow'), p: t('svc.shadow_p') },
  ];
  document.title = `IQ-AgEWS – ${t('svc.title')}`;
  const request = `${repo}/issues/new?template=service_request.yml`;
  // ترويسة ملوّنة بعرض الصفحة، ثم بطاقات الخدمات في شبكة (style.css: الصفحات المستقلة)
  const count = (k) => S.filter((s) => s.st === k).length;
  document.getElementById('r').innerHTML = `<section class="doc-head"><div class="doc-in"><p class="doc-crumbs">${a('index.html', t('res.back'))} · ${a('research.html' + en, t('res.title'))}</p>
    <h1>${t('svc.title')}</h1><p class="doc-lead">${t('svc.intro')}</p>
    <ul class="doc-stats">${['now', 'req', 'partner'].map((k) => `<li class="st-${k}"><b>${count(k)}</b><span>${ST[k]}</span></li>`).join('')}</ul></div></section>
    <div class="doc-in doc-body">
    ${t('page.unofficial') ? `<p class="muted">${t('page.unofficial')}</p>` : ''}
    <div class="svc-grid">${S.map((s) => `<section class="svc svc-${s.st}"><h3>${s.h}</h3><span class="st st-${s.st}">${ST[s.st]}</span><p>${s.p}</p>${s.how ? `<p class="svc-how">${s.how}</p>` : ''}</section>`).join('')}</div>
    <h2>${t('svc.terms')}</h2><ul><li>${t('svc.t1')}</li><li>${t('svc.t2')}</li><li>${t('svc.t3')}</li><li>${t('svc.t4')}</li><li>${t('svc.t5')}</li></ul>
    <section class="doc-cta"><h2>${t('svc.ask')}</h2><p>${t('svc.ask_p')}</p><p><a class="btn" href="${esc(request)}">${t('svc.ask_l')}</a></p><p class="muted">${t('svc.ask_note')}</p></section></div>`;
})();
