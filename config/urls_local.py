"""Local dev URLs: production URLs + serving uploaded media (Apache does this in prod)."""
from django.conf import settings
from django.conf.urls.static import static
from .urls import urlpatterns as base_patterns

urlpatterns = base_patterns + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
