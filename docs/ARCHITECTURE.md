# معمارية IQ-AgEWS

```
ERA5-Land (Copernicus CDS مباشرة)                        agews/cds.py + agews/era5land.py
مصادر آلية (Open-Meteo: توقع، GloFAS، CAMS، SEAS5)        agews/sources.py   (تخزين وتحديث تزايدي؛ ERA5 احتياطي)
CHIRPS v3 (ثقة الجفاف) وWaPOR v3 (سياق)، ملفات COG      agews/chirps.py، agews/wapor.py + agews/cog.py
IMERG V07 (ثقة الجفاف، مع CHIRPS دليل واحد)              agews/imerg.py     (import_imerg.py، يحتاج رمز Earthdata)
حرائق VIIRS من FIRMS (الخطر معطّل)                       agews/firms.py     (import_firms.py، يحتاج مفتاحاً)
قناع الأراضي الزراعية وحدود المحافظات                    agews/cropmask.py
أرشيف FAO ASIS (VHI, ASI)                                agews/asis.py      (import_asis.py)
فهرس البيانات الحكومية المفتوحة (NOGP)                  agews/nogp.py      (metadata only, cached)
موصلات مؤسسية (وزارة البيئة، EMPRES-i+...)               agews/connectors.py (config/connectors.json)
إدخال يدوي (وزارات)                                      agews/manual.py
رصد صحي بشري – مؤرشف، خارج النطاق (operational=false)  agews/health.py
   ↑ كل طلبات الشبكة أعلاه عبر agews/net.py: https فقط، وفحص الشهادة إلزامي، وسياسة إعادة واحدة (NOGP وحده عبر curl)
        │
        ▼
محرك المؤشرات  agews/indicators.py   SPI/SPEI لا-معلمي، مئينات، حر، غبار، فيضان، HydroSOS، أمطار الموسم
        │
        ▼
محرك المحفزات  agews/triggers.py     قواعد any/all متسلسلة، بديل fallback، محفز استشرافي، عتبات استكشافية لا ترفع المستوى
        │
        ▼
خط المعالجة   agews/pipeline.py     استمرار الأشهر، الاختبار الرجعي، المخاطر التشغيلية فقط، حالة التغطية
        │
        ▼
الأداء        agews/performance.py  تكرار تجاوز العتبات، كشف مواسم الجفاف، تغذية البيانات
              agews/verification.py مهارة توقع الحرارة بتوقعات صدرت فعلاً
        │
        ▼
الإنذارات     agews/alerts.py       سجل لكل إنذار: الثقة وأسبابها، الصلاحية، طبيعة البيانات، القطاعات، المراجعة
        │
        ▼
البروتوكولات  agews/protocols.py    config/protocols.json: إجراء + جهة قائدة + مهلة؛ مهام متابعة وتأكيد التفعيل
        │
        ▼
المخرجات      agews/report.py       site/ (لوحة بأقسام + نشرة) + CAP 1.2 + سجل الإنذارات + متابعة المهام
```

## قرارات تصميم موثقة
| القرار | السبب |
|---|---|
| ERA5 بنموذج ثابت (`models=era5`) | الدمج الافتراضي يكسر تجانس السلسلة بعد 2017 (رطوبة التربة قفزت ×10) |
| SPI لا-معلمي (Gringorten) | بلا مكتبات خارجية، ومتين مع الأصفار في المناخ الجاف |
| شرط استمرار المراقبة شهرين | المعايرة: يقرّب فترات العودة من الأهداف (الأرقام في STATUS.md) |
| التوقع الموسمي يرفع إلى "مراقبة" فقط | مهارته غير مختبرة على العراق |
| SPEI-6 بديل فقط حين يغيب ASIS | `fallback_for` في القاعدة |
| حد أدنى للانحراف = جذر المتوسط (الأوبئة) | بيانات أعداد بواسونية؛ يمنع الإنذارات الكاذبة |
| TLS إلزامي في الموصلات | بيانات تُطلق إنذارات رسمية لا تُسحب عبر قناة غير موثوقة |

## الخطوات التالية المعروفة
- معايرة على بيانات الإنتاج (وزارة الزراعة / الجهاز المركزي للإحصاء).
- متوسطات مكانية لـERA5-Land على الأراضي الزراعية بدل نقطة المركز، وحدود الأقضية.
- واجهة استقبال مؤمّنة (push API) للجهات التي تدفع بياناتها.
- ربط EIS Iraq بعد تجديد الشهادة، وEMPRES-i+ بعد الاتفاق مع البيطرة.
- اختبار مهارة التوقع الموسمي (hindcasts) على العراق.

## بوابة البيانات الوطنية
تُحدَّث بيانات NOGP الوصفية من واجهة REST العامة وتُعرض مستقلة عن مؤشرات الإنذار.
لا تُحوَّل سجلات المرفقات إلى observations إلا بعد مراجعة المخطط والوحدات والتواريخ
والترخيص ومراقبة الجودة. راجع docs/NATIONAL_DATA_GATEWAY.md.

سجل المؤشرات: `config/indicator_registry.json`. صلاحية البيانات: `agews/cache.py` (ملف `.meta.json` بجانب كل ملف Cache: وقت الجمع وآخر بيانات فعلية؛ التوقع المنتهي لا يُستخدم)، وضبط الجودة `agews/qc.py`. سجل المصادر: `config/source_registry.json`، واختبارها `agews/source_probe.py` عبر `probe_sources.py` (النتيجة `data/source_probe.json`). النطاق: `docs/AGRICULTURAL_SCOPE.md`. خارطة الطريق: `docs/ROADMAP.md`.
