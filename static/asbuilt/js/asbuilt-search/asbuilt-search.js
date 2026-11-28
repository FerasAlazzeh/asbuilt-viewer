// Grid view of every document of one type. Columns come from the configuration: one per dimension that
// applies to the document type (showing its values) and one per file kind (a download link).

let documentTypes = [];
let dimensions = [];

function escapeHtml(text) {
    return $('<div>').text(text == null ? '' : String(text)).html();
}

function appliesTo(dimension, type) {
    return dimension.document_types.length === 0 || dimension.document_types.indexOf(type.id) !== -1;
}

function fileLinkHtml(url) {
    return url ? '<a target="blank" rel="noopener noreferrer" href="' + escapeHtml(url) + '">' +
        '<i style="font-size: 22px;" class="icon-file fa-2x"></i></a>' : '';
}

// One grid row per document: dimension columns hold that dimension's value labels, file columns the file urls
function toRecord(doc, type, shownDimensions) {
    const record = {recid: doc.id, date: doc.date, title: doc.title};
    shownDimensions.forEach(d => {
        record['dimension_' + d.id] = doc.values.filter(v => v.dimension === d.id).map(v => v.label).join(', ');
    });
    type.file_kinds.forEach(k => {
        const file = doc.files.find(f => f.kind === k.id);
        record['file_' + k.id] = file ? file.url : null;
    });
    return record;
}

function showGrid(type) {
    if (w2ui.documents_grid) {
        w2ui.documents_grid.destroy();
    }
    const shown = dimensions.filter(d => appliesTo(d, type));
    const textColumns = [{field: 'date', caption: 'Date'}, {field: 'title', caption: 'Title'}]
        .concat(shown.map(d => ({field: 'dimension_' + d.id, caption: d.name})));

    $('#documents-grid').w2grid({
        name: 'documents_grid',
        show: {lineNumbers: true, toolbar: true, footer: true},
        multiSearch: true,
        searches: textColumns.map(c => ({field: c.field, caption: c.caption, type: 'text'})),
        columns: textColumns.map(c => ({field: c.field, caption: c.caption, size: '10%', sortable: true, resizable: true}))
            .concat(type.file_kinds.map(k => ({
                field: 'file_' + k.id, caption: k.name, size: '6%', resizable: true,
                render: record => fileLinkHtml(record['file_' + k.id])
            })))
    });
    $.getJSON(root_api + 'documents/?' + $.param({document_type: type.id}), function (documents) {
        w2ui.documents_grid.add(documents.map(doc => toRecord(doc, type, shown)));
    });
}


//--------------------------------------------------DOCUMENT TYPE PILLS-------------------------------------------------------

// Up to this many document types show as pills; more show as a dropdown
const PILL_LIMIT = 6;

function selectDocumentType(type) {
    const $container = $('#doc_type_pills').empty();
    if (documentTypes.length > PILL_LIMIT) {
        const $select = $('<select class="choice-select">')
            .append(documentTypes.map(t => $('<option>').val(t.id).text(t.name)))
            .val(type.id)
            .on('change', () => selectDocumentType(documentTypes.find(t => String(t.id) === $select.val())));
        $container.append($select);
    } else {
        $container.append(documentTypes.map(t => $('<button type="button" class="pill">')
            .text(t.name)
            .toggleClass('selected', t.id === type.id)
            .click(() => selectDocumentType(t))));
    }
    showGrid(type);
}

$.when($.getJSON(root_api + 'document-types/'), $.getJSON(root_api + 'dimensions/')).then(function (types, dims) {
    documentTypes = types[0];
    dimensions = dims[0];
    if (documentTypes.length) {
        selectDocumentType(documentTypes[0]);
    }
});
