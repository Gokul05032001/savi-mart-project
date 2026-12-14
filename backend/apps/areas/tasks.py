from celery import shared_task


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def run_area_analysis_task(self, analysis_id: int):
    from .services import run_area_analysis

    try:
        return run_area_analysis(analysis_id).pk
    except Exception as exc:  # noqa: BLE001
        raise self.retry(exc=exc)


@shared_task
def sync_savomart_stores_task():
    from integrations.savomart_stores import sync_stores

    return sync_stores()
