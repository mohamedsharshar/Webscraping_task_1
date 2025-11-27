import os
from dotenv import load_dotenv
load_dotenv() # هذا السطر يقرأ ملف .env ويحمل متغيراته

from types import SimpleNamespace
from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func 
from scrapy.utils.project import get_project_settings
from scrapy.spiderloader import SpiderLoader
from celery.result import AsyncResult
from .db import database, models
from .routers import tasks
from tasks.celery_app import celery

models.Base.metadata.create_all(bind=database.engine)

app = FastAPI()

app.include_router(tasks.router, prefix="/api", tags=["Tasks"])

app.mount("/static", StaticFiles(directory="dashboard/static"), name="static")
templates = Jinja2Templates(directory="dashboard/templates")


def get_available_spiders():
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    scraper_project_path = os.path.join(project_root, 'scraper')
    original_cwd = os.getcwd()
    try:
        os.chdir(scraper_project_path)
        settings = get_project_settings()
        loader = SpiderLoader(settings)
        return sorted(loader.list())
    finally:
        os.chdir(original_cwd)

@app.get("/", response_class=HTMLResponse)
def read_root(request: Request, db: Session = Depends(database.get_db)):
    """
    يعرض لوحة التحكم الرئيسية مع الحالة الحية للمهام عند تحميل الصفحة.
    """
    available_spiders = get_available_spiders()
    db_sites = db.query(models.Site).all()
    db_sites_map = {site.name: site for site in db_sites}

    sites_with_stats = []
    active_sites_count = 0
    
    STATUS_MAP = {
        'PENDING': 'قيد الانتظار',
        'STARTED': 'قيد التشغيل',
        'SUCCESS': 'خامل', # سنعتبر النجاح كخمول للعرض
        'FAILURE': 'فشل',
        'REVOKED': 'تم الإلغاء',
        'IDLE': 'خامل' # حالتنا الافتراضية
    }

    for spider_name in available_spiders:
        site_in_db = db_sites_map.get(spider_name)
        product_count = 0
        initial_status = 'IDLE'
        task_id = None

        if site_in_db:
            product_count = db.query(func.count(models.Product.id)).filter(models.Product.site_id == site_in_db.id).scalar()
            site_obj = site_in_db
            task_id = site_in_db.last_task_id
            
            if task_id:
                task_result = AsyncResult(task_id, app=celery)
                task_status = task_result.status
                if task_status in ['PENDING', 'STARTED']:
                    initial_status = task_status

            if site_in_db.is_active:
                active_sites_count += 1
        else:
            site_obj = SimpleNamespace(name=spider_name, is_active=True, last_task_id=None)
            active_sites_count += 1

        sites_with_stats.append({
            "site": site_obj, 
            "product_count": product_count,
            "last_task_id": task_id,
            "initial_status": initial_status,
            "initial_status_display": STATUS_MAP.get(initial_status, 'خامل')
        })

    total_products = db.query(func.count(models.Product.id)).scalar()

    context = {
        "request": request,
        "sites_list_with_stats": sites_with_stats,
        "total_products": total_products,
        "active_sites_count": active_sites_count,
    }
    
    return templates.TemplateResponse("main_dashboard.html", context)

@app.get("/products", response_class=HTMLResponse)
def get_all_products(request: Request, db: Session = Depends(database.get_db)):
    products = db.query(models.Product).order_by(models.Product.id.desc()).all()
    return templates.TemplateResponse("products.html", {"request": request, "products_list": products})