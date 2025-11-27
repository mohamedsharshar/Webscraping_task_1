// قاموس لترجمة حالات Celery إلى نصوص عربية مفهومة
const STATUS_MAP = {
    'PENDING': 'قيد الانتظار',
    'STARTED': 'قيد التشغيل',
    'SUCCESS': 'خامل', // سنعتبر النجاح كخمول للعرض
    'FAILURE': 'فشل',
    'REVOKED': 'تم الإلغاء',
    'IDLE': 'خامل' // حالتنا الافتراضية
};

// --- دالة لمراقبة حالة المهمة ---
function pollTaskStatus(taskId, onUpdate, onFinal) {
    const interval = setInterval(async () => {
        try {
            const response = await fetch(`/api/task-status/${taskId}`);
            if (!response.ok) {
                throw new Error(`Server responded with status: ${response.status}`);
            }
            const data = await response.json();

            // استدعاء دالة التحديث مع البيانات الجديدة
            onUpdate(data);

            // التحقق إذا كانت المهمة قد انتهت
            if (data.status === 'SUCCESS' || data.status === 'FAILURE' || data.status === 'REVOKED') {
                clearInterval(interval);
                onFinal(data);
            }
        } catch (error) {
            console.error('Error polling task status:', error);
            clearInterval(interval);
            const errorData = { status: 'FAILURE', result: `Error polling status: ${error.message}` };
            onFinal(errorData);
        }
    }, 2000); // التحقق كل ثانيتين
}

// --- دالة تشغيل العناكب (Spider) ---
async function runSpider(spiderName) {
    const button = document.getElementById(`button-${spiderName}`);
    const statusCell = document.getElementById(`status-${spiderName}`);

    // تعطيل الزر وتغيير المحتوى
    button.disabled = true;
    button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> <span>جاري البدء...</span>';
    statusCell.textContent = 'جاري البدء...';

    try {
        const response = await fetch('/api/run-spider', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ spider_name: spiderName }),
        });

        if (!response.ok) throw new Error('Failed to start spider task.');
        
        const data = await response.json();
        const taskId = data.task_id;
        
        // تحديث data-task-id في الصف
        const row = document.getElementById(`site-row-${spiderName}`);
        row.dataset.taskId = taskId;

        pollTaskStatus(
            taskId,
            // دالة onUpdate (تُستدعى مع كل تحديث)
            (updateData) => {
                const displayStatus = STATUS_MAP[updateData.status] || updateData.status;
                statusCell.textContent = displayStatus;
                button.innerHTML = `<i class="fas fa-spinner fa-spin"></i> <span>${displayStatus}</span>`;
            },
            // دالة onFinal (تُستدعى عند انتهاء المهمة)
            (finalData) => {
                const finalStatus = STATUS_MAP[finalData.status] || 'خامل';
                statusCell.textContent = finalStatus;
                button.disabled = false;
                button.innerHTML = '<i class="fas fa-play"></i> <span>تشغيل</span>';

                // تحديث عدد المنتجات بعد النجاح
                if (finalData.status === 'SUCCESS') {
                    // يمكنك إضافة منطق لتحديث عدد المنتجات هنا، مثلاً بإعادة تحميل الصفحة
                    // location.reload();
                }
            }
        );

    } catch (error) {
        console.error('Error running spider:', error);
        statusCell.textContent = 'فشل في البدء';
        button.disabled = false;
        button.innerHTML = '<i class="fas fa-play"></i> <span>تشغيل</span>';
    }
}


// <<<--- تعديل هنا: إضافة دالة تشغيل النشر إلى WooCommerce ---<<<
async function startWooCommerceSync() {
    const button = document.getElementById('publish-wc-button');
    const statusDiv = document.getElementById('publish-wc-status');

    button.disabled = true;
    button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> <span>جاري البدء...</span>';
    statusDiv.innerHTML = '<strong>الحالة:</strong> جاري بدء مهمة النشر...';

    try {
        const response = await fetch('/api/publish-to-woocommerce', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
        });

        if (!response.ok) throw new Error('Failed to start publishing task.');

        const data = await response.json();
        const taskId = data.task_id;

        pollTaskStatus(
            taskId,
            // onUpdate
            (updateData) => {
                const displayStatus = STATUS_MAP[updateData.status] || updateData.status;
                let metaStatus = '';
                if (updateData.meta && updateData.meta.status) {
                    metaStatus = ` (${updateData.meta.status})`;
                }
                statusDiv.innerHTML = `<strong>الحالة:</strong> ${displayStatus}${metaStatus}`;
                button.innerHTML = `<i class="fas fa-spinner fa-spin"></i> <span>${displayStatus}</span>`;
            },
            // onFinal
            (finalData) => {
                let finalMessage = "الحالة: خامل";
                if (finalData.status === 'SUCCESS') {
                    finalMessage = `<strong>الحالة:</strong> اكتملت بنجاح! <br> ${finalData.result || ''}`;
                } else if (finalData.status === 'FAILURE') {
                    finalMessage = `<strong>الحالة:</strong> فشلت المهمة. <br> <small style="color: var(--danger-color);">${finalData.error || 'Check logs for details.'}</small>`;
                }
                
                statusDiv.innerHTML = finalMessage;
                button.disabled = false;
                button.innerHTML = '<i class="fas fa-rocket"></i> <span>بدء المزامنة والنشر</span>';
            }
        );

    } catch (error) {
        console.error('Error starting WooCommerce sync:', error);
        statusDiv.innerHTML = '<strong>الحالة:</strong> فشل في بدء المهمة.';
        button.disabled = false;
        button.innerHTML = '<i class="fas fa-rocket"></i> <span>بدء المزامنة والنشر</span>';
    }
}


// --- عند تحميل الصفحة، تحقق من حالة المهام النشطة ---
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('tr[data-task-id]').forEach(row => {
        const taskId = row.dataset.taskId;
        const initialStatus = row.dataset.initialStatus;
        const spiderName = row.id.replace('site-row-', '');
        
        // فقط تحقق من المهام التي كانت نشطة عند تحميل الصفحة
        if (taskId && (initialStatus === 'PENDING' || initialStatus === 'STARTED')) {
            const button = document.getElementById(`button-${spiderName}`);
            const statusCell = document.getElementById(`status-${spiderName}`);

            pollTaskStatus(
                taskId,
                // onUpdate
                (updateData) => {
                    const displayStatus = STATUS_MAP[updateData.status] || updateData.status;
                    statusCell.textContent = displayStatus;
                    button.innerHTML = `<i class="fas fa-spinner fa-spin"></i> <span>${displayStatus}</span>`;
                },
                // onFinal
                (finalData) => {
                    const finalStatus = STATUS_MAP[finalData.status] || 'خامل';
                    statusCell.textContent = finalStatus;
                    button.disabled = false;
                    button.innerHTML = '<i class="fas fa-play"></i> <span>تشغيل</span>';
                }
            );
        }
    });
});