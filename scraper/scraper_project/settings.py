# scraper/scraper_project/settings.py

# Scrapy settings for scraper_project project
#
# For simplicity, this file contains only settings considered important or
# commonly used. You can find more settings consulting the documentation:
#
#     https://docs.scrapy.org/en/latest/topics/settings.html
#     https://docs.scrapy.org/en/latest/topics/downloader-middleware.html
#     https://docs.scrapy.org/en/latest/topics/spider-middleware.html

# PostgreSQL Database Settings
DATABASE = {
    'drivername': 'postgresql',
    'host': 'localhost',
    'port': '5432',
    'username': 'postgres',
    'password': 'root',  # غيّرها!
    'database': 'scraper_db'
}

BOT_NAME = "scraper_project"

SPIDER_MODULES = ["scraper_project.spiders"]
NEWSPIDER_MODULE = "scraper_project.spiders"


# Crawl responsibly by identifying yourself (and your website) on the user-agent
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Safari/537.36"

# Obey robots.txt rules
ROBOTSTXT_OBEY = False

# Configure a delay for requests for the same website (default: 0)
DOWNLOAD_DELAY = 2
# The download delay setting will honor only one of:
CONCURRENT_REQUESTS_PER_DOMAIN = 1  # طلب واحد لكل دومين في نفس الوقت
CONCURRENT_REQUESTS = 1  # تقليل العدد الكلي للطلبات المتزامنة

# Memory management settings
MEMUSAGE_ENABLED = True
MEMUSAGE_LIMIT_MB = 2048  # 2GB حد أقصى
MEMUSAGE_WARNING_MB = 1536  # تحذير عند 1.5GB
MEMUSAGE_CHECK_INTERVAL_SECONDS = 60  # فحص كل دقيقة

# معالجة البيانات على دفعات
CONCURRENT_ITEMS = 25  # معالجة 25 منتج كحد أقصى في نفس الوقت
REACTOR_THREADPOOL_MAXSIZE = 8  # تقليل عدد الخيوط

# DNS Cache للتقليل من استهلاك الموارد
DNSCACHE_ENABLED = True
DNSCACHE_SIZE = 1000

# Configure item pipelines
# See https://docs.scrapy.org/en/latest/topics/item-pipeline.html
ITEM_PIPELINES = {
   "scraper_project.pipelines.PostgresPipeline": 300,
   # تعطيل AIPipeline مؤقتاً لحد ما نضيف DEEPSEEK_API_KEY
   # "scraper_project.ai_pipeline.AIPipeline": 400,
}

# Selenium Configuration - Custom Middleware
DOWNLOADER_MIDDLEWARES = {
    'scraper_project.selenium_middleware.SeleniumMiddleware': 800
}

# Enable and configure the AutoThrottle extension (disabled by default)
# See https://docs.scrapy.org/en/latest/topics/autothrottle.html
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 5
AUTOTHROTTLE_MAX_DELAY = 60
AUTOTHROTTLE_TARGET_CONCURRENCY = 1.0
AUTOTHROTTLE_DEBUG = True # Set to False in production if logs are too noisy

# Set settings whose default value is deprecated to a future-proof value
REQUEST_FINGERPRINTER_IMPLEMENTATION = "2.7"
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
FEED_EXPORT_ENCODING = "utf-8"

# تم إزالة Playwright - نستخدم requests مباشرة لمتابعة redirects
# تم نقل CONCURRENT_REQUESTS و DOWNLOAD_DELAY للأعلى


# --- <<< بداية قسم إعدادات Selenium >>> ---

# 1. تفعيل Selenium Middleware
# تعليق مؤقت لحد ما نثبت scrapy-selenium
# DOWNLOADER_MIDDLEWARES = {
#    'scrapy_selenium.SeleniumMiddleware': 800
# }

# 2. إعداد Selenium لاستخدام webdriver-manager لإدارة chromedriver تلقائياً
# تأكد من تثبيت المكتبة أولاً: pip install webdriver-manager
try:
    from webdriver_manager.chrome import ChromeDriverManager

    SELENIUM_DRIVER_NAME = 'chrome'
    # سيقوم هذا السطر بتنزيل وإعداد chromedriver تلقائياً عند الحاجة
    SELENIUM_DRIVER_EXECUTABLE_PATH = ChromeDriverManager().install()
    SELENIUM_DRIVER_ARGUMENTS = [
        '--headless',           # تشغيل المتصفح في الخلفية بدون واجهة رسومية
        '--no-sandbox',         # مطلوب للتشغيل في بيئات مثل Docker أو Linux servers
        '--disable-dev-shm-usage', # التغلب على مشاكل الموارد المحدودة
        '--disable-gpu',        # تعطيل تسريع الـ GPU، ضروري في وضع --headless
        f'user-agent={USER_AGENT}' # استخدام نفس User-Agent المحدد أعلاه
    ]
except ImportError:
    import logging
    logging.warning("webdriver-manager is not installed. Selenium middleware might fail.")
    logging.warning("Please run: pip install webdriver-manager")

# --- <<< نهاية قسم إعدادات Selenium >>> ---
# PostgreSQL Database Settings
