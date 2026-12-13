(function () {
  // تقرير دوري وقطاعي: ?period=daily|weekly|monthly&sector=all|crops|livestock|irrigation_water|soil_land|rangeland&gov=all|<id>
  // القيم نفسها في كل التقارير؛ الاختيار يحدد ما يُعرض فقط ولا يغيّر أي حساب.
  const A = window.AGEWS, D = A.data, C = A.cfg, ORDER = A.order || Object.keys(C.hazards);
  const { t, tx, SEP, SEP2, TO } = window.AGEWS_I18N(A);
  document.title = t('txt.bulletin.001');
  const esc = (s) => String(tx(s ?? '')).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const pill = (l, rec) => `<span class="pill lv${rec ? 'r' : l ?? 'n'}" style="background:${rec ? C.recovery.color : (l == null ? 'var(--na)' : C.levels[l].color)}">${rec ? tx(C.recovery.name) : (l == null ? t('txt.bulletin.002') : tx(C.levels[l].name))}</span>`;
  const CONF = A.confidence || {};
  const confTag = (k) => (CONF[k] ? ` <small class="conf conf-${CONF[k].grade}">${t('conf.' + CONF[k].grade)}</small>` : '');
  const PERIODS = { daily: [t('txt.bulletin.003'), 1, t('txt.bulletin.004')], weekly: [t('txt.bulletin.005'), 7, t('txt.bulletin.006')], monthly: [t('txt.bulletin.007'), 30, t('txt.bulletin.008')] };
  const SECTORS = { all: t('txt.bulletin.009'), crops: t('txt.bulletin.010'), livestock: t('txt.bulletin.011'), irrigation_water: t('txt.bulletin.012'),
    soil_land: t('txt.bulletin.013'), rangeland: t('txt.bulletin.014') };
  const q = new URLSearchParams(location.search);
  const period = PERIODS[q.get('period')] ? q.get('period') : 'weekly';
  const sector = SECTORS[q.get('sector')] ? q.get('sector') : 'all';
  const P0 = D.results.filter((r) => !r.skipped);
  const govSel = P0.some((r) => r.id === q.get('gov')) ? q.get('gov') : 'all';
  const P = govSel === 'all' ? P0 : P0.filter((r) => r.id === govSel);
  const HZ = ORDER.filter((k) => C.hazards[k] && (sector === 'all' || (C.hazards[k].agricultural_domain || []).includes(sector)));
  const nameToId = Object.fromEntries(Object.entries(C.hazards).map(([k, v]) => [v.name, k]));
  const days = PERIODS[period][1];
  const since = new Date(new Date(D.generated).getTime() - days * 86400000);
  const dm = P0.map((r) => r.hazards.drought && r.hazards.drought.data_month).find(Boolean);
  const sel = (id, opts, cur) => `<select id="${id}">${Object.entries(opts).map(([k, v]) => `<option value="${k}" ${k === cur ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
  const govOpts = Object.assign({ all: t('txt.bulletin.015') }, Object.fromEntries(P0.map((r) => [r.id, r.name])));

  let h = `<p class="print">${sel('pp', Object.fromEntries(Object.entries(PERIODS).map(([k, v]) => [k, v[0]])), period)}
      ${sel('ss', SECTORS, sector)} ${sel('gg', govOpts, govSel)}
      <button id="print">${t('txt.bulletin.018')}</button> · <a href="index.html">${t('txt.bulletin.019')}</a></p>
    <h1>${t('txt.bulletin.020', { v1: esc(PERIODS[period][2]) })} ${esc(SECTORS[sector])}</h1>
    <p class="muted">IQ-AgEWS · ${govSel === 'all' ? `${P.length} ${t('txt.bulletin.016')}` : esc(P[0].name)} ${t('txt.bulletin.021')} <span class="ltr">${esc(D.generated.replace('T', ' '))}</span>
      ${t('txt.bulletin.022')} <span class="ltr">${esc(since.toISOString().slice(0, 10))}</span> ${t('txt.bulletin.023')} <span class="ltr">${esc(dm || '—')}</span></p>
    <p style="background:#fff4e5;padding:6px 10px;border-radius:6px;font-size:13px">${t('txt.bulletin.024')}${t('page.unofficial') ? ` ${t('page.unofficial')}` : ''}${D.sandbox ? ` <b>${t('page.sandbox')}</b>` : ''}${D.demo ? ` <b>${t('txt.bulletin.017')}</b>` : ''}</p>`;

  // 1. الإنذارات النشطة (سجلات كاملة)
  const recs = (D.alerts || []).filter((a) => HZ.includes(a.hazard_id) && P.some((r) => r.id === a.gov_id));
  h += `<h2>${t('txt.bulletin.025')}${recs.length})</h2>`;
  if (!recs.length) h += `<p>${t('txt.bulletin.026')}</p>`;
  else h += `<table><tr><th>${t('txt.bulletin.027')}</th><th>${t('txt.bulletin.028')}</th><th>${t('txt.bulletin.029')}</th><th>${t('txt.bulletin.030')}</th><th>${t('txt.bulletin.031')}</th><th>${t('txt.bulletin.032')}</th></tr>${recs.map((a) => `<tr><td>${pill(a.level)}</td><td>${esc(a.hazard)}</td><td>${esc(a.gov)}</td><td>${esc(a.confidence)}</td><td class="ltr">${esc(a.valid_until.slice(0, 10))}</td><td>${esc(a.review)}</td></tr>`).join('')}</table>`;

  // 2. التغيرات خلال الفترة
  const log = (D.alerts_log || []).filter((e) => new Date(e.time) >= since && HZ.includes(nameToId[e.hazard]) && P.some((r) => r.name === e.gov));
  h += `<h2>${t('txt.bulletin.033')}${log.length})</h2>`;
  h += log.length ? `<table><tr><th>${t('txt.bulletin.034')}</th><th>${t('txt.bulletin.029')}</th><th>${t('txt.bulletin.028')}</th><th>${t('txt.bulletin.035')}</th></tr>${log.map((e) => `<tr><td class="ltr">${esc(e.time.replace('T', ' '))}</td><td>${esc(e.gov)}</td><td>${esc(e.hazard)}</td><td>${esc(e.change)}: ${pill(e.from || 0)} ${TO} ${pill(e.to || 0)}</td></tr>`).join('')}</table>` : `<p class="muted">${t('txt.bulletin.036')}</p>`;

  // 3. التفاصيل حسب المحافظة
  h += `<h2>${t('txt.bulletin.037')}</h2>`;
  const PR = C.protocols || { agencies: {}, hazards: {} };
  const actTxt = (hz, l) => (((PR.hazards[hz] || {}).levels || {})[l] || []).map((a) => `${esc(a.do)} <span style="color:#666">(${esc(PR.agencies[a.lead] || a.lead)}${t('txt.bulletin.038', { v1: a.within_hours })}</span>`);
  // محافظة "هادئة" (كل مستوياتها عادي، ولا تعافٍ، ولا تغيّر في الفترة) تُختصر في سطر حين يشمل التقرير كل المحافظات؛
  // نقص البيانات يبقى ظاهراً في القسم 4، فلا يضيع شيء بالاختصار
  const quiet = [];
  P.forEach((r) => {
    const rows = HZ.filter((k) => r.hazards[k]).map((k) => [k, r.hazards[k]]);
    const lv = rows.map(([, z]) => z.level).filter((x) => x != null);
    if (govSel === 'all' && !rows.some(([, z]) => !z.context_only && z.level > 0) && !rows.some(([, z]) => z.recovery) && !log.some((e) => e.gov === r.name)) { quiet.push(r); return; }
    h += `<div class="gov"><b style="font-size:16px">${esc(r.name)}</b> ${pill(lv.length ? Math.max(...lv) : null)}`;
    h += `<table style="margin-top:6px"><tr><th>${t('txt.bulletin.028')}</th><th>${t('txt.bulletin.027')}</th><th>${t('txt.bulletin.041')}</th></tr>${rows.map(([k, z]) => `<tr><td>${esc(C.hazards[k].name)}${confTag(k)}</td><td>${z.context_only ? `<span class="pill lvn" style="background:var(--na)">${t('state.context')}</span>` : pill(z.level, z.recovery)}</td><td>${z.level ? esc(z.reason) : (z.context_only ? `<span class="muted">${esc(z.context_reason)}</span>` : z.no_data ? `<span class="muted">${t('txt.bulletin.039')}</span>` : (z.out_of_season ? `<span class="muted">${t('txt.bulletin.040')}</span>` : '—'))}</td></tr>`).join('')}</table>`;
    // إجراءات "إنذار" فأعلى لا تُنشر قبل موافقة لجنة التفعيل
    const acts = rows.filter(([, z]) => z.level >= 1).map(([k, z]) => {
      const a = recs.find((x) => x.gov_id === r.id && x.hazard_id === k) || {}, ok = z.level < 2 || !('approved_level' in a) || a.approved_level >= z.level;
      return `<li><b>${esc(C.hazards[k].name)}:</b> ${ok ? actTxt(k, z.level).join(SEP2) : t(a.rejected ? 'gate.rejected' : 'gate.pending')}</li>`;
    });
    if (acts.length) h += `<p><b>${t('txt.bulletin.042')}</b></p><ul>${acts.join('')}</ul>`;
    const s = HZ.includes('drought') && r.hazards.drought && r.hazards.drought.seasonal;
    if (s && s.pct_normal != null) h += `<p class="muted">${t('txt.bulletin.043', { v1: s.pct_normal })}</p>`;
    h += '</div>';
  });
  if (quiet.length) h += `<div class="gov"><b style="font-size:16px">${t('bul.quiet_title', { n: quiet.length })}</b> ${pill(0)}<p>${quiet.map((r) => esc(r.name)).join(SEP)}</p><p class="muted">${t('bul.quiet_note')}</p></div>`;

  // 4. تغطية البيانات
  const gaps = P.map((r) => [r, HZ.filter((k) => r.hazards[k] && r.hazards[k].no_data)]).filter(([, g]) => g.length);
  h += `<h2>${t('txt.bulletin.044')}</h2>`;
  h += gaps.length ? `<ul>${gaps.map(([r, g]) => `<li><b>${esc(r.name)}:</b> ${t('txt.bulletin.045')} ${g.map((k) => esc(C.hazards[k].name)).join(SEP)}</li>`).join('')}</ul><p class="muted">${t('txt.bulletin.046')}</p>` : `<p class="muted">${t('txt.bulletin.047')}</p>`;

  // 5. درجة التحقق من كل خطر: ما قيس فعلاً، حتى لا يُقرأ "عادي" في خطر ضعيف التحقق كما يُقرأ في غيره
  const confHz = HZ.filter((k) => CONF[k]);
  if (confHz.length) h += `<h2>${t('conf.title')}</h2><ul>${confHz.map((k) => `<li><b>${esc(C.hazards[k].name)}</b>${confTag(k)}: ${esc(CONF[k].note)}</li>`).join('')}</ul>`;

  h += `<h2>${t('txt.bulletin.048')}</h2><ul class="muted">
    <li>${t('txt.bulletin.049')}</li>
    <li>${t('txt.bulletin.050')}</li>
    <li>${t('txt.bulletin.051')}</li>
    <li>${t('txt.bulletin.052')}</li>
    <li>${t('txt.bulletin.053')}</li></ul>`;
  document.getElementById('b').innerHTML = h;
  document.getElementById('print').addEventListener('click', () => window.print());
  const go = () => { const u = new URLSearchParams({ period: document.getElementById('pp').value, sector: document.getElementById('ss').value, gov: document.getElementById('gg').value }); location.search = u.toString(); };
  ['pp', 'ss', 'gg'].forEach((id) => document.getElementById(id).addEventListener('change', go));
})();
