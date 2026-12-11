# دليل المساهمة – IQ-AgEWS

## البدء
```bash
git clone <رابط المستودع>
cd iq-agews
python3 run.py --all --serve       # أول تشغيل يسحب سجل 1991–الآن (دقائق)
python3 import_asis.py             # أرشيف FAO ASIS (VHI وASI) – طويل، يُستأنف تلقائياً
python3 -m unittest discover -s tests
```
المتطلبات: Python 3.10+ فقط. لا مكتبات خارجية في المحرك. بناء المذكرة المفاهيمية يحتاج Node.js: `cd docs/concept-note && npm install && npm run build`.

## قواعد العمل
- **العتبات والقواعد في `config/`** وليس في الكود. أي تغيير في العتبات يُرفق بنتيجة `python3 calibrate.py`.
- **كل وحدة خطر جديدة** تُضاف في `config/hazards.json` + دالة مؤشر في `agews/indicators.py` (أو موصل في `config/connectors.json`) + اختبار في `tests/`.
- **لا تُعطَّل** فحوص شهادات TLS، ولا تُكتب أسرار في الملفات. الأسرار في متغيرات البيئة.
- **لا تُرفع بيانات حقيقية من الوزارات** إلى المستودع (`inputs/observations.csv`, `inputs/health_weekly.csv`, مجلدات الاستقبال مستثناة في `.gitignore`). البيانات الصحية مجمّعة فقط، بلا بيانات مرضى.
- الواجهة عربية RTL. النصوص الموجهة للمستخدم بالعربية الفصحى.
- شغّل الاختبارات قبل أي دمج.

## البنية
انظر `README.md` و`docs/ARCHITECTURE.md`.

## حالة المشروع
نموذج أولي. العتبات مبدئية وغير معتمدة رسمياً، وملفات CAP تصدر بحالة `Test`.
