"""
Configurable document model.

Admins define:
- DocumentType: e.g. "Drawing", "Specs", each with FileKinds (e.g. "As-Built", "CAD"),
  some of which open in the image viewer.
- Dimension: a tag category such as "Contract" or "Discipline". A dimension can have a parent
  dimension (e.g. Sub-discipline -> Discipline, To Street -> From Street -> Street) so its values
  cascade, can be required, can allow one or many values per document, and can apply to all or
  only some document types.
- Value: an entry within a dimension (e.g. "ELECTRICAL"), optionally with a code (e.g. a contract
  number or street id) and a parent value from the parent dimension.

Documents are tagged with Values and have one file per FileKind.
"""
import os

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify


# Where the viewer's home button (and the Space key) zooms to, as (x, y) fractions of the image
HOME_POSITIONS = {
    'bottom-right': (1.0, 1.0),
    'bottom-left': (0.0, 1.0),
    'top-right': (1.0, 0.0),
    'top-left': (0.0, 0.0),
    'sheet': None,  # the whole sheet
}

# Map zoom levels the viewer allows
MIN_ZOOM, MAX_ZOOM = -2.0, 4.0


def zoom_field(**kwargs):
    return models.FloatField(validators=[MinValueValidator(MIN_ZOOM), MaxValueValidator(MAX_ZOOM)], **kwargs)


def fraction_field(**kwargs):
    return models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(1.0)], **kwargs)


class DocumentType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    order = models.PositiveIntegerField(default=0, help_text='Position in lists (lowest first).')
    home_position = models.CharField(
        max_length=20, default='bottom-right',
        choices=[(key, key.replace('-', ' ').capitalize()) for key in HOME_POSITIONS],
        help_text='Where the viewer\'s home button and Space key zoom to, usually the title block. '
                  'Users can save a different spot for an individual drawing.')
    home_zoom = zoom_field(default=2.2, help_text=f'Zoom level for the home position ({MIN_ZOOM}–{MAX_ZOOM}). '
                                                  'Ignored for "Sheet".')

    class Meta:
        ordering = ('order', 'name')

    def __str__(self):
        return self.name


class FileKind(models.Model):
    document_type = models.ForeignKey(DocumentType, on_delete=models.CASCADE, related_name='file_kinds')
    name = models.CharField(max_length=100)
    viewable = models.BooleanField(
        default=False, help_text='The kind the viewer shows by default for this document type. '
                                 'Images and PDFs of any kind open in the viewer; other files are downloads.')
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('document_type', 'order', 'name')
        constraints = [models.UniqueConstraint(fields=('document_type', 'name'), name='unique_file_kind')]

    def __str__(self):
        return f'{self.document_type}: {self.name}'


class Dimension(models.Model):
    """A tag category documents are tagged and searched by."""
    name = models.CharField(max_length=100, unique=True)
    parent = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='children',
        help_text='Values of this dimension belong to a value of the parent dimension '
                  '(e.g. Sub-discipline belongs to Discipline).')
    required = models.BooleanField(default=False, help_text='Every document must have a value.')
    multiple = models.BooleanField(default=True, help_text='A document can have more than one value.')
    document_types = models.ManyToManyField(
        DocumentType, blank=True, related_name='dimensions',
        help_text='Document types this dimension applies to. Leave empty for all.')
    order = models.PositiveIntegerField(default=0, help_text='Position in forms and search (lowest first).')

    class Meta:
        ordering = ('order', 'name')

    def __str__(self):
        return self.name

    def clean(self):
        ancestor = self.parent
        while ancestor is not None:
            if ancestor.pk == self.pk:
                raise ValidationError({'parent': 'A dimension cannot be its own ancestor.'})
            ancestor = ancestor.parent

    def applies_to(self, document_type):
        """True if this dimension is used for documents of the given type."""
        types = [t.pk for t in self.document_types.all()]
        return not types or (document_type is not None and document_type.pk in types)


class Value(models.Model):
    dimension = models.ForeignKey(Dimension, on_delete=models.CASCADE, related_name='values')
    name = models.CharField(max_length=500)
    code = models.CharField(max_length=100, blank=True, help_text='Optional identifier, e.g. a contract number.')
    parent = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='children',
        help_text="Required when the dimension has a parent: the value from the parent dimension.")

    class Meta:
        verbose_name = 'tag value'
        ordering = ('dimension', 'code', 'name')
        constraints = [models.UniqueConstraint(fields=('dimension', 'parent', 'name'), name='unique_value')]

    def __str__(self):
        return ' › '.join(v.label for v in self.path())

    @property
    def label(self):
        return f'{self.code} – {self.name}' if self.code else self.name

    def path(self):
        """This value and its ancestors, root first."""
        values, value = [], self
        while value is not None:
            values.insert(0, value)
            value = value.parent
        return values

    def clean(self):
        if self.dimension_id is None:
            return
        parent_dimension = self.dimension.parent
        if parent_dimension is None and self.parent_id is not None:
            raise ValidationError({'parent': f'{self.dimension} has no parent dimension, so values cannot have a parent.'})
        if parent_dimension is not None:
            if self.parent_id is None:
                raise ValidationError({'parent': f'Choose the {parent_dimension} this value belongs to.'})
            if self.parent.dimension_id != parent_dimension.pk:
                raise ValidationError({'parent': f'The parent must be a {parent_dimension} value.'})


class Document(models.Model):
    document_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name='documents')
    title = models.CharField(max_length=200, db_index=True, help_text='e.g. the drawing number.')
    date = models.DateField(blank=True, null=True)
    values = models.ManyToManyField(Value, blank=True, related_name='documents')

    class Meta:
        ordering = ('title',)

    def __str__(self):
        return self.title


def document_file_path(instance, filename):
    document = instance.document
    parts = [document.document_type.name, document.title, instance.kind.name]
    return os.path.join(*[slugify(p) or 'untitled' for p in parts], filename)


class DocumentFile(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='files')
    kind = models.ForeignKey(FileKind, on_delete=models.PROTECT, related_name='files')
    file = models.FileField(upload_to=document_file_path, max_length=500)
    # A custom home view saved from the viewer, overriding the document type's home position:
    # the centre as fractions of the image width/height (from the top-left) and the zoom level.
    home_x = fraction_field(null=True, blank=True)
    home_y = fraction_field(null=True, blank=True)
    home_zoom = zoom_field(null=True, blank=True)

    @property
    def home(self):
        if self.home_x is None or self.home_y is None or self.home_zoom is None:
            return None
        return {'x': self.home_x, 'y': self.home_y, 'zoom': self.home_zoom}

    class Meta:
        ordering = ('kind__order', 'kind__name')
        constraints = [models.UniqueConstraint(fields=('document', 'kind'), name='one_file_per_kind')]

    def __str__(self):
        return f'{self.document} ({self.kind.name})'

    def clean(self):
        # read the related object, not document_id: on a new document the admin validates files before saving it
        document = getattr(self, 'document', None)
        if self.kind_id and document is not None and document.document_type_id \
                and self.kind.document_type_id != document.document_type_id:
            raise ValidationError({'kind': f'{self.kind.name} is not a file kind of {self.document.document_type}.'})
