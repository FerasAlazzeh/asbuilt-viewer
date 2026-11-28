from collections import defaultdict

from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import Dimension, Document, DocumentFile, DocumentType, Value
from .serializer import (DimensionSerializer, DocumentSerializer, DocumentTypeSerializer, HomeViewSerializer,
                         ValueSerializer)

# The API is read-only (documents and tags are managed in the Django admin), except for saving a
# drawing's custom home view from the viewer.


class DocumentTypeAPI(viewsets.ReadOnlyModelViewSet):
    queryset = DocumentType.objects.prefetch_related('file_kinds')
    serializer_class = DocumentTypeSerializer


class DimensionAPI(viewsets.ReadOnlyModelViewSet):
    queryset = Dimension.objects.prefetch_related('document_types')
    serializer_class = DimensionSerializer


class ValueAPI(viewsets.ReadOnlyModelViewSet):
    """Values, filterable by ?dimension=<id> and ?parent=<id> (for cascading dropdowns)."""
    queryset = Value.objects.all()
    serializer_class = ValueSerializer
    filterset_fields = ('dimension', 'parent')
    search_fields = ('name', 'code')
    ordering_fields = ('name', 'code')


def descendant_ids(value_ids):
    """The given value ids plus the ids of all their descendants."""
    found, frontier = set(value_ids), set(value_ids)
    while frontier:
        frontier = set(Value.objects.filter(parent__in=frontier).values_list('pk', flat=True)) - found
        found |= frontier
    return found


class DocumentAPI(viewsets.ReadOnlyModelViewSet):
    """
    Documents, filterable by:
    - ?document_type=<id>
    - ?title=<prefix>   (title starts with, case-insensitive)
    - ?value=<id>       (repeatable). Values in the same dimension are OR'd, different dimensions are
                         AND'd, and a value also matches its descendants (Street matches its segments).
    """
    serializer_class = DocumentSerializer
    search_fields = ('title', 'values__name', 'values__code')
    ordering_fields = ('title', 'date')

    def get_queryset(self):
        params = self.request.query_params
        documents = Document.objects.prefetch_related('values', 'files__kind')
        if params.get('document_type'):
            documents = documents.filter(document_type=params['document_type'])
        if params.get('title'):
            documents = documents.filter(title__istartswith=params['title'])

        try:
            value_ids = [int(v) for v in params.getlist('value') if v]
        except ValueError:
            raise ValidationError({'value': 'Values must be ids.'})
        by_dimension = defaultdict(list)
        for value in Value.objects.filter(pk__in=value_ids):
            by_dimension[value.dimension_id].append(value.pk)
        for ids in by_dimension.values():
            matching = Document.objects.filter(values__in=descendant_ids(ids)).values('pk')
            documents = documents.filter(pk__in=matching)
        return documents

    @action(detail=True, methods=['put', 'delete'], url_path=r'files/(?P<kind>\d+)/home')
    def home(self, request, pk=None, kind=None):
        """PUT {x, y, zoom} saves a custom home view for one of the document's files; DELETE clears it."""
        document_file = get_object_or_404(DocumentFile, document_id=pk, kind_id=kind)
        if request.method == 'DELETE':
            document_file.home_x = document_file.home_y = document_file.home_zoom = None
        else:
            home = HomeViewSerializer(data=request.data)
            home.is_valid(raise_exception=True)
            document_file.home_x = home.validated_data['x']
            document_file.home_y = home.validated_data['y']
            document_file.home_zoom = home.validated_data['zoom']
        document_file.save(update_fields=['home_x', 'home_y', 'home_zoom'])
        return Response({'home': document_file.home})
