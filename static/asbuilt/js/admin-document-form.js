// Document form in the admin: only show the tag fields that apply to the chosen document type.
// Each tag field's select has data-document-types="1,3" (empty means every type).
(function () {
    'use strict';

    function update() {
        const typeSelect = document.getElementById('id_document_type');
        if (!typeSelect) {
            return;
        }
        const type = typeSelect.value;
        document.querySelectorAll('select[data-document-types]').forEach(function (select) {
            const types = select.dataset.documentTypes ? select.dataset.documentTypes.split(',') : [];
            const applies = types.length === 0 || (type !== '' && types.indexOf(type) !== -1);
            const row = select.closest('[class*="field-dimension_"]') || select.closest('.form-row');
            if (row) {
                row.style.display = applies ? '' : 'none';
            }
            // clear hidden fields so they aren't saved (the form would reject them anyway)
            if (!applies && (select.multiple ? select.selectedOptions.length : select.value)) {
                Array.from(select.options).forEach(function (option) { option.selected = false; });
                if (window.django && window.django.jQuery) {
                    window.django.jQuery(select).trigger('change');
                }
            }
        });
    }

    // ------------------------------------------------------------------ drop zone for the Files section

    const IMAGE = /\.(jpe?g|png|gif|webp|svg|bmp)$/i;
    const CAD = /\.(dwg|dxf|dgn|dwf)$/i;

    // rows of the files table that don't have a file yet
    function emptyFileRows(group) {
        return Array.from(group.querySelectorAll('input[type=file][name^="files-"]'))
            .filter(function (input) {
                const row = input.closest('tr');
                return !input.name.includes('__prefix__') && input.files.length === 0 && row &&
                    !row.classList.contains('has_original') && row.style.display !== 'none';
            })
            .map(function (input) { return input.closest('tr'); });
    }

    // Guess a file's kind from the document type's kinds: images -> a kind that opens in the viewer,
    // CAD files -> a kind named like "CAD", anything else -> a download kind. Prefers kinds not used yet.
    function guessKind(select, file, group) {
        const type = (document.getElementById('id_document_type') || {}).value;
        if (!type) {
            return;
        }
        const used = Array.from(group.querySelectorAll('select[name$="-kind"]'))
            .filter(function (s) { return s !== select; })
            .map(function (s) { return s.value; });
        const kinds = Array.from(select.options).filter(function (o) {
            return o.value && o.dataset.documentType === type;
        });
        const unused = kinds.filter(function (o) { return used.indexOf(o.value) === -1; });
        const viewable = function (o) { return o.dataset.viewable === 'true'; };
        let pick;
        if (IMAGE.test(file.name)) {
            pick = unused.find(viewable) || kinds.find(viewable);
        } else if (CAD.test(file.name)) {
            pick = kinds.find(function (o) { return /cad/i.test(o.dataset.name); });
        }
        pick = pick || unused.find(function (o) { return !viewable(o); }) || unused[0];
        if (pick) {
            select.value = pick.value;
            select.dispatchEvent(new Event('change', {bubbles: true}));
        }
    }

    function attachFile(row, file, group) {
        const input = row.querySelector('input[type=file]');
        const transfer = new DataTransfer();
        transfer.items.add(file);
        input.files = transfer.files;
        input.dispatchEvent(new Event('change', {bubbles: true}));
        // show the file name (unfold only does this for rows it has already seen, not newly added ones)
        const label = input.closest('label');
        const shown = label && label.querySelector('input[type=text]');
        if (shown) {
            shown.value = file.name;
            shown.setAttribute('value', file.name);
        }

        const kind = row.querySelector('select[name$="-kind"]');
        if (kind) {
            guessKind(kind, file, group);
        }
        const cell = row.querySelector('td.field-preview') || row.querySelector('td');
        if (cell) {
            const preview = document.createElement('div');
            preview.className = 'new-file-preview';
            if (IMAGE.test(file.name)) {
                const img = document.createElement('img');
                img.src = URL.createObjectURL(file);
                img.alt = '';
                preview.appendChild(img);
            } else {
                preview.textContent = file.name;
            }
            cell.replaceChildren(preview);
        }
    }

    function addFiles(fileList, group) {
        Array.from(fileList).forEach(function (file) {
            let row = emptyFileRows(group)[0];
            if (!row) {
                const add = group.querySelector('.add-row');
                if (!add) {
                    return;
                }
                add.click();
                row = emptyFileRows(group).pop();
            }
            if (row) {
                attachFile(row, file, group);
            }
        });
    }

    function setupDropZone() {
        const group = document.getElementById('files-group');
        if (!group) {
            return;
        }
        const zone = document.createElement('label');
        zone.className = 'dropzone files-dropzone';
        zone.innerHTML = '<span class="material-symbols-outlined dropzone-icon">upload_file</span>' +
            '<strong>Drop files here</strong><span>or click to choose. Each file gets its own row; ' +
            'check the guessed kind before saving.</span>';
        const picker = document.createElement('input');
        picker.type = 'file';
        picker.multiple = true;
        zone.appendChild(picker);
        picker.addEventListener('change', function () {
            addFiles(picker.files, group);
            picker.value = '';
        });
        ['dragenter', 'dragover'].forEach(function (event) {
            zone.addEventListener(event, function (e) { e.preventDefault(); zone.classList.add('is-over'); });
        });
        ['dragleave', 'drop'].forEach(function (event) {
            zone.addEventListener(event, function () { zone.classList.remove('is-over'); });
        });
        zone.addEventListener('drop', function (e) {
            e.preventDefault();
            addFiles(e.dataTransfer.files, group);
        });
        const heading = group.querySelector('h2');
        const table = group.querySelector('table');
        if (table) {
            table.closest('fieldset, .tabular, div').before(zone);
        } else if (heading) {
            heading.after(zone);
        } else {
            group.prepend(zone);
        }
        // a file dropped elsewhere on the page shouldn't make the browser leave the form
        window.addEventListener('dragover', function (e) { e.preventDefault(); });
        window.addEventListener('drop', function (e) { e.preventDefault(); });
    }

    document.addEventListener('DOMContentLoaded', function () {
        setupDropZone();
        update();
        const typeSelect = document.getElementById('id_document_type');
        if (typeSelect) {
            typeSelect.addEventListener('change', update);
            // unfold may enhance the select; listen for jQuery-triggered changes too
            if (window.django && window.django.jQuery) {
                window.django.jQuery(typeSelect).on('change', update);
            }
        }
    });
})();
