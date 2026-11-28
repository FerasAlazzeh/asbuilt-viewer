from rest_framework import serializers

from .models import MAX_ZOOM, MIN_ZOOM, Dimension, Document, DocumentFile, DocumentType, FileKind, Value


class FileKindSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileKind
        fields = ['id', 'name', 'viewable']


class DocumentTypeSerializer(serializers.ModelSerializer):
    file_kinds = FileKindSerializer(many=True, read_only=True)

    class Meta:
        model = DocumentType
        fields = ['id', 'name', 'file_kinds', 'home_position', 'home_zoom']


class DimensionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dimension
        fields = ['id', 'name', 'parent', 'required', 'multiple', 'document_types']


class ValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = Value
        fields = ['id', 'dimension', 'parent', 'name', 'code', 'label']


class DocumentFileSerializer(serializers.ModelSerializer):
    kind = serializers.IntegerField(source='kind_id')
    kind_name = serializers.CharField(source='kind.name')
    viewable = serializers.BooleanField(source='kind.viewable')
    url = serializers.FileField(source='file')
    home = serializers.DictField(read_only=True)

    class Meta:
        model = DocumentFile
        fields = ['kind', 'kind_name', 'viewable', 'url', 'home']


class HomeViewSerializer(serializers.Serializer):
    """A custom home view: centre as fractions of the image (from the top-left) and zoom level."""
    x = serializers.FloatField(min_value=0.0, max_value=1.0)
    y = serializers.FloatField(min_value=0.0, max_value=1.0)
    zoom = serializers.FloatField(min_value=MIN_ZOOM, max_value=MAX_ZOOM)


class DocumentSerializer(serializers.ModelSerializer):
    values = ValueSerializer(many=True, read_only=True)
    files = DocumentFileSerializer(many=True, read_only=True)

    class Meta:
        model = Document
        fields = ['id', 'document_type', 'title', 'date', 'values', 'files']
