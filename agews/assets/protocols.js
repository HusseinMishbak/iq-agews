(function () {
  // صفحة البروتوكولات: تعرض config/protocols.json كما هو، لكل خطر ومستوى. لا تحسب شيئاً ولا تعتمد شيئاً.
  // النسخة المكتوبة نفسها في docs/PROTOCOLS_GUIDE.md، يولّدها protocols_guide.py من الملف ذاته.
  const A = window.AGEWS, C = A.cfg || {}, P = C.protocols || { agencies: {}, hazards: {} }, R = A.research || {};
  const { t, tx, LANG } = window.AGEWS_I18N(A);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const repo = R.repository || 'https://github.com/HusseinMishbak/iq-agews';
  const en = LANG === 'ar' ? '' : '?lang=en';
  const ag = (id) => esc(tx(P.agencies[id] || id));
  const list = (v) => (Array.isArray(v) ? v : v ? [v] : []).map(ag).join(t('sep.list')) || '—';
  const LV = { 1: t('pro.l1'), 2: t('pro.l2'), 3: t('pro.l3') };
  const order = (A.order || Object.keys(P.hazards)).filter((k) => P.hazards[k]);
  const hzName = (k) => esc(tx(((C.hazards || {})[k] || {}).name || k));
  const stages = Object.entries(P.raci_stages || {}).filter(([k]) => !k.startsWith('_'));
  const fund = (x) => ((x.funding || {}).source ? `${t('pro.yes')}: ${esc(tx(x.funding.source))}` : x.finance ? `<span class="st st-req">${t('pro.fund_unset')}</span>` : t('pro.no'));
  const acts = order.flatMap((k) => Object.values(P.hazards[k].levels || {}).flat());
  const hazard = (k) => {
    const h = P.hazards[k], gov = h.governance || {};
    const lv = Object.keys(h.levels || {}).sort().map((l) => `<h3>${LV[l] || l}</h3>
      <div class="tbl"><table class="proto"><tr><th>${t('pro.c_do')}</th><th>${t('pro.c_lead')}</th><th>${t('pro.c_support')}</th><th>${t('pro.c_hours')}</th><th>${t('pro.c_fund')}</th><th>${t('pro.c_stop')}</th></tr>
      ${h.levels[l].map((x) => `<tr><td>${esc(tx(x.do))}</td><td>${ag(x.lead)}</td><td>${list(x.support)}</td><td class="ltr">${x.within_hours ?? '—'}</td><td>${fund(x)}</td><td>${esc(tx(x.stop || '')) || '—'}</td></tr>`).join('')}</table></div>`).join('');
    const sd = (h.stand_down || []).length ? `<h3>${t('pro.after')}</h3><ul>${h.stand_down.map((s) => `<li>${esc(tx(s.do || s))}</li>`).join('')}</ul>` : '';
    const raci = gov.raci ? `<h3>${t('pro.raci')}</h3><p class="muted">${t('pro.raci_note')}</p><div class="tbl"><table class="proto"><tr><th>${t('pro.stage')}</th><th>R</th><th>A</th><th>C</th><th>I</th></tr>
      ${stages.map(([s, label]) => { const r = gov.raci[s] || {}; return `<tr><td>${esc(tx(label))}</td><td>${list(r.R)}</td><td>${list(r.A)}</td><td>${list(r.C)}</td><td>${list(r.I)}</td></tr>`; }).join('')}</table></div>` : '';
    return `<section class="pro-hz" id="hz-${esc(k)}"><h2>${hzName(k)}</h2>${gov.status ? `<p><span class="st st-req">${esc(tx(gov.status))}</span></p>` : ''}${lv}${sd}${raci}</section>`;
  };
  const act = P.activation || {}, hrs = act.confirm_within_hours || {};
  const guide = `${repo}/blob/main/docs/PROTOCOLS_GUIDE${LANG === 'ar' ? '' : '.en'}.md`;
  document.title = `IQ-AgEWS – ${t('pro.title')}`;
  document.getElementById('r').innerHTML = `<section class="doc-head"><div class="doc-in"><p class="doc-crumbs"><a href="index.html">${t('res.back')}</a> · <a href="services.html${en}">${t('svc.title')}</a></p>
    <h1>${t('pro.title')}</h1><p class="doc-lead">${t('pro.intro')}</p>
    <ul class="doc-stats"><li><b>${order.length}</b><span>${t('pro.k_hz')}</span></li><li><b>${acts.length}</b><span>${t('pro.k_acts')}</span></li><li class="st-req"><b>${acts.filter((x) => x.finance && !(x.funding || {}).source).length}</b><span>${t('pro.k_unfunded')}</span></li></ul></div></section>
    <div class="doc-in doc-body">
    <p><span class="st st-req">${esc(tx(P.status || ''))}</span></p>
    <h2>${t('pro.rules')}</h2><ul><li>${t('pro.r1', { lead: ag(act.lead), h2: hrs[2] ?? '—', h3: hrs[3] ?? '—' })}</li><li>${t('pro.r2')}</li><li>${t('pro.r3')}</li><li>${t('pro.r4')}</li></ul>
    <p class="doc-crumbs">${order.map((k) => `<a href="#hz-${esc(k)}">${hzName(k)}</a>`).join(' · ')}</p>
    ${order.map(hazard).join('')}
    <p class="muted">${t('pro.source')} <a href="${esc(guide)}">${t('pro.guide')}</a></p></div>`;
})();
