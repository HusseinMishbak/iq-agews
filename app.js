/* IQ-AgEWS – مركز عمليات الإنذار المبكر (واجهة بأقسام).
   مستلهم من: GloFAS (هيدروغراف وعتبات فترة العودة)، GDO/EDO (طبقات خرائط ومقارنة زمنية)،
   HydroSOS (فئات الحالة المائية الخمس)، FEWS NET EWX (الهطول التراكمي مقابل المناخ)،
   WHO EWARS (عتبات الرصد الأسبوعي للأوبئة). */
(function () {
  const A = window.AGEWS;
  if (!A) { document.body.innerHTML = '<p style="padding:30px">لم يُعثر على data.js. شغّل <code>python3 run.py</code> أولاً.</p>'; return; }
  const D = A.data, C = A.cfg, ORDER = A.order;
  // لغة العرض (i18n.js): t لنصوص الواجهة، وtx لنصوص البيانات. لغة غير مكتملة لا تُفعَّل
  const { t, tx, LANG, SEP, SEP2, TO } = window.AGEWS_I18N(A);
  const tr = t;   // للنطاقات التي تستخدم t اسماً لمهمة أو صف
  document.title = t('page.title');
  const $ = (id) => document.getElementById(id);
  if (t('page.unofficial')) { const n = $('langnote'); n.textContent = t('page.unofficial'); n.hidden = false; }
  const esc = (s) => String(tx(s ?? '')).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const lvlColor = (l, rec) => rec ? C.recovery.color : (l == null ? 'var(--na)' : C.levels[l].color);
  const lvlName = (l, rec) => rec ? tx(C.recovery.name) : (l == null ? t('txt.ui.001') : tx(C.levels[l].name));
  // الرمز قبل الاسم يميّز المستوى لمن لا يفرّق الألوان (style.css)، ولون النص يحقق تبايناً ≥ 4.5
  // نص داكن أو أبيض حسب الخلفية: أيهما أعلى تبايناً
  const ink = (bg) => {
    const h = (bg.startsWith('var(') ? getComputedStyle(document.documentElement).getPropertyValue(bg.slice(4, -1)) : bg).trim().replace('#', '');
    if (!/^[0-9a-f]{6}$/i.test(h)) return '';
    const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
    const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    return 1.05 / (y + 0.05) >= (y + 0.05) / 0.056 ? ';color:#fff' : ';color:#1b1200';
  };
  const lvlClass = (l, rec) => `lv${rec ? 'r' : l ?? 'n'}`;
  const pill = (l, rec) => `<span class="pill ${lvlClass(l, rec)}" style="background:${lvlColor(l, rec)}">${lvlName(l, rec)}</span>`;
  // خطر سياقي (الفيضان، والصقيع في أشهر الإزهار): قيمه تُعرض بلا مستوى، ولا يُقرأ غيابه على أنه "عادي"
  const zName = (z) => (z.context_only ? t('state.context') : lvlName(z.level, z.recovery));
  const zPill = (z) => (z.context_only ? `<span class="pill lvn" style="background:var(--na)">${t('state.context')}</span>` : pill(z.level, z.recovery));
  const overallPill = (r) => (unsure(r) ? `<span class="pill" style="background:${C_PARTIAL};color:#222">${t('state.partial')}</span>` : pill(r.overall));
  // درجة التحقق: ما قيس فعلاً من أداء كل خطر (config/hazard_confidence.json)، لا اعتماد
  const CONF = A.confidence || {};
  const confTag = (k) => (CONF[k] ? `<span class="conf conf-${CONF[k].grade}">${t('conf.label')}: ${t('conf.' + CONF[k].grade)}</span>` : '');
  const gloLink = (k, label) => `<a class="glo-link" href="#reference:${k}">${label || t('glo.what')}</a>`;  // مدخل المسرد في صفحة المرجع
  const confNote = (k) => (CONF[k] ? `<p class="muted conf-note">${confTag(k)} ${esc(CONF[k].note)} ${gloLink('verification')}</p>` : '');
  // رموز القطاعات (crops…) تُعرض بأسمائها في لغة الواجهة
  const DOM_KEY = { crops: 'txt.bulletin.010', livestock: 'txt.bulletin.011', irrigation_water: 'txt.bulletin.012', soil_land: 'txt.bulletin.013', rangeland: 'txt.bulletin.014' };
  const domName = (d) => (DOM_KEY[d] ? t(DOM_KEY[d]) : esc(d));
  const fmt = (v) => (v == null ? '—' : (typeof v === 'number' ? (Math.abs(v) >= 100 ? Math.round(v) : v) : esc(v)));
  const active = D.results.filter((r) => !r.skipped);
  const skipped = D.results.filter((r) => r.skipped);
  const byId = Object.fromEntries(D.results.map((r) => [r.id, r]));
  const hz = (r, k) => (r.hazards || {})[k] || {};
  // بروتوكولات الإجراء (config/protocols.json): الإجراء + الجهة القائدة + المهلة
  const P = C.protocols || { agencies: {}, hazards: {} };
  const agency = (id) => P.agencies[id] || id || '';
  const protoActs = (k, l) => ((P.hazards[k] || {}).levels || {})[l] || (C.actions?.[k]?.[l] || []).map((d) => ({ do: d }));
  const hrs = (h) => (h >= 48 && h % 24 === 0 ? `${h / 24} ${t('txt.ui.002')}` : `${h} ${t('txt.ui.003')}`);
  const actLi = (a) => `<li>${esc(a.do)}${a.lead ? ` <span class="muted">– ${esc(agency(a.lead))}${a.support?.length ? ` ${t('txt.ui.004')} ${a.support.map(agency).map(esc).join(SEP)})` : ''}${t('txt.ui.005')} ${hrs(a.within_hours)}</span>` : ''}${a.finance ? ` <span class="tag">${t('txt.ui.006')}</span>` : ''}</li>`;
  let gov = (active.slice().sort((a, b) => (b.overall ?? -1) - (a.overall ?? -1))[0] || {}).id;

  // ================================================================ الرأس
  const dm = active.map((r) => hz(r, 'drought').data_month).find(Boolean);
  $('meta').innerHTML = `<span>${t('txt.ui.007')} <b class="ltr">${esc(D.generated.replace('T', ' '))}</b></span>
    <span>${t('txt.ui.008')} <b class="ltr">${esc(dm || '—')}</b></span>
    <span>${t('txt.ui.009')} <b>${active.length}</b></span>
    <span><a href="bulletin.html">${t('txt.ui.010')}</a></span>`;
  if (D.sandbox) { const b = $('banner'); b.classList.add('demo'); b.textContent = t('page.sandbox'); }
  // حداثة التشغيل: إن مضى على آخر تشغيل أكثر من 36 ساعة بساعة جهاز القارئ، يظهر تنبيه أعلى الصفحة،
  // فلا تُقرأ مستويات قديمة على أنها حالية. التشغيل اليومي يتم 06:00، فـ36 ساعة تعني تخلّف تشغيل واحد على الأقل.
  const runAgeH = (g, now) => { const t0 = Date.parse(g); return Number.isFinite(t0) ? (now - t0) / 36e5 : null; };
  const ageH = runAgeH(D.generated, Date.now());
  if (!D.sandbox && ageH != null && ageH > 36) {
    const b = $('banner'); b.classList.add('demo', 'stale-run');
    const ago = ageH >= 48 ? `${Math.floor(ageH / 24)} ${t('txt.ui.002')}` : `${Math.floor(ageH)} ${t('txt.ui.003')}`;
    b.textContent = [b.textContent, t('page.stale_run', { ago, when: D.generated.replace('T', ' ') })].filter(Boolean).join(' ');
  }
  if (D.demo) {
    const b = $('banner'); b.classList.add('demo');
    b.textContent = t('txt.ui.011');
  }
  $('govsel').innerHTML = active.map((r) => `<option value="${r.id}">${esc(r.name)}</option>`).join('');
  $('govsel').value = gov;
  $('govsel').addEventListener('change', (e) => { gov = e.target.value; render(); });

  const activeAlerts = [];
  active.forEach((r) => Object.entries(r.hazards).forEach(([k, z]) => { if (z.level >= 1) activeAlerts.push({ r, k, z }); }));
  activeAlerts.sort((a, b) => b.z.level - a.z.level);

  // أربع صفحات رئيسة، والصفحات الفنية السابقة تحت "المرجع" بروابطها نفسها
  const MAIN = ['today', 'governorate', 'tasks', 'reference', 'knowledge'].map((id) => [id, t('nav.' + id)]);
  const REF = [
    'overview', 'drought', 'climate', 'water', ...(ORDER.includes('health') ? ['health'] : []), 'environment', 'sources',
    'indicators', 'alerts', 'performance', 'reports',
  ].map((id) => [id, t('nav.' + id)]);
  const VIEWS = [...MAIN, ...REF];
  function tabs(cur) {
    const ref = REF.some(([id]) => id === cur), link = (n) => ([id, name]) =>
      `<a href="#${id}" class="${id === cur || (id === 'reference' && ref) ? 'on' : ''}"${id === cur ? ' aria-current="page"' : ''}>${name}${n(id) ? `<span class="count">${n(id)}</span>` : ''}</a>`;
    const late = (D.action_tasks || []).filter((x) => !x.closed && x.overdue).length;
    $('tabs').innerHTML = MAIN.map(link((id) => (id === 'today' ? activeAlerts.length : id === 'tasks' ? late : 0))).join('');
    $('subtabs').innerHTML = ref ? REF.map(link(() => 0)).join('') : ''; $('subtabs').hidden = !ref;
  }

  // ================================================================ الخريطة
  let maps = [];
  function makeMap(el, colorOf, tipOf, onPick = (id) => pickGov(id)) {
    if (!window.L) { $(el).outerHTML = `<div class="mapfallback">${t('txt.ui.012')}</div>`; return null; }
    const map = L.map(el).setView([33.2, 43.9], 6);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 10, attribution: '© OpenStreetMap · geoBoundaries (CC0), Iraq CSO/OCHA (CC BY 3.0 IGO)' }).addTo(map);
    const layer = L.layerGroup().addTo(map);
    const paint = () => {
      layer.clearLayers();
      if (window.AGEWS_BOUNDARIES) {
        L.geoJSON(window.AGEWS_BOUNDARIES, {
          style: (f) => ({ color: f.properties.gov_id === gov ? '#000' : '#fff', weight: f.properties.gov_id === gov ? 3 : 1, fillOpacity: 0.6, fillColor: byId[f.properties.gov_id] ? colorOf(byId[f.properties.gov_id]) : '#ccc' }),
          onEachFeature: (f, l) => {
            const r = byId[f.properties.gov_id];
            if (!r) return;
            l.bindTooltip(`${esc(r.name)}: ${r.skipped ? t('txt.ui.013') : tipOf(r)}`, { sticky: true });
            if (!r.skipped) l.on('click', () => onPick(r.id));
          },
        }).addTo(layer);
        return;  // المضلع نفسه يحمل اللون والتلميح؛ الدوائر للحالة التي لا حدود فيها
      }
      D.results.forEach((r) => {
        const m = L.circleMarker([r.lat, r.lon], { radius: r.skipped ? 6 : 12, color: r.id === gov ? '#000' : '#fff', weight: r.id === gov ? 3 : 2, fillOpacity: 0.95, fillColor: r.skipped ? '#9aa4af' : colorOf(r) }).addTo(layer);
        m.bindTooltip(`${esc(r.name)}: ${r.skipped ? t('txt.ui.013') : tipOf(r)}`, { direction: 'top' });
        if (!r.skipped) m.on('click', () => onPick(r.id));
      });
    };
    paint();
    maps.push(map);
    return { map, paint };
  }

  // صناديق الألوان: الحد الأعلى لكل صندوق (القيمة < الحد)
  const SPI_BINS = [[-2, '#7f0000', '≤ -2'], [-1.5, '#c62828', t('txt.ui.014')], [-1, '#ef6c00', t('txt.ui.015')], [-0.5, '#f9a825', t('txt.ui.016')], [0.5, '#e0e0e0', t('txt.ui.017')], [1, '#90caf9', t('txt.ui.018')], [99, '#1565c0', '> 1']];
  const PCT_BINS = [[10, '#7f0000', '< 10'], [25, '#ef6c00', '10–25'], [75, '#e0e0e0', '25–75'], [90, '#90caf9', '75–90'], [101, '#1565c0', '> 90']];
  const VHI_BINS = [[0.15, '#7f0000', '< 0.15'], [0.25, '#c62828', '0.15–0.25'], [0.35, '#ef6c00', '0.25–0.35'], [0.55, '#e0e0e0', '0.35–0.55'], [1.01, '#2e7d32', '> 0.55']];
  const ASI_BINS = [[10, '#e0e0e0', '< 10%'], [25, '#f9a825', '10–25%'], [40, '#ef6c00', '25–40%'], [70, '#c62828', '40–70%'], [101, '#7f0000', '> 70%']];
  const SEAS_BINS = [[60, '#c62828', '< 60%'], [80, '#f9a825', '60–80%'], [120, '#e0e0e0', '80–120%'], [9999, '#1565c0', '> 120%']];
  const bin = (v, bins) => { if (v == null) return 'var(--na)'; const b = bins.find((x) => v <= x[0]); return (b || bins[bins.length - 1])[1]; };
  const binLegend = (bins) => bins.map((b) => `<span><i style="background:${b[1]}"></i>${b[2]}</span>`).join('');
  // لا إنذار في المتاح، لكن خطراً آلياً واحداً على الأقل بلا بيانات: لا يُعرض بالأخضر
  const C_PARTIAL = '#b0bec5';
  const unsure = (r) => r.overall === 0 && r.coverage?.status !== 'complete';
  const lvlLegend = () => [0, 1, 2, 3].map((l) => `<span><i style="background:${C.levels[l].color}"></i>${tx(C.levels[l].name)}</span>`).join('') + `<span><i style="background:var(--na)"></i>${t('txt.ui.001')}</span>`;
  const HYDRO = { much_below: '#7f0000', below: '#ef6c00', normal: '#9e9e9e', above: '#64b5f6', much_above: '#0d47a1' };
  const HYDRO_NAME = { much_below: t('txt.ui.019'), below: t('txt.ui.020'), normal: t('txt.ui.021'), above: t('txt.ui.022'), much_above: t('txt.ui.023') };

  const LAYERS = {
    overall: { name: t('txt.ui.024'), color: (r) => (unsure(r) ? C_PARTIAL : lvlColor(r.overall)), tip: (r) => (unsure(r) ? t('state.partial_no_alert') : lvlName(r.overall) + (r.coverage?.status === 'partial' ? ` ${t('txt.ui.025')}` : '')), legend: () => lvlLegend() + `<span><i style="background:${C_PARTIAL}"></i>${t('state.partial_legend')}</span>` },
    ...Object.fromEntries(ORDER.map((k) => [k, { name: C.hazards[k].name, color: (r) => lvlColor(hz(r, k).level, hz(r, k).recovery), tip: (r) => zName(hz(r, k)), legend: lvlLegend }])),
    spi3: { name: 'SPI-3', color: (r) => bin(hz(r, 'drought').indicators?.spi3, SPI_BINS), tip: (r) => fmt(hz(r, 'drought').indicators?.spi3), legend: () => binLegend(SPI_BINS) },
    sm: { name: t('txt.ui.026'), color: (r) => bin(hz(r, 'drought').indicators?.sm_pct, PCT_BINS), tip: (r) => fmt(hz(r, 'drought').indicators?.sm_pct), legend: () => binLegend(PCT_BINS) },
    vhi: { name: 'VHI (FAO ASIS)', color: (r) => bin(hz(r, 'drought').indicators?.vhi, VHI_BINS), tip: (r) => fmt(hz(r, 'drought').indicators?.vhi), legend: () => binLegend(VHI_BINS) },
    asi: { name: 'ASI % (FAO ASIS)', color: (r) => bin(hz(r, 'drought').indicators?.asi, ASI_BINS), tip: (r) => `${fmt(hz(r, 'drought').indicators?.asi)}%`, legend: () => binLegend(ASI_BINS) },
    seas: { name: t('txt.ui.027'), color: (r) => bin(hz(r, 'drought').seasonal?.pct_normal, SEAS_BINS), tip: (r) => `${fmt(hz(r, 'drought').seasonal?.pct_normal)}${t('txt.ui.028')}`, legend: () => binLegend(SEAS_BINS) },
    hydro: { name: t('txt.ui.029'), color: (r) => (r.water?.status ? HYDRO[r.water.status.code] : 'var(--na)'), tip: (r) => r.water?.status?.label || t('txt.ui.030'), legend: () => Object.entries(HYDRO).map(([k, c]) => `<span><i style="background:${c}"></i>${HYDRO_NAME[k]}</span>`).join('') + `<span><i style="background:var(--na)"></i>${t('txt.ui.030')}</span>` },
  };

  // ================================================================ رسوم
  // محور الزمن يتبع اتجاه القراءة: الأقدم يميناً بالعربية، ويساراً في لغات LTR
  const RTL = document.documentElement.dir === 'rtl';
  const svgOpen = (W, H, extra = '') => `<svg viewBox="0 0 ${W} ${H}" width="100%" ${extra}>`;
  function lineChart(hist) {
    const W = 640, H = 210, P = { l: 34, r: 10, t: 12, b: 34 }, n = hist.length; if (!n) return '';
    const step = (W - P.l - P.r) / Math.max(n - 1, 1), x = (i) => (RTL ? W - P.r - i * step : P.l + i * step);
    const y = (v) => P.t + ((3 - v) * (H - P.t - P.b - 14)) / 6;
    let s = svgOpen(W, H);
    [-2, -1, 0, 1, 2].forEach((v) => { s += `<line x1="${P.l}" x2="${W - P.r}" y1="${y(v)}" y2="${y(v)}" stroke="${v === 0 ? '#9aa4af' : '#e6eaef'}" stroke-dasharray="${v === -1 ? '4 3' : ''}"/><text x="${P.l - 6}" y="${y(v) + 4}" font-size="10" direction="ltr" text-anchor="end" fill="#5f6b7a">${v}</text>`; });
    hist.forEach((h, i) => { const bw = (W - P.l - P.r) / n; s += `<rect x="${x(i) - bw / 2}" y="${H - P.b - 8}" width="${bw}" height="8" fill="${lvlColor(h.level)}"><title>${h.m}: ${lvlName(h.level)}</title></rect>`; if (i % 6 === 0) s += `<text x="${x(i)}" y="${H - 8}" font-size="10" text-anchor="middle" fill="#5f6b7a">${h.m}</text>`; });
    const path = (key, col) => { let d = '', pen = false; hist.forEach((h, i) => { const v = h[key]; if (v == null) { pen = false; return; } d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(Math.max(-3, Math.min(3, v))).toFixed(1)} `; pen = true; }); return `<path d="${d}" fill="none" stroke="${col}" stroke-width="2"/>`; };
    s += path('spei3', '#ef6c00') + path('spi3', '#116aab');
    s += `<text x="${W - P.r}" y="${P.t + 2}" font-size="11" direction="ltr" text-anchor="end" fill="#116aab">— SPI-3</text><text x="${W - P.r - 60}" y="${P.t + 2}" font-size="11" direction="ltr" text-anchor="end" fill="#ef6c00">— SPEI-3</text>`;
    return s + `</svg><div class="muted">${t('txt.ui.031')}</div>`;
  }

  function bars(series, key, label, opts = {}) {
    if (!series || !series.length) return `<p class="muted">${t('txt.ui.032')}</p>`;
    const W = 640, H = opts.h || 160, P = 26, vals = series.map((s) => s[key]).filter((v) => v != null);
    const thr = opts.thresholds || [];
    const mx = (Math.max(...vals, ...thr.map((t) => t.v)) * 1.1) || 1, mn = opts.zero ? 0 : Math.min(...vals) - 2;
    const bw = (W - 2 * P) / series.length, yy = (v) => H - P - ((v - mn) / (mx - mn)) * (H - 2 * P);
    let s = `<div class="muted">${label}</div>` + svgOpen(W, H, 'style="max-width:620px"');
    series.forEach((d, i) => {
      const v = d[key]; if (v == null) return;
      const xx = RTL ? W - P - (i + 1) * bw : P + i * bw;
      s += `<rect x="${xx + 2}" y="${yy(v)}" width="${Math.max(bw - 4, 1)}" height="${H - P - yy(v)}" fill="${opts.color ? opts.color(d) : '#ef6c00'}" opacity=".8"><title>${d.t || d.w}: ${v}</title></rect>`;
      if (series.length <= 20) s += `<text x="${xx + bw / 2}" y="${yy(v) - 3}" font-size="9" text-anchor="middle">${Math.round(v)}</text>`;
      if (i % Math.ceil(series.length / 8) === 0) s += `<text x="${xx + bw / 2}" y="${H - 8}" font-size="9" text-anchor="middle" fill="#5f6b7a">${String(d.t || d.w).slice(5, 10)}</text>`;
    });
    thr.forEach((t) => { if (t.v <= mx) s += `<line x1="${P}" x2="${W - P}" y1="${yy(t.v)}" y2="${yy(t.v)}" stroke="${t.c}" stroke-dasharray="5 3"/><text x="${P + 2}" y="${yy(t.v) - 3}" font-size="10" fill="${t.c}">${t.n}</text>`; });
    return s + '</svg>';
  }

  function hydrograph(w) {
    if (!w || !w.series?.length) return `<p class="muted">${t('txt.ui.033')} <code>config/governorates.json</code> (river_point).</p>`;
    const S = w.series, W = 660, H = 240, P = { l: 46, r: 10, t: 14, b: 28 }, T = w.thresholds || {};
    const vals = S.map((s) => s.q).concat([T.p95, T.p99].filter(Boolean));
    const mx = Math.max(...vals) * 1.08, n = S.length;
    const step = (W - P.l - P.r) / (n - 1), x = (i) => (RTL ? W - P.r - i * step : P.l + i * step), y = (v) => P.t + (1 - v / mx) * (H - P.t - P.b);
    let s = svgOpen(W, H);
    const fc0 = S.findIndex((d) => d.fc);
    if (fc0 >= 0) s += `<rect x="${Math.min(x(fc0), x(n - 1))}" y="${P.t}" width="${Math.abs(x(fc0) - x(n - 1))}" height="${H - P.t - P.b}" fill="#fff4e5"/><text x="${(x(fc0) + x(n - 1)) / 2}" y="${P.t + 12}" font-size="11" text-anchor="middle" fill="#7a4b00">${t('txt.ui.034')}</text>`;
    [['p95', t('txt.ui.035'), '#f9a825'], ['p99', t('txt.ui.036'), '#ef6c00'], ['rp5', t('txt.ui.037'), '#c62828']].forEach(([k, n2, c]) => { if (T[k] && T[k] < mx) s += `<line x1="${P.l}" x2="${W - P.r}" y1="${y(T[k])}" y2="${y(T[k])}" stroke="${c}" stroke-dasharray="6 3"/><text x="${P.l + 4}" y="${y(T[k]) - 3}" font-size="10" fill="${c}">${n2} (${T[k]})</text>`; });
    [0, 0.5, 1].forEach((f) => { s += `<text x="${P.l - 4}" y="${y(mx * f) + 4}" font-size="10" text-anchor="end" fill="#5f6b7a">${Math.round(mx * f)}</text>`; });
    let d = ''; S.forEach((p, i) => { d += `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.q).toFixed(1)} `; });
    s += `<path d="${d}" fill="none" stroke="#116aab" stroke-width="2"/>`;
    S.forEach((p, i) => { if (i % 15 === 0) s += `<text x="${x(i)}" y="${H - 8}" font-size="10" text-anchor="middle" fill="#5f6b7a">${p.t.slice(5)}</text>`; });
    return s + `</svg><div class="muted">${t('txt.ui.040', { v1: T.rp5 ? ` ${t('txt.ui.039', { v1: T.rp5 })} ${T.rp5_lo}–${T.rp5_hi}${T.rp5 >= mx ? t('txt.ui.038') : ''}.` : '' })}</div>`;
  }

  function rainChart(rs) {
    if (!rs) return `<p class="muted">${t('txt.ui.032')}</p>`;
    const M = rs.months, W = 640, H = 220, P = { l: 40, r: 10, t: 14, b: 28 };
    const mx = (Math.max(...M.map((m) => Math.max(m.p80 || 0, m.actual || 0))) * 1.1) || 1, n = M.length;
    const step = (W - P.l - P.r - 40) / (n - 1), x = (i) => (RTL ? W - P.r - 20 - i * step : P.l + 20 + i * step), y = (v) => P.t + (1 - v / mx) * (H - P.t - P.b);
    let s = svgOpen(W, H);
    const band = M.map((m, i) => `${x(i)},${y(m.p80)}`).join(' ') + ' ' + M.map((m, i) => `${x(i)},${y(m.p20)}`).reverse().join(' ');
    s += `<polygon points="${band}" fill="#e3f2fd"/>`;
    s += `<polyline points="${M.map((m, i) => `${x(i)},${y(m.median)}`).join(' ')}" fill="none" stroke="#64b5f6" stroke-width="2" stroke-dasharray="5 3"/>`;
    const act = M.map((m, i) => [m, i]).filter(([m]) => m.actual != null);
    if (act.length) s += `<polyline points="${act.map(([m, i]) => `${x(i)},${y(m.actual)}`).join(' ')}" fill="none" stroke="#c62828" stroke-width="3"/>` + act.map(([m, i]) => `<circle cx="${x(i)}" cy="${y(m.actual)}" r="4" fill="#c62828"><title>${m.m}: ${m.actual} ${t('txt.ui.041')}</title></circle>`).join('');
    M.forEach((m, i) => { s += `<text x="${x(i)}" y="${H - 8}" font-size="10" text-anchor="middle" fill="#5f6b7a">${m.m.slice(5)}</text>`; });
    [0, 0.5, 1].forEach((f) => { s += `<text x="${P.l - 4}" y="${y(mx * f) + 4}" font-size="10" text-anchor="end" fill="#5f6b7a">${Math.round(mx * f)}</text>`; });
    const last = act.length ? act[act.length - 1][0] : null;
    const note = last && last.median ? `<p>${t('txt.ui.042')} <span class="ltr">${last.m}</span>: <b>${last.actual}</b> ${t('txt.ui.043', { v1: last.median })}<b>${Math.round(100 * last.actual / last.median)}%</b> ${t('txt.ui.044')}</p>` : '';
    return s + `</svg><div class="legend"><span><i style="background:#c62828"></i>${t('txt.ui.045', { v1: esc(rs.season) })}</span><span><i style="background:#64b5f6"></i>${t('txt.ui.046')}</span><span><i style="background:#e3f2fd"></i>${t('txt.ui.047')}</span></div>${note}`;
  }

  // خريطة المشهد الرئيس: SVG من الحدود المحلية، بلا بلاطات ولا شبكة. الاسم والرمز مع اللون
  const MARK = { 1: '!', 2: '!!', 3: '!!!' };
  function iraqMap(key, only) {
    const B = window.AGEWS_BOUNDARIES; if (!B) return '';
    const L0 = LAYERS[key], K = 70, kx = K * Math.cos(33.2 * Math.PI / 180), X = (x) => ((x - 38.7) * kx).toFixed(1), Y = (y) => ((37.45 - y) * K).toFixed(1);
    const ring = (q) => `M${q.map(([x, y]) => `${X(x)},${Y(y)}`).join('L')}Z`;
    const shape = (g) => (g.type === 'Polygon' ? [g.coordinates] : g.coordinates).map((poly) => poly.map(ring).join('')).join('');
    const F = B.features.filter((f) => byId[f.properties.gov_id]).sort((a, b) => (a.properties.gov_id === only) - (b.properties.gov_id === only));
    const body = F.map((f) => {
      const r = byId[f.properties.gov_id], off = r.skipped || (only && r.id !== only);
      const tip = `${esc(r.name)}: ${r.skipped ? t('txt.ui.013') : L0.tip(r)}`;
      return `<a class="gv${off ? ' off' : ''}" ${r.skipped ? '' : `href="#governorate" data-open="${r.id}"`} aria-label="${tip.replace(/<[^>]*>/g, '')}"><path fill-rule="evenodd" d="${shape(f.geometry)}" style="fill:${off ? 'var(--hero-off)' : L0.color(r)}"><title>${tip.replace(/<[^>]*>/g, '')}</title></path></a>`;
    }).join('');
    // موضع الاسم: مركز مساحة المضلع الأكبر، لا نقطة التوقع
    const centre = (g) => (g.type === 'Polygon' ? [g.coordinates] : g.coordinates).map(([q]) => {
      let a = 0, cx = 0, cy = 0;
      q.forEach(([x, y], i) => { const [u, v] = q[(i + 1) % q.length], w = x * v - u * y; a += w; cx += (x + u) * w; cy += (y + v) * w; });
      return [Math.abs(a), cx / (3 * a), cy / (3 * a)];
    }).sort((p, q) => q[0] - p[0])[0];
    const names = only ? '' : F.map((f) => {
      const [, lon, lat] = centre(f.geometry), r = byId[f.properties.gov_id], lv = key === 'overall' ? r.overall : hz(r, key).level;
      return `<text x="${X(lon)}" y="${Y(lat)}">${esc(r.name)}</text>${MARK[lv] ? `<text x="${X(lon)}" y="${(+Y(lat) + 13).toFixed(1)}" class="mk">${MARK[lv]}</text>` : ''}`;   // عنصران لا tspan: محرك Safari يقطّع الاسم العربي عند tspan
    }).join('');
    return `<svg class="iraq" viewBox="0 0 ${Math.ceil((48.7 - 38.7) * kx)} ${Math.ceil((37.45 - 28.95) * K)}" role="group" aria-label="${t('today.map')}">${body}<g class="names" aria-hidden="true">${names}</g></svg>`;
  }

  function evidenceHtml(z) {
    return (z.evidence || []).map((e) => {
      const title = e.level === 'forecast' ? esc(e.label) : `${t('txt.ui.048')} ${tx(C.levels[e.level].name)}`;
      const conds = e.conditions.map((c) => {
        const st = c.met === null ? `<span class="na">${t('txt.ui.001')}</span>`
          : c.exploratory ? `<span class="na">${t('txt.ui.050', { v1: c.exploratory_met ? ` ${t('txt.ui.049')}` : '' })}</span>`
          : (c.met ? `<span class="ok">${t('txt.ui.051')}</span>` : `<span class="no">${t('txt.ui.052')}</span>`);
        return `<li>${esc(c.label)}: <b class="ltr">${fmt(c.value)}</b> <span class="muted ltr">(${esc(c.rule)})</span> ${st}${c.note ? ` <span class="muted">– ${esc(c.note)}</span>` : ''}</li>`;
      }).join('');
      return `<div class="ev"><b>${title}</b>: ${e.met ? t('txt.ui.053') : t('txt.ui.054')}<ul>${conds}</ul></div>`;
    }).join('');
  }

  // غياب البيانات لا يعني انخفاض الخطر: وسم صريح حين يُحسب المستوى الإجمالي من بعض المخاطر الآلية فقط
  function covTag(r) {
    const c = r.coverage; if (!c) return '';
    const stale = (c.stale || []).length ? `<span class="tag" title="${t('txt.ui.055')} ${esc(c.stale.map((k) => tx(C.hazards[k]?.name || k)).join(SEP))}">${t('txt.ui.056')}</span>` : '';
    if (c.status === 'complete') return stale;
    const names = c.missing.map((k) => tx(C.hazards[k]?.name || k)).join(SEP);
    return (c.status === 'none' ? `<span class="tag">${t('txt.ui.057')}</span>`
      : `<span class="tag" title="${t('txt.ui.058')} ${esc(names)}">${t('txt.ui.059')}</span>`) + stale;
  }

  // حالة مدخلات المحافظة: متى جُمعت، وآخر بيانات فعلية، وصلاحيتها
  const DS_LABEL = { archive_era5land: t('txt.ui.060'), dust_hist: t('txt.ui.062'), archive_era5: t('txt.ui.063'), river: t('txt.ui.064'), seas: t('txt.ui.065'), fc16: t('txt.ui.066'), dust: t('txt.ui.067') };
  const DS_STATUS = { fresh: [t('txt.ui.068'), 'var(--l0)'], stale: [t('txt.ui.069'), 'var(--l2)'], expired: [t('txt.ui.070'), 'var(--l3)'], missing: [t('txt.ui.071'), 'var(--na)'] };
  const DS_MODE = { live: t('txt.ui.072'), cache_fallback: t('txt.ui.073'), offline: t('txt.ui.074') };
  function dataStatusTable(r) {
    const st = r.data_status || {}; const keys = Object.keys(st); if (!keys.length) return '';
    return `<h3>${t('txt.ui.076')}</h3><table><tr><th>${t('txt.ui.077')}</th><th>${t('txt.ui.078')}</th><th>${t('txt.ui.079')}</th><th>${t('txt.ui.080')}</th><th>${t('txt.ui.081')}</th></tr>${keys.map((k) => {
      const f = st[k]; const [lbl, col] = DS_STATUS[f.status] || [f.status, 'var(--na)'];
      return `<tr><td>${esc(DS_LABEL[k] || k)}</td><td><span class="pill" style="background:${col}${ink(col)}">${esc(lbl)}</span>${(f.reasons || []).length ? `<div class="muted">${esc(f.reasons.join('؛ '))}</div>` : ''}</td><td>${esc(DS_MODE[f.mode] || f.mode || '—')}</td><td class="ltr">${esc((f.fetched_at || '—').replace('T', ' ').replace('+00:00', ' UTC'))}${f.estimated ? ` <span class="muted">${t('txt.ui.075')}</span>` : ''}</td><td class="ltr">${esc(f.last_data_time || '—')}</td></tr>`; }).join('')}</table>
      <p class="muted">${t('txt.ui.082')}</p>`;
  }

  // بوابة الموافقة: نص الحالة حين لا تشمل موافقة لجنة التفعيل المستوى القائم، وإلا ''
  const alertOf = (r, k) => (D.alerts || []).find((a) => a.gov_id === r.id && a.hazard_id === k) || {};
  const gate = (r, k, l) => {
    const a = alertOf(r, k);
    return l < 2 || !('approved_level' in a) || a.approved_level >= l ? '' : t(a.rejected ? 'gate.rejected' : 'gate.pending');
  };
  const REPORT = { suspected: t('report.suspected'), reported: t('report.reported'), confirmed: t('report.confirmed') };
  function hazardCard(r, k) {
    const z = hz(r, k); if (!Object.keys(z).length) return '';
    const acts = z.level ? protoActs(k, z.level) : [], g = gate(r, k, z.level);
    let h = `<div class="haz"><div class="haz-head"><b>${esc(C.hazards[k].name)}</b><span>${zPill(z)}${z.forecast_raised ? `<span class="tag">${t('txt.ui.083')}</span>` : ''}</span></div>`;
    if (z.no_data) return h + `<p class="muted">${t('txt.ui.085')}${(z.reasons || []).length ? ` ${t('txt.ui.084')} ` + esc(z.reasons.join('؛ ')) : ''} ${gloLink('no_data', t('glo.meaning'))}</p></div>`;
    if (z.context_only) h += `<p>${esc(z.context_reason)} ${gloLink('context', t('glo.meaning'))}</p>`;
    if (z.reason) h += `<p><b>${t('txt.ui.084')}</b> ${esc(z.reason)}</p>`;
    if (z.level && 'report_status' in z) h += `<p><b>${t('report.status')}:</b> ${esc(REPORT[z.report_status] || t('report.unspecified'))}${z.capped_by_status ? ` (${t('report.capped')})` : ''}</p>`;
    if (z.pending_approval) h += `<p style="color:var(--warn-ink)">${t('report.pending')}</p>`;
    if (z.held_back) h += `<p style="color:var(--warn-ink)">${t('txt.ui.086', { v1: lvlName(z.raw_level) })}</p>`;
    if (acts.length) h += `<div class="actions">${g ? `<p class="gate">${g}</p>` : ''}<b>${t('txt.ui.088')}${lvlName(z.level)}):</b><ul>${acts.map(actLi).join('')}</ul>${z.level >= 2 && P.activation ? `<p class="muted">${t('txt.ui.087', { v1: esc(agency(P.activation.lead)) })} ${hrs(P.activation.confirm_within_hours[z.level])}.</p>` : ''}</div>`;
    if (z.evidence?.length) h += `<details><summary>${t('txt.ui.089')}</summary>${evidenceHtml(z)}</details>`;
    return h + '</div>';
  }

  const matrix = () => {
    const head = `<tr><th>${t('txt.ui.090')}</th>${ORDER.map((k) => `<th>${esc(C.hazards[k].name)}</th>`).join('')}<th>${t('txt.ui.091')}</th></tr>`;
    const rows = active.map((r) => `<tr class="row ${r.id === gov ? 'sel' : ''}"><td class="gov" data-g="${r.id}">${esc(r.name)}</td>${ORDER.map((k) => {
      const z = hz(r, k); if (!Object.keys(z).length) return '<td class="cell lvn" style="background:var(--na)">—</td>';
      return `<td class="cell ${lvlClass(z.level, z.recovery)}" data-g="${r.id}" style="background:${lvlColor(z.level, z.recovery)}">${zName(z)}${z.forecast_raised ? `<span class="tag">${t('txt.ui.083')}</span>` : ''}</td>`;
    }).join('')}<td>${overallPill(r)}${covTag(r)}</td></tr>`).join('');
    const sk = skipped.length ? `<tr class="skipped"><td colspan="${ORDER.length + 2}">${skipped.length} ${t('txt.ui.092')} <code>python3 run.py --all</code></td></tr>` : '';
    return `<table class="matrix">${head}${rows}${sk}</table>`;
  };
  const pickGov = (id) => { gov = id; $('govsel').value = gov; render(); };
  const bindGov = () => document.querySelectorAll('[data-g]').forEach((el) => {
    el.addEventListener('click', () => pickGov(el.dataset.g));
    if (!el.classList.contains('gov')) return;          // خلايا المصفوفة تكرر الصف نفسه: اسم المحافظة وحده يكفي لوحة المفاتيح
    el.tabIndex = 0; el.setAttribute('role', 'button');
    el.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault(); pickGov(el.dataset.g);
      document.querySelector(`.gov[data-g="${el.dataset.g}"]`)?.focus();
    });
  });

  // ================================================================ الأقسام
  let layerKey = 'overall';
  const V = {};

  V.overview = () => {
    const counts = [0, 1, 2, 3].map((l) => active.filter((r) => r.overall === l && !unsure(r)).length), gaps = active.filter((r) => unsure(r) || r.overall == null).length;
    $('view').innerHTML = `<div class="grid top">
      <section class="card"><h2>${t('txt.overview.002')}</h2>
        <div class="layerbar">${Object.entries(LAYERS).map(([k, L]) => `<button data-layer="${k}" class="${k === layerKey ? 'on' : ''}">${esc(L.name)}</button>`).join('')}</div>
        <div id="map1" class="mapbox"></div><div class="legend">${LAYERS[layerKey].legend()}</div></section>
      <section class="card"><h2>${t('txt.overview.003')}</h2>
        <div class="kpis">${[0, 1, 2, 3].map((l) => `<div class="kpi ${lvlClass(l)}" style="background:${C.levels[l].color}"><b>${counts[l]}</b><span>${tx(C.levels[l].name)}</span></div>`).join('')}</div>
        ${gaps ? `<p class="muted">${t('today.incomplete')}: <b>${gaps}</b></p>` : ''}
        <h3>${t('txt.overview.004')}${activeAlerts.length})</h3>
        ${activeAlerts.length ? `<table>${activeAlerts.slice(0, 10).map((a) => `<tr><td>${pill(a.z.level)}</td><td>${esc(C.hazards[a.k].name)}</td><td class="gov" data-g="${a.r.id}" style="cursor:pointer">${esc(a.r.name)}</td></tr>`).join('')}</table>` : `<p class="muted">${t('txt.overview.001')}</p>`}
        <p class="muted"><a href="#alerts">${t('txt.overview.005')}</a></p></section></div>
      <section class="card" style="margin-top:18px"><h2>${t('txt.overview.006')}</h2>${matrix()}</section>`;
    makeMap('map1', LAYERS[layerKey].color, LAYERS[layerKey].tip);
    document.querySelectorAll('[data-layer]').forEach((b) => b.addEventListener('click', () => { layerKey = b.dataset.layer; render(); }));
    bindGov();
  };

  function waporCard() {
    const rows = active.filter((x) => hz(x, 'drought').wapor);
    if (!rows.length) return '';
    const cell = (a, unit, k = 1, d = 0) => !a ? '<td>—</td><td>—</td>' :
      `<td class="ltr">${(a.value * k).toFixed(d)} ${unit}</td><td>${a.stale ? `<span class="tag">${t('state.old_value')}</span>` : a.pct_of_mean == null ? '—' : `<b class="ltr">${a.pct_of_mean}%</b>`} <span class="muted ltr">${esc(a.month)}</span></td>`;
    return `<section class="card" style="margin-top:18px"><h2>${t('wapor.title')}</h2>
      <table><tr><th>${t('txt.ui.090')}</th><th>${t('wapor.aeti')}</th><th>${t('wapor.of_month_mean')}</th><th>${t('wapor.npp')}</th><th>${t('wapor.of_month_mean')}</th><th>${t('wapor.rsm')}</th><th>${t('wapor.of_month_mean')}</th></tr>
      ${rows.map((x) => { const w = hz(x, 'drought').wapor; return `<tr class="${x.id === gov ? 'sel' : ''}"><td class="gov" data-g="${x.id}" style="cursor:pointer">${esc(x.name)}</td>${cell(w.aeti, 'mm')}${cell(w.npp, 'gC/m²')}${cell(w.rsm, '%', 100)}</tr>`; }).join('')}</table>
      <p class="muted">${t('wapor.note')}</p></section>`;
  }
  function exposureCard() {
    const rows = active.filter((x) => hz(x, 'drought').exposure).sort((a, b) => hz(b, 'drought').exposure.pct - hz(a, 'drought').exposure.pct);
    if (!rows.length) return '';
    return `<section class="card" style="margin-top:18px"><h2>${t('exposure.title')}</h2>
      <table><tr><th>${t('exposure.gov')}</th><th>${t('exposure.share')}</th><th>${t('exposure.ci')}</th><th>${t('exposure.usual')}</th><th>${t('exposure.rank')}</th><th>${t('exposure.points')}</th></tr>
      ${rows.map((x) => { const e = hz(x, 'drought').exposure; return `<tr class="${x.id === gov ? 'sel' : ''}"><td class="gov" data-g="${x.id}" style="cursor:pointer">${esc(x.name)}</td><td><b class="ltr">${e.pct}%</b> <span class="muted ltr">${esc(e.month)}</span>${e.stale ? ` <span class="tag">${t('state.old_value')}</span>` : ''}</td><td class="ltr">${e.ci95[0]}–${e.ci95[1]}%</td><td class="ltr">${e.usual_pct == null ? '—' : e.usual_pct + '%'}</td><td class="ltr">${e.years_below_pct == null ? '—' : e.years_below_pct + '%'}</td><td class="ltr">${e.points}/${e.points_total}</td></tr>`; }).join('')}</table>
      <p class="muted">${t('exposure.note')}</p></section>`;
  }
  V.drought = () => {
    const r = byId[gov], dr = hz(r, 'drought');
    const months = ((active.find((x) => hz(x, 'drought').history) || {}).hazards?.drought?.history || []).map((h) => h.m);
    const bt = dr.backtest || {};
    $('view').innerHTML = `<div class="grid two">
      <section class="card"><h2>${t('txt.drought.008')}</h2>
        <div class="slider"><span>${t('txt.drought.009')}</span><input type="range" id="tslider" min="0" max="${Math.max(months.length - 1, 0)}" value="${Math.max(months.length - 1, 0)}"><b class="ltr" id="tlabel">${months[months.length - 1] || ''}</b></div>
        <div id="map2" class="mapbox"></div><div class="legend">${lvlLegend()}</div></section>
      <section class="card"><h2>${esc(r.name)}${t('txt.drought.010')} ${pill(dr.level, dr.recovery)}</h2>
        ${dr.history ? lineChart(dr.history) : `<p class="muted">${t('txt.ui.032')}</p>`}
        ${hazardCard(r, 'drought')}
        <h3>${t('txt.drought.011', { v1: bt.years || '—' })}</h3>
        ${bt.return_period ? `<table><tr><th>${t('txt.drought.002')}</th><th>${t('txt.drought.003')}</th><th>${t('txt.drought.004')}</th></tr>${[1, 2, 3].map((l) => `<tr><td>${pill(l)} ${t('txt.drought.001')}</td><td>${bt.freq[l]}</td><td>${bt.return_period[l] ?? '—'}</td></tr>`).join('')}</table>
        <p class="muted">${t('txt.drought.005')} <b>${bt.ref_hits}/${bt.ref_total}</b></p>
        <table><tr>${bt.reference.map((x) => `<th class="ltr">${x.season}</th>`).join('')}</tr><tr>${bt.reference.map((x) => `<td>${pill(x.level)}</td>`).join('')}</tr></table>` : ''}
      </section></div>
      <section class="card" style="margin-top:18px"><h2>${t('txt.drought.012')}</h2>
        <table><tr><th>${t('txt.ui.090')}</th><th>${t('txt.drought.002')}</th><th>SPI-1</th><th>SPI-3</th><th>SPI-6</th><th>SPEI-3</th><th>SPEI-6</th><th>${t('txt.drought.013')}</th><th>${t('txt.drought.014')}</th><th>VHI</th><th>ASI %</th><th>${t('txt.ui.027')}</th></tr>
        ${active.map((x) => { const d = hz(x, 'drought'), i = d.indicators || {}; return `<tr class="${x.id === gov ? 'sel' : ''}"><td class="gov" data-g="${x.id}" style="cursor:pointer">${esc(x.name)}</td><td>${pill(d.level, d.recovery)}</td>${['spi1', 'spi3', 'spi6', 'spei3', 'spei6'].map((k) => `<td style="background:${i[k] == null ? 'transparent' : bin(i[k], SPI_BINS) + '33'}">${fmt(i[k])}</td>`).join('')}<td>${fmt(i.sm_pct)}</td><td>${fmt(i.q30_pct)}</td><td style="background:${i.vhi == null ? 'transparent' : bin(i.vhi, VHI_BINS) + '55'}">${fmt(i.vhi)}</td><td style="background:${i.asi == null ? 'transparent' : bin(i.asi, ASI_BINS) + '55'}">${fmt(i.asi)}</td><td>${fmt(d.seasonal?.pct_normal)}</td></tr>`; }).join('')}</table>
        <p class="muted">${t('txt.drought.015', { v1: r.asis_method === 'cropland_mask_adm1' ? t('txt.drought.006') : t('txt.drought.007') })}</p></section>${exposureCard()}${waporCard()}`;
    let idx = months.length - 1;
    const m = makeMap('map2', (x) => { const h = (hz(x, 'drought').history || [])[idx]; return h ? lvlColor(h.level) : 'var(--na)'; }, (x) => { const h = (hz(x, 'drought').history || [])[idx]; return h ? `${lvlName(h.level)} · SPI-3 ${fmt(h.spi3)}` : t('txt.ui.001'); });
    $('tslider').addEventListener('input', (e) => { idx = +e.target.value; $('tlabel').textContent = months[idx]; m && m.paint(); });
    bindGov();
  };

  V.climate = () => {
    const r = byId[gov], ht = hz(r, 'heat'), s = hz(r, 'drought').seasonal || {};
    $('view').innerHTML = `<div class="grid two">
      <section class="card"><h2>${esc(r.name)}${t('txt.climate.002')}</h2>${rainChart(r.rain_season)}</section>
      <section class="card"><h2>${esc(r.name)}${t('txt.climate.003')} ${pill(ht.level)}</h2>${bars(ht.series, 'tmax', t('txt.climate.001'))}${hazardCard(r, 'heat')}</section></div>
      <section class="card" style="margin-top:18px"><h2>${t('txt.climate.004')}</h2>
        <table><tr><th>${t('txt.ui.090')}</th><th>${t('txt.climate.005')}</th>${(s.months || []).map((m) => `<th class="ltr">${m.month}</th>`).join('')}</tr>
        ${active.map((x) => { const q = hz(x, 'drought').seasonal || {}; return `<tr><td>${esc(x.name)}</td><td style="background:${q.pct_normal == null ? 'transparent' : bin(q.pct_normal, SEAS_BINS) + '55'}"><b>${fmt(q.pct_normal)}%</b></td>${(q.months || []).map((m) => `<td>${m.mean} / ${m.clim} ${t('txt.ui.041')}</td>`).join('')}</tr>`; }).join('')}</table>
        <p class="muted">${t('txt.climate.006')}</p></section>`;
  };

  V.water = () => {
    const rivers = active.filter((x) => x.water);
    const r = byId[gov].water ? byId[gov] : rivers[0];
    $('view').innerHTML = `<div class="grid two">
      <section class="card"><h2>${t('txt.water.002')}</h2>
        <table><tr><th>${t('txt.ui.090')}</th><th>${t('txt.water.003')}</th><th>${t('txt.ui.078')}</th><th>${t('txt.water.004')}</th><th>${t('txt.water.005')}</th></tr>
        ${rivers.map((x) => `<tr class="${r && x.id === r.id ? 'sel' : ''}"><td class="gov" data-g="${x.id}" style="cursor:pointer">${esc(x.name)}</td><td>${esc(x.water.river)}</td><td><span class="status-dot" style="background:${HYDRO[x.water.status?.code] || '#ccc'}"></span>${esc(x.water.status?.label || '—')}</td><td>${fmt(x.water.status?.pct)}</td><td>${zPill(hz(x, 'flood'))}</td></tr>`).join('')}</table>
        <p class="muted">${D.results.length - rivers.length} ${t('txt.water.006')}</p>
        <div id="map3" class="mapbox" style="height:300px"></div><div class="legend">${LAYERS.hydro.legend()}</div></section>
      <section class="card"><h2>${r ? esc(r.name) + ' – ' + esc(r.water.river) : ''}${t('txt.water.007')}</h2>${r ? hydrograph(r.water) + hazardCard(r, 'flood') : `<p class="muted">${t('txt.water.001')}</p>`}</section></div>`;
    makeMap('map3', LAYERS.hydro.color, LAYERS.hydro.tip);
    bindGov();
  };

  V.health = () => {
    const r = byId[gov], h = hz(r, 'health'), dis = C.hazards.health.diseases;
    const rows = []; active.forEach((x) => (hz(x, 'health').diseases || []).forEach((d) => rows.push({ x, d })));
    rows.sort((a, b) => b.d.level - a.d.level);
    $('view').innerHTML = `<div class="grid two">
      <section class="card"><h2>${t('txt.health.012')}</h2>
        ${rows.length ? `<table><tr><th>${t('txt.ui.090')}</th><th>${t('txt.health.002')}</th><th>${t('txt.health.003')}</th><th>${t('txt.health.004')}</th><th>${t('txt.health.005')}</th><th>${t('txt.drought.002')}</th></tr>${rows.map(({ x, d }) => `<tr><td class="gov" data-g="${x.id}" style="cursor:pointer">${esc(x.name)}</td><td>${esc(d.name)}</td><td class="ltr">${esc(d.week)}${d.stale ? ` <span class="muted">${t('txt.health.001')}</span>` : ''}</td><td><b>${d.cases}</b></td><td>${fmt(d.baseline_mean)}</td><td>${pill(d.level)}</td></tr>`).join('')}</table>` : `<p class="muted">${t('txt.health.006')} <code>inputs/health_weekly.csv</code>.</p>`}
        <h3>${t('txt.health.013')}</h3><table><tr><th>${t('txt.health.002')}</th><th>${t('txt.health.014')}</th><th>${t('txt.health.015')}</th></tr>${Object.values(dis).map((d) => `<tr><td>${esc(d.name)}</td><td>${d.immediate ? `${t('txt.health.007')} ${tx(C.levels[d.immediate_level].name)}` : `≥ ${d.min_cases} ${t('txt.health.008', { v1: C.hazards.health.sd_multipliers['1'] })}`}</td><td>${esc(d.link)}</td></tr>`).join('')}</table>
        <p class="muted">${t('txt.health.016')}</p></section>
      <section class="card"><h2>${esc(r.name)} ${pill(h.level)}</h2>
        ${(h.diseases || []).map((d) => bars(d.series, 'c', `${esc(d.name)} ${t('txt.health.009')}`, { zero: true, h: 140, color: (p) => (p.w === d.week && d.level ? C.levels[d.level].color : '#90a4ae'), thresholds: d.baseline_mean != null ? [{ v: d.baseline_mean, n: t('txt.health.010'), c: '#116aab' }] : [] })).join('') || `<p class="muted">${t('txt.health.011')}</p>`}
        ${hazardCard(r, 'health')}</section></div>`;
    bindGov();
  };

  V.environment = () => {
    const r = byId[gov], du = hz(r, 'dust');
    const CS = D.connectors || [];
    $('view').innerHTML = `<div class="grid two">
      <section class="card"><h2>${esc(r.name)}${t('txt.environment.012')} ${pill(du.level)}</h2>
        ${bars(du.series, 'max', t('txt.environment.001'), { zero: true, thresholds: C.hazards.dust.levels.map((b) => ({ v: b.any[0].value, n: tx(C.levels[b.level].name), c: C.levels[b.level].color })) })}
        ${hazardCard(r, 'dust')}${hazardCard(r, 'salinity')}</section>
      <section class="card"><h2>${t('txt.environment.013')}</h2>
        ${CS.length ? `<table><tr><th>${t('txt.environment.008')}</th><th>${t('txt.environment.009')}</th><th>${t('txt.ui.078')}</th><th>${t('txt.environment.010')}</th></tr>${CS.map((c) => {
          const purpose = { observations: t('txt.environment.002'), context: t('txt.environment.003'), boundaries: t('txt.environment.004'), catalog: t('txt.environment.005') }[c.purpose] || c.purpose;
          const col = c.state === 'ناجح' ? 'var(--l0)' : (c.state === 'فشل' ? 'var(--l3)' : 'var(--na)');
          const det = c.error ? esc(c.error) : (c.written != null ? `${c.records ?? 0} ${t('txt.environment.007')} ${c.written}${c.rejected_count ? `${t('txt.environment.006')} ${c.rejected_count}` : ''}` : esc(c.note));
          return `<tr><td>${esc(c.provider)}<div class="muted ltr">${esc(c.id)} · ${esc(c.type)}</div></td><td>${purpose}</td><td><span class="pill" style="background:${col}${ink(col)}">${esc(c.state)}</span></td><td class="muted">${det}</td></tr>`;
        }).join('')}</table>` : `<p class="muted">${t('txt.environment.011')}</p>`}
        <p class="muted">${t('txt.environment.014')} <code>inputs/moe_drop</code>${t('txt.environment.015')} <code>python3 connectors.py probe https://eis-iraq.gov.iq</code>.</p>
        <h3>${t('txt.environment.016')}</h3><p class="muted">${t('txt.environment.017')}</p></section></div>`;
  };

  V.sources = () => {
    const N = D.national_catalog || {};
    const datasets = N.datasets || [];
    const organizations = N.relevant_organizations || [];
    const link = (value) => {
      const raw = String(value || '');
      if (raw.startsWith('http://nogp.gov.iq/')) return raw.replace('http://', 'https://');
      if (raw.startsWith('https://nogp.gov.iq/')) return raw;
      return '';
    };
    const synced = N.last_synced_at ? N.last_synced_at.replace('T', ' ').replace('+00:00', ' UTC') : '—';
    const state = !N.success ? t('txt.sources.001') : (N.stale ? t('txt.sources.002') : t('txt.sources.003'));
    const dsRows = datasets.map((d) => {
      const resources = (d.resources || []).map((r) => {
        const href = link(r.download_url || r.resource_url);
        const title = esc(r.name || (`${t('txt.sources.004')} ` + r.id));
        const meta = esc((r.format || t('txt.sources.004')) + (r.uploaded_at ? ' · ' + r.uploaded_at.slice(0, 10) : ''));
        return '<li>' + (href ? '<a href="' + esc(href) + '" target="_blank" rel="noopener">' + title + '</a>' : title) + ' <span class="muted">(' + meta + ')</span></li>';
      }).join('');
      const page = link(d.landing_page);
      const pageLink = page ? '<a href="' + esc(page) + `" target="_blank" rel="noopener">${t('txt.sources.005')}</a>` : '—';
      const resourceBlock = resources ? `<details><summary>${t('txt.sources.006')}</summary><ul>` + resources + '</ul></details>' : `<div class="muted">${t('txt.sources.007')}</div>`;
      const errorBlock = d.resources_error ? '<div class="muted">' + esc(d.resources_error) + '</div>' : '';
      return '<tr>' +
        '<td><b>' + esc(d.name_ar) + '</b><div class="muted">' + esc(d.name_en) + '</div><div class="muted ltr">ID ' + esc(d.id) + ' · ' + esc(d.domain) + '</div></td>' +
        '<td>' + esc(d.organization_ar) + '</td>' +
        '<td class="ltr">' + esc(d.updated_at || '—') + '</td>' +
        '<td>' + esc(d.resource_count ?? 0) + '</td>' +
        `<td><span class="muted">${t('txt.sources.008')}</span></td>` +
        '<td>' + esc((d.license && d.license.name) || t('txt.sources.009')) + '</td>' +
        '<td>' + pageLink + resourceBlock + errorBlock + '</td>' +
        '</tr>';
    }).join('');
    const registry = A.source_registry || D.source_registry || {};
    const institutionalSources = registry.sources || [];
    const sourceLink = (value) => {
      const raw = String(value || '');
      return /^https:\/\/[a-z0-9.-]+(?::[0-9]+)?\//i.test(raw) ? raw : '';
    };
    const sourceRows = institutionalSources.map((source) => {
      const href = sourceLink(source.url);
      const api = sourceLink(source.api_url);
      const styles = {
        connected_catalog: 'var(--l0)',
        public_archive: '#4a6f97',
        portal_api_unverified: 'var(--l2)',
        authenticated_pending: 'var(--na)',
        inventory_verification: 'var(--na)',
        restricted_pending: 'var(--l3)'
      };
      return '<tr>' +
        '<td><b>' + esc(source.institution_ar) + '</b><div class="muted">' + esc(source.domain_ar) + '</div></td>' +
        '<td><span class="pill" style="background:' + (styles[source.status] || 'var(--na)') + ink((styles[source.status] || 'var(--na)')) + '">' + esc(source.status_ar) + '</span><div class="muted">' + esc(source.access_model_ar) + '</div></td>' +
        '<td>' + esc(source.verified_ar) + '</td>' +
        '<td>' + esc(source.next_step_ar) + '</td>' +
        '<td>' + (href ? '<a href="' + esc(href) + `" target="_blank" rel="noopener">${t('txt.sources.010')}</a>` : '—') +
          (api ? '<div><a href="' + esc(api) + `" target="_blank" rel="noopener">${t('txt.sources.011')}</a></div>` : `<div class="muted">${t('txt.sources.012')}</div>`) + '</td>' +
      '</tr>';
    }).join('');
    const AS = D.agri_sources || {};
    const avColor = { ok: 'var(--l0)', reachable: '#4a6f97', empty: 'var(--l1)', auth_required: 'var(--na)', rate_limited: 'var(--l2)',
      forbidden: 'var(--l3)', tls_error: 'var(--l3)', dns_error: 'var(--l3)', unreachable: 'var(--l3)', http_error: 'var(--l3)',
      invalid_response: 'var(--l3)', not_tested: 'var(--na)' };
    const catLabels = (AS.enums && AS.enums.catalog_status) || {};
    const avLabels = AS.availability_labels || {};
    const qLabels = AS.quality_labels || {};
    const agriRows = (AS.sources || []).map((s) => {
      const av = s.availability_status || 'not_tested';
      const findings = (s.probe_findings || []).slice(0, 2).map(esc).join('<br>');
      return '<tr>' +
        '<td><b>' + esc(s.source_name) + '</b><div class="muted">' + esc(s.provider) + '</div><div class="muted ltr">' + esc(s.source_id) + '</div></td>' +
        '<td>' + esc(catLabels[s.catalog_status] || s.catalog_status) + (s.used_in_pipeline ? `<div><span class="tag">${t('txt.sources.013')}</span></div>` : '') + '</td>' +
        '<td><span class="pill" style="background:' + (avColor[av] || 'var(--na)') + ink((avColor[av] || 'var(--na)')) + '">' + esc(avLabels[av] || av) + '</span>' +
          (s.http_status ? ' <span class="muted ltr">HTTP ' + esc(s.http_status) + '</span>' : '') + '</td>' +
        '<td>' + esc(qLabels[s.quality_status] || s.quality_status || '—') + (findings ? '<div class="muted">' + findings + '</div>' : '') + '</td>' +
        '<td class="ltr">' + esc(s.last_data_timestamp || '—') + '</td>' +
        '<td>' + esc((s.hazards_supported || []).map((h) => tx((C.hazards[h] && C.hazards[h].name) || h)).join(SEP)) + '</td>' +
        '<td class="muted">' + esc(s.limitations || '') + '</td>' +
      '</tr>';
    }).join('');
    const orgRows = organizations.map((o) => {
      const href = link(o.datasets_url);
      return '<tr><td>' + esc(o.name_ar) + '</td><td>' + esc(o.name_en) + '</td><td>' + esc(o.dataset_count ?? 0) + '</td><td>' +
        (href ? '<a href="' + esc(href) + `" target="_blank" rel="noopener">${t('txt.sources.014')}</a>` : '—') + '</td></tr>';
    }).join('');
    $('view').innerHTML =
      '<div class="grid top">' +
        `<section class="card"><h2>${t('txt.sources.015')}</h2>` +
          `<p>${t('txt.sources.016')} <b class="ltr">` + esc(synced) + '</b></p>' +
          '<div class="kpis">' +
            '<div class="kpi plain"><b>' + esc(N.dataset_total ?? '—') + `</b><span>${t('txt.sources.017')}</span></div>` +
            '<div class="kpi plain"><b>' + esc(N.organization_total ?? '—') + `</b><span>${t('txt.sources.018')}</span></div>` +
            '<div class="kpi plain"><b>' + datasets.length + `</b><span>${t('txt.sources.019')}</span></div>` +
            '<div class="kpi plain"><b>' + organizations.length + `</b><span>${t('txt.sources.020')}</span></div>` +
          '</div>' +
          '<p><span class="pill" style="background:' + (N.success && !N.stale ? 'var(--l0)' : 'var(--na)') + ink((N.success && !N.stale ? 'var(--l0)' : 'var(--na)')) + '">' + esc(state) + '</span> ' +
          `<span class="muted">${t('txt.sources.021')}</span></p>` +
          `<p><a href="https://nogp.gov.iq/ApiDocs.aspx" target="_blank" rel="noopener">${t('txt.sources.022')}</a> · <a href="https://nogp.gov.iq/" target="_blank" rel="noopener">${t('txt.sources.023')}</a></p>` +
        '</section>' +
        `<section class="card"><h2>${t('txt.sources.024')}</h2><ul>` +
          `<li>${t('txt.sources.025')}</li>` +
          `<li>${t('txt.sources.026')}</li>` +
          `<li>${t('txt.sources.027')}</li>` +
        `</ul><p class="muted">${t('txt.sources.028')}</p></section>` +
      '</div>' +
      `<section class="card" style="margin-top:18px"><h2>${t('txt.sources.029')}</h2>` +
        `<details class="tech"><summary>${t('tech.summary')}</summary><p class="muted">` + esc(AS.policy_ar || '') + '</p></details>' +
        `<p class="muted">${t('txt.sources.030')} <span class="ltr">` + esc(AS.probe_generated || t('txt.sources.031')) + '</span></p>' +
        (agriRows ? `<table><tr><th>${t('txt.sources.032')}</th><th>${t('txt.sources.033')}</th><th>${t('txt.sources.034')}</th><th>${t('txt.sources.035')}</th><th>${t('txt.ui.081')}</th><th>${t('txt.sources.036')}</th><th>${t('txt.sources.037')}</th></tr>` + agriRows + '</table>' : `<p class="muted">${t('txt.sources.038')}</p>`) +
      '</section>' +
      `<section class="card" style="margin-top:18px"><h2>${t('txt.sources.039')}</h2>` +
        '<p class="muted">' + esc(registry.policy_ar || t('txt.sources.040')) + '</p>' +
        (sourceRows ? `<table><tr><th>${t('txt.sources.041')}</th><th>${t('txt.sources.042')}</th><th>${t('txt.sources.043')}</th><th>${t('txt.sources.044')}</th><th>${t('txt.sources.045')}</th></tr>` + sourceRows + '</table>' : `<p class="muted">${t('txt.sources.046')}</p>`) +
      '</section>' +
      `<section class="card" style="margin-top:18px"><h2>${t('txt.sources.047')}</h2>` +
        `<p>${t('txt.sources.048')}</p>` +
        `<p><a href="station_registry_template.csv" download>${t('txt.sources.049')}</a> · <a href="station_observations_template.csv" download>${t('txt.sources.050')}</a></p>` +
        `<p class="muted">${t('txt.sources.051')} <code>python3 ingest.py stations station_registry.csv --stage</code><br>${t('txt.sources.052')} <code>python3 ingest.py validate station_observations.csv --stations data/staging/station_registry_accepted.csv --stage</code></p>` +
        `<p class="muted">${t('txt.sources.053')}</p>` +
      '</section>' +
      `<section class="card" style="margin-top:18px"><h2>${t('txt.sources.054')}</h2>` +
        (dsRows ? `<table><tr><th>${t('txt.sources.055')}</th><th>${t('txt.sources.056')}</th><th>${t('txt.sources.057')}</th><th>${t('txt.sources.058')}</th><th>${t('txt.sources.059')}</th><th>${t('txt.sources.060')}</th><th>${t('txt.sources.061')}</th></tr>` + dsRows + '</table>' : `<p class="muted">${t('txt.sources.062')}</p>`) +
        '<p class="muted">' + esc(N.catalog_scope_note || '') + '</p><p class="muted">' + esc(N.integration_note || '') + '</p>' +
      '</section>' +
      `<section class="card" style="margin-top:18px"><h2>${t('txt.sources.063')}</h2>` +
        (orgRows ? `<table><tr><th>${t('txt.sources.056')}</th><th>${t('txt.sources.064')}</th><th>${t('txt.sources.065')}</th><th>${t('txt.sources.066')}</th></tr>` + orgRows + '</table>' : `<p class="muted">${t('txt.sources.067')}</p>`) +
      '</section>';
  };

  function tasksCard(T = D.action_tasks || [], K = D.action_kpis || {}) {
    const open = T.filter((t) => !t.closed && (t.status === 'مفتوح' || t.status === 'جارٍ'))
      .sort((a, b) => (b.overdue - a.overdue) || a.due.localeCompare(b.due));
    const recent = T.filter((t) => !open.includes(t)).slice(-30).reverse();
    const row = (t) => `<tr${t.overdue ? ' style="background:#fdecea"' : ''}><td class="gov" data-g="${esc(t.gov_id)}" style="cursor:pointer">${esc(t.gov)}</td><td>${esc(t.hazard)} ${pill(t.level)}</td><td>${esc(t.action)}${t.finance ? ` <span class="tag">${tr('txt.ui.006')}</span>` : ''}</td><td>${esc(agency(t.lead))}</td><td class="ltr">${esc(t.due.replace('T', ' '))}</td><td>${esc(t.status)}${t.overdue ? ` <b style="color:var(--l3)">${tr('txt.ui.093')}</b>` : ''}${t.note ? `<br><span class="muted">${esc(t.note)}</span>` : ''}</td><td class="ltr muted" style="font-size:11px">${esc(t.id)}</td></tr>`;
    const head = `<tr><th>${t('txt.ui.090')}</th><th>${t('txt.ui.094')}</th><th>${t('txt.ui.095')}</th><th>${t('txt.ui.096')}</th><th>${t('txt.ui.097')}</th><th>${t('txt.ui.078')}</th><th>${t('txt.ui.098')}</th></tr>`;
    const kp = K.total ? `<p>${t('txt.ui.101')} <b>${K.open}</b> ${t('txt.ui.102')} <b>${K.overdue}</b> ${t('txt.ui.103')} <b>${K.done}</b>${K.on_time_pct != null ? ` ${t('txt.ui.099')} <b>${K.on_time_pct}%</b>` : ''}${K.median_hours_to_done != null ? ` ${t('txt.ui.100')} <b>${K.median_hours_to_done}</b> ${t('txt.ui.003')}` : ''}</p>` : '';
    const iss = (D.action_issues || []).length ? `<ul class="muted">${D.action_issues.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
    return `<section class="panel"><h2 class="ph">${t('txt.ui.107')}</h2>
      <p class="muted">${t('txt.ui.108')} ${esc(P.status || '')}</p>
      <details class="tech"><summary>${t('tech.summary')}</summary><p class="muted">${t('tech.tasks_file')} <code>inputs/action_status.csv</code> (<a href="action_status_template.csv" download>${t('txt.ui.109')}</a>${t('txt.ui.110')}</p></details>
      ${kp}${open.length ? `<h3>${t('txt.ui.104')}${open.length})</h3><table>${head}${open.map(row).join('')}</table>` : `<p class="muted">${t('txt.ui.105')}</p>`}
      ${recent.length ? `<details><summary>${t('txt.ui.106')}${recent.length})</summary><table>${head}${recent.map(row).join('')}</table></details>` : ''}${iss}</section>`;
  }

  // سجل الإنذار الكامل (agews/alerts.py): الثقة وأسبابها، الصلاحية، طبيعة البيانات، القطاعات، التوصية، المراجعة
  const CONF_COLOR = { 'عالية': 'var(--l0)', 'متوسطة': 'var(--warn-ink)', 'منخفضة': 'var(--l3)' };
  function alertRecords() {
    const A2 = D.alerts;
    if (!A2) return activeAlerts.length ? `<table><tr><th>${t('txt.drought.002')}</th><th>${t('txt.ui.094')}</th><th>${t('txt.ui.090')}</th><th>${t('txt.ui.111')}</th></tr>${activeAlerts.map((a) => `<tr class="alert-row"><td>${pill(a.z.level)}</td><td>${esc(C.hazards[a.k].name)}</td><td class="gov" data-g="${a.r.id}" style="cursor:pointer">${esc(a.r.name)}</td><td class="muted">${esc(a.z.reason)}</td></tr>`).join('')}</table>` : `<p class="muted">${t('txt.overview.001')}</p>`;
    if (!A2.length) return `<p class="muted">${t('alert.none')}</p>`;
    return A2.map((a) => `<div class="haz alert-row" style="margin-bottom:8px">
      <div class="haz-head"><b>${esc(a.hazard)} – <span class="gov" data-g="${esc(a.gov_id)}" style="cursor:pointer">${esc(a.gov)}</span></b><span>${pill(a.level)}</span></div>
      <p class="muted ltr" style="font-size:11px">${esc(a.id)}</p>
      <p><b>${t('alert.reason')}</b> ${esc(a.reason)}</p>
      <p><b>${t('alert.confidence')}</b> <span style="color:${CONF_COLOR[a.confidence] || 'inherit'};font-weight:700">${esc(a.confidence)}</span> <span class="muted">(${a.confidence_reasons.map(esc).join(SEP2)})</span></p>
      <p><b>${t('alert.data_nature')}</b> ${esc(a.data_nature)} · <b>${t('alert.since')}</b> <span class="ltr">${esc(a.since.replace('T', ' '))}</span> · <b>${t('alert.valid_until')}</b> <span class="ltr">${esc(a.valid_until.replace('T', ' '))}</span></p>
      <p><b>${t('alert.domains')}</b> ${a.domains.map(domName).join(SEP)}</p>
      <p><b>${t('alert.review')}</b> ${esc(a.review)} · <b>${t('alert.recommendation')}</b> <span class="muted">${esc(a.recommendation_status)}</span></p></div>`).join('');
  }

  // ================================================================ المؤشرات
  // كل مؤشر: منهجيته من config/indicator_registry.json، وقيمته وحالة تغطيته في كل محافظة،
  // والعتبات التي تستخدمه، وتاريخه حيث يتوفر، وتنزيل CSV. غياب القيمة يظهر بسببه، لا كصفر.
  const IR = A.indicator_registry || { indicators: {}, enums: {} };
  const ENUM = (k, v) => ((IR.enums || {})[k] || {})[v] || v || '—';
  const HIST_KEYS = ['spi3', 'spei3', 'sm_pct', 'vhi', 'asi'];
  let curInd = null;
  function indHazards(id) {
    return ORDER.filter((k) => (C.hazards[k].levels || []).some((b) => (b.any || b.all || []).some((c) => c.ind === id)) ||
      (C.hazards[k].forecast_rule && (C.hazards[k].forecast_rule.any || C.hazards[k].forecast_rule.all || []).some((c) => c.ind === id)));
  }
  function indCell(r, id) {
    // يرجع {value, state}؛ state مفتاح ثابت يُترجم عند العرض، مع سبب صريح لكل غياب
    if (r.skipped) return { value: null, state: 'skipped' };
    const hzs = indHazards(id).concat((IR.indicators[id] || {}).hazards || []);
    for (const k of hzs) {
      const z = hz(r, k);
      if (!Object.keys(z).length) continue;
      if (z.out_of_season) return { value: null, state: 'out_of_season' };
      if (z.no_data) return { value: null, state: C.hazards[k].type === 'manual' ? 'no_report' : 'missing' };
      const v = (z.indicators || {})[id];
      if (v !== undefined && v !== null) return { value: v, state: z.stale_data ? 'stale' : 'ok' };
      if (z.indicators && id in z.indicators) return { value: null, state: 'no_value' };
    }
    return { value: null, state: 'not_computed' };
  }
  const STATE_BG = { ok: '', stale: '#fff4e5', missing: '#fdecea' };
  function csvOf(id) {
    const m = IR.indicators[id] || {};
    const safe = (s) => (/^[=+\-@\t\r]/.test(s) && Number.isNaN(Number(s)) ? `'${s}` : s);  // منع حقن الصيغ في Excel
    const q = (s) => `"${safe(String(s ?? '')).replace(/"/g, '""')}"`;
    const head = [`# indicator=${id}`, `# name_ar=${m.name_ar || ''}`, `# unit=${m.unit || ''}`, `# source=${m.source || ''}`,
      `# validation_status=${m.validation_status || ''}`, `# generated=${D.generated}`].join('\n');
    const rows = D.results.map((r) => { const c = indCell(r, id); return [r.id, tx(r.name), c.value ?? '', c.state, t('state.' + c.state)].map(q).join(','); });
    return '﻿' + head + '\ngov_id,gov,value,state,state_label\n' + rows.join('\n') + '\n';
  }
  V.indicators = () => {
    const ids = Object.keys(IR.indicators || {});
    if (!ids.length) { $('view').innerHTML = `<section class="card"><p class="muted">${t('ind.registry_missing')}</p></section>`; return; }
    if (!curInd || !IR.indicators[curInd]) curInd = ids.includes('spi3') ? 'spi3' : ids[0];
    const m = IR.indicators[curInd];
    // القائمة مجمّعة حسب الخطر الأول للمؤشر حتى يسهل الوصول إلى 40 مؤشراً
    const grp = new Map(); ids.forEach((id) => { const k = (IR.indicators[id].hazards || indHazards(id))[0] || 'other'; if (!grp.has(k)) grp.set(k, []); grp.get(k).push(id); });
    const opts = [...grp.entries()].map(([k, list]) => `<optgroup label="${esc(C.hazards[k]?.name || t('ind.other'))}">${list.map((id) => `<option value="${esc(id)}" ${id === curInd ? 'selected' : ''}>${indName(id)} (${esc(id)})</option>`).join('')}</optgroup>`).join('');
    const rules = indHazards(curInd).map((k) => {
      const H = C.hazards[k];
      const ls = (H.levels || []).flatMap((b) => (b.any || b.all || []).filter((c) => c.ind === curInd).map((c) =>
        `<li>${pill(b.level)} <span class="ltr">${esc(c.op)} ${esc(c.value)}</span>${c.validation === 'exploratory' ? ` <span class="tag">${t('ind.exploratory')}</span>` : ''}${c.fallback_for ? ` <span class="muted">${t('ind.fallback')}</span>` : ''}</li>`));
      return `<p><b>${esc(H.name)}</b></p><ul>${ls.join('') || `<li class="muted">${t('ind.context_only')}</li>`}</ul>`;
    }).join('') || `<p class="muted">${t('ind.no_rules')}</p>`;
    const rows = D.results.map((r) => { const c = indCell(r, curInd);
      return `<tr class="${r.id === gov ? 'sel' : ''}" style="background:${r.id === gov ? '' : STATE_BG[c.state] || '#f7f7f7'}"><td class="gov" data-g="${r.id}" style="cursor:pointer">${esc(r.name)}</td><td><span class="sw" style="background:${indColor(curInd, c.value)}"></span><b>${nf(c.value)}</b></td><td>${esc(t('state.' + c.state))}</td></tr>`; }).join('');
    const counts = {}; D.results.forEach((r) => { const s = t('state.' + indCell(r, curInd).state); counts[s] = (counts[s] || 0) + 1; });
    const vs = valsOf(curInd), sorted = vs.slice().sort((a, b) => a.v - b.v), r0 = byId[gov], c0 = indCell(r0, curInd);
    const lo = sorted[0], hi = sorted[sorted.length - 1], md = median(vs.map((x) => x.v));
    const hist = HIST_KEYS.includes(curInd) ? (hz(r0, 'drought').history || []) : [];
    const histChart = hist.length ? (() => {
      const W = 760, H = 220, P = { l: 44, r: 34, t: 14, b: 26 }, pts = hist.map((h, i) => [i, h[curInd]]).filter(([, v]) => v != null);
      if (pts.length < 2) return '';
      const vals = pts.map(([, v]) => v).concat(indRules(curInd).map((c) => c.value)), mn = Math.min(...vals), mx = Math.max(...vals), sp = mx - mn || 1;
      const x = (i) => (RTL ? W - P.r - (i * (W - P.l - P.r)) / (hist.length - 1) : P.l + (i * (W - P.l - P.r)) / (hist.length - 1)), y = (v) => P.t + (1 - (v - mn) / sp) * (H - P.t - P.b);
      let s = svgOpen(W, H, `class="wide" role="img" aria-label="${esc(t('ind.history_title', { n: hist.length, gov: tx(r0.name) }))}"`);
      indRules(curInd).forEach((c) => { s += `<line x1="${P.l}" x2="${W - P.r}" y1="${y(c.value)}" y2="${y(c.value)}" stroke="${C.levels[c.level].color}" stroke-dasharray="5 3"/><text x="${P.l + 2}" y="${y(c.value) - 3}" font-size="10" direction="ltr" fill="${C.levels[c.level].color}">${esc(c.op)} ${c.value}</text>`; });
      [mn, (mn + mx) / 2, mx].forEach((v) => { s += `<text x="${P.l - 4}" y="${y(v) + 4}" font-size="10" text-anchor="end" direction="ltr" fill="#5f6b7a">${+v.toFixed(2)}</text>`; });
      s += `<polyline points="${pts.map(([i, v]) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')}" fill="none" stroke="#116aab" stroke-width="2"/>`;
      s += pts.map(([i, v]) => `<circle cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3" fill="${indColor(curInd, v)}" stroke="#fff"><title>${esc(hist[i].m)}: ${v}</title></circle>`).join('');
      hist.forEach((h, i) => { if (i % 6 === 0) s += `<text x="${x(i)}" y="${H - 8}" font-size="10" text-anchor="middle" fill="#5f6b7a">${esc(h.m)}</text>`; });
      return s + '</svg>';
    })() : '';
    const histTable = hist.length ? `<details><summary>${t('ind.history_table')}</summary><table><tr><th>${t('ind.col_month')}</th><th>${t('ind.col_value')}</th><th>${t('ind.col_drought_level')}</th></tr>${hist.slice().reverse().map((h) => `<tr><td class="ltr">${esc(h.m)}</td><td class="ltr">${fmt(h[curInd])}</td><td>${pill(h.level)}</td></tr>`).join('')}</table></details>` : '';
    $('view').innerHTML = `<section class="page-head"><p class="eyebrow">${t('ind.eyebrow')}</p>
        <label class="inline big">${t('ind.pick')} <select id="indsel">${opts}</select></label>
        <h2>${indName(curInd)}</h2><p class="muted ltr">${esc(LANG === 'ar' ? m.name_en || '' : m.name_ar || '')} · <code>${esc(curInd)}</code></p>
        <p>${esc(m.definition_ar || '')}</p></section>
      ${stats([
        { v: `${vs.length}<small>/${active.length}</small>`, l: t('ind.k_with'), c: 'var(--navy)' },
        lo ? { v: nf(lo.v), l: t('ind.k_min'), s: esc(lo.r.name), c: indColor(curInd, lo.v) } : null,
        md != null ? { v: nf(md), l: t('ind.k_median'), c: indColor(curInd, md) } : null,
        hi ? { v: nf(hi.v), l: t('ind.k_max'), s: esc(hi.r.name), c: indColor(curInd, hi.v) } : null,
        { v: c0.value == null ? '—' : nf(c0.value), l: esc(r0.name), s: esc(t('state.' + c0.state)), c: indColor(curInd, c0.value) },
      ])}
      <div class="grid two panels">
        <section class="panel"><h2 class="ph">${t('ind.map_title')}</h2><div id="imap" class="mapbox"></div><div class="legend">${indLegend(curInd)}</div>
          <p class="muted">${t('ind.map_note')}</p></section>
        <section class="panel"><h2 class="ph">${t('ind.rank_title')}</h2><p class="muted">${t(lowBad(curInd) ? 'ind.rank_low' : 'ind.rank_high')}</p>${rankBars(curInd, gov)}</section>
      </div>
      ${histChart ? `<section class="panel"><h2 class="ph">${esc(t('ind.history_title', { n: hist.length, gov: tx(r0.name) }))}</h2>${histChart}${histTable}</section>` : ''}
      <div class="grid two panels">
        <section class="panel"><h2 class="ph">${t('ind.card_title')}</h2>
        <table class="meta-t">
          <tr><th>${t('ind.unit')}</th><td>${esc(m.unit || '—')}</td></tr>
          <tr><th>${t('ind.data_nature')}</th><td>${esc(ENUM('data_nature', m.data_nature))}</td></tr>
          <tr><th>${t('ind.source')}</th><td>${esc(m.source || '—')}</td></tr>
          <tr><th>${t('ind.method')}</th><td>${esc(m.method_ar || '—')}</td></tr>
          <tr><th>${t('ind.resolution')}</th><td>${esc(m.spatial_resolution || '—')} · ${esc(m.temporal_resolution || '—')}</td></tr>
          <tr><th>${t('ind.latency')}</th><td>${esc(m.latency || '—')}</td></tr>
          <tr><th>${t('ind.validity')}</th><td>${esc(m.validity_limits_ar || '—')}</td></tr>
          <tr><th>${t('ind.threshold_method')}</th><td>${esc(m.threshold_method_ar || '—')}</td></tr>
          <tr><th>${t('ind.validation')}</th><td>${esc(ENUM('validation_status', m.validation_status))}</td></tr>
          <tr><th>${t('ind.suitability')}</th><td>${esc(ENUM('alert_suitability', m.alert_suitability))}</td></tr>
          <tr><th>${t('ind.domains')}</th><td>${(m.agricultural_domain || []).map(domName).join(SEP)}</td></tr>
          <tr><th>${t('ind.code')}</th><td class="ltr"><code>${esc(m.code_ref || '')}</code></td></tr>
        </table>
        <h3>${t('ind.rules_title')}</h3>${rules}</section>
        <section class="panel"><h2 class="ph">${t('ind.values_title')}</h2>
          <p class="muted">${Object.entries(counts).map(([s, n]) => `${esc(s)}: <b>${n}</b>`).join(' · ')}</p>
          <p><button class="btn-o" id="inddl">${t('ind.download')}</button> <span class="muted">${t('ind.download_note')}</span></p>
          <table><tr><th>${t('ind.col_gov')}</th><th>${t('ind.col_value')}</th><th>${t('ind.col_state')}</th></tr>${rows}</table></section>
      </div>`;
    layerMap('imap', curInd);
    $('indsel').addEventListener('change', (e) => { curInd = e.target.value; render(); $('indsel').focus(); });
    $('inddl').addEventListener('click', () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csvOf(curInd)], { type: 'text/csv;charset=utf-8' }));
      a.download = `iq-agews_${curInd}_${D.generated.slice(0, 10)}.csv`;
      document.body.appendChild(a); a.click(); a.remove();
    });
    bindGov();
  };

  V.alerts = () => {
    const log = D.alerts_log || [];
    $('view').innerHTML = `<div class="grid two">
      <section class="card"><h2>${t('txt.overview.004')}${activeAlerts.length})</h2>
        ${alertRecords()}
        <h3>${t('txt.alerts.005')}</h3><p>${D.cap_files.length ? D.cap_files.map((f) => `<a class="ltr" href="cap/${encodeURIComponent(f)}">${esc(f)}</a>`).join('<br>') : `<span class="muted">${t('txt.alerts.001')}</span>`}</p>
        <p class="muted">${t('txt.alerts.006')}</p></section>
      <section class="card"><h2>${t('txt.alerts.007')}</h2>
        ${log.length ? `<table><tr><th>${t('txt.alerts.002')}</th><th>${t('txt.ui.090')}</th><th>${t('txt.ui.094')}</th><th>${t('txt.alerts.003')}</th></tr>${log.slice(0, 60).map((e) => `<tr><td class="ltr">${esc(e.time.replace('T', ' '))}</td><td>${esc(e.gov)}</td><td>${esc(e.hazard)}</td><td>${esc(e.change)}: ${pill(e.from || 0)} ${TO} ${pill(e.to || 0)}</td></tr>`).join('')}</table>` : `<p class="muted">${t('txt.alerts.004')}</p>`}</section></div>`;
    bindGov();
  };

  V.performance = () => {
    const PF = D.performance;
    if (!PF) { $('view').innerHTML = `<section class="card"><p class="muted">${t('txt.performance.001')}</p></section>`; return; }
    const rp = (v) => (v == null ? `<span class="muted">${t('txt.performance.002')}</span>` : `${v}`);
    const tgt = (hz, k) => { const t = (C.hazards[hz].calibration || {}).targets_return_period_years; return t ? `<span class="muted ltr">(${t[k][0]}–${t[k][1]})</span>` : ''; };
    const inT = (hz, k, v) => { const t = (C.hazards[hz].calibration || {}).targets_return_period_years; if (!t) return ''; const ok = v != null && v >= t[k][0] && v <= t[k][1]; return ok ? '' : ' style="background:#fff4e5"'; };
    const hindTable = (hz) => {
      const H = PF.hindcast[hz]; if (!H || !H.rows.length) return `<p class="muted">${t('txt.performance.003')}</p>`;
      const head = `<tr><th>${t('txt.ui.090')}</th>${['1', '2', '3'].map((k) => `<th>${t('txt.performance.004')} ${lvlName(+k)} ${tgt(hz, k)}</th>`).join('')}<th>${t('txt.performance.005')}</th></tr>`;
      return `<table>${head}${H.rows.map((r) => `<tr><td>${esc(r.gov)}</td>${['1', '2', '3'].map((k) => `<td${inT(hz, k, r.return_period[k])}>${rp(r.return_period[k])}</td>`).join('')}<td class="ltr">${['1', '2', '3'].map((k) => r.days_per_year[k]).join(' / ')}</td></tr>`).join('')}</table>
        <p class="muted">${t('txt.performance.007', { v1: ['1', '2', '3'].map((k) => H.avg_return_period[k]).join(' / ') })}${C.hazards[hz].calibration ? ` ${t('txt.performance.006', { v1: esc(C.hazards[hz].calibration.date) })} ${esc(C.hazards[hz].calibration.inside_targets)}).` : ''}</p>`;
    };
    const dr = PF.drought;
    const S = PF.seasonal;
    const feeds = PF.feeds.rows;
    const lagCls = (d) => (d == null ? '' : d > 45 ? ' style="background:#fdecea"' : d > 10 ? ' style="background:#fff4e5"' : '');
    const pct = (v) => (v == null ? '—' : `${Math.round(100 * v)}%`);
    const FS = PF.forecast_skill;
    const issuedTable = () => {
      const L = PF.issued; if (!L) return '';
      const cell = (v) => (v == null ? '—' : `${Math.round(100 * v)}%`);
      return `<h3>${t('issued.title')}</h3><table><tr><th>${t('txt.ui.094')}</th><th>${t('issued.days')}</th><th>${t('issued.verified')}</th><th>${t('issued.pending')}</th><th>${t('issued.reference')}</th><th>${t('issued.events')}</th><th>${t('perf.pod')}</th><th>${t('perf.far')}</th></tr>
        ${ORDER.filter((k) => L.hazards[k]).map((k) => { const x = L.hazards[k], c = x.levels[1]; return `<tr><td>${esc(C.hazards[k].name)}</td><td>${x.days}</td><td>${x.verified}</td><td>${x.pending}</td><td class="ltr">${esc(x.reference)}</td><td>${c.hits + c.misses}</td><td>${cell(c.pod)}</td><td>${cell(c.far)}</td></tr>`; }).join('')}</table>
        <p class="muted">${t('issued.note', { n: L.min_events })}</p>`;
    };
    const contTable = (head, rows) => `<table><tr><th>${head}</th><th>${t('perf.hits')}</th><th>${t('perf.misses')}</th><th>${t('perf.false_alarms')}</th><th>${t('perf.pod')}</th><th>${t('perf.far')}</th><th>CSI</th></tr>${rows.map(([n, c]) => `<tr><td>${n}</td><td>${c.hits ?? c.tp}</td><td>${c.misses ?? c.fn}</td><td>${c.false_alarms ?? c.fp}</td><td class="ltr">${pct(c.pod)}</td><td class="ltr">${pct(c.far)}</td><td class="ltr">${fmt(c.csi)}</td></tr>`).join('')}</table>`;
    const skill = !FS ? `<p class="muted">${t('txt.performance.008')} <code>python3 verify_forecasts.py</code>.</p>` : `
        <table><tr><th>${t('perf.lead_days')}</th><th>${t('perf.tmax_bias')}</th><th>${t('perf.mae')}</th><th>${t('perf.tmin_bias')}</th><th>${t('perf.mae')}</th></tr>${Object.entries(FS.pooled.leads).map(([k, L]) => `<tr><td>${k}</td><td class="ltr">${fmt(L.tmax.bias)}</td><td class="ltr">${fmt(L.tmax.mae)}</td><td class="ltr">${fmt(L.tmin.bias)}</td><td class="ltr">${fmt(L.tmin.mae)}</td></tr>`).join('')}</table>
        <h3>${t('perf.heat_rule_title')}</h3>${contTable(t('perf.level_or_above'), ['1', '2', '3'].map((k) => [lvlName(+k), FS.pooled.heat_level[k]]))}
        ${FS.bias_trial ? `<h3>${t('txt.performance.009')} ${esc(FS.bias_trial.split)})</h3>${contTable(t('perf.forecast'), [[t('perf.raw'), FS.bias_trial.raw.winter_cold['1']], [t('perf.corrected_used'), FS.bias_trial.operational.winter_cold['1']]])}<p class="muted">${t('perf.winter_note')}</p>` : ''}
        <h3>${t('perf.frost_day_title')}</h3>${contTable(t('perf.lead_days'), ['1', '3', '5', '7'].map((k) => [k, FS.pooled.leads[k].frost]))}
        <p class="muted">${FS.governorates_n} ${t('txt.performance.010')}</p>`;
    const HZ = PF.horizon, IM = PF.impact;
    const ci = (c, k) => (c[k] == null ? '—' : `${pct(c[k])}${c[`${k}_ci`] ? ` (${pct(c[`${k}_ci`][0])}–${pct(c[`${k}_ci`][1])})` : ''}`);
    const horizonCard = !HZ ? '' : (() => {
      const R = HZ.references, refs = ['gsod', 'airports', 'era5land'].filter((k) => R[k]);
      const days = Object.keys(R.gsod.leads);
      return `<section class="card" style="margin-bottom:18px"><h2>${t('hz.title')}</h2>
        <p><b>${t('hz.summary', { day: R.gsod.skill_to_day, st: pct(R.gsod.heat['8-14']['1'].far), far: pct(R.era5land.heat['8-14']['1'].far) })}</b></p>
        <div style="overflow-x:auto"><table><tr><th>${t('perf.lead_days')}</th>${refs.map((k) => `<th>${t(`hz.${k}`)}<br><span class="muted">${t('hz.error_vs_clim')}</span></th>`).join('')}<th>${t('hz.hot_day')}</th></tr>
        ${days.map((k) => `<tr><td>${k}</td>${refs.map((f) => { const e = R[f].leads[k].tmax; return `<td class="ltr">${e ? `${fmt(e.mae)} / ${fmt(e.clim_mae)}` : '—'}</td>`; }).join('')}<td class="ltr">${ci(R.gsod.leads[k].tmax_p95, 'pod')} · ${ci(R.gsod.leads[k].tmax_p95, 'far')}</td></tr>`).join('')}</table></div>
        <h3>${t('hz.levels_title')}</h3>
        <div style="overflow-x:auto"><table><tr><th>${t('hz.reference')}</th><th>${t('hz.window')}</th><th>${t('perf.level_or_above')}</th><th>${t('hz.events')}</th><th>${t('perf.pod')}</th><th>${t('perf.far')}</th></tr>
        ${refs.map((f) => ['1-7', '8-14'].map((w) => ['1', '2'].map((l) => { const c = R[f].heat[w][l]; return `<tr><td>${t(`hz.${f}`)}</td><td class="ltr">${w}</td><td>${lvlName(+l)}</td><td>${c.hits + c.misses}</td><td class="ltr">${ci(c, 'pod')}</td><td class="ltr">${ci(c, 'far')}</td></tr>`; }).join('')).join('')).join('')}</table></div>
        <p class="muted">${t('hz.note', { issues: HZ.issues, first: esc(HZ.first_issue), last: esc(HZ.last_issue) })}</p>
        <p class="muted">${t('hz.no_target')}</p></section>`;
    })();
    const impactCard = !IM ? '' : `<section class="card" style="margin-bottom:18px"><h2>${t('im.title')}</h2>
        <p><b>${t('im.summary')}</b></p>
        <table><tr><th>${t('im.crop')}</th><th>${t('im.measure')}</th><th>${t('im.rho')}</th><th>${t('im.dry_years')}</th><th>${t('im.other_years')}</th></tr>
        ${['wheat', 'barley'].map((c) => [['im.yield', IM.national[c].all], ['im.production', IM.national[c].production_exploratory.all]].map(([m, x]) => `<tr><td>${t(`im.${c}`)}</td><td>${t(m)}</td><td class="ltr">${fmt(x.rho)} (${fmt(x.ci[0])} – ${fmt(x.ci[1])})</td><td class="ltr">${fmt(x.widespread_drought.mean_anomaly_pct)}%</td><td class="ltr">${fmt(x.other.mean_anomaly_pct)}%</td></tr>`).join('')).join('')}</table>
        <p class="muted">${t('im.note', { n: IM.national.wheat.all.n })}</p></section>`;
    const CE = PF.candidates, SP = PF.specific_thresholds, TR = PF.threshold_register;
    const candidateCard = !CE ? '' : `<section class="card" style="margin-bottom:18px"><h2>${t('cd.title')}</h2>
        <p><b>${t('cd.summary')}</b></p>
        <div style="overflow-x:auto"><table><tr><th>${t('cd.rule')}</th><th>${t('cd.ref')}</th><th>${t('cd.st')}</th><th>${t('cd.diff')}</th></tr>
        ${Object.entries(CE.drought).map(([k, r]) => { const two = (m) => `${pct(m.pod)} · ${pct(m.far)}`, d = (x) => (x ? `${x.diff} (${x.ci[0]} – ${x.ci[1]})` : '—');
          return `<tr><td>${t(`cd.${k}`)}</td><td class="ltr">${two(r.from_split)}</td><td class="ltr">${two(r.stations_from_split)}</td><td class="ltr">${d(r.vs_current_from_split)} / ${d(r.vs_current_stations)}</td></tr>`; }).join('')}</table></div>
        <p class="muted">${t('cd.note', { n: CE.irrigated_path_vs_npp.added_seasons })}</p>
        ${SP ? `<h3>${t('cd.salinity')}</h3><div style="overflow-x:auto"><table><tr><th>${t('cd.crop')}</th>${['100', '90', '75', '50'].map((y) => `<th>${t('cd.yield', { n: y })}</th>`).join('')}</tr>
        ${SP.salinity_by_crop.rows.map((r) => `<tr><td>${t(`cd.crop.${r.crop}`)}</td>${['100', '90', '75', '50'].map((y) => `<td class="ltr">${r.ecw_dsm_by_yield_pct[y]}</td>`).join('')}</tr>`).join('')}</table></div><p class="muted">${t('cd.salinity_note')}</p>` : ''}
        ${TR ? `<p>${t('cd.register', TR)}</p>` : ''}</section>`;
    $('view').innerHTML = `<section class="card" style="margin-bottom:18px"><h2>${t('perf.read_title')}</h2>
        <p>${t('txt.performance.022')} <b>${t('txt.performance.023')}</b> ${t('txt.performance.024')} <b>${t('txt.performance.025')}</b> ${t('txt.performance.026')} <b>${t('txt.performance.027')}</b>${t('txt.performance.028')} <b>${t('txt.performance.029')}</b></p></section>
      <section class="card" style="margin-bottom:18px"><h2>${t('perf.s1')}</h2>${skill}${issuedTable()}</section>
      ${horizonCard}${impactCard}${candidateCard}
      <div class="grid two">
      <section class="card"><h2>${t('perf.s2')}</h2>
        <p>${t('txt.performance.030')} <b>${dr.pod_pct ?? '—'}%</b> (${dr.hits}/${dr.total} ${t('txt.performance.031')} <b>${t('txt.performance.032')}</b>${t('txt.performance.033')}</p>
        ${dr.contingency && dr.contingency.all ? contTable(t('perf.period'), [[t('perf.all_record'), dr.contingency.all], [t('perf.to_2010'), dr.contingency.to_2010], [t('perf.from_2010'), dr.contingency.from_2010]]) : ''}
        ${PF.drought_independent ? `<h3>${t('txt.performance.011')}${PF.drought_independent.window.join('–')})</h3>${contTable(t('perf.unit'), [[t('perf.gov_season'), PF.drought_independent.by_gov], [t('perf.national_half'), PF.drought_independent.national]])}
          <p class="muted ltr">${esc(PF.drought_independent.citation)}</p><p class="muted">${t('txt.performance.012')}</p>` : ''}
        <table><tr><th>${t('txt.ui.090')}</th><th>${t('txt.performance.034')}</th><th>${t('txt.performance.035')}</th><th>${t('txt.performance.036')}</th></tr>${dr.rows.map((r) => `<tr><td>${esc(r.gov)}</td><td class="ltr">${['1', '2', '3'].map((k) => r.return_period[k] ?? '—').join(' / ')}</td><td>${r.ref_hits}/${r.ref_total}</td><td>${r.other_warning_rate == null ? '—' : Math.round(100 * r.other_warning_rate) + '%'}</td></tr>`).join('')}</table>
        <p class="muted">${t('txt.performance.037')}</p>
        <h2>${t('txt.performance.038')}</h2>
        ${(() => { const rows = D.results.filter((r) => hz(r, 'drought').chirps).map((r) => { const c = hz(r, 'drought').chirps, g = c.agreement || {};
            return `<tr><td>${esc(r.name)}</td><td class="ltr">${fmt(g.r)}</td><td class="ltr">${g.drought_agreement == null ? '—' : Math.round(100 * g.drought_agreement) + '%'}</td><td class="ltr">${esc(c.month)}: ${fmt(c.spi3)} / ${fmt(c.spi3_era5)}</td></tr>`; }).join('');
          return rows ? `<table><tr><th>${t('txt.ui.090')}</th><th>${t('txt.performance.013')}</th><th>${t('txt.performance.014')}</th><th>${t('txt.performance.015')}</th></tr>${rows}</table>
            <p class="muted">${t('txt.performance.016')}</p>` : `<p class="muted">${t('txt.performance.017')}</p>`; })()}
        <h2>${t('txt.performance.039')}</h2>
        ${S.n ? `<p>${t('txt.performance.018')} <b>${S.hit_rate}%</b> ${t('txt.performance.019', { v1: S.n })} ${S.chance_pct}%).</p>` : `<p class="muted">${t('txt.performance.020')}</p>`}
        <p class="muted">${t('txt.performance.040', { v1: S.pending })}</p></section>
      <section class="card"><h2>${t('perf.s3')}</h2><h2>${t('txt.performance.041')}</h2>${hindTable('heat')}
        <h2>${t('txt.performance.042')}</h2>${hindTable('frost')}
        <p class="muted">${t('txt.performance.043')}</p>
        <h2>${t('txt.performance.044')}</h2>${hindTable('livestock_heat')}
        <h2>${t('txt.performance.045')}</h2>${hindTable('dust')}
        <p class="muted">${t('txt.performance.046')}</p>
        <h2>${t('txt.performance.047')}</h2>${hindTable('flood')}
        <p class="muted">${t('txt.performance.048')}</p></section></div>
      <section class="card" style="margin-top:18px"><h2>${t('perf.s4')}</h2>
        <p>${t('txt.performance.049')} ${Object.entries(PF.feeds.worst_lag_days).map(([s, d]) => `${esc(s)} <b>${d}</b> ${t('txt.performance.021')}`).join(' · ') || '—'}</p>
        <details><summary>${t('txt.performance.050')}${feeds.length})</summary><table><tr><th>${t('txt.ui.090')}</th><th>${t('txt.sources.032')}</th><th>${t('txt.performance.051')}</th><th>${t('txt.performance.052')}</th><th>${t('txt.ui.078')}</th></tr>${feeds.map((f) => `<tr><td>${esc(f.gov)}</td><td>${esc(f.source)}</td><td class="ltr">${esc(f.last || '—')}</td><td${lagCls(f.lag_days)}>${f.lag_days ?? '—'}</td><td>${esc(f.state || '')}</td></tr>`).join('')}</table></details></section>`;
  };

  V.reports = () => {
    const r = byId[gov];
    const q = D.quality_issues || [];
    $('view').innerHTML = `<div class="grid two">
      <section class="card"><h2>${t('txt.reports.012')} ${esc(r.name)} – ${esc(A.zones[r.zone])} ${overallPill(r)}${covTag(r)}</h2>
        ${ORDER.map((k) => hazardCard(r, k)).join('')}
        ${dataStatusTable(r)}
        ${Object.keys(r.manual || {}).length ? `<h3>${t('txt.reports.001')}</h3><table><tr><th>${t('txt.reports.002')}</th><th>${t('txt.reports.003')}</th><th>${t('txt.reports.004')}</th><th>${t('txt.sources.032')}</th><th>${t('txt.reports.005')}</th></tr>${Object.entries(r.manual).map(([k, v]) => `<tr><td>${esc(C.indicators[k].label)}</td><td>${fmt(v.value)}</td><td class="ltr">${esc(v.date)}</td><td>${esc(v.source)}</td><td>${esc(v.reporter)}</td></tr>`).join('')}</table>` : ''}
        <p><a href="bulletin.html">${t('txt.reports.013')}</a> · <a href="observations_template.csv" download>${t('txt.reports.014')}</a></p></section>
      <section class="card"><h2>${t('txt.reports.015')}</h2>
        <p class="muted">${t('txt.reports.016')} <code>config/hazards.json</code>${t('txt.reports.017')}</p>
        ${ORDER.map((k) => { const H = C.hazards[k]; if (!H.levels) return `<details><summary>${esc(H.name)}</summary><p class="muted">${esc(H._note || '')}</p></details>`;
          const lines = H.levels.map((b) => `<li>${pill(b.level)} ${b.any ? t('txt.reports.006') : t('txt.reports.007')}: ${(b.any || b.all).map((c) => `${esc(C.indicators[c.ind].label)} <span class="ltr">${c.op} ${c.value}</span>${c.validation === 'exploratory' ? ` <span class="tag">${t('txt.reports.008')}</span>` : ''}`).join(SEP)}</li>`).join('');
          return `<details><summary>${esc(H.name)}</summary><ul>${lines}</ul>${H.persistence_months ? `<p class="muted">${t('txt.reports.009')} ${['1', '2', '3'].map((x) => H.persistence_months[x]).join('/')}</p>` : ''}</details>`; }).join('')}
        <h3>${t('txt.reports.018')}</h3><p class="muted">${t('txt.reports.016')} <code>config/protocols.json</code>. ${esc(P.status || '')}</p>
        ${ORDER.filter((k) => P.hazards[k]).map((k) => `<details><summary>${esc(C.hazards[k].name)}</summary>${['1', '2', '3'].map((l) => `<p>${pill(+l)}</p><ul>${protoActs(k, l).map(actLi).join('')}</ul>`).join('')}${(P.hazards[k].stand_down || []).length ? `<p><b>${t('txt.reports.010')}</b></p><ul>${P.hazards[k].stand_down.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}</details>`).join('')}
        <h3>${t('txt.reports.019')}</h3>${q.length ? `<ul>${q.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : `<p class="muted">${t('txt.reports.011')}</p>`}
        <h3>${t('txt.reports.020')}</h3><ul class="muted">
          <li><a href="https://www.fao.org/giews/earthobservation/country/index.jsp?code=IRQ&lang=en" target="_blank" rel="noopener">${t('txt.reports.021')}</a> ${t('txt.reports.022')}</li>
          <li><a href="https://www.fao.org/hih-geospatial-platform/news/detail/fao-launches-the-risk-monitor--a-new-early-warning-system-to-tackle-food-security-risks/en" target="_blank" rel="noopener">FAO Risk Monitor</a> ${t('txt.reports.023')}</li>
          <li><a href="https://iraq.un.org/en/node/281301" target="_blank" rel="noopener">${t('txt.reports.024')}</a> ${t('txt.reports.025')}</li>
          <li><a href="https://www.who.int/emergencies/surveillance/early-warning-alert-and-response-system-ewars/" target="_blank" rel="noopener">WHO EWARS</a> ${t('txt.reports.026')}</li></ul>
        <h3>${t('txt.reports.027')}</h3><ul class="muted"><li>${t('txt.reports.028')}</li><li>${t('txt.reports.029')}</li><li>${t('txt.reports.030')}</li><li>${t('txt.reports.031')}</li></ul></section></div>`;
  };


  // ================================================================ السبب بلغة غير المختص
  // جملة من الشروط المتحققة فعلاً. الأرقام والمؤشرات كاملة تحت "الأدلة الكاملة". "إجهاد" لا "ضرر": المؤشرات لا تقيس الضرر
  function plainReason(r, k) {
    const z = hz(r, k), i = z.indicators || {}, l = z.level;
    const met = new Set((z.evidence || []).filter((e) => e.level !== 'forecast' && e.level <= l).flatMap((e) => e.conditions.filter((c) => c.met).map((c) => c.ind)));
    const any = (...xs) => xs.some((x) => met.has(x)), one = (v) => (v == null ? '—' : `<span class="ltr">${Number(v).toFixed(1).replace(/\.0$/, '')}</span>`);
    if (k === 'drought') {
      if (z.forecast_raised) return t('why.seasonal', { p: Math.round(i.seas3_pct_normal) });
      const parts = [any('spi1', 'spi3') && t('why.rain'), any('sm_pct') && t('why.soil'), any('q30_pct') && t('why.river_low'), any('reservoir_pct') && t('why.reservoir'), any('vhi', 'asi', 'spei6') && t('why.veg')].filter(Boolean);
      if (!parts.length) return esc(z.reason);
      let n = 0; for (const h of (z.history || []).slice().reverse()) { if (h.level >= 1) n += 1; else break; }
      return parts.join(SEP) + (n >= 3 ? SEP + t('why.months', { n }) : '') + '.';
    }
    if (k === 'heat') return t('why.heat', { t: one(i.tmax_fc_max), n: i.heat_run_p90 });
    if (k === 'frost') return any('tmin_fc_min_spring') ? t('why.frost_spring', { t: one(i.tmin_fc_min_spring) }) : t('why.frost_winter', { t: one(i.tmin_fc_min) });
    if (k === 'livestock_heat') return t('why.livestock');
    if (k === 'fire') return t('why.fire', { n: i.fire_count_72h ?? '—', f: one(i.fire_frp_72h) });
    if (k === 'dust') return t(l >= 2 ? 'why.dust2' : 'why.dust1');
    if (k === 'flood') return t(l >= 3 ? 'why.flood3' : l === 2 ? 'why.flood2' : 'why.flood1', { r: esc(r.water?.river || '') });
    const m = (r.manual || {})[{ salinity: 'ec_dsm', pests: 'pest_level', animal_disease: 'animal_disease_level' }[k]] || {};
    const place = m.district ? t('why.place', { d: esc(LANG !== 'ar' && m.district_en ? m.district_en : m.district) }) : '';     // district_en من جدول OCHA (config/districts.json)
    if (k === 'salinity') return t('why.salinity', { v: one(m.value ?? i.ec_dsm), place });
    const ST = { confirmed: t('why.st_confirmed'), reported: t('why.st_reported'), suspected: t('why.st_suspected') };
    return t('why.report', { subject: m.subject ? esc(m.subject) : t('why.unnamed', { v: m.value ?? l }), place, status: ST[m.report_status] || t('why.st_none') });
  }

  // أول إجراء مستحق من المهام المفتوحة، وإلا من البروتوكول
  function nextAction(r, k, l) {
    const g = gate(r, k, l);
    if (g) {
      const c = (D.action_tasks || []).find((x) => !x.closed && x.gov_id === r.id && x.hazard_id === k && x.level === l && x.kind === 'confirm');
      return { text: g, lead: P.activation?.lead, due: c?.due, overdue: c?.overdue, more: 0 };
    }
    const open = (D.action_tasks || []).filter((x) => !x.closed && x.gov_id === r.id && x.hazard_id === k && x.level === l && x.kind === 'action' && (x.status === 'مفتوح' || x.status === 'جارٍ')).sort((a, b) => a.due.localeCompare(b.due));
    if (open.length) return { text: open[0].action, lead: open[0].lead, due: open[0].due, overdue: open[0].overdue, more: open.length - 1 };
    const p = protoActs(k, l); return p.length ? { text: p[0].do, lead: p[0].lead, hours: p[0].within_hours, more: p.length - 1 } : null;
  }
  const badge = (l) => `<span class="badge ${lvlClass(l)}">${lvlName(l)} · ${t('lvl.of', { n: l })}</span>`;

  function alertCard({ r, k, z }, inGov) {
    const a = nextAction(r, k, z.level), rec = alertOf(r, k);
    return `<article class="alert-card ${lvlClass(z.level)}">${badge(z.level)}<h3>${inGov ? esc(C.hazards[k].name) : `<a href="#governorate" data-open="${r.id}">${esc(r.name)}: ${esc(C.hazards[k].name)}</a>`}</h3>
      <p class="why">${plainReason(r, k)}</p>
      ${a ? `<div class="next${a.overdue ? ' late' : ''}"><b>${esc(a.text)}</b><span>${esc(agency(a.lead))}${a.due ? ` · ${a.overdue ? t('today.overdue') : t('today.due')} <span class="ltr">${esc(a.due.replace('T', ' '))}</span>` : a.hours ? `${t('txt.ui.005')} ${hrs(a.hours)}` : ''}</span>${a.more ? `<span class="muted">${t('today.more', { n: a.more })}</span>` : ''}</div>` : ''}
      ${confNote(k)}<div class="alert-foot"><span class="muted">${rec.confidence ? `${t('today.confidence', { c: esc(rec.confidence) })} · ${esc(rec.review)}` : ''}</span></div></article>`;
  }
  const bindOpen = (then) => document.querySelectorAll('[data-open]').forEach((el) => el.addEventListener('click', () => { gov = el.dataset.open; $('govsel').value = gov; if (then) then(); }));

  // ================================================================ اليوم
  const SECTORS = { crops: t('txt.bulletin.010'), livestock: t('txt.bulletin.011'), irrigation_water: t('txt.bulletin.012'), soil_land: t('txt.bulletin.013'), rangeland: t('txt.bulletin.014') };
  let sector = 'all', todayLayer = 'overall';
  // فيلم الواجهة: يبدأ تلقائياً بلا صوت (سياسة المتصفحات)، والموسيقى مدمجة في الملف نفسه وتُسمع بزر الصوت.
  // لا تشغيل تلقائي مع "توفير البيانات" أو الاتصال 2G أو "تقليل الحركة". ‎?v=‎ بصمة الملف من البناء حتى لا تُعرض نسخة مخزنة قديمة.
  const MEDIA_V = A.media_v || '';
  const NET = navigator.connection || {};
  const heroAuto = !NET.saveData && !/2g$/.test(NET.effectiveType || '') && !matchMedia('(prefers-reduced-motion: reduce)').matches;
  let heroMuted = true;
  const SPEAKER = (on) => `<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="M3 9v6h4l5 4V5L7 9H3z"/>${on
    ? '<path d="M16.5 12a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z"/>'
    : '<path d="M16 9.4 17.4 8l2.1 2.1L21.6 8 23 9.4 20.9 11.5 23 13.6 21.6 15l-2.1-2.1-2.1 2.1L16 13.6l2.1-2.1z"/>'}</svg>`;
  function bindHero() {
    const vid = $('agews-hero-video'), btn = $('hero-sound');
    if (!vid || !btn) return;
    const sync = () => {
      btn.setAttribute('aria-pressed', String(!vid.muted));
      btn.innerHTML = `${SPEAKER(!vid.muted)}<span>${t(vid.muted ? 'film.unmute' : 'film.mute')}</span>`;
    };
    const start = () => vid.play().catch(() => { if (!vid.muted) { vid.muted = true; vid.play().catch(() => {}); } });
    btn.addEventListener('click', () => { vid.muted = !vid.muted; heroMuted = vid.muted; if (vid.paused) start(); sync(); });
    vid.addEventListener('volumechange', () => { heroMuted = vid.muted; sync(); });
    vid.muted = heroMuted;   // يبقى اختيار الزائر بعد إعادة رسم الصفحة
    sync();
    if (heroAuto) start();
  }

  V.today = () => {
    const inSector = (a) => sector === 'all' || (C.hazards[a.k].agricultural_domain || []).includes(sector);
    const list = activeAlerts.filter(inSector), act = list.filter((a) => a.z.level >= 2), watch = list.filter((a) => a.z.level === 1);
    const need = new Set(activeAlerts.filter((a) => a.z.level >= 2).map((a) => a.r.id)).size, none = active.filter((r) => r.coverage?.status === 'none');
    const since = new Date(new Date(D.generated) - 864e5), log = (D.alerts_log || []).filter((e) => new Date(e.time) > since);
    const up = log.filter((e) => e.to > e.from).length, n = (f) => active.filter(f).length;
    const keys = [[3, n((r) => r.overall === 3)], [2, n((r) => r.overall === 2)], [1, n((r) => r.overall === 1)], [0, n((r) => r.overall === 0 && !unsure(r))]];
    const key = (bg, c, name) => `<li><i style="background:${bg}"></i><b>${c}</b><span>${name}</span></li>`;
    $('view').innerHTML = `<section class="hero-film" aria-label="${t('film.title')}"><h2 class="sr">${t('film.title')}</h2>
        <div class="hero-banner-frame">
          <video id="agews-hero-video" muted loop playsinline controls ${heroAuto ? 'autoplay preload="auto"' : 'preload="none"'} poster="media/hero-film.jpg?v=${MEDIA_V}" src="media/hero-film.mp4?v=${MEDIA_V}" aria-label="${t('film.label')}"></video>
          <button type="button" id="hero-sound" class="hero-sound" aria-pressed="false"></button>
        </div><p class="muted film-note">${t(heroAuto ? 'film.note' : 'film.note_saver')}</p>
      </section>
      <section class="hero"><div class="hero-in"><div class="hero-text">
        <h2>${need ? t('today.need', { n: need }) : t('today.none')}</h2>
        <p>${t('today.since', { up, down: log.length - up })}</p>${none.length ? `<p><b>${t('today.nodata', { list: none.map((r) => esc(r.name)).join(SEP) })}</b></p>` : ''}
        ${todayLayer === 'overall' ? `<ul class="keys">${keys.map(([l, c]) => key(C.levels[l].color, c, lvlName(l))).join('')}${key('var(--na)', n((r) => unsure(r) || r.overall == null), t('today.incomplete'))}</ul><p class="muted">${gloLink('levels', t('glo.levels_link'))}</p>` : `<div class="legend">${LAYERS[todayLayer].legend()}</div>`}
        <label>${t('today.layer')} <select id="tlayer">${['overall', ...ORDER].map((k) => `<option value="${k}" ${k === todayLayer ? 'selected' : ''}>${esc(LAYERS[k].name)}</option>`).join('')}</select></label>
      </div>${iraqMap(todayLayer)}</div></section>
      <section class="sect-row"><h2 class="sect">${t('today.action_title')}</h2>
        <label>${t('today.sector')} <select id="sector"><option value="all">${t('today.all_sectors')}</option>${Object.entries(SECTORS).map(([k, v]) => `<option value="${k}" ${k === sector ? 'selected' : ''}>${v}</option>`).join('')}</select></label></section>
      ${sector !== 'all' && activeAlerts.length > list.length ? `<p class="muted">${t('today.filtered', { n: activeAlerts.length - list.length })}</p>` : ''}
      ${act.length ? `<div class="alert-grid">${act.map((a) => alertCard(a)).join('')}</div>` : `<p>${t('today.none')}</p>`}
      ${watch.length ? `<h2 class="sect">${t('today.watch_title')}</h2><div class="alert-grid">${watch.map((a) => alertCard(a)).join('')}</div>` : ''}
      <p class="muted">${t('today.fresh', { when: `<b class="ltr">${esc(D.generated.replace('T', ' '))}</b>`, month: `<b class="ltr">${esc(dm || '—')}</b>` })} ${t('today.manual')}</p>
      `;
    bindHero();
    $('sector').addEventListener('change', (e) => { sector = e.target.value; render(); $('sector').focus(); });
    $('tlayer').addEventListener('change', (e) => { todayLayer = e.target.value; render(); $('tlayer').focus(); });
    bindOpen();
  };

  // ================================================================ عناصر عرض مشتركة: المحافظة والمؤشرات والمهام والمرجع
  // سلّم الألوان لكل مؤشر له فئات معروفة؛ غيره يُلوَّن بالمستوى الذي توحي به عتبته وحده، وإلا بتدرج من أدنى قيمة إلى أعلاها
  const IND_SCALE = {
    spi1: [-3, 3, SPI_BINS], spi3: [-3, 3, SPI_BINS], spi6: [-3, 3, SPI_BINS], spei3: [-3, 3, SPI_BINS], spei6: [-3, 3, SPI_BINS], spi3_chirps: [-3, 3, SPI_BINS],
    sm_pct: [0, 100, PCT_BINS], q30_pct: [0, 100, PCT_BINS], vhi: [0, 1, VHI_BINS], asi: [0, 100, ASI_BINS],
    seas3_pct_normal: [0, 200, SEAS_BINS], imerg_pct_normal: [0, 200, SEAS_BINS], aeti_pct_mean: [0, 200, SEAS_BINS], npp_pct_mean: [0, 200, SEAS_BINS], rsm_pct_mean: [0, 200, SEAS_BINS],
  };
  const LOW_BAD = new Set(['seas3_pct_normal', 'imerg_pct_normal', 'aeti_pct_mean', 'npp_pct_mean', 'rsm_pct_mean', 'spi3_chirps', 'tmin_fc_min']);
  const OPS = { '<=': (a, b) => a <= b, '<': (a, b) => a < b, '>=': (a, b) => a >= b, '>': (a, b) => a > b };
  // شروط "أي منها" وحدها: شرط "كلها" لا يكفي فيه مؤشر واحد للحكم. الشروط الاستكشافية لا تُحسب
  const indRules = (id) => ORDER.flatMap((k) => (C.hazards[k].levels || []).flatMap((b) => (b.any || []).filter((c) => c.ind === id && OPS[c.op] && typeof c.value === 'number' && c.validation !== 'exploratory').map((c) => ({ ...c, level: b.level, k }))));
  const ruleLevel = (id, v) => (v == null ? null : indRules(id).filter((c) => OPS[c.op](v, c.value)).reduce((m, c) => Math.max(m, c.level), 0));
  const lowBad = (id) => LOW_BAD.has(id) || indRules(id).some((c) => c.op[0] === '<');
  const indMeta = (id) => (IR.indicators || {})[id] || {};
  const indName = (id) => { const m = indMeta(id); return esc(LANG === 'ar' ? (m.name_ar || id) : (m.name_en || m.name_ar || id)); };
  const nf = (v) => (v == null || Number.isNaN(+v) ? '—' : `<span class="ltr">${Math.abs(v) >= 100 ? Math.round(v) : +(+v).toFixed(2)}</span>`);
  const valsOf = (id) => active.map((r) => ({ r, v: indCell(r, id).value })).filter((x) => x.v != null && typeof x.v === 'number');
  const median = (a) => { if (!a.length) return null; const s = a.slice().sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  function seqColor(f) {   // من أزرق فاتح إلى أزرق المنظومة
    const a = [219, 233, 245], b = [17, 106, 171], c = a.map((x, i) => Math.round(x + (b[i] - x) * Math.max(0, Math.min(1, f))));
    return `#${c.map((x) => x.toString(16).padStart(2, '0')).join('')}`;
  }
  function indColor(id, v) {
    if (v == null || typeof v !== 'number') return 'var(--na)';
    if (IND_SCALE[id]) return bin(v, IND_SCALE[id][2]);
    if (indRules(id).length) return lvlColor(ruleLevel(id, v));
    const vs = valsOf(id).map((x) => x.v), lo = Math.min(...vs), hi = Math.max(...vs);
    return seqColor(hi > lo ? (v - lo) / (hi - lo) : 0.5);
  }
  function indLegend(id) {
    if (IND_SCALE[id]) return binLegend(IND_SCALE[id][2]) + `<span><i style="background:var(--na)"></i>${t('txt.ui.001')}</span>`;
    if (indRules(id).length) return lvlLegend() + `<span class="muted">${t('ind.legend_rule')}</span>`;
    const vs = valsOf(id).map((x) => x.v);
    return vs.length ? `<span><i style="background:${seqColor(0)}"></i>${nf(Math.min(...vs))}</span><span><i style="background:${seqColor(1)}"></i>${nf(Math.max(...vs))}</span>` : '';
  }

  // شريط أرقام: قيمة كبيرة وتسمية وسطر توضيح، بحافة علوية ملوّنة اختيارياً
  const stats = (items) => `<ul class="stats">${items.filter(Boolean).map((x) => `<li${x.c ? ` style="--c:${x.c}"` : ''}><b>${x.v}</b><span>${x.l}</span>${x.s ? `<small>${x.s}</small>` : ''}</li>`).join('')}</ul>`;

  // ترتيب المحافظات أفقياً على مؤشر واحد، المحافظة المختارة مميزة، وخطوط العتبات من سجل الإنذار
  function rankBars(id, sel) {
    const rows = valsOf(id).sort((a, b) => (lowBad(id) ? a.v - b.v : b.v - a.v));
    if (!rows.length) return `<p class="muted">${t('ind.no_values')}</p>`;
    const rules = indRules(id), W = 640, RH = 22, LBL = 112, PAD = 46, H = rows.length * RH + 30;
    const lo = Math.min(0, ...rows.map((x) => x.v), ...rules.map((c) => c.value)), hi = Math.max(0, ...rows.map((x) => x.v), ...rules.map((c) => c.value));
    const span = hi - lo || 1, plot = W - LBL - 2 * PAD;
    const px = (v) => { const f = (v - lo) / span; return RTL ? W - LBL - PAD - f * plot : LBL + PAD + f * plot; };
    let s = svgOpen(W, H, `class="rank" role="img" aria-label="${t('ind.rank_title')}"`);
    rules.forEach((c) => { const x = px(c.value).toFixed(1); s += `<line x1="${x}" x2="${x}" y1="14" y2="${H - 4}" stroke="${C.levels[c.level].color}" stroke-width="1.5" stroke-dasharray="4 3"/><text x="${x}" y="10" font-size="10" text-anchor="middle" direction="ltr" fill="${C.levels[c.level].color}">${esc(c.op)} ${c.value}</text>`; });
    s += `<line x1="${px(0)}" x2="${px(0)}" y1="14" y2="${H - 4}" stroke="#9aa4af"/>`;
    rows.forEach(({ r, v }, i) => {
      const y = 18 + i * RH, a = px(0), b = px(v), on = r.id === sel, left = b < a;
      s += `<g class="${on ? 'on' : ''}"><rect x="${Math.min(a, b).toFixed(1)}" y="${y}" width="${Math.max(Math.abs(b - a), 1.5).toFixed(1)}" height="${RH - 7}" rx="2" fill="${indColor(id, v)}" ${on ? 'stroke="#000" stroke-width="1.5"' : ''}><title>${esc(r.name)}: ${+(+v).toFixed(2)}</title></rect>`
        + `<text x="${RTL ? W - 4 : LBL - 6}" y="${y + 12}" font-size="12" text-anchor="end" direction="ltr" ${on ? 'font-weight="700"' : ''} fill="#333a40">${esc(r.name)}</text>`
        + `<text x="${(left ? b - 4 : b + 4).toFixed(1)}" y="${y + 12}" font-size="11" text-anchor="${left ? 'end' : 'start'}" direction="ltr" fill="#5c656d">${Math.abs(v) >= 100 ? Math.round(v) : +(+v).toFixed(2)}</text></g>`;
    });
    return s + '</svg>';
  }

  // مقياس أفقي لقيمة واحدة: فئات المؤشر ملونة وعلامة القيمة، مع ترتيب المحافظة والوسيط الوطني
  function gaugeRow(r, id) {
    const sc = IND_SCALE[id], c = indCell(r, id), v = c.value;
    const [lo, hi, bins] = sc, pct = (x) => (100 * (Math.max(lo, Math.min(hi, x)) - lo)) / (hi - lo);
    let p0 = 0; const stops = bins.map(([ub, col]) => { const p1 = pct(ub); const st = `${col} ${p0.toFixed(1)}% ${p1.toFixed(1)}%`; p0 = p1; return st; }).join(', ');
    const all = valsOf(id), ord = all.slice().sort((a, b) => (lowBad(id) ? a.v - b.v : b.v - a.v)), rank = ord.findIndex((x) => x.r.id === r.id) + 1, md = median(all.map((x) => x.v));
    return `<div class="gauge-row"><span class="g-name">${indName(id)}</span>
      <span class="gauge" style="background:linear-gradient(to ${RTL ? 'left' : 'right'}, ${stops})">${v == null ? '' : `<i style="inset-inline-start:${pct(v).toFixed(1)}%"></i>`}${md == null ? '' : `<u style="inset-inline-start:${pct(md).toFixed(1)}%" title="${t('gov.median')}"></u>`}</span>
      <b class="g-val">${v == null ? `<span class="muted">${esc(t('state.' + c.state))}</span>` : nf(v)}</b>
      <span class="g-rank muted">${rank ? t('gov.rank', { n: rank, of: all.length }) : ''}</span></div>`;
  }

  // ================================================================ المحافظة
  // مؤشر واحد يلخص كل خطر في بطاقته: القيمة التي يقرأ منها المستوى
  const HZ_KEY = { drought: 'spi3', heat: 'tmax_fc_max', frost: 'tmin_fc_min', livestock_heat: 'thi_fc_max', dust: 'dust_fc_max', flood: 'flood_ratio_p95', fire: 'fire_count_72h', salinity: 'ec_dsm', pests: 'pest_level', animal_disease: 'animal_disease_level' };
  function hazardTile(r, k) {
    const z = hz(r, k); if (!Object.keys(z).length) return '';
    const id = HZ_KEY[k], v = id ? (z.indicators || {})[id] : null;
    const col = z.context_only || z.no_data ? 'var(--na)' : lvlColor(z.level, z.recovery);
    const line = z.no_data ? t('gov.tile_nodata') : v == null ? '' : `${indName(id)}: <b>${nf(v)}</b>`;
    return `<a class="hz-tile" href="#gov-hz-${k}" style="--c:${col}"><span class="hz-name">${esc(C.hazards[k].name)}</span>${zPill(z)}<span class="hz-val">${line}</span>${confTag(k)}</a>`;
  }
  const GOV_LAYERS = ['overall', 'spi3', 'spei3', 'sm_pct', 'vhi', 'asi', 'seas3_pct_normal', 'tmax_fc_max', 'tmin_fc_min', 'thi_fc_max', 'dust_fc_max'];
  const GAUGES = ['spi1', 'spi3', 'spi6', 'spei3', 'spei6', 'sm_pct', 'q30_pct', 'vhi', 'asi', 'seas3_pct_normal', 'aeti_pct_mean', 'npp_pct_mean', 'rsm_pct_mean'];
  let govLayer = 'spi3';
  const layerName = (k) => (k === 'overall' ? esc(LAYERS.overall.name) : indName(k));
  function layerMap(el, key, focus) {
    const col = (x) => (key === 'overall' ? LAYERS.overall.color(x) : indColor(key, indCell(x, key).value));
    const tip = (x) => (key === 'overall' ? LAYERS.overall.tip(x) : (() => { const c = indCell(x, key); return c.value == null ? esc(t('state.' + c.state)) : `${+(+c.value).toFixed(2)}`; })());
    const m = makeMap(el, col, tip);
    // المحافظة المختارة في وسط الخريطة مع جوارها، وإلا العراق كله
    const B = window.AGEWS_BOUNDARIES, f = focus && B && B.features.find((x) => x.properties.gov_id === focus);
    if (m && B) m.map.fitBounds(f ? L.geoJSON(f).getBounds().pad(0.35) : L.geoJSON(B).getBounds(), { padding: [6, 6] });
    return m;
  }
  const levelStrip = (hist) => {
    const n = [0, 1, 2, 3].map((l) => hist.filter((h) => h.level === l).length);
    return `<div class="lvl-strip" role="img" aria-label="${t('gov.strip')}">${hist.map((h) => `<i style="background:${lvlColor(h.level)}" title="${esc(h.m)}: ${lvlName(h.level)}"></i>`).join('')}</div>
      <p class="muted">${t('gov.strip_sum', { n: hist.length })} ${[0, 1, 2, 3].map((l) => `${lvlName(l)} <b>${n[l]}</b>`).join(SEP)}</p>`;
  };
  V.governorate = () => {
    const r = byId[gov], mine = activeAlerts.filter((a) => a.r.id === gov), dr = hz(r, 'drought'), e = dr.exposure, di = dr.indicators || {};
    const rest = ORDER.filter((k) => Object.keys(hz(r, k)).length && !mine.some((a) => a.k === k));
    const open = (D.action_tasks || []).filter((x) => !x.closed && x.gov_id === gov);
    const zs = ORDER.map((k) => hz(r, k)).filter((z) => Object.keys(z).length), cnt = (f) => zs.filter(f).length;
    const rankOf = (id) => { const o = valsOf(id).sort((a, b) => (lowBad(id) ? a.v - b.v : b.v - a.v)); const i = o.findIndex((x) => x.r.id === gov); return i < 0 ? '' : t('gov.rank', { n: i + 1, of: o.length }); };
    const lt = hz(r, 'livestock_heat'), du = hz(r, 'dust');
    $('view').innerHTML = `<section class="hero small"><div class="hero-in"><div class="hero-text"><p class="eyebrow">${t('gov.eyebrow')} · ${esc(A.zones[r.zone])}</p><h2>${esc(r.name)}</h2><p>${overallPill(r)}${covTag(r)}</p><p class="gov-sum">${govSummary(r)}</p></div>${iraqMap('overall', gov)}</div></section>
      ${stats([
        { v: cnt((z) => !z.context_only && z.level > 0), l: t('gov.k_alert'), c: cnt((z) => !z.context_only && z.level > 0) ? 'var(--l2)' : 'var(--l0)' },
        { v: cnt((z) => !z.context_only && z.level === 0), l: t('gov.k_normal'), c: 'var(--l0)' },
        { v: cnt((z) => z.no_data), l: t('gov.k_nodata'), c: 'var(--na)' },
        { v: open.length, l: t('gov.k_tasks'), c: open.some((x) => x.overdue) ? 'var(--l3)' : 'var(--navy)' },
        { v: nf(di.spi3), l: 'SPI-3', s: rankOf('spi3'), c: bin(di.spi3, SPI_BINS) },
        e ? { v: `<span class="ltr">${e.pct}%</span>`, l: t('gov.k_veg'), s: e.usual_pct == null ? esc(e.month) : t('gov.veg_usual', { u: e.usual_pct }), c: 'var(--navy)' } : null,
      ])}
      ${mine.length ? `<h2 class="sect">${t('gov.alerts')}</h2><div class="alert-grid">${mine.map((a) => `<div>${alertCard(a, true)}<details class="card"><summary>${t('txt.ui.089')}</summary>${hazardCard(r, a.k)}</details></div>`).join('')}</div>` : `<p class="ok-line">${t('gov.none')}</p>`}
      <section class="panel"><h2 class="ph">${t('gov.profile')}</h2><p class="muted">${t('gov.profile_note')}</p><div class="hz-grid">${ORDER.map((k) => hazardTile(r, k)).join('')}</div></section>
      <div class="grid two panels">
        <section class="panel"><h2 class="ph">${t('gov.map_title')}</h2>
          <label class="inline">${t('gov.layer')} <select id="glayer">${GOV_LAYERS.map((k) => `<option value="${k}" ${k === govLayer ? 'selected' : ''}>${layerName(k)}</option>`).join('')}</select></label>
          <div id="gmap" class="mapbox"></div><div class="legend">${govLayer === 'overall' ? LAYERS.overall.legend() : indLegend(govLayer)}</div></section>
        <section class="panel"><h2 class="ph">${t('gov.compare_title', { x: layerName(govLayer === 'overall' ? 'spi3' : govLayer) })}</h2>
          <p class="muted">${t('gov.compare_note')}</p>${rankBars(govLayer === 'overall' ? 'spi3' : govLayer, gov)}</section>
      </div>
      <section class="panel"><h2 class="ph">${t('gov.ind_title')}</h2><p class="muted">${t('gov.ind_note')}</p>
        <div class="gauges">${GAUGES.filter((id) => indCell(r, id).state !== 'not_computed').map((id) => gaugeRow(r, id)).join('')}</div>
        <p class="legend"><span><i class="mk-v"></i>${t('gov.this_gov')}</span><span><i class="mk-m"></i>${t('gov.median')}</span> <a href="#indicators">${t('gov.all_ind')}</a></p></section>
      <div class="grid two panels">
        <section class="panel"><h2 class="ph">${t('gov.drought')} ${pill(dr.level, dr.recovery)}</h2>${dr.history ? lineChart(dr.history) + levelStrip(dr.history) + `<p><button class="btn-o" id="gov-dl">${t('gov.download')}</button> <span class="muted">${t('gov.download_note')}</span></p>` : `<p class="muted">${t('txt.ui.032')}</p>`}${e ? `<p>${t('gov.veg', { p: e.pct, m: `<span class="ltr">${esc(e.month)}</span>` })}. ${e.usual_pct == null ? '' : t('gov.veg_usual', { u: e.usual_pct })}</p>` : ''}</section>
        <section class="panel"><h2 class="ph">${t('gov.rain')}</h2>${rainChart(r.rain_season)}</section>
        <section class="panel"><h2 class="ph">${t('gov.heat')} ${zPill(hz(r, 'heat'))}</h2>${bars(hz(r, 'heat').series, 'tmax', t('txt.climate.001'))}</section>
        ${lt.series?.length ? `<section class="panel"><h2 class="ph">${t('gov.thi')} ${zPill(lt)}</h2>${bars(lt.series, 'thi', t('gov.thi_note'), { color: () => '#8d6e63' })}</section>` : ''}
        ${du.series?.length ? `<section class="panel"><h2 class="ph">${t('gov.dust')} ${zPill(du)}</h2>${bars(du.series, 'max', t('txt.environment.001'), { zero: true, color: () => '#a1887f', thresholds: (C.hazards.dust.levels || []).filter((b) => b.any?.[0]).map((b) => ({ v: b.any[0].value, n: tx(C.levels[b.level].name), c: C.levels[b.level].color })) })}</section>` : ''}
        ${r.water ? `<section class="panel"><h2 class="ph">${t('gov.river')}: ${esc(r.water.river)}</h2>${hydrograph(r.water)}</section>` : ''}
      </div>
      <div class="grid two panels">
        <section class="panel"><h2 class="ph">${t('gov.rest')}</h2>${rest.map((k) => `<details class="row" id="gov-hz-${k}"><summary><span>${esc(C.hazards[k].name)} ${confTag(k)}</span>${zPill(hz(r, k))}</summary>${confNote(k)}${hazardCard(r, k)}</details>`).join('') || `<p class="muted">${t('gov.rest_none')}</p>`}</section>
        <section class="panel"><h2 class="ph">${t('gov.tasks')} (${open.length})</h2>${open.length ? taskList(open) : `<p class="muted">${t('txt.ui.105')}</p>`}
          <h3>${t('gov.changes')}</h3>${govChanges(r)}</section>
      </div>
      <details class="card"><summary>${t('txt.ui.076')}</summary>${dataStatusTable(r)}</details>
      <p class="links"><a href="bulletin.html?gov=${encodeURIComponent(gov)}">${t('gov.bulletin')}</a> · <a href="#indicators">${t('gov.all_ind')}</a> · <a href="research.html">${t('gov.research')}</a></p>`;
    // بطاقة خطر في إنذار تفتح بطاقته أعلى الصفحة؛ غيرها يفتح تفاصيله في "بقية المخاطر"
    document.querySelectorAll('.hz-tile').forEach((a) => a.addEventListener('click', (ev) => {
      ev.preventDefault();
      const d = document.getElementById(a.getAttribute('href').slice(1));
      if (d) { d.open = true; d.scrollIntoView({ block: 'center', behavior: 'smooth' }); d.querySelector('summary')?.focus(); }
      else document.querySelector('.alert-grid')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }));
    layerMap('gmap', govLayer, gov);
    $('glayer').addEventListener('change', (ev) => { govLayer = ev.target.value; const y = window.scrollY; render(); window.scrollTo(0, y); $('glayer').focus(); });
    const dl = $('gov-dl');
    if (dl) dl.addEventListener('click', () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([historyCsv(r)], { type: 'text/csv;charset=utf-8' }));
      a.download = `iq-agews_${r.id}_drought_36m_${D.generated.slice(0, 10)}.csv`;
      a.click();
    });
    bindOpen(render);
  };
  // ملخص المحافظة: كم خطراً في كل حالة، حتى يُقرأ "عادي" مع عدد ما لا بيانات له
  function govSummary(r) {
    const zs = ORDER.map((k) => hz(r, k)).filter((z) => Object.keys(z).length);
    const n = (f) => zs.filter(f).length;
    return t('gov.summary', { a: n((z) => !z.context_only && z.level > 0), n: n((z) => !z.context_only && z.level === 0), d: n((z) => z.no_data), c: n((z) => z.context_only) });
  }
  // آخر تغيّرات المستوى في المحافظة، من سجل الإنذارات
  function govChanges(r) {
    const L = (D.alerts_log || []).filter((e) => e.gov === r.name).slice(-10).reverse();
    if (!L.length) return `<p class="muted">${t('gov.no_changes')}</p>`;
    return `<table><tr><th>${t('txt.bulletin.034')}</th><th>${t('txt.bulletin.028')}</th><th>${t('txt.bulletin.035')}</th></tr>${L.map((e) => `<tr><td class="ltr">${esc(e.time.replace('T', ' '))}</td><td>${esc(e.hazard)}</td><td>${pill(e.from)} ${TO} ${pill(e.to)}</td></tr>`).join('')}</table>`;
  }
  // سلسلة الجفاف لآخر 36 شهراً. VHI وASI من FAO لا تُنزَّل حتى يُحسم ترخيص إعادة نشرها
  const HIST_COLS = ['m', 'level', 'raw', 'spi3', 'spei3', 'sm_pct', 'p'];
  const historyCsv = (r) => '﻿' + HIST_COLS.join(',') + '\n' + (hz(r, 'drought').history || []).map((x) => HIST_COLS.map((c) => x[c] ?? '').join(',')).join('\n') + '\n';
  const taskList = (T) => `<ul class="tasks">${T.slice().sort((a, b) => (b.overdue - a.overdue) || a.due.localeCompare(b.due)).map((x) => `<li class="${x.overdue ? 'late' : ''}"><b>${esc(x.action)}</b><span>${esc(agency(x.lead))} · ${x.overdue ? t('today.overdue') : t('today.due')} <span class="ltr">${esc(x.due.replace('T', ' '))}</span></span></li>`).join('')}</ul>`;

  // أعمدة أفقية للعدّ (HTML لا SVG حتى يتبع اتجاه القراءة تلقائياً)
  const countBars = (rows, color = 'var(--navy)') => {
    const mx = Math.max(1, ...rows.map((x) => x[1]));
    return rows.length ? `<div class="cbars">${rows.map(([name, n, c]) => `<div class="cbar"><span class="cb-name">${name}</span><span class="cb-track"><i style="width:${((100 * n) / mx).toFixed(1)}%;background:${c || color}"></i></span><b class="ltr">${n}</b></div>`).join('')}</div>` : `<p class="muted">${t('tasks.none_yet')}</p>`;
  };
  const tally = (T, f) => [...T.reduce((m, x) => m.set(f(x), (m.get(f(x)) || 0) + 1), new Map()).entries()].sort((a, b) => b[1] - a[1]);

  // صفحة المهام: مرشحات بالمحافظة والخطر والجهة، وعدادات، وتوزيع، وتنزيل ما يظهر. المؤشرات العامة (نسبة الالتزام بالموعد) تبقى للكل
  let taskF = { gov: 'all', hz: 'all', lead: 'all' };
  const taskCsv = (T) => {
    const q = (v) => { const s = String(v ?? ''); return `"${(/^[=+\-@\t\r]/.test(s) && Number.isNaN(Number(s)) ? `'${s}` : s).replace(/"/g, '""')}"`; };  // منع حقن الصيغ في Excel
    const cols = ['id', 'gov', 'hazard', 'level', 'action', 'lead', 'opened', 'due', 'status', 'closed'];
    return '﻿' + cols.join(',') + '\n' + T.map((x) => cols.map((c) => q(c === 'lead' ? agency(x.lead) : x[c])).join(',')).join('\n') + '\n';
  };
  // ما أعدّه البروتوكول لكل خطر ومستوى: عدد الإجراءات وأقصر مهلة، وعبء كل جهة قائدة
  function protocolPanel() {
    const acts = ORDER.flatMap((k) => [1, 2, 3].flatMap((l) => (((P.hazards[k] || {}).levels || {})[l] || []).map((a) => ({ ...a, k, l }))));
    if (!acts.length) return '';
    const cell = (k, l) => { const A2 = acts.filter((a) => a.k === k && a.l === l); if (!A2.length) return '<td class="muted">—</td>'; const h = Math.min(...A2.map((a) => a.within_hours || Infinity)); return `<td><b>${A2.length}</b> <span class="muted">${Number.isFinite(h) ? `· ${hrs(h)}` : ''}</span></td>`; };
    return `<div class="grid two panels">
      <section class="panel"><h2 class="ph">${t('tasks.proto_title')}</h2><p class="muted">${t('tasks.proto_note')}</p>
        <table class="proto"><tr><th>${t('txt.ui.094')}</th>${[1, 2, 3].map((l) => `<th>${pill(l)}</th>`).join('')}</tr>${ORDER.filter((k) => acts.some((a) => a.k === k)).map((k) => `<tr><td>${esc(C.hazards[k].name)}</td>${[1, 2, 3].map((l) => cell(k, l)).join('')}</tr>`).join('')}</table></section>
      <section class="panel"><h2 class="ph">${t('tasks.load_title')}</h2><p class="muted">${t('tasks.load_note', { n: acts.length })}</p>
        ${countBars(tally(acts.filter((a) => a.lead), (a) => a.lead).map(([id, n]) => [esc(agency(id)), n]))}</section></div>`;
  }
  V.tasks = () => {
    const T = D.action_tasks || [];
    const opts = (f) => [...new Map(T.map(f)).entries()].sort((a, b) => String(a[1]).localeCompare(String(b[1]), 'ar'));
    const sel = (id, key, list, label) => `<label>${label} <select id="${id}"><option value="all">${t('tasks.all')}</option>${list.map(([v, n]) => `<option value="${esc(v)}" ${taskF[key] === v ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></label>`;
    const F = T.filter((x) => (taskF.gov === 'all' || x.gov_id === taskF.gov) && (taskF.hz === 'all' || x.hazard_id === taskF.hz) && (taskF.lead === 'all' || x.lead === taskF.lead));
    const all = taskF.gov === 'all' && taskF.hz === 'all' && taskF.lead === 'all', K = all ? (D.action_kpis || {}) : {};
    const nOpen = F.filter((x) => !x.closed).length, nLate = F.filter((x) => !x.closed && x.overdue).length;
    $('view').innerHTML = `<section class="page-head"><p class="eyebrow">${t('tasks.eyebrow')}</p><h2>${t('tasks.title')}</h2><p>${t('tasks.intro')}</p>
      <div class="filters">${sel('tf-gov', 'gov', opts((x) => [x.gov_id, x.gov]), t('tasks.f_gov'))}${sel('tf-hz', 'hz', opts((x) => [x.hazard_id, x.hazard]), t('tasks.f_hz'))}${sel('tf-lead', 'lead', opts((x) => [x.lead, agency(x.lead)]), t('tasks.f_lead'))}
        <button class="btn-o" id="tf-dl" ${F.length ? '' : 'disabled'}>${t('tasks.download', { n: F.length })}</button></div></section>
      ${stats([
        { v: nOpen, l: t('tasks.k_open'), c: 'var(--navy)' },
        { v: nLate, l: t('tasks.k_overdue'), c: nLate ? 'var(--l3)' : 'var(--l0)' },
        { v: F.filter((x) => x.closed).length, l: t('tasks.k_closed'), c: 'var(--l0)' },
        { v: F.length, l: t('tasks.k_total'), c: 'var(--rule)' },
        K.on_time_pct != null ? { v: `<span class="ltr">${K.on_time_pct}%</span>`, l: t('tasks.k_ontime'), c: 'var(--l0)' } : null,
        K.median_hours_to_done != null ? { v: `<span class="ltr">${K.median_hours_to_done}</span>`, l: t('tasks.k_median'), c: 'var(--navy)' } : null,
      ])}
      <div class="grid three panels">
        <section class="panel"><h2 class="ph">${t('tasks.by_status')}</h2>${countBars(tally(F, (x) => esc(x.status)), '#5c7f99')}</section>
        <section class="panel"><h2 class="ph">${t('tasks.by_hazard')}</h2>${countBars(tally(F, (x) => esc(x.hazard)), '#ef6c00')}</section>
        <section class="panel"><h2 class="ph">${t('tasks.by_lead')}</h2>${countBars(tally(F, (x) => esc(agency(x.lead))))}</section>
      </div>
      ${tasksCard(F, K)}
      ${protocolPanel()}`;
    ['gov', 'hz', 'lead'].forEach((k) => $('tf-' + k).addEventListener('change', (e) => { taskF[k] = e.target.value; V.tasks(); $('tf-' + k).focus(); }));
    $('tf-dl').addEventListener('click', () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([taskCsv(F)], { type: 'text/csv;charset=utf-8' }));
      a.download = `iq-agews_tasks_${D.generated.slice(0, 10)}.csv`;
      a.click();
    });
    bindGov();
  };

  // المرجع: أرقام موجزة، وبطاقات مجمّعة حسب الغرض، وبحث فوري، ومسرد يشرح ما يُساء فهمه (الثقة مقابل التحقق، وسياق فقط، ولا بيانات)
  const GLOSSARY = ['levels', 'no_data', 'context', 'partial', 'confidence', 'verification', 'recovery', 'committee', 'cap', 'spi'];
  const REF_GROUPS = [['maps', ['overview', 'drought', 'climate', 'water', 'environment', 'health']], ['method', ['indicators', 'sources', 'reports']], ['record', ['alerts', 'performance']]];

  V.knowledge = () => {
    $('view').innerHTML = `<section class="lead"><h2>${t('knowledge.title')}</h2><p>${t('knowledge.intro')}</p></section>
      <div class="alert-grid">
        <a class="ref" href="knowledge/index.html"><h2>${t('knowledge.portal')}</h2><p>${t('knowledge.portal_desc')}</p></a>
        <a class="ref" href="knowledge/user-guide.html"><h2>${t('knowledge.user')}</h2><p>${t('knowledge.user_desc')}</p></a>
        <a class="ref" href="knowledge/toolkit.html"><h2>${t('knowledge.toolkit')}</h2><p>${t('knowledge.toolkit_desc')}</p></a>
        <a class="ref" href="knowledge/brochures.html"><h2>${t('knowledge.brochures')}</h2><p>${t('knowledge.brochures_desc')}</p></a>
        <a class="ref" href="knowledge/training-pack.html"><h2>${t('knowledge.training')}</h2><p>${t('knowledge.training_desc')}</p></a>
        <a class="ref" href="knowledge/glossary.html"><h2>${t('knowledge.glossary')}</h2><p>${t('knowledge.glossary_desc')}</p></a>
        <a class="ref" href="knowledge/changelog.html"><h2>${t('knowledge.changelog')}</h2><p>${t('knowledge.changelog_desc')}</p></a>
        <a class="ref" href="knowledge/references.html"><h2>${t('knowledge.refs')}</h2><p>${t('knowledge.refs_desc')}</p></a>
      </div>
      <p class="muted">${t('knowledge.status')}</p>`;
  };

  V.reference = () => {
    const names = Object.fromEntries(REF), nInd = Object.keys(IR.indicators || {}).length, nSrc = ((A.source_registry || {}).sources || []).length;
    const meta = { indicators: t('ref.m_ind', { n: nInd }), sources: nSrc ? t('ref.m_src', { n: nSrc }) : '', alerts: t('ref.m_alerts', { n: activeAlerts.length }), overview: t('ref.m_govs', { n: active.length }) };
    const GROUP_NAME = { maps: t('ref.g_maps'), method: t('ref.g_method'), record: t('ref.g_record') };
    const card = (href, name, desc, m) => `<a class="ref-card" href="${href}" data-q="${esc(name + ' ' + desc)}"><h3>${name}</h3><p>${desc}</p>${m ? `<span class="ref-meta">${m}</span>` : ''}</a>`;
    const groups = REF_GROUPS.map(([g, ids]) => {
      const cs = ids.filter((id) => names[id]).map((id) => card('#' + id, names[id], t('ref.' + id), meta[id])).join('');
      return cs ? `<section class="ref-group" data-group><h2 class="ph">${GROUP_NAME[g]}</h2><div class="ref-grid">${cs}</div></section>` : '';
    }).join('') + `<section class="ref-group" data-group><h2 class="ph">${t('ref.g_outside')}</h2><div class="ref-grid">${card('research.html', t('ref.research_title'), t('ref.research'))}${card('protocols.html', t('ref.protocols_title'), t('ref.protocols'))}${card('outlook.html', t('ref.outlook_title'), t('ref.outlook'))}${card('extension.html', t('ref.ext_title'), t('ref.ext'))}${card('kpi.html', t('ref.kpi_title'), t('ref.kpi'))}<a class="ref-card" href="services.html" data-q="${esc(t('ref.services_title') + ' ' + t('ref.services'))}"><h3>${t('ref.services_title')}</h3><p>${t('ref.services')}</p></a></div></section>`;
    const glo = GLOSSARY.map((k) => [t('glo.' + k + '.t'), t('glo.' + k + '.d')]);
    $('view').innerHTML = `<section class="page-head"><p class="eyebrow">${t('ref.eyebrow')}</p><h2>${t('ref.title')}</h2><p>${t('ref.intro')}</p>
        <label class="search">${t('ref.search')} <input id="refq" type="search" autocomplete="off"></label></section>
      ${stats([
        { v: nInd, l: t('ref.k_ind'), c: 'var(--navy)' },
        nSrc ? { v: nSrc, l: t('ref.k_src'), c: 'var(--navy)' } : null,
        { v: ORDER.length, l: t('ref.k_hz'), c: 'var(--navy)' },
        { v: active.length, l: t('ref.k_govs'), c: 'var(--navy)' },
        { v: activeAlerts.length, l: t('ref.k_alerts'), c: activeAlerts.length ? 'var(--l2)' : 'var(--l0)' },
      ])}
      <div id="refcards">${groups}</div>
      <section class="panel"><h2 class="ph">${t('glo.title')}</h2><dl class="glossary" id="refglo">${glo.map(([a, b], i) => `<div id="glo-${GLOSSARY[i]}" data-q="${esc(a + ' ' + b)}"><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl>
        <p class="muted" id="refnone" hidden>${t('ref.none')}</p></section>`;
    $('refq').addEventListener('input', (e) => {
      const q = e.target.value.trim().toLowerCase();
      let shown = 0;
      document.querySelectorAll('#refcards [data-q], #refglo [data-q]').forEach((el) => { const ok = !q || el.dataset.q.toLowerCase().includes(q); el.hidden = !ok; shown += ok; });
      document.querySelectorAll('#refcards [data-group]').forEach((g) => { g.hidden = !g.querySelector('[data-q]:not([hidden])'); });
      $('refnone').hidden = shown > 0;
    });
  };

  // ================================================================ التوجيه
  function render() {
    maps.forEach((m) => m.remove()); maps = [];
    const [v, anchor] = (location.hash || '#today').slice(1).split(':');  // #reference:levels يفتح الصفحة على مدخل المسرد
    const view = V[v] && VIEWS.some(([id]) => id === v) ? v : 'today';
    tabs(view);
    $('toolbar').hidden = ['today', 'tasks', 'reference', 'knowledge', 'alerts', 'sources', 'performance'].includes(view);
    $('toolbar-note').textContent = ['overview', 'governorate'].includes(view) ? '' : t('txt.ui.112');
    V[view]();
    const target = anchor && document.getElementById('glo-' + anchor);
    if (target) { target.classList.add('hit'); target.scrollIntoView({ block: 'center' }); return true; }
    return false;
  }
  window.addEventListener('hashchange', () => { if (!render()) window.scrollTo(0, 0); });
  render();
})();
