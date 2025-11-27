import logging
from tasks.celery_app import celery
from publishers.woocommerce_publisher import WooCommercePublisher

@celery.task(name='tasks.publish_to_woocommerce', bind=True)
def publish_to_woocommerce(self):
    """
    مهمة Celery لتشغيل المزامنة مع WooCommerce.
    """
    try:
        self.update_state(state='STARTED', meta={'status': 'Initializing publisher...'})
        
        publisher = WooCommercePublisher()
        
        self.update_state(state='STARTED', meta={'status': 'Syncing products...'})
        result_message = publisher.sync_products()
        
        return result_message

    except Exception as e:
        logging.error(f"Celery task 'publish_to_woocommerce' failed: {e}", exc_info=True)
        # رفع الاستثناء مرة أخرى سيجعل حالة المهمة "FAILURE" تلقائيًا
        raise