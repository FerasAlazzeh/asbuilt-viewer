from django.conf import settings


def site(request):
    """Make the configurable product name available to every template as {{ product_name }}."""
    return {'product_name': settings.SITE_NAME}
