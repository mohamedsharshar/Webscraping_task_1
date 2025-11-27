import os
import sys
from dotenv import load_dotenv
load_dotenv() # هذا السطر يقرأ ملف .env ويحمل متغيراته

# هذه الخطوة لا تزال حاسمة لضمان أن 'tasks' و 'dashboard' يمكن العثور عليهما
project_root = os.path.dirname(os.path.abspath(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# الآن فقط نقوم باستيراد تطبيق Celery
from tasks.celery_app import celery

if __name__ == '__main__':
    celery.start(argv=sys.argv[1:])