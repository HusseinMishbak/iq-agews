(function () {
  // مدخل المرشد الزراعي: اختر محافظتك، فترى ما بلغ "مراقبة" فأعلى بلغة بسيطة، وما يفعله الإرشاد الزراعي حسب البروتوكول
  // (مسودة)، ورسالة قصيرة جاهزة للنسخ. لا نصائح زراعية من خارج المنظومة.
  const A = window.AGEWS, D = A.data, C = A.cfg || {}, P = C.protocols || { agencies: {}, hazards: {} }, E = A.extension || { governorates: {} };
  const { t, tx, LANG } = window.AGEWS_I18N(A);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const L = LANG === 'ar' ? 'ar' : 'en';
  const pill = (l) => `<span class="pill" style="background:${C.levels[l].color};color:#fff">${esc(tx(C.levels[l].name))}</span>`;
  const EXT = 'moa_ext';
  const govs = D.results.filter((r) => !r.skipped);
  const asked = new URLSearchParams(location.search).get('gov');
  let gov = (govs.find((r) => r.id === (asked || localStorage.getItem('agews_ext_gov'))) || govs[0] || {}).id;
  // إجراءات الإرشاد في البروتوكول حتى المستوى القائم (المستويات تراكمية)
  const extActs = (hz, lv) => Object.entries((P.hazards[hz] || {}).levels || {}).filter(([l]) => +l <= lv)
    .flatMap(([l, acts]) => acts.filter((a) => a.lead === EXT || (a.support || []).includes(EXT)).map((a) => ({ ...a, l: +l })));
  document.title = `IQ-AgEWS – ${t('ext.title')}`;
  const render = () => {
    const r = govs.find((x) => x.id === gov) || {};
    const items = E.governorates[gov] || [];
    const card = (x) => {
      const acts = extActs(x.hazard_id, x.level);
      return `<section class="svc"><h3>${esc(tx(C.hazards[x.hazard_id].name))} ${pill(x.level)}</h3>
        ${x.confirmed ? '' : `<p><span class="st st-req">${t('ext.unconfirmed')}</span></p>`}
        <p><b>${t('ext.why')}</b> ${esc(x['why_' + L])}</p>
        ${acts.length ? `<p><b>${t('ext.acts')}</b></p><ul>${acts.map((a) => `<li>${esc(tx(a.do))} <span class="muted">(${a.lead === EXT ? t('ext.lead') : t('ext.support')} · ${t('ext.within', { h: `<span class="ltr">${a.within_hours}</span>` })})</span></li>`).join('')}</ul>` : `<p class="muted">${t('ext.no_acts')}</p>`}
        <p><b>${t('ext.msg')}</b></p><textarea readonly rows="4" style="width:100%" dir="${LANG === 'ar' ? 'rtl' : 'ltr'}">${esc(x['message_' + L])}</textarea>
        <p><button class="btn-o" type="button" data-copy>${t('ext.copy')}</button></p></section>`;
    };
    document.getElementById('r').innerHTML = `<section class="doc-head"><div class="doc-in"><p class="doc-crumbs"><a href="index.html">${t('res.back')}</a> · <a href="protocols.html${LANG === 'ar' ? '' : '?lang=en'}">${t('pro.title')}</a></p>
      <h1>${t('ext.title')}</h1><p class="doc-lead">${t('ext.intro')}</p></div></section>
      <div class="doc-in doc-body">
      ${E.synthetic ? `<p class="warn">${t('ext.synthetic')}</p>` : ''}
      <p><label>${t('ext.pick')} <select id="ext-gov">${govs.map((x) => `<option value="${esc(x.id)}" ${x.id === gov ? 'selected' : ''}>${esc(tx(x.name))}</option>`).join('')}</select></label>
        <span class="muted">${t('ext.run', { when: `<span class="ltr">${esc(D.generated.replace('T', ' '))}</span>` })}</span></p>
      ${items.length ? `<div class="svc-grid">${items.map(card).join('')}</div>` : `<section class="doc-cta"><h2>${esc(tx(r.name || ''))}</h2><p>${t('ext.none')}</p></section>`}
      <p class="muted">${t('ext.note')}</p></div>`;
    document.getElementById('ext-gov').addEventListener('change', (e) => { gov = e.target.value; localStorage.setItem('agews_ext_gov', gov); render(); document.getElementById('ext-gov').focus(); });
    document.querySelectorAll('[data-copy]').forEach((b) => b.addEventListener('click', () => {
      const ta = b.closest('section').querySelector('textarea');
      ta.select();
      const done = () => { b.textContent = t('ext.copied'); setTimeout(() => { b.textContent = t('ext.copy'); }, 1500); };
      if (navigator.clipboard) navigator.clipboard.writeText(ta.value).then(done, () => { document.execCommand('copy'); done(); });
      else { document.execCommand('copy'); done(); }
    }));
  };
  render();
})();
