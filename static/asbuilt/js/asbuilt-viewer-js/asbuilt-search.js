// Search panel for the viewer. Everything is driven by the configured document types and dimensions
// (see /api/document-types/ and /api/dimensions/): a pill per document type and file kind, and a filter
// field per dimension. Dimensions with a parent (Discipline -> Sub-discipline, Street -> From Street)
// are nested under it and appear once a parent value is picked. Results update as filters change.

const api = {
    documentTypes: root_api + 'document-types/',
    dimensions: root_api + 'dimensions/',
    values: root_api + 'values/',
    documents: root_api + 'documents/'
};

function escapeHtml(text) {
    return $('<div>').text(text == null ? '' : String(text)).html();
}

function debounce(fn, ms) {
    let timer;
    return function () {
        clearTimeout(timer);
        timer = setTimeout(fn, ms);
    };
}


//------------------------------------FILTER FIELDS------------------------------------------------------------------

const fields = {};   // dimension id -> FilterField

// One filter: a label, an autocomplete input with clear (✕) and open (▾) buttons, and a container for
// the fields of child dimensions. onChange runs when a value is picked or cleared.
class FilterField {
    constructor(dimension, $container, onChange) {
        this.dimension = dimension;
        this.choices = [];
        this.onChange = onChange;
        const id = 'dimension_' + dimension.id;
        this.$el = $('<div class="field">').attr('data-dimension', dimension.id).append(
            $('<label>').attr('for', id).text(dimension.name),
            $('<div class="combo">').append(
                $('<input type="text">').attr({id: id, placeholder: 'Any ' + dimension.name.toLowerCase()}),
                $('<button type="button" class="combo-clear" title="Clear"><i class="icon-remove"></i></button>').hide(),
                $('<button type="button" class="combo-toggle" title="Show options"><i class="icon-chevron-down"></i></button>')),
            $('<div class="field-children">'));
        $container.append(this.$el);
        this.$children = this.$el.children('.field-children');
        this.input = this.$el.find('input')[0];
        this.awesomplete = new Awesomplete(this.input, {
            minChars: 0,
            maxItems: 500,
            filter: Awesomplete.FILTER_CONTAINS,
            autoFirst: true,
            sort: false,
            list: []
        });
        this.input.addEventListener('awesomplete-selectcomplete', () => this._changed());
        // typing then leaving the field: keep it only if it matches a choice
        this.input.addEventListener('change', () => {
            if (!this.selected()) {
                this.input.value = '';
            }
            this._changed();
        });
        this.input.addEventListener('focus', () => this.awesomplete.evaluate());
        this.$el.find('.combo-toggle').click(() => this.toggle());
        this.$el.find('.combo-clear').click(() => {
            this.clear();
            this._changed();
        });
    }

    _changed() {
        this.$el.find('.combo-clear').first().toggle(this.input.value !== '');
        this.onChange(this);
    }

    setChoices(choices) {
        this.choices = choices;
        this.awesomplete.list = choices.map(c => c.label);
    }

    selected() {
        return this.choices.find(c => c.label === this.input.value) || null;
    }

    clear() {
        this.input.value = '';
        this.$el.find('.combo-clear').first().hide();
    }

    toggle() {
        const list = this.awesomplete;
        if (list.isOpened) {
            list.close();
        } else {
            Object.values(fields).forEach(f => f.awesomplete.close());
            list.evaluate();
            list.open();
            this.input.focus();
        }
    }
}


//------------------------------------FORM STATE------------------------------------------------------------------

let documentTypes = [];
let dimensions = [];          // configured dimensions, in order
let currentType = null;
let currentKind = null;

function appliesTo(dimension, documentType) {
    return dimension.document_types.length === 0 ||
        (documentType !== null && dimension.document_types.indexOf(documentType.id) !== -1);
}

// Load a dimension's choices: the children of its parent's selected value (or all values at the top level)
function loadValues(dimension) {
    const params = {dimension: dimension.id, ordering: 'code,name'};
    const parent = dimension.parent && fields[dimension.parent];
    if (parent) {
        const choice = parent.selected();
        if (!choice) {
            fields[dimension.id].setChoices([]);
            return;
        }
        params.parent = choice.id;
    }
    $.getJSON(api.values + '?' + $.param(params), values => {
        fields[dimension.id].setChoices(values.map(v => ({id: v.id, label: v.label})));
    });
}

// Show a field only if it applies to the document type and, for child dimensions, its parent has a value
function updateVisibility() {
    dimensions.forEach(d => {
        const parent = d.parent && fields[d.parent];
        const visible = appliesTo(d, currentType) && (!parent || parent.selected() !== null);
        if (!visible && fields[d.id].input.value) {
            fields[d.id].clear();
        }
        fields[d.id].$el.toggle(visible);
    });
}

// A value was picked or cleared: reset everything below it, then search
function onFilterChanged(field) {
    const resetBelow = dimension => dimensions.filter(d => d.parent === dimension.id).forEach(child => {
        fields[child.id].clear();
        loadValues(child);
        resetBelow(child);
    });
    resetBelow(field.dimension);
    updateVisibility();
    runSearch();
}

// Up to this many choices show as pills; more show as a dropdown so a long list stays tidy
const PILL_LIMIT = 6;

function renderPills($container, items, selected, onPick) {
    if (items.length > PILL_LIMIT) {
        const $select = $('<select class="choice-select">')
            .append(items.map(item => $('<option>').val(item.id).text(item.name)))
            .val(selected ? selected.id : null)
            .on('change', () => onPick(items.find(item => String(item.id) === $select.val())));
        $container.empty().append($select);
        return;
    }
    $container.empty().append(items.map(item => $('<button type="button" class="pill">')
        .text(item.name)
        .toggleClass('selected', selected !== null && item.id === selected.id)
        .click(() => onPick(item))));
}

function selectDocumentType(type) {
    currentType = type;
    renderPills($('#doc_type_pills'), documentTypes, currentType, selectDocumentType);
    // default to the first file kind that opens in the viewer
    const kinds = type ? type.file_kinds : [];
    selectFileKind(kinds.find(k => k.viewable) || kinds[0] || null, false);
    $('#file_kind_section').toggle(kinds.length > 1);
    updateVisibility();
    runSearch();
}

function selectFileKind(kind, search) {
    currentKind = kind;
    renderPills($('#file_kind_pills'), currentType ? currentType.file_kinds : [], currentKind,
        k => selectFileKind(k, true));
    if (search) {
        runSearch();
    }
}

$.when($.getJSON(api.documentTypes), $.getJSON(api.dimensions)).then(function (typesResponse, dimensionsResponse) {
    documentTypes = typesResponse[0];
    dimensions = dimensionsResponse[0];

    // build fields parents-first so every child can nest inside its parent's field
    const built = new Set();
    let remaining = dimensions.slice();
    while (remaining.length) {
        const ready = remaining.filter(d => !d.parent || built.has(d.parent));
        if (!ready.length) {
            break;
        }
        ready.forEach(d => {
            const $container = d.parent ? fields[d.parent].$children : $('#search_fields');
            fields[d.id] = new FilterField(d, $container, onFilterChanged);
            built.add(d.id);
        });
        remaining = remaining.filter(d => !built.has(d.id));
    }
    dimensions.filter(d => !d.parent).forEach(loadValues);
    selectDocumentType(documentTypes[0] || null);
    openLinkedDocument();
});

$('#title_input').on('input', debounce(runSearch, 250));

document.getElementById('clear_all').addEventListener('click', function () {
    $('#title_input').val('');
    Object.values(fields).forEach(f => f.clear());
    dimensions.forEach(loadValues);
    updateVisibility();
    runSearch();
});


//-----------------------------------------SEARCH----------------------------------------------------------------------------------------

// Tags to show for a document: each tag's full path (e.g. "Market St › 1st St › 2nd St") under its
// top-level dimension, skipping values whose sub-value is also shown
function describeTags(doc) {
    const byId = {};
    doc.values.forEach(v => { byId[v.id] = v; });
    const hasChild = {};
    doc.values.forEach(v => { if (v.parent) hasChild[v.parent] = true; });
    const dimensionName = id => (dimensions.find(d => d.id === id) || {}).name;

    const tags = [];
    dimensions.forEach(dimension => {
        doc.values.filter(v => v.dimension === dimension.id && !hasChild[v.id]).forEach(v => {
            const path = [];
            let root = v;
            for (let x = v; x; x = byId[x.parent]) {
                path.unshift(x.label);
                root = x;
            }
            tags.push({dimension: dimensionName(root.dimension), text: path.join(' › ')});
        });
    });
    return tags;
}

// ------------------------------------------------------------------ PDF thumbnails

// Render page 1 of a PDF result once its card scrolls into view, two at a time
const pdfThumbQueue = [];
let pdfThumbsRendering = 0;

function nextPdfThumb() {
    while (pdfThumbsRendering < 2 && pdfThumbQueue.length) {
        const img = pdfThumbQueue.shift();
        if (!document.body.contains(img)) {
            continue;  // the results changed
        }
        pdfThumbsRendering++;
        renderPdfPage(img.dataset.pdf, 1, 480)
            .then(page => {
                img.src = page.url;
                img.classList.remove('is-loading');
            })
            .catch(() => img.replaceWith($('<div class="result-file"><i class="icon-file"></i></div>')[0]))
            .finally(() => {
                pdfThumbsRendering--;
                nextPdfThumb();
            });
    }
}

const pdfThumbObserver = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
    entries.forEach(entry => {
        if (entry.isIntersecting) {
            pdfThumbObserver.unobserve(entry.target);
            pdfThumbQueue.push(entry.target);
        }
    });
    nextPdfThumb();
}, {rootMargin: '200px'}) : null;

// A result card: images and PDFs get a thumbnail and open in a viewer tab; other files link to the file
function resultCard(obj) {
    const meta = obj.tags.slice(0, 2).map(t => t.text).join(' · ');
    const $body = $('<div class="result-body">').append(
        $('<div class="result-title">').text(obj.title),
        meta ? $('<div class="result-meta">').text(meta) : null);
    if (obj.viewable) {
        const $thumb = $('<img class="result-thumb" alt="">');
        if (isPdf(obj.img)) {
            $thumb.addClass('is-loading').attr('data-pdf', obj.img);
            $body.find('.result-title').append(' <span class="result-badge">PDF</span>');
        } else {
            $thumb.addClass('lazyload').attr('data-src', obj.img);
        }
        return $('<div class="result-card">').attr({id: obj.key + 'thumbnail', title: 'Open ' + obj.title})
            .append($thumb, $body)
            .click(() => state.open_drawing(obj));
    }
    return $('<a class="result-card" target="_blank" rel="noopener noreferrer">').attr({href: obj.img, title: 'Download'})
        .append($('<div class="result-file"><i class="icon-download-alt"></i></div>'), $body);
}

function showResults(results) {
    const $list = $('.thumbnails').empty();
    $('#search_results').html('<strong>' + results.length + '</strong> result' + (results.length === 1 ? '' : 's'));
    // only results that open in the viewer can be paged through with next / previous
    const viewable = results.filter(r => r.viewable);
    state.query = viewable.length ? viewable : null;
    if (!results.length) {
        $list.append('<div class="empty-state">No documents match these filters.</div>');
    }
    results.forEach(obj => $list.append(resultCard(obj)));
    $list.find('img[data-pdf]').each((i, img) => {
        if (pdfThumbObserver) {
            pdfThumbObserver.observe(img);
        } else {
            pdfThumbQueue.push(img);
        }
    });
    nextPdfThumb();
    // keep "n of N" and the next/previous buttons in step with the new results
    const image = state.current_image();
    if (image) {
        showDescription(image.obj);
    } else {
        highlightCurrent();
    }
}

// A search result for one file of a document (null if the document has no file of that kind)
function resultFor(doc, type, kind) {
    const file = doc.files.find(f => f.kind === kind.id);
    if (!file) {
        return null;
    }
    return {
        key: 'doc' + doc.id + '-' + kind.id, docId: doc.id, kindId: kind.id,
        title: doc.title, img: file.url, tags: describeTags(doc), viewable: isViewableFile(file.url),
        home: file.home, defaultHome: {position: type.home_position, zoom: type.home_zoom}
    };
}

// Open the document in ?document=<id> (e.g. from the admin's "View on site" button): select its type,
// search, and open its first viewable file in a viewer tab
function openLinkedDocument() {
    const id = new URLSearchParams(location.search).get('document');
    if (!id) {
        return;
    }
    $.getJSON(api.documents + encodeURIComponent(id) + '/', doc => {
        const type = documentTypes.find(t => t.id === doc.document_type);
        // prefer a kind marked "opens in viewer", but any image or PDF will do
        const viewableKinds = type ? type.file_kinds.filter(k => doc.files.some(f => f.kind === k.id && isViewableFile(f.url))) : [];
        const kind = viewableKinds.find(k => k.viewable) || viewableKinds[0];
        if (!kind) {
            return;
        }
        currentType = type;
        renderPills($('#doc_type_pills'), documentTypes, currentType, selectDocumentType);
        $('#file_kind_section').toggle(type.file_kinds.length > 1);
        selectFileKind(kind, false);
        updateVisibility();
        runSearch();
        state.open_drawing(resultFor(doc, type, kind));
    });
}

let searchRequest = 0;

function runSearch() {
    if (!currentType || !currentKind) {
        showResults([]);
        return;
    }
    const type = currentType, kind = currentKind;
    const params = {document_type: type.id, title: $('#title_input').val(), value: []};
    dimensions.forEach(d => {
        const choice = appliesTo(d, type) && fields[d.id].selected();
        if (choice) {
            params.value.push(choice.id);
        }
    });

    // ignore responses to searches that have since been replaced by a newer one
    const request = ++searchRequest;
    $.getJSON(api.documents + '?' + $.param(params, true), function (documents) {
        if (request !== searchRequest) {
            return;
        }
        const results = documents.map(doc => resultFor(doc, type, kind)).filter(r => r !== null);
        showResults(results);
    });
}
