// Drawing viewer: one LeafletImage per open tab, tracked by a single LeafletTabState.
// Uses a class-based tab state instead of per-drawing global variables.

const CONTROLS_TAB = 'Controls';

// Shows a document's title, its position in the results and its tags in the Description panel
function showDescription(obj) {
    $('#doc_empty').hide();
    $('#doc_title').text(obj.title);
    const results = state.query || [];
    const index = results.findIndex(o => o.key === obj.key);
    $('#doc_position').text(index === -1 ? '' : (index + 1) + ' of ' + results.length);
    $('#doc_tags').empty().append(obj.tags.map(t => $('<div>').append(
        $('<dt>').text(t.dimension), $('<dd>').text(t.text).attr('title', t.text))));
    $('#doc_download').attr('href', obj.img).show();
    $('#previous_drawing, #next_drawing').prop('disabled', results.length < 2);
    highlightCurrent();
}

function clearDescription() {
    $('#doc_title, #doc_position, #doc_tags').empty();
    $('#doc_download').hide();
    $('#doc_empty').show();
    $('#previous_drawing, #next_drawing').prop('disabled', true);
    highlightCurrent();
}

// Outline the search result shown in the active viewer tab
function highlightCurrent() {
    const image = typeof state !== 'undefined' && state.current_image();
    $('.result-card.is-current').removeClass('is-current');
    if (image) {
        $('#' + image.obj.key + 'thumbnail').addClass('is-current');
    }
}

// Map size of every image's long side; the short side follows the image's own proportions
const IMAGE_EXTENT = 2000;

// PDF pages are rendered with their long side this many pixels (sharp when zoomed in, without
// using too much memory)
const PDF_RENDER_SIZE = 4096;

// ------------------------------------------------------------------ files the viewer can show

const IMAGE_FILE = /\.(jpe?g|png|gif|webp|svg|bmp)$/i;
const PDF_FILE = /\.pdf$/i;

function filePath(url) {
    return new URL(url, window.location.href).pathname;  // ignores ?query (e.g. signed S3 links)
}

function isPdf(url) {
    return PDF_FILE.test(filePath(url));
}

// Images and PDFs open in the viewer; other files (CAD, ...) are downloads
function isViewableFile(url) {
    return IMAGE_FILE.test(filePath(url)) || isPdf(url);
}

// PDF.js is loaded the first time a PDF is needed (URLs set in AsbuiltViewer.html)
let pdfjsLib = null;

function loadPdfJs() {
    if (!pdfjsLib) {
        pdfjsLib = import(window.PDFJS.lib).then(lib => {
            lib.GlobalWorkerOptions.workerSrc = window.PDFJS.worker;
            return lib;
        });
    }
    return pdfjsLib;
}

const pdfDocuments = new Map();  // url -> Promise of the loaded PDF

function openPdf(url) {
    if (!pdfDocuments.has(url)) {
        const loading = loadPdfJs().then(lib => lib.getDocument({url: url}).promise);
        loading.catch(() => pdfDocuments.delete(url));  // let a later attempt retry
        pdfDocuments.set(url, loading);
    }
    return pdfDocuments.get(url);
}

// Render one PDF page to an image. Resolves with {url (blob), width, height, pages}.
// longSide is the rendered size of the page's long side in pixels.
function renderPdfPage(url, pageNumber, longSide) {
    return openPdf(url).then(pdf => pdf.getPage(pageNumber).then(page => {
        const base = page.getViewport({scale: 1});
        const viewport = page.getViewport({scale: longSide / Math.max(base.width, base.height)});
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(viewport.width);
        canvas.height = Math.round(viewport.height);
        const context = canvas.getContext('2d');
        context.fillStyle = '#fff';
        context.fillRect(0, 0, canvas.width, canvas.height);
        return page.render({canvasContext: context, viewport: viewport}).promise
            .then(() => new Promise(resolve => canvas.toBlob(resolve, 'image/png')))
            .then(blob => ({url: URL.createObjectURL(blob), width: canvas.width, height: canvas.height,
                            pages: pdf.numPages}));
    }));
}

// Resolves with the image's natural [width, height] (falls back to 4:3 if it can't be loaded)
function imageSize(url) {
    return new Promise(function (resolve) {
        const img = new Image();
        img.onload = function () { resolve([img.naturalWidth, img.naturalHeight]); };
        img.onerror = function () { resolve([4, 3]); };
        img.src = url;
    });
}


// Fractions of the image for each document-type home position (null = the whole sheet)
const HOME_POSITIONS = {
    'bottom-right': [1, 1], 'bottom-left': [0, 1], 'top-right': [1, 0], 'top-left': [0, 0], 'sheet': null
};

function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
}

// A short message over the map, e.g. after saving a home view
function toast(map, message) {
    const $toast = $('<div class="map-toast">').text(message).appendTo(map.getContainer());
    setTimeout(() => $toast.addClass('hide'), 2200);
    setTimeout(() => $toast.remove(), 2600);
}

// Map button that zooms back out to show the whole sheet
const ResetZoomControl = L.Control.extend({
    options: {position: 'topleft'},

    initialize: function (image) {
        this.image = image;
    },

    onAdd: function () {
        const container = L.DomUtil.create('div', 'leaflet-bar reset-zoom-control');
        const button = L.DomUtil.create('a', '', container);
        button.href = '#';
        button.title = 'Reset zoom: show the whole sheet (0)';
        button.innerHTML = '<i class="icon-resize-small"></i>';
        L.DomEvent.disableClickPropagation(container);
        L.DomEvent.on(button, 'click', e => { L.DomEvent.preventDefault(e); this.image.reset_zoom(); });
        return container;
    }
});

// Page picker for multi-page PDFs: ◀ 2 / 5 ▶ (hidden for single-page files)
const PageControl = L.Control.extend({
    options: {position: 'topright'},

    initialize: function (image) {
        this.image = image;
    },

    onAdd: function () {
        const container = L.DomUtil.create('div', 'leaflet-bar page-control');
        this.prev = L.DomUtil.create('a', '', container);
        this.prev.href = '#';
        this.prev.title = 'Previous page';
        this.prev.innerHTML = '<i class="icon-chevron-left"></i>';
        this.label = L.DomUtil.create('span', 'page-control-label', container);
        this.next = L.DomUtil.create('a', '', container);
        this.next.href = '#';
        this.next.title = 'Next page';
        this.next.innerHTML = '<i class="icon-chevron-right"></i>';
        L.DomEvent.disableClickPropagation(container);
        L.DomEvent.on(this.prev, 'click', e => { L.DomEvent.preventDefault(e); this.image.go_to_page(this.image.page - 1); });
        L.DomEvent.on(this.next, 'click', e => { L.DomEvent.preventDefault(e); this.image.go_to_page(this.image.page + 1); });
        this.container = container;
        this.update();
        return container;
    },

    update: function () {
        if (!this.container) {
            return;
        }
        const image = this.image;
        this.container.style.display = image.pageCount > 1 ? '' : 'none';
        this.label.textContent = image.page + ' / ' + image.pageCount;
        L.DomUtil[image.page <= 1 ? 'addClass' : 'removeClass'](this.prev, 'leaflet-disabled');
        L.DomUtil[image.page >= image.pageCount ? 'addClass' : 'removeClass'](this.next, 'leaflet-disabled');
    }
});

// Map buttons to save the current view as this drawing's home view, and to reset it to the default
const HomeViewControl = L.Control.extend({
    options: {position: 'topleft'},

    initialize: function (image) {
        this.image = image;
    },

    onAdd: function () {
        const container = L.DomUtil.create('div', 'leaflet-bar home-view-control');
        this.pin = L.DomUtil.create('a', '', container);
        this.pin.href = '#';
        this.pin.title = 'Set home view here: the home button and Space key will zoom to this spot for everyone';
        this.pin.innerHTML = '<i class="icon-pushpin"></i>';
        this.reset = L.DomUtil.create('a', '', container);
        this.reset.href = '#';
        this.reset.title = 'Reset home view to the document type default';
        this.reset.innerHTML = '<i class="icon-undo"></i>';
        L.DomEvent.disableClickPropagation(container);
        L.DomEvent.on(this.pin, 'click', e => { L.DomEvent.preventDefault(e); this.image.save_home(); });
        L.DomEvent.on(this.reset, 'click', e => { L.DomEvent.preventDefault(e); this.image.reset_home(); });
        this.update();
        return container;
    },

    // the reset button only shows when the drawing has a custom home view
    update: function () {
        if (this.reset) {
            L.DomUtil[this.image.obj.home ? 'removeClass' : 'addClass'](this.reset, 'is-hidden');
        }
    }
});


// One dock tab containing one Leaflet map that displays one drawing image at a time.
// `key` identifies the result the tab was opened with; it never changes, even when paging to other results.
class LeafletImage {
    constructor(obj) {
        this.key = obj.key;
        this.obj = obj;
        this.map_id = obj.key + 'map';

        $('<div class="editor1-window editor-host">').attr({id: obj.key, caption: obj.title}).appendTo(document.body);
        this.tab = new dockspawn.PanelContainer(document.getElementById(obj.key), dockManager);
        // dockspawn reports tab clicks/closes by title_const; use the stable key rather than the shown title
        this.tab.title_const = obj.key;
        this.tab.elementContent.innerHTML = '<div id="' + this.map_id + '" class="map-size"></div>';
        this.node = dockManager.dockFill(documentNode, this.tab);
        this.page = 1;
        this.pageCount = 1;
        this._request = 0;
        this.map = this._configure_map();
        this._fit();
    }

    _configure_map() {
        const map = L.map(this.map_id, {
            // low enough to fit a tall (portrait) page; quarter-step zoom so pages fit snugly
            minZoom: -2,
            zoomSnap: 0.25,
            rotate: true,
            maxZoom: 4,
            zoomControl: false,
            zoom: 0,
            crs: L.CRS.Simple,
            center: [0, 0],
            maxBoundsViscosity: 1.0,
            attributionControl: false,
            fullscreenControl: true,
            fullscreenControlOptions: {
                title: 'Fullscreen mode',
                titleCancel: 'Exit fullscreen mode'
            }
        });

        // home button / space bar zoom to the drawing's home view, usually the title block (set in _apply_home)
        this.zoomHome = L.Control.zoomHome({
            zoomHomeIcon: 'icon-search',
            zoomHomeTitle: 'Zoom to the title block (Space)'
        });
        this.zoomHome.addTo(map);
        map.addControl(new ResetZoomControl(this));
        this.homeControl = new HomeViewControl(this);
        map.addControl(this.homeControl);

        this.pageControl = new PageControl(this);
        map.addControl(this.pageControl);

        map.addControl(L.control.zoomBox({modal: true}));
        map.addControl(new clockwise_rotate());
        map.doubleClickZoom.disable();

        setTimeout(function () { map.invalidateSize(); }, 400);
        return map;
    }

    // Image fractions (0-1 from the top-left) <-> map coordinates, at the zoom level the image is laid out at
    _to_latlng(fx, fy) {
        return this.map.unproject([fx * this.size[0], fy * this.size[1]], this.map.getMaxZoom() - 2.7);
    }

    _to_fraction(latlng) {
        const point = this.map.project(latlng, this.map.getMaxZoom() - 2.7);
        const clamp = v => Math.min(1, Math.max(0, v));
        return [clamp(point.x / this.size[0]), clamp(point.y / this.size[1])];
    }

    // What to show for the current result and page: the image itself, or the PDF page rendered to an image
    _source() {
        const url = this.obj.img;
        if (isPdf(url)) {
            return renderPdfPage(url, this.page, PDF_RENDER_SIZE);
        }
        return imageSize(url).then(([width, height]) => ({url: url, width: width, height: height, pages: 1}));
    }

    // Show the current result (and page), sizing the map to its own proportions so it isn't stretched
    _fit() {
        const map = this.map, request = ++this._request;
        return this._source().then(source => {
            if (request !== this._request) {   // the user has moved on to another page or result
                if (source.url.startsWith('blob:')) URL.revokeObjectURL(source.url);
                return;
            }
            this.pageCount = source.pages;
            const scale = IMAGE_EXTENT / Math.max(source.width, source.height);
            this.size = [source.width * scale, source.height * scale];
            this.bounds = new L.LatLngBounds(this._to_latlng(0, 1), this._to_latlng(1, 0));
            if (this.overlay) {
                this.overlay.setUrl(source.url);
                this.overlay.setBounds(this.bounds);
            } else {
                this.overlay = L.imageOverlay(source.url, this.bounds).addTo(map);
            }
            // a rendered PDF page is held in memory as a blob; free the previous one
            if (this.blobUrl && this.blobUrl !== source.url) {
                URL.revokeObjectURL(this.blobUrl);
            }
            this.blobUrl = source.url.startsWith('blob:') ? source.url : null;
            // tell leaflet that the map is exactly as big as the image
            map.setMaxBounds(this.bounds);
            this._apply_home();
            this.pageControl.update();
            map.fitBounds(this.bounds);
        }).catch(error => {
            console.error(error);
            if (request === this._request) {
                toast(map, 'This file could not be shown. Use Download in the description panel to open it.');
            }
        });
    }

    go_to_page(page) {
        if (page < 1 || page > this.pageCount || page === this.page) {
            return;
        }
        this.page = page;
        this.pageControl.update();
        this._fit();
    }

    // Point the home button at the drawing's custom home view, or else the document type's default
    _apply_home() {
        const home = this.obj.home;
        const fallback = this.obj.defaultHome || {position: 'bottom-right', zoom: 2.2};
        const corner = HOME_POSITIONS[fallback.position];
        if (home) {
            this.zoomHome.setHomeCoordinates(this._to_latlng(home.x, home.y));
            this.zoomHome.setHomeZoom(home.zoom);
        } else if (corner) {
            this.zoomHome.setHomeCoordinates(this._to_latlng(corner[0], corner[1]));
            this.zoomHome.setHomeZoom(fallback.zoom);
        } else {
            this.zoomHome.setHomeCoordinates(this.bounds.getCenter());
            this.zoomHome.setHomeZoom(this.map.getBoundsZoom(this.bounds));
        }
        this.homeControl.update();
    }

    _home_url() {
        return root_api + 'documents/' + this.obj.docId + '/files/' + this.obj.kindId + '/home/';
    }

    _set_home(method, data, message) {
        $.ajax({
            url: this._home_url(), method: method, headers: {'X-CSRFToken': csrfToken()},
            contentType: 'application/json', data: data ? JSON.stringify(data) : undefined
        }).done(response => {
            this.obj.home = response.home;   // also updates this result in the search results
            this._apply_home();
            toast(this.map, message);
        }).fail(() => toast(this.map, 'Could not save the home view. Please try again.'));
    }

    // Save the current view as this drawing's home view (for everyone)
    save_home() {
        const [x, y] = this._to_fraction(this.map.getCenter());
        const zoom = Math.min(this.map.getMaxZoom(), Math.max(this.map.getMinZoom(), this.map.getZoom()));
        this._set_home('PUT', {x: x, y: y, zoom: zoom}, 'Home view saved for this drawing');
    }

    reset_home() {
        this._set_home('DELETE', null, 'Home view reset to the default');
    }

    // swap the image shown in this tab (used by next/previous)
    show(obj) {
        this.obj = obj;
        this.page = 1;
        this.pageCount = 1;
        this._fit();
        this.tab.setTitle(obj.title);
        this.center();
    }

    center() {
        const map = this.map;
        setTimeout(function () { map.invalidateSize(true); }, 400);
    }

    zoom_to_title() {
        this.zoomHome._zoomHome();
    }

    reset_zoom() {
        if (this.bounds) {
            this.map.fitBounds(this.bounds);
        }
    }

    destroy() {
        this._request++;
        if (this.blobUrl) {
            URL.revokeObjectURL(this.blobUrl);
        }
        this.map.remove();
    }
}


// Singleton tracking every open drawing tab, the selected tab, and the current search results.
class LeafletTabState {
    constructor() {
        this.current_tab_key = CONTROLS_TAB;
        this._tabs = new Map();
        this.query = null;
    }

    has_tab(key) {
        return this._tabs.has(key);
    }

    get tab_count() {
        return this._tabs.size;
    }

    current_image() {
        return this._tabs.get(this.current_tab_key) || null;
    }

    // thumbnail clicked: open a new tab for the drawing (one tab per drawing)
    open_drawing(obj) {
        if (this.has_tab(obj.key)) {
            return;
        }
        this._tabs.set(obj.key, new LeafletImage(obj));
        this.current_tab_key = obj.key;
        showDescription(obj);
    }

    // a tab was clicked or became active
    select_tab(key) {
        this.current_tab_key = key;
        const image = this.current_image();
        if (image) {
            showDescription(image.obj);
            image.center();
        } else {
            clearDescription();
        }
    }

    close_tab(key) {
        const image = this._tabs.get(key);
        if (image) {
            image.destroy();
            this._tabs.delete(key);
        }
        if (this.current_tab_key === key) {
            this.current_tab_key = CONTROLS_TAB;
            clearDescription();
        }
    }

    center_current_image() {
        const image = this.current_image();
        if (image) {
            image.center();
        }
    }

    // page through the search results inside the current tab, wrapping around at either end
    _step(offset) {
        const image = this.current_image();
        if (!image || !this.query || this.query.length === 0) {
            return;
        }
        const i = this.query.findIndex(function (o) { return o.key === image.obj.key; });
        const n = this.query.length;
        const target = this.query[((i === -1 ? 0 : i + offset) % n + n) % n];
        image.show(target);
        showDescription(target);
    }

    next() { this._step(1); }

    previous() { this._step(-1); }

    zoom_to_title() {
        const image = this.current_image();
        if (image) {
            image.zoom_to_title();
        }
    }

    reset_zoom() {
        const image = this.current_image();
        if (image) {
            image.reset_zoom();
        }
    }
}


//------------------------------------------------------INIT DOCK MANAGER-----------------------------------------------

// Convert a div to the dock manager.  Panels can then be docked on to it
var divDockManager = document.getElementById("my_dock_manager");
var dockManager = new dockspawn.DockManager(divDockManager);
dockManager.initialize();
// Let the dock manager element fill in the entire screen
var onResized = function (e) {
    dockManager.resize(window.innerWidth - (divDockManager.clientLeft + divDockManager.offsetLeft), window.innerHeight - (divDockManager.clientTop + divDockManager.offsetTop));
};

window.onresize = onResized;

var serarchtab = new dockspawn.PanelContainer(document.getElementById("search"), dockManager);
var viewtab = new dockspawn.PanelContainer(document.getElementById("view"), dockManager);
var datatab = new dockspawn.PanelContainer(document.getElementById("data"), dockManager);

// Dock the panels on the dock manager
var documentNode = dockManager.context.model.documentManagerNode;

// search tab
var searchnode = dockManager.dockLeft(documentNode, serarchtab, .22);

// view tab
var viewnode = dockManager.dockFill(documentNode, viewtab);

// description tab
var datanode = dockManager.dockDown(documentNode, datatab, .24);

//------------------------------------------------------INIT DOCK MANAGER-----------------------------------------------


var state = new LeafletTabState();
onResized(null);
clearDescription();


//----------------------------------------------NEXT / PREVIOUS / HOT KEYS-----------------------------------------------------

$('#next_drawing').click(function () {
    state.next();
});

$('#previous_drawing').click(function () {
    state.previous();
});

$(document).keydown(function (e) {
    // keys typed into the search fields aren't shortcuts
    if ($(e.target).is('input, textarea, select, [contenteditable]')) {
        return;
    }
    switch (e.which) {
        case 37: // left
            state.previous();
            break;
        case 39: // right
            state.next();
            break;
        case 32: // space
            state.zoom_to_title();
            break;
        case 48: // 0
        case 96: // 0 on the number pad
            state.reset_zoom();
            break;
    }
});
