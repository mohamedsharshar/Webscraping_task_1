import os
import sys

# Add project root to sys.path to fix multiprocessing import issues
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from celery import Celery

# عنوان وسيط الرسائل (Redis)
BROKER_URL = 'redis://localhost:6379/0'

# عنوان الواجهة الخلفية للنتائج
RESULT_BACKEND_URL = 'redis://localhost:6379/1'

# <<<--- التعديل هنا: إضافة وحدة مهام النشر ---<<<
celery = Celery('tasks',
                broker=BROKER_URL,
                backend=RESULT_BACKEND_URL,
                include=['tasks.scraper_tasks', 'tasks.publisher_tasks']) # <-- هذا هو السطر الجديد

# لم نعد بحاجة إلى autodiscover_tasks
# celery.autodiscover_tasks(['tasks'])

# اسم المنطقة الزمنية
celery.conf.timezone = 'UTC'

# إعدادات إضافية
celery.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    broker_connection_retry_on_startup=True,
)