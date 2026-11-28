from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html, format_html_join
from unfold.admin import ModelAdmin, TabularInline
from unfold.contrib.filters.admin import AutocompleteSelectMultipleFilter
from unfold.decorators import display
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm
from unfold.widgets import UnfoldAdminSelect2MultipleWidget, UnfoldAdminSelect2Widget

from .bulk_upload import BulkUploadForm, FileKindSelect
from .models import Dimension, Document, DocumentFile, DocumentType, FileKind, Value

# The admin is styled by django-unfold: its sidebar, colours and logo are in settings.UNFOLD, and the
# site class in main/sites.py.

IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.bmp')


def is_image(document_file):
    return document_file.kind.viewable and document_file.file.name.lower().endswith(IMAGE_EXTENSIONS)


# ---------------------------------------------------------------- configuration

class FileKindInline(TabularInline):
    model = FileKind
    extra = 1


@admin.register(DocumentType)
class DocumentTypeAdmin(ModelAdmin):
    list_display = ('name', 'file_kind_names', 'home_position', 'home_zoom', 'order')
    list_editable = ('order',)
    fieldsets = [
        (None, {'fields': ['name', 'order']}),
        ('Viewer home view', {
            'fields': ['home_position', 'home_zoom'],
            'description': 'Where the home button and Space key zoom to in the drawing viewer. '
                           'Users can save a different spot for an individual drawing with the pin button.'}),
    ]
    inlines = [FileKindInline]

    @admin.display(description='File kinds')
    def file_kind_names(self, obj):
        return ', '.join(k.name + (' (viewer)' if k.viewable else '') for k in obj.file_kinds.all())

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('file_kinds')


@admin.register(Dimension)
class DimensionAdmin(ModelAdmin):
    list_display = ('name', 'parent', 'required', 'multiple', 'applies_to_types', 'order')
    list_editable = ('required', 'multiple', 'order')
    filter_horizontal = ('document_types',)

    @admin.display(description='Applies to')
    def applies_to_types(self, obj):
        return ', '.join(t.name for t in obj.document_types.all()) or 'All document types'

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('parent').prefetch_related('document_types')


@admin.register(Value)
class ValueAdmin(ModelAdmin):
    list_display = ('name', 'code', 'dimension', 'parent')
    list_filter = ('dimension',)
    search_fields = ('name', 'code')
    autocomplete_fields = ('parent',)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('dimension', 'parent__parent__parent')


# ---------------------------------------------------------------- documents

class TagFilter(AutocompleteSelectMultipleFilter):
    """Documents list filter: pick any tag values (searchable)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.title = 'tag'


def dimension_field_name(dimension):
    return f'dimension_{dimension.pk}'


def dimension_fields():
    """A tag form field for every dimension, keyed by field name."""
    return {dimension_field_name(d): dimension_form_field(d)
            for d in Dimension.objects.prefetch_related('document_types')}


def dimension_form_field(dimension):
    """A form field for tagging a document with values of one dimension."""
    queryset = dimension.values.select_related('parent__parent__parent')
    help_parts = []
    if dimension.required:
        help_parts.append('Required.')
    types = [t.name for t in dimension.document_types.all()]
    if types:
        help_parts.append('Only for: ' + ', '.join(types) + '.')
    if dimension.parent:
        help_parts.append(f'Picking a value also tags its {dimension.parent}.')
    common = dict(queryset=queryset, required=False, label=dimension.name, help_text=' '.join(help_parts))
    # one-line searchable pickers (select2); data-document-types lets the form hide fields that don't apply
    # to the chosen document type (static/asbuilt/js/admin-document-form.js)
    attrs = {'data-document-types': ','.join(str(t.pk) for t in dimension.document_types.all())}
    if dimension.multiple:
        return forms.ModelMultipleChoiceField(widget=UnfoldAdminSelect2MultipleWidget(attrs=attrs), **common)
    return forms.ModelChoiceField(widget=UnfoldAdminSelect2Widget(attrs=attrs), **common)


def with_ancestors(values):
    """The given values plus all their parent values (tagging a sub-value also tags its parents)."""
    found = {}
    for value in values:
        for v in value.path():
            found[v.pk] = v
    return list(found.values())


def tag_rule_errors(dimensions, values, document_type):
    """Check a document's tags against each dimension's rules. Returns {dimension: error message}."""
    errors = {}
    for dimension in dimensions:
        mine = [v for v in values if v.dimension_id == dimension.pk]
        if not dimension.applies_to(document_type):
            if mine:
                errors[dimension] = f'{dimension} does not apply to {document_type} documents.'
        elif dimension.required and not mine:
            errors[dimension] = f'{dimension} is required.'
        elif not dimension.multiple and len(mine) > 1:
            errors[dimension] = (f'Only one {dimension} is allowed, but these were picked (directly or through '
                                 f'their sub-values): ' + ', '.join(v.label for v in mine))
    return errors


def chosen_values(form, dimensions):
    """The values picked in a form's dimension fields, plus their ancestors."""
    picked = []
    for dimension in dimensions:
        chosen = form.cleaned_data.get(dimension_field_name(dimension))
        if chosen:
            picked.extend(chosen if dimension.multiple else [chosen])
    return with_ancestors(picked)


class DocumentFormBase(forms.ModelForm):
    """Document form with one field per Dimension (added by DocumentAdmin.get_form)."""

    class Meta:
        model = Document
        fields = ('document_type', 'title', 'date')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dimensions = list(Dimension.objects.prefetch_related('document_types'))
        if self.instance.pk:
            current = list(self.instance.values.all())
            for dimension in self.dimensions:
                chosen = [v for v in current if v.dimension_id == dimension.pk]
                name = dimension_field_name(dimension)
                if name in self.fields:
                    self.initial[name] = chosen if dimension.multiple else (chosen[0] if chosen else None)

    def selected_values(self):
        """Every value chosen in the dimension fields, plus their ancestors."""
        return chosen_values(self, self.dimensions)

    def clean(self):
        cleaned = super().clean()
        document_type = cleaned.get('document_type')
        if document_type is None:
            return cleaned
        for dimension, message in tag_rule_errors(self.dimensions, self.selected_values(), document_type).items():
            field = dimension_field_name(dimension)
            self.add_error(field if field in self.fields else None, message)
        return cleaned

    def _save_m2m(self):
        super()._save_m2m()
        self.instance.values.set(self.selected_values())


class DocumentFileInline(TabularInline):
    model = DocumentFile
    extra = 1
    fields = ('preview', 'kind', 'file', 'custom_home')
    readonly_fields = ('preview', 'custom_home')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'kind':
            # options carry their document type, for the drop zone to guess each file's kind
            kwargs['widget'] = FileKindSelect
            kwargs['queryset'] = FileKind.objects.select_related('document_type')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    @admin.display(description='Preview')
    def preview(self, obj):
        if not obj.pk or not obj.file:
            return ''
        if is_image(obj):
            return format_html('<a href="{0}" target="_blank" rel="noopener"><img class="admin-preview" src="{0}" alt=""></a>',
                               obj.file.url)
        return format_html('<a href="{}" target="_blank" rel="noopener">Download</a>', obj.file.url)

    @admin.display(description='Custom home view')
    def custom_home(self, obj):
        home = obj.home if obj.pk else None
        if home is None:
            return 'Document type default'
        return f"x {home['x']:.0%}, y {home['y']:.0%}, zoom {home['zoom']:.1f} (set in the viewer)"


@admin.register(Document)
class DocumentAdmin(ModelAdmin):
    list_display = ('thumbnail', 'title', 'type_badge', 'date', 'tags', 'file_links')
    list_display_links = ('thumbnail', 'title')
    list_filter = ('document_type', ('values', TagFilter))
    list_filter_submit = True
    search_fields = ('title', 'values__name', 'values__code')
    inlines = [DocumentFileInline]
    list_per_page = 50
    warn_unsaved_form = True

    class Media:
        js = ('asbuilt/js/admin-document-form.js',)

    @display(description='Type', label=True, ordering='document_type__name')
    def type_badge(self, obj):
        return obj.document_type.name

    def view_on_site(self, obj):
        """The "View on site" button opens the document in the drawing viewer."""
        return reverse('asbuilt-viewer') + f'?document={obj.pk}'

    @admin.display(description='')
    def thumbnail(self, obj):
        files = list(obj.files.all())
        image = next((f for f in files if is_image(f)), None)
        if image is not None:
            return format_html('<img class="admin-thumb" src="{}" alt="" loading="lazy">', image.file.url)
        # no image: show the file type instead
        extension = files[0].file.name.rsplit('.', 1)[-1].upper()[:4] if files and '.' in files[0].file.name else ''
        return format_html('<span class="admin-thumb admin-thumb-file">{}</span>', extension or '—')

    @admin.display(description='Tags')
    def tags(self, obj):
        """One chip per tag path, e.g. "Discipline: Civil › Streetscape" rather than both values separately."""
        values = list(obj.values.all())
        by_id = {v.pk: v for v in values}
        parents = {v.parent_id for v in values}
        chips = []
        for value in values:
            if value.pk in parents:
                continue  # shown as part of its sub-value's path
            path = [value]
            while path[0].parent_id in by_id:
                path.insert(0, by_id[path[0].parent_id])
            chips.append((path[0].dimension.name, ' › '.join(v.label for v in path)))
        return format_html_join('', '<span class="admin-tag"><b>{}</b> {}</span>', chips)

    @admin.display(description='Files')
    def file_links(self, obj):
        return format_html_join(', ', '<a class="admin-file-link" href="{}" target="_blank" rel="noopener">{}</a>',
                                ((f.file.url, f.kind.name) for f in obj.files.all()))

    def get_queryset(self, request):
        return (super().get_queryset(request).select_related('document_type')
                .prefetch_related('values__dimension', 'files__kind').distinct())

    def get_form(self, request, obj=None, **kwargs):
        kwargs['form'] = type('DocumentForm', (DocumentFormBase,), dimension_fields())
        return super().get_form(request, obj, **kwargs)

    # ------------------------------------------------------------ bulk upload

    def get_urls(self):
        return [
            path('bulk-upload/', self.admin_site.admin_view(self.bulk_upload_view), name='main_document_bulk_upload'),
        ] + super().get_urls()

    def bulk_upload_view(self, request):
        """Upload many files at once, one document per file. The page's script sends one file per request
        and gets JSON back; without the script, the whole form is submitted and the results are shown."""
        if not self.has_add_permission(request):
            raise PermissionDenied
        form_class = type('BulkUploadDocumentsForm', (BulkUploadForm,), dimension_fields())
        wants_json = request.headers.get('x-requested-with') == 'XMLHttpRequest'
        results = None
        if request.method == 'POST':
            form = form_class(request.POST, request.FILES)
            if form.is_valid():
                results = [form.save_file(f) for f in form.cleaned_data['files']]
                if wants_json:
                    return JsonResponse({'results': results})
            elif wants_json:
                return JsonResponse({'errors': {name: [str(e) for e in errors] for name, errors in form.errors.items()}},
                                    status=400)
        else:
            form = form_class()
        context = {
            **self.admin_site.each_context(request),
            'title': 'Upload documents',
            'opts': self.model._meta,
            'form': form,
            'dimension_fields': [form[dimension_field_name(d)] for d in form.dimensions],
            'results': results,
            'media': self.media + form.media,
        }
        return TemplateResponse(request, 'admin/main/document/bulk_upload.html', context)

    def get_fieldsets(self, request, obj=None):
        return [
            (None, {'fields': ['document_type', 'title', 'date']}),
            ('Tags', {'fields': [dimension_field_name(d) for d in Dimension.objects.all()]}),
        ]


# ---------------------------------------------------------------- users and groups, in the unfold style

admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    pass
