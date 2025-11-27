import os
import sys
import subprocess
import logging

# Add project root to sys.path BEFORE any other imports
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from tasks.celery_app import celery

@celery.task(name='tasks.run_spider', bind=True)
def run_spider(self, spider_name: str):
    """
    مهمة Celery لتشغيل عنكبوت Scrapy باستخدام subprocess.
    """
    try:
        self.update_state(state='STARTED', meta={'spider_name': spider_name})

        # Get project root and scraper path
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        scraper_project_path = os.path.join(project_root, 'scraper')
        venv_python = os.path.join(project_root, '.venv', 'Scripts', 'python.exe')
        
        # Use subprocess instead of multiprocessing to avoid pickle issues
        cmd = [
            venv_python,
            '-m', 'scrapy',
            'crawl',
            spider_name
        ]
        
        logging.info(f"Starting spider '{spider_name}'...")
        
        # Run the spider using subprocess without capturing output (real-time logs)
        result = subprocess.run(
            cmd,
            cwd=scraper_project_path,
            env={**os.environ, 'PYTHONPATH': project_root}
        )
        
        if result.returncode == 0:
            logging.info(f"Spider '{spider_name}' finished successfully.")
            return f"Spider '{spider_name}' finished successfully."
        else:
            logging.error(f"Spider '{spider_name}' failed with return code: {result.returncode}")
            raise Exception(f"Spider '{spider_name}' failed with return code {result.returncode}. Check worker logs.")
            
    except Exception as e:
        logging.error(f"Celery task failed for spider {spider_name}: {e}")
        raise