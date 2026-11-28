"""
Bulk upload: create one document per uploaded file, titled from the file name, with shared tags.

If a document of the same type and title already exists, the file is added to it (unless it already
has a file of that kind, in which case the file is skipped). Existing documents keep their tags.
"""
from pathlib import PurePath

from django import forms
from django.db import transaction
from django.urls import reverse
from unfold.widgets import UnfoldAdminSelectWidget, UnfoldAdminSingleDateWidget

from .models import Dimension, Document, DocumentFile, DocumentType, FileKind


class FileKindSelect(UnfoldAdminSelectWidget):
    """A file kind dropdown whose options say which document type they belong to and whether they open
    in the viewer, so the page can show only the kinds of the chosen type and guess a file's kind."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        kind = getattr(value, 'instance', None)
        if kind is not None:
            option['attrs']['data-document-type'] = kind.document_type_id
            option['attrs']['data-viewable'] = 'true' if kind.viewable else 'false'
            option['attrs']['data-name'] = kind.name
        return option


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(f, initial) for f in data]
        return [single(data, initial)] if data else single(data, initial)


def title_from_filename(filename):
    """'C-1234-EL-001.jpg' -> 'C-1234-EL-001'"""
    return PurePath(filename).stem.strip()


class BulkUploadForm(forms.Form):
    """Shared settings for a bulk upload. Dimension fields are added by the admin (see DocumentAdmin)."""
    document_type = forms.ModelChoiceField(DocumentType.objects.all(), widget=UnfoldAdminSelectWidget)
    kind = forms.ModelChoiceField(FileKind.objects.select_related('document_type'), label='File kind',
                                  widget=FileKindSelect)
    date = forms.DateField(required=False, widget=UnfoldAdminSingleDateWidget,
                           help_text='Optional. Applied to new documents.')
    files = MultipleFileField(help_text='Each file becomes a document titled from its file name.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dimensions = list(Dimension.objects.prefetch_related('document_types'))

    def clean(self):
        # imported here: admin.py imports this module
        from .admin import chosen_values, dimension_field_name, tag_rule_errors

        cleaned = super().clean()
        document_type, kind = cleaned.get('document_type'), cleaned.get('kind')
        if document_type and kind and kind.document_type_id != document_type.pk:
            self.add_error('kind', f'{kind.name} is not a file kind of {document_type}.')
        if document_type:
            self.values = chosen_values(self, self.dimensions)
            for dimension, message in tag_rule_errors(self.dimensions, self.values, document_type).items():
                field = dimension_field_name(dimension)
                self.add_error(field if field in self.fields else None, message)
        return cleaned

    def save_file(self, uploaded):
        """Create or update the document for one uploaded file. Returns a result dict for the page."""
        document_type, kind = self.cleaned_data['document_type'], self.cleaned_data['kind']
        title = title_from_filename(uploaded.name)
        result = {'file': uploaded.name, 'title': title}
        if not title:
            return {**result, 'status': 'error', 'message': 'The file name is empty.'}

        with transaction.atomic():
            document = Document.objects.filter(document_type=document_type, title=title).first()
            if document is not None and document.files.filter(kind=kind).exists():
                return {**result, 'status': 'skipped', 'url': self._url(document),
                        'message': f'Skipped: {title} already has a file of kind “{kind.name}”.'}
            if document is None:
                document = Document.objects.create(document_type=document_type, title=title,
                                                   date=self.cleaned_data.get('date'))
                document.values.set(self.values)
                status, message = 'created', f'Created {title}.'
            else:
                status, message = 'added', f'Added the {kind.name} file to the existing {title}.'
            DocumentFile.objects.create(document=document, kind=kind, file=uploaded)
        return {**result, 'status': status, 'message': message, 'url': self._url(document)}

    @staticmethod
    def _url(document):
        return reverse('admin:main_document_change', args=[document.pk])
