/* لغة العرض. البيانات والحسابات تبقى بالعربية كما هي؛ الترجمة عند العرض فقط.
   t(key): نصوص الواجهة من i18n/<lang>.json. tx(s): نصوص البيانات (أسماء، أسباب، سجلات) من _data و_patterns في الملف نفسه.
   نص بلا ترجمة يُعرض بالعربية كما هو، ولا يُحذف. الخوارزمية نفسها في agews/i18n.py (ملفات CAP). */
window.AGEWS_I18N = function (A) {
  const I18N = A.i18n || {}, AR = /[ء-ي]/;
  const ready = (l) => l && I18N[l] && I18N[l]._complete;      // لغة غير مكتملة لا تُفعَّل
  const asked = new URLSearchParams(location.search).get('lang');
  if (ready(asked)) localStorage.setItem('agews_lang', asked);
  const saved = localStorage.getItem('agews_lang');
  const LANG = ready(saved) ? saved : 'ar', D = I18N[LANG] || {};
  const t = (key, vars) => {
    const s = D[key] ?? (I18N.ar || {})[key] ?? key;           // المفتاح الناقص يعود إلى العربية
    return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)) : s;
  };
  const dict = D._data || {}, pats = (D._patterns || []).map(([re, to]) => [new RegExp('^' + re + '$'), to]), memo = {};
  const look = (s) => {
    if (!AR.test(s)) return s;
    if (Object.hasOwn(dict, s)) return dict[s];
    for (const [re, to] of pats) { const m = s.match(re); if (m) return to.replace(/\$(\d)/g, (_, i) => look(m[i] ?? '')); }
    for (const [sep, out] of [['؛ ', '; '], ['، ', ', ']]) if (s.includes(sep)) return s.split(sep).map(look).join(D._dir === 'rtl' ? sep : out);   // لغة RTL (الكردية) تبقي الفاصلة العربية
    return s;
  };
  // العربية تُعرض بلا تشكيل إلا للضرورة (قرار المستخدم 2026-12-13): نصوص الواجهة كُتبت بلا حركات، ونصوص البيانات
  // من ملفات الإعداد تُجرَّد من الحركات عند العرض فقط. القيم الأصلية تبقى كما هي للمقارنة وللتقارير.
  const bare = (s) => (typeof s === 'string' ? s.replace(/[ً-ْ]/g, '') : s);
  const tx = LANG === 'ar' ? bare : (s) => (typeof s === 'string' ? (memo[s] ??= look(s)) : s);
  document.documentElement.lang = LANG;
  document.documentElement.dir = D._dir || 'rtl';
  document.querySelectorAll('[data-i18n]').forEach((el) => { el.textContent = t(el.dataset.i18n); });
  const langs = Object.keys(I18N).filter(ready);
  const pick = (l) => { localStorage.setItem('agews_lang', l); const u = new URL(location.href); u.searchParams.delete('lang'); if (u.href === location.href) location.reload(); else location.href = u.href; };
  const box = document.getElementById('lang');
  if (box && langs.length > 1) {
    box.innerHTML = '';
    langs.forEach((l) => {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = I18N[l]._name; b.lang = l; b.setAttribute('aria-pressed', String(l === LANG));
      b.addEventListener('click', () => l !== LANG && pick(l));
      box.appendChild(b);
    });
  }
  return { t, tx, LANG, SEP: t('sep.list'), SEP2: t('sep.item'), TO: t('sep.to') };
};
