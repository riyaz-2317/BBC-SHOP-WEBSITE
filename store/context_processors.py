from django.conf import settings


def store_settings(request):
    return {
        "WHATSAPP_NUMBER": settings.WHATSAPP_NUMBER,
        "LOW_STOCK_THRESHOLD": settings.LOW_STOCK_THRESHOLD,
        "SITE_URL": settings.SITE_URL,
    }
