# دليل المراجِع: كيف تدقق IQ-AgEWS

[English version below](#reviewer-guide-how-to-audit-iq-agews)

هذا الدليل لمن يريد التحقق من صحة ما تعرضه المنظومة، من الباحثين والجهات والمنظمات. لاختبار الواجهة ببيانات اصطناعية، انظر [دليل الاختبار](TESTING_GUIDE.md).

> **قبل أن تبدأ:** IQ-AgEWS نموذج أولي. عتباتها مبدئية لم تعتمدها الجهات الرسمية، وإنذاراتها ليست رسمية. والمطلوب منك أن تجد ما هو خطأ أو غير موثّق، لا أن تؤكد ما هو صحيح.

- **الموقع:** <https://husseinmishbak.github.io/iq-agews/>
- **صفحة الباحثين:** <https://husseinmishbak.github.io/iq-agews/research.html>
- **الشيفرة:** <https://github.com/HusseinMishbak/iq-agews>

## 1. مراجعة سريعة دون تثبيت (15 دقيقة)

1. **صفحة اليوم:** هل الحالة العامة مفهومة؟ هل تميّز بين "عادي" و"لا بيانات"؟
2. **صفحة المحافظة:**
   - اختر محافظة تعرفها، ثم افتح كل خطر.
   - هل سبب المستوى منطقي؟
   - هل تتفق المؤشرات المعروضة مع ما تعرفه عن الموسم؟
3. **درجة التحقق:** بجانب كل خطر درجة مثل "جزئي" أو "متوسط" أو "ضعيف"، ومعها ملف دليلها. افتح الدليل، وتحقق أن الدرجة لا تبالغ في وصف ما قيس فعلاً.
4. **صفحة المرجع:** هل المسرد يشرح المصطلحات بوضوح؟
5. **صفحة الباحثين:** هل الحدود والتراخيص مذكورة بصدق؟

## 2. تتبّع رقم إلى مصدره

كل رقم في اللوحة له مسار موثّق. مثال: مؤشر SPI-3 لمحافظة نينوى.

| الخطوة | أين | ماذا تتحقق |
|---|---|---|
| 1. القيمة | `data.json` → `data.results[]` حيث `id = "ninawa"` → `hazards.drought.indicators.spi3` | أنها القيمة المعروضة في اللوحة |
| 2. التعريف والطريقة | `research/indicator_registry.json` → `indicators.spi3`: `method_ar` و`code_ref` و`source` | أن الطريقة معيارية، وأن الشيفرة (`agews/indicators.py: standardized_index`) تطبّقها فعلاً |
| 3. العتبة | `research/threshold_register.json`: كل عتبة بمعرّفها وقيمتها وتاريخها وحساسيتها، وحقل `approval` فارغ لأنها غير معتمدة | أن المستوى المعروض يتبع العتبة المسجلة |
| 4. المصدر وترخيصه | `research/source_registry.json` | أن المصدر والترخيص موصوفان بدقة |
| 5. المصدر الأصلي | ERA5-Land من Copernicus، أو ERA5 عبر Open-Meteo | أعد حساب الهطول الشهري للنقطة نفسها (إحداثياتها في `research/governorates.csv`) وقارن |

لقراءة القيمة مباشرة:

```bash
curl -s https://husseinmishbak.github.io/iq-agews/data.json \
  | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; r=next(x for x in d['results'] if x['id']=='ninawa'); print(d['generated'], r['hazards']['drought']['indicators']['spi3'])"
```

**ما يُعد خطأً يستحق البلاغ:**
- قيمة تختلف عن المصدر الأصلي بأكثر من فرق التقريب.
- مستوى لا يتبع عتبته المسجلة.
- طريقة موصوفة لا تطابق الشيفرة.
- ترخيص موصوف خطأً.
- حدّ مهم غير مذكور.

## 3. التحقق من الملفات المنزّلة

لكل ملف في صفحة الباحثين بصمة SHA-256. بعد التنزيل:

```bash
shasum -a 256 monthly_indicators.csv
```

يجب أن تطابق البصمة المنشورة. الملفات تُعاد كتابتها مع كل تشغيل يومي، لذا تُحفظ لقطة ثابتة من الحزمة لكل يوم في [الأرشيف](https://husseinmishbak.github.io/iq-agews/archive/)، مع بيان بصمات ملفاتها. استشهد برابط لقطة اليوم الذي حلّلته وبصمتها، ولا تتغير اللقطة بعد نشرها.

## 4. إعادة الإنتاج على جهازك

المتطلبات: Python 3.10 أو أحدث، دون مكتبات إضافية.

```bash
git clone https://github.com/HusseinMishbak/iq-agews.git
cd iq-agews
python3 check.py                          # جاهزية الجهاز، دون إنترنت
python3 -m unittest discover -s tests     # كل الاختبارات، دون إنترنت
python3 sandbox.py --serve                # سيناريوهات اصطناعية بنتائج متوقعة معروفة
python3 run.py --only ninawa              # بناء حقيقي لمحافظة واحدة من المصادر المفتوحة (يحتاج إنترنت)
```

- **المصادر المفتوحة:** البناء الحقيقي يجلب بياناته منها مباشرة. ERA5-Land من Copernicus يحتاج مفتاحاً مجانياً، وإن غاب تُحسب المحافظة من ERA5 عبر Open-Meteo.
- **فروق متوقعة:** قد تختلف نتيجتك قليلاً عن المنشور إذا حدّث المصدر بياناته بعد تشغيلنا.
- **تحقق الأداء:** نتائج التحقق التاريخي في `docs/reports/` وملفات `config/*_verification.json`، ولكلٍّ سكربت يعيد حسابه، مثل `verify_frost_dust.py` و`verify_horizon.py`.

## 5. كيف تبلّغ عن ملاحظة

افتح بلاغاً جديداً من <https://github.com/HusseinMishbak/iq-agews/issues/new/choose> واختر النموذج المناسب:

| النموذج | متى |
|---|---|
| رقم أو مستوى أشك فيه | قيمة أو مستوى أو درجة تحقق لا تتفق مع المصدر أو مع الواقع |
| خطأ في النص أو الترجمة | صياغة مضللة أو ترجمة خاطئة بالعربية أو الإنجليزية |
| مصدر بيانات أفضل | مصدر رسمي أو أدق، أو ترخيص موصوف خطأً |
| الإبلاغ عن خلل | عطل تقني قابل لإعادة الإنتاج |

- **للأسئلة العامة:** استخدم [النقاشات](https://github.com/HusseinMishbak/iq-agews/discussions).
- **الخصوصية:** لا ترفق بيانات شخصية، ولا ملفات حكومية مقيدة، ولا مفاتيح وصول.
- **الحساب:** البلاغ عام ويحتاج حساباً على GitHub.

## 6. ما يحدث بعد البلاغ

- يُراجَع البلاغ ويوسم.
- إن ثبت الخطأ، يُصحَّح في طلب دمج يشير إلى البلاغ، ويُغلق البلاغ بتعليق يذكر التصحيح.
- تغيير أي عتبة عاملة لا يتم بناءً على بلاغ وحده: يُسجَّل في سجل العتبات، وينتظر قرار الجهة المختصة.

---

# Reviewer guide: how to audit IQ-AgEWS

This guide is for researchers, agencies and organisations who want to check what the system shows. To test the interface with synthetic data, see the [testing guide](TESTING_GUIDE.md) (Arabic).

> **Before you start:** IQ-AgEWS is a prototype. Its thresholds are provisional and not approved by official agencies, and its warnings are not official. We ask you to find what is wrong or undocumented, not to confirm what is right.

- **Site:** <https://husseinmishbak.github.io/iq-agews/>
- **Research page:** <https://husseinmishbak.github.io/iq-agews/research.html>
- **Code:** <https://github.com/HusseinMishbak/iq-agews>

## 1. Quick review without installing anything (15 minutes)

1. **Today view:** is the overall status clear? Does it separate "normal" from "no data"?
2. **Governorate view:**
   - Pick a governorate you know, then open each hazard.
   - Does the reason for the level make sense?
   - Do the indicators match what you know of the season?
3. **Verification grade:** each hazard carries a grade such as "partial", "moderate" or "weak", with its evidence file. Open the evidence and check that the grade does not overstate what was measured.
4. **Reference view:** does the glossary explain the terms clearly?
5. **Research page:** are the limitations and licences stated honestly?

## 2. Trace a number to its source

Every number on the dashboard has a documented path. Example: SPI-3 for Nineveh.

| Step | Where | What to check |
|---|---|---|
| 1. Value | `data.json` → `data.results[]` with `id = "ninawa"` → `hazards.drought.indicators.spi3` | It is the value shown on the dashboard |
| 2. Definition and method | `research/indicator_registry.json` → `indicators.spi3`: `method_ar`, `code_ref`, `source` | The method is standard, and the code (`agews/indicators.py: standardized_index`) implements it |
| 3. Threshold | `research/threshold_register.json`: every threshold with its id, value, date and sensitivity. `approval` is empty because none is approved | The level shown follows the registered threshold |
| 4. Source and licence | `research/source_registry.json` | Source and licence are described accurately |
| 5. Original source | ERA5-Land from Copernicus, or ERA5 through Open-Meteo | Recompute monthly rainfall for the same point (coordinates in `research/governorates.csv`) and compare |

Read the value directly with the `curl` command in the Arabic section above.

**What counts as an error worth reporting:**
- A value that differs from the original source by more than rounding.
- A level that does not follow its registered threshold.
- A described method that does not match the code.
- A licence described wrongly.
- An important limitation left out.

## 3. Check downloaded files

Every file on the research page has a SHA-256 fingerprint. After downloading, run `shasum -a 256 <file>`; the result must match the published one. Files are rewritten on every daily run, so a fixed snapshot of the package is kept for each day in the [archive](https://husseinmishbak.github.io/iq-agews/archive/), with a manifest of its file fingerprints. Cite the link and fingerprint of the snapshot you analysed; a snapshot never changes after publication.

## 4. Reproduce on your machine

Python 3.10 or later, with no extra packages. Use the commands in the Arabic section above:
- `check.py` and the test suite run offline.
- `sandbox.py --serve` serves synthetic scenarios with known expected results.
- `run.py --only ninawa` does a real build of one governorate from open sources. It needs internet. ERA5-Land from Copernicus needs a free key; without one, the governorate is computed from ERA5 through Open-Meteo.

Your result may differ slightly if a source revised its data after our run. Historical verification results are in `docs/reports/` and `config/*_verification.json`, each with a script that recomputes it.

## 5. How to report

Open a new issue at <https://github.com/HusseinMishbak/iq-agews/issues/new/choose> and pick a form:
- **Doubtful number or level:** a value, level or verification grade that disagrees with the source or with reality.
- **Text or translation error:** misleading wording or a wrong Arabic or English translation.
- **Better data source:** an official or more accurate source, or a licence described wrongly.
- **Bug report:** a reproducible technical fault.

General questions go to [Discussions](https://github.com/HusseinMishbak/iq-agews/discussions). Do not attach personal data, restricted government files or access keys. Issues are public and need a GitHub account.

## 6. What happens next

- Each report is reviewed and labelled.
- A confirmed error is fixed in a pull request that references the issue, and the issue is closed with a comment describing the fix.
- A working threshold is never changed on a report alone: it goes into the threshold register and waits for the competent agency's decision.
