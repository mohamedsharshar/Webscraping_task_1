# scraper_project/selenium_middleware.py
"""
Custom Selenium Middleware for Scrapy
يعمل مع Selenium 4.x الحديث
"""

from scrapy import signals
from scrapy.http import HtmlResponse
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import time
import logging


class SeleniumMiddleware:
    """Middleware مخصص لاستخدام Selenium مع Scrapy"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.driver = None
        
    @classmethod
    def from_crawler(cls, crawler):
        middleware = cls()
        crawler.signals.connect(middleware.spider_opened, signal=signals.spider_opened)
        crawler.signals.connect(middleware.spider_closed, signal=signals.spider_closed)
        return middleware
    
    def spider_opened(self, spider):
        """تهيئة Selenium عند فتح السبايدر"""
        self.logger.info("🚀 تهيئة Selenium Chrome Driver...")
        
        # إعداد خيارات Chrome
        chrome_options = Options()
        chrome_options.add_argument('--headless')  # التشغيل بدون واجهة
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # تثبيت وإعداد Chrome Driver تلقائياً
        try:
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.driver.set_page_load_timeout(30)
            self.logger.info("✅ تم تهيئة Selenium بنجاح")
        except Exception as e:
            self.logger.error(f"❌ خطأ في تهيئة Selenium: {e}")
            self.driver = None
    
    def spider_closed(self, spider):
        """إغلاق Selenium عند إغلاق السبايدر"""
        if self.driver:
            self.logger.info("🔒 إغلاق Selenium Driver...")
            self.driver.quit()
    
    def process_request(self, request, spider):
        """معالجة الطلبات التي تحتاج Selenium"""
        
        # فقط الطلبات التي تحتوي على meta['use_selenium'] = True
        if not request.meta.get('use_selenium', False):
            return None
        
        if not self.driver:
            self.logger.error("❌ Selenium Driver غير متاح")
            return None
        
        try:
            self.logger.info(f"🌐 فتح الصفحة بـ Selenium: {request.url}")
            
            # فتح الصفحة
            self.driver.get(request.url)
            
            # الانتظار المحدد في meta أو 3 ثواني افتراضياً
            wait_time = request.meta.get('selenium_wait', 3)
            time.sleep(wait_time)
            
            # الحصول على محتوى الصفحة
            body = self.driver.page_source.encode('utf-8')
            
            # إنشاء response يحتوي على driver للوصول إليه في callback
            response = HtmlResponse(
                url=request.url,
                body=body,
                encoding='utf-8',
                request=request
            )
            
            # إضافة driver إلى meta للاستخدام في callback
            response.meta['driver'] = self.driver
            
            self.logger.info(f"✅ تم تحميل الصفحة بنجاح ({len(body)} bytes)")
            
            return response
            
        except Exception as e:
            self.logger.error(f"❌ خطأ في Selenium: {e}")
            return None
