import scrapy

class ProductItem(scrapy.Item):
    """
    هذا الكلاس يحدد هيكل البيانات الذي نتوقع سحبه لكل منتج.
    """
    
    name_ar = scrapy.Field()
    name_en = scrapy.Field()
    short_description_ar = scrapy.Field()
    short_description_en = scrapy.Field()
    long_description_ar = scrapy.Field()
    long_description_en = scrapy.Field()
    
    sku = scrapy.Field()
    composite_sku = scrapy.Field()
    
    # حقول الفئات
    main_category_ar = scrapy.Field()
    main_category_en = scrapy.Field()
    sub_category_ar = scrapy.Field()
    sub_category_en = scrapy.Field()
    sub_sub_category_ar = scrapy.Field()
    sub_sub_category_en = scrapy.Field()
    
    brand_ar = scrapy.Field()
    brand_en = scrapy.Field()
    
    weight = scrapy.Field()
    price = scrapy.Field()
    stock_quantity = scrapy.Field()
    stock_status = scrapy.Field()
    
    thumbnail_url = scrapy.Field()
    attachment_urls = scrapy.Field()
    video_url = scrapy.Field()
    gallery_images = scrapy.Field()

    product_url = scrapy.Field()
    image_urls = scrapy.Field()
    spider_name = scrapy.Field()
    
    # ✅ الحقول الإضافية المطلوبة للـ pipelines
    product_id = scrapy.Field()  # هيتحط من PostgresPipeline
    database_save_failed = scrapy.Field()  # flag للأخطاء
