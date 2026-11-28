// Bulk upload page: collect dropped/chosen files, then upload them one request at a time with progress.
// Without this script the form still works: it submits every file at once.
(function () {
    'use strict';

    const IMAGE = /\.(jpe?g|png|gif|webp|svg|bmp)$/i;

    document.addEventListener('DOMContentLoaded', function () {
        const form = document.getElementById('bulk-form');
        if (!form) {
            return;
        }
        const typeSelect = document.getElementById('id_document_type');
        const kindSelect = document.getElementById('id_kind');
        const input = form.querySelector('input[type=file][name=files]');
        const dropzone = document.getElementById('bulk-dropzone');
        const list = document.getElementById('bulk-files');
        const submit = document.getElementById('bulk-submit');
        const summary = document.getElementById('bulk-summary');
        let files = [];      // [{file, row}]
        let uploading = false;

        // ---------------------------------------------------------- file kinds follow the document type

        function updateKinds() {
            const type = typeSelect.value;
            let firstMatch = null, firstViewable = null;
            Array.from(kindSelect.options).forEach(function (option) {
                if (!option.value) {
                    return;
                }
                const matches = option.dataset.documentType === type;
                option.hidden = !matches;
                option.disabled = !matches;
                if (matches) {
                    firstMatch = firstMatch || option;
                    if (option.dataset.viewable === 'true') {
                        firstViewable = firstViewable || option;
                    }
                }
            });
            const current = kindSelect.selectedOptions[0];
            if (!current || current.disabled || !current.value) {
                kindSelect.value = (firstViewable || firstMatch || {value: ''}).value;
            }
            document.getElementById('bulk-tags-hint').style.display = type ? 'none' : '';
        }

        typeSelect.addEventListener('change', updateKinds);
        if (window.django && window.django.jQuery) {
            window.django.jQuery(typeSelect).on('change', updateKinds);
        }
        updateKinds();

        // ---------------------------------------------------------- the file list

        function title(name) {
            return name.replace(/\.[^.]+$/, '').trim();
        }

        function render() {
            submit.textContent = files.length ? 'Upload ' + files.length + ' file' + (files.length === 1 ? '' : 's') : 'Upload';
            submit.disabled = uploading || files.length === 0;
        }

        function addFiles(fileList) {
            Array.from(fileList).forEach(function (file) {
                if (files.some(function (f) { return f.file.name === file.name && f.file.size === file.size; })) {
                    return;  // already in the list
                }
                const row = document.createElement('li');
                row.className = 'bulk-file';
                const thumb = document.createElement(IMAGE.test(file.name) ? 'img' : 'span');
                thumb.className = 'bulk-file-thumb';
                if (thumb.tagName === 'IMG') {
                    thumb.src = URL.createObjectURL(file);
                } else {
                    thumb.textContent = (file.name.split('.').pop() || '').toUpperCase().slice(0, 4);
                }
                const name = document.createElement('span');
                name.className = 'bulk-file-name';
                name.textContent = file.name;
                const status = document.createElement('span');
                status.className = 'bulk-file-status';
                status.textContent = 'Title: ' + (title(file.name) || '(empty)');
                const remove = document.createElement('button');
                remove.type = 'button';
                remove.className = 'bulk-file-remove';
                remove.title = 'Remove';
                remove.textContent = '×';
                const entry = {file: file, row: row, status: status};
                remove.addEventListener('click', function () {
                    files = files.filter(function (f) { return f !== entry; });
                    row.remove();
                    render();
                });
                row.append(thumb, name, status, remove);
                list.appendChild(row);
                files.push(entry);
            });
            input.value = '';
            render();
        }

        input.addEventListener('change', function () { addFiles(input.files); });

        ['dragenter', 'dragover'].forEach(function (event) {
            dropzone.addEventListener(event, function (e) {
                e.preventDefault();
                dropzone.classList.add('is-over');
            });
        });
        ['dragleave', 'drop'].forEach(function (event) {
            dropzone.addEventListener(event, function () { dropzone.classList.remove('is-over'); });
        });
        dropzone.addEventListener('drop', function (e) {
            e.preventDefault();
            addFiles(e.dataTransfer.files);
        });
        // a file dropped elsewhere on the page shouldn't make the browser leave the page
        window.addEventListener('dragover', function (e) { e.preventDefault(); });
        window.addEventListener('drop', function (e) { e.preventDefault(); });

        // ---------------------------------------------------------- upload, one file per request

        function showErrors(errors) {
            form.querySelectorAll('.bulk-field-error.from-script').forEach(function (el) { el.remove(); });
            let first = null;
            Object.keys(errors).forEach(function (name) {
                const field = form.querySelector('.field-' + name) || form.querySelector('#bulk-dropzone');
                const message = document.createElement('p');
                message.className = 'bulk-field-error from-script';
                message.textContent = errors[name].join(' ');
                (field || form).appendChild(message);
                first = first || field;
            });
            if (first) {
                first.scrollIntoView({behavior: 'smooth', block: 'center'});
            }
        }

        form.addEventListener('submit', async function (e) {
            e.preventDefault();
            if (uploading || !files.length) {
                return;
            }
            uploading = true;
            render();
            const counts = {created: 0, added: 0, skipped: 0, error: 0};
            const pending = files.filter(function (f) { return !f.done; });

            for (let i = 0; i < pending.length; i++) {
                const entry = pending[i];
                summary.textContent = 'Uploading ' + (i + 1) + ' of ' + pending.length + '…';
                entry.row.className = 'bulk-file is-uploading';
                entry.status.textContent = 'Uploading…';
                const data = new FormData(form);
                data.delete('files');
                data.append('files', entry.file);
                let response, body;
                try {
                    response = await fetch(window.location.href, {
                        method: 'POST', body: data, credentials: 'same-origin',
                        headers: {'X-Requested-With': 'XMLHttpRequest'}
                    });
                    body = await response.json();
                } catch (err) {
                    body = {results: [{status: 'error', message: 'Upload failed: ' + err.message}]};
                }
                if (response && response.status === 400 && body.errors) {
                    // a problem with the shared settings: stop and show it
                    entry.row.className = 'bulk-file';
                    entry.status.textContent = 'Not uploaded';
                    showErrors(body.errors);
                    summary.textContent = 'Fix the highlighted fields, then upload again.';
                    uploading = false;
                    render();
                    return;
                }
                const result = body.results[0];
                counts[result.status] = (counts[result.status] || 0) + 1;
                entry.done = result.status !== 'error';
                entry.row.className = 'bulk-file is-' + result.status;
                entry.status.textContent = '';
                if (result.url) {
                    const link = document.createElement('a');
                    link.href = result.url;
                    link.textContent = result.message;
                    entry.status.appendChild(link);
                } else {
                    entry.status.textContent = result.message;
                }
            }

            uploading = false;
            files = files.filter(function (f) { return !f.done; });  // keep failed ones to retry
            render();
            const parts = [];
            if (counts.created) parts.push(counts.created + ' created');
            if (counts.added) parts.push(counts.added + ' added to existing documents');
            if (counts.skipped) parts.push(counts.skipped + ' skipped');
            if (counts.error) parts.push(counts.error + ' failed');
            summary.textContent = 'Done: ' + parts.join(', ') + '.';
        });

        render();
    });
})();
