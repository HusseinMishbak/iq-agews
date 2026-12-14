# دليل بيانات الباحثين (IQ-AgEWS)

[English version below](#research-data-guide-iq-agews)

حزمة ملفات CSV تُبنى مع كل تشغيل في `site/research/`، وتُعرض في صفحة `research.html`. القيم هي نفسها التي تحسبها اللوحة.

> **الترخيص:** البيانات المشتقة التي تنتجها المنظومة منشورة بترخيص [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) منذ 2026-12-14: يجوز استخدامها وإعادة نشرها بشرط ذكر المصدر. ويبقى لكل مصدر أصلي ترخيصه المذكور في `data_dictionary.csv`، ولا يشمل الترخيص البيانات المستثناة أدناه. الشيفرة بترخيص Apache-2.0.

## الملفات
| الملف | المحتوى |
|---|---|
| `monthly_indicators.csv` | مؤشرات الجفاف والمياه ومستوى الجفاف لكل محافظة وكل شهر مكتمل منذ 1991 |
| `levels_current.csv` | مستوى كل خطر في آخر تشغيل |
| `indicators_current.csv` | قيم المؤشرات في آخر تشغيل |
| `alerts_log.csv` | سجل تغيّر المستويات |
| `governorates.csv` | إحداثيات نقطة كل محافظة، ومصدر سلسلتها المناخية ورطوبة تربتها |
| `data_dictionary.csv` | معنى كل عمود ووحدته ومصدره وترخيص مصدره وحدوده |
| ملفات JSON | سجل المؤشرات والمصادر والعتبات، ونتائج التحقق |

## حدود يجب ذكرها عند الاستخدام
- **نقطة واحدة لكل محافظة** لسلسلة ERA5-Land (خلية نحو 9 كم)، ونقطة واحدة على النهر لسلسلة GloFAS. لا تمثل المحافظة كلها. رطوبة التربة وCHIRPS محسوبتان على نقاط من الأراضي الزراعية حيث توفرت، والعمود `soil_moisture_source` يبين ذلك.
- **العتبات مبدئية**، ولم تعتمدها أي جهة رسمية. المستويات نتيجة لها.
- **البيانات غير رسمية**، ولا تحل محل بيانات هيئة الأنواء الجوية أو الوزارات.
- **إعادة تحليل ونماذج، لا قياسات محطات.** تصريف GloFAS محاكاة لا تمثل تشغيل السدود.
- **SPI وSPEI لا-معلميان** (ترتيب تجريبي بصيغة Gringorten) مقابل 1991–2020، فالقيم القصوى محدودة بطول السجل: نحو ±2.1 داخل فترة الأساس، ونحو ±2.9 خارجها. قيم أشهر فترة الأساس جزء من العينة نفسها.
- **الخلية الفارغة** تعني أن القيمة غير محسوبة: سجل ناقص، أو موسم جاف مناخياً متوسطه أقل من 10 مم في حالة SPI. لا تعني صفراً.
- **السلسلة تُعاد مع كل تشغيل.** قد تتغير آخر الأشهر حين تُنقّح المصادر (العمود `chirps_prelim`). اذكر تاريخ البناء وبصمة الملف عند الاستشهاد.

## ما لا تتضمنه الحزمة
- القيم الخام من FAO ASIS وWaPOR: ترخيص إعادة نشرها لم يُتحقق منه. مستوى الجفاف يستند إلى VHI وASI ضمن أدلة أخرى، فإعادة حسابه كاملاً تحتاج بياناتهما من FAO مباشرة.
- قيم بلاغات الجهات (الملوحة، والآفات، والأمراض الحيوانية، وخزين السدود)، ومستويا الملوحة والأمراض الحيوانية. مستوى الآفات منشور، وهو مشتق من البلاغات.

## نسب المصادر
يُذكر مع أي استخدام: ERA5-Land وGloFAS وCAMS من Copernicus، وCHIRPS v3 من Climate Hazards Center (UCSB)، وOpen-Meteo، وNASA FIRMS وGPM IMERG حيث استُخدمت. التراخيص في `data_dictionary.csv`.

> تحتوي على معلومات معدّلة من خدمات Copernicus. لا تتحمل المفوضية الأوروبية ولا ECMWF مسؤولية أي استخدام لها.

## الاستشهاد وإعادة الإنتاج
صيغة الاستشهاد في `CITATION.cff`. لبناء الحزمة من البيانات المخزنة: `python3 run.py --offline --all`.

---

# Research data guide (IQ-AgEWS)

CSV files built on every run into `site/research/` and listed on `research.html`. The values are the ones the dashboard computes.

> **Licence:** the derived data produced by the system are published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) from 2026-12-14: you may use and redistribute them with attribution. Each original source keeps its own licence, listed in `data_dictionary.csv`, and the licence does not cover the excluded data below. The code is under Apache-2.0.

## Files
| File | Content |
|---|---|
| `monthly_indicators.csv` | Drought and water indicators and the drought level, per governorate and complete month since 1991 |
| `levels_current.csv` | Level of each hazard in the latest run |
| `indicators_current.csv` | Indicator values in the latest run |
| `alerts_log.csv` | Log of level changes |
| `governorates.csv` | Coordinates of each governorate's point, and the source of its climate and soil-moisture series |
| `data_dictionary.csv` | Meaning, unit, source, source licence and limits of each column |
| JSON files | Indicator, source and threshold registers, and verification results |

## Limits to state when you use the data
- **There is one point per governorate** for ERA5-Land (a cell of about 9 km) and one river point for GloFAS. They do not represent the whole governorate. Soil moisture and CHIRPS are computed over cropland points where available; `soil_moisture_source` says which.
- **Thresholds are provisional** and no authority has approved them. The levels depend on them.
- **The data are unofficial** and do not replace data from the meteorological organisation or the ministries.
- **They are reanalysis and model output, not station measurements.** GloFAS discharge is simulated and does not represent dam operation.
- **SPI and SPEI are non-parametric** (empirical rank, Gringorten) against 1991–2020, so extremes are capped by record length: about ±2.1 inside the base period and ±2.9 outside it. Base-period months are part of their own sample.
- **An empty cell** means not computed: an incomplete record or, for SPI, a climatologically dry season averaging under 10 mm. It does not mean zero.
- **The series is rebuilt on every run.** Recent months can change as sources are revised (`chirps_prelim`). Cite the build date and the file checksum.

## Not included
- Raw FAO ASIS and WaPOR values: redistribution terms are not yet verified. The drought level uses VHI and ASI among other evidence, so recomputing it in full needs those data from FAO directly.
- Values reported by agencies (salinity, pests, animal disease, reservoir storage), and the salinity and animal disease levels. The pest level is included; it is derived from agency reports.

## Source attribution
Credit with any use: ERA5-Land, GloFAS and CAMS from Copernicus; CHIRPS v3 from the Climate Hazards Center (UCSB); Open-Meteo; and NASA FIRMS and GPM IMERG where used. Licences are in `data_dictionary.csv`.

> Contains modified Copernicus service information. Neither the European Commission nor ECMWF is responsible for any use that may be made of it.

## Citation and reproduction
The citation is in `CITATION.cff`. To build the package from cached data: `python3 run.py --offline --all`.
