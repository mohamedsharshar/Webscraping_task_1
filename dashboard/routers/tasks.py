from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from celery.result import AsyncResult
from tasks.celery_app import celery
from tasks.scraper_tasks import run_spider
from tasks.publisher_tasks import publish_to_woocommerce # <<<--- استيراد المهمة الجديدة
from ..db import database, models

router = APIRouter()

class SpiderTaskRequest(BaseModel):
    spider_name: str

@router.post("/run-spider", status_code=202)
def start_spider_task(task_request: SpiderTaskRequest, db: Session = Depends(database.get_db)):
    """
    نقطة نهاية (Endpoint) لبدء تشغيل عنكبوت Scrapy في الخلفية.
    يقوم الآن بحفظ task_id في قاعدة البيانات.
    """
    spider_name = task_request.spider_name
    if not spider_name:
        raise HTTPException(status_code=400, detail="Spider name is required.")
    
    # بدء المهمة في Celery
    task = run_spider.delay(spider_name=spider_name)
    
    # --- حفظ task_id في قاعدة البيانات ---
    site = db.query(models.Site).filter(models.Site.name == spider_name).first()
    
    if not site:
        site = models.Site(name=spider_name, url="N/A")
        db.add(site)
        db.flush()

    site.last_task_id = task.id
    db.commit()

    return {"message": "Spider task started successfully", "task_id": task.id}

# <<<--- تعديل هنا: إضافة نقطة النهاية الجديدة للنشر ---<<<
@router.post("/publish-to-woocommerce", status_code=202)
def start_woocommerce_publish_task():
    """
    نقطة نهاية (Endpoint) لبدء مهمة المزامنة والنشر إلى WooCommerce.
    """
    task = publish_to_woocommerce.delay()
    return {"message": "WooCommerce publishing task started", "task_id": task.id}


@router.get("/task-status/{task_id}")
def get_task_status(task_id: str):
    """
    نقطة نهاية (Endpoint) للاستعلام عن حالة مهمة Celery.
    """
    task_result = AsyncResult(task_id, app=celery)
    
    result = {
        "task_id": task_id,
        "status": task_result.status,
        "result": task_result.result if task_result.ready() else None
    }
    
    if task_result.status == 'FAILURE':
        result['error'] = str(task_result.info)
    elif task_result.status == 'STARTED' and task_result.info:
        # لعرض الحالة المخصصة من داخل المهمة
        result['meta'] = task_result.info
        
    return result