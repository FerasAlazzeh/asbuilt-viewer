from django.urls import include, path
from rest_framework import routers

from .views import DimensionAPI, DocumentAPI, DocumentTypeAPI, ValueAPI

router = routers.DefaultRouter()
router.register('document-types', DocumentTypeAPI, 'document-type')
router.register('dimensions', DimensionAPI, 'dimension')
router.register('values', ValueAPI, 'value')
router.register('documents', DocumentAPI, 'document')

urlpatterns = [
    path('', include(router.urls)),
]
