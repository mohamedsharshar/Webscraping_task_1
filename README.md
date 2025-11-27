# AlmadaScraper — تشغيل الداشبورد وسبايدر Electric House

الملف هذا يشرح خطوات تشغيل لوحة التحكم (FastAPI) وعامل Celery لتشغيل سبايدر `electric_house` محلياً.

متطلبات سريعة:
- Python 3.10+ مثبت و`python` قابل للاستدعاء من PowerShell.
- Docker (موصى به لتشغيل Redis) أو Redis مثبت محلياً.

خطوات سريعة (PowerShell):

1) افتح PowerShell في جذر المشروع:
```powershell
cd 'C:\Users\20100\Downloads\AlmadaScraper'
```

2) أنشئ وفعّل بيئة افتراضية وثبت الاعتماديات:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

3) شغّل Redis (باستخدام Docker — موصى):
```powershell
docker run -d --name redis -p 6379:6379 redis:7
```

4) تشغيل خادم الداشبورد (نافذة PowerShell 1):
```powershell
cd 'C:\Users\20100\Downloads\AlmadaScraper'
.\.venv\Scripts\Activate.ps1
uvicorn dashboard.main:app --reload --host 127.0.0.1 --port 8000
```

5) تشغيل عامل Celery (نافذة PowerShell 2):
```powershell
cd 'C:\Users\20100\Downloads\AlmadaScraper'
.\.venv\Scripts\Activate.ps1
celery -A tasks.celery_app.celery worker --loglevel=info
```

6) ابدأ السبايدر من الواجهة أو عبر طلب POST (مثال PowerShell):
```powershell
$body = @{ spider_name = "electric_house" } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/run-spider -Method Post -Body $body -ContentType "application/json"
```

بديل لتجربة السبايدر مباشرة (بدون Celery):
```powershell
cd 'C:\Users\20100\Downloads\AlmadaScraper\scraper'
.\.venv\Scripts\Activate.ps1
scrapy crawl electric_house -o electric_house_output.json
```

ملاحظات:
- بعض محددات CSS/XPath في `scraper/scraper_project/spiders/electric_house_scrapy.py` قد تحتاج تعديل بناءً على البنية الحقيقية للموقع.
- إذا أردت أن أحاول تشغيل أي شيء هنا، أخبرني أي جزء تريد أن أشغّله (لكن تشغيل الخدمات يعتمد على وجود Redis وبيئة Python على هذا الجهاز).
