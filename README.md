# AsBuilt Viewer

A document management system and viewer for engineering as-built drawings, specs, reports and RFP/RFI/RFQ documents. It was originally built for a city transportation agency's engineering archive.

- **Your own tagging scheme:** you define the document types, their file kinds and the dimensions documents are tagged and searched by (contract, discipline, street, whatever fits your archive). Dimensions can cascade (Discipline → Sub-discipline, Street → From Street → To Street), be required, allow one or many values, and apply to every document type or only some.
- **Viewer** (`/asbuilt-viewer/`): a dockable, multi-tab drawing viewer. The search panel builds one dropdown per dimension. Each opened drawing is a `LeafletImage` (its own Leaflet map in its own tab), tracked by a `LeafletTabState` singleton (`static/asbuilt/js/asbuilt-viewer-js/asbuilt-dock-management.js`). It has pan/zoom, box zoom, 90° rotation and fullscreen, plus keyboard navigation: ←/→ page through search results, Space zooms to the title block.
- **PDFs**: images and PDFs open in the viewer with the same tools; multi-page PDFs get a page picker. PDFs are drawn with [PDF.js](https://mozilla.github.io/pdf.js/) (bundled in `static/asbuilt/js/pdfjs`; your web server must serve `.mjs` files as JavaScript).
- **Search** (`/asbuilt-search/`): a grid of every document of a type, with a column per dimension and file kind.
- **Admin** (`/admin/`, styled with [django-unfold](https://github.com/unfoldadmin/django-unfold)): configure document types and dimensions, then upload and tag documents. Each tag field is a searchable picker, and only the fields that apply to the chosen document type are shown.
- **API** (`/api/`): read-only Django REST Framework endpoints for document types, dimensions, values and documents.

## Run locally

Requires Python 3.10+ (3.12 recommended).

```sh
uv venv .venv                         # or: python3.12 -m venv .venv
uv pip install --python .venv -r requirements.txt
export DJANGO_SETTINGS_MODULE=config.settings_local
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py seed_demo      # optional: example configuration + sample drawings
.venv/bin/python manage.py runserver
```

Log in at http://127.0.0.1:8000/login/. In the viewer, pick a Document Type, optionally narrow by any dimension, and press Search.

### Sample archive

To try everything end to end, load a realistic (entirely fictional) archive for the "Bay City Transit Authority":

```sh
.venv/bin/python manage.py load_sample_archive          # into an empty archive
.venv/bin/python manage.py load_sample_archive --reset  # replaces ALL documents and setup
```

It creates about 70 documents across six contracts: as-built drawing sets (title blocks, revision tables, red-line field changes), signed-and-sealed PDFs with an obviously fake demo seal, multi-sheet PDF record sets, DXF CAD files, specifications, a geotechnical report with boring logs, a hazardous materials survey and RFIs, all tagged by contract, facility, line, discipline and street segment. It also writes `sample-uploads/` with files that aren't loaded, for trying **Upload documents** and drag and drop (see `sample-uploads/README.txt`). Use `--small` for a quicker two-contract version.

Run the tests with `.venv/bin/python manage.py test`. Install `requirements-dev.txt` to include the S3 storage tests, which use a fake S3 (no AWS account needed).

## Setting up your archive

Everything is configured in **Admin**:

1. **Document types**: e.g. Drawing, Specs, Report. Give each one its *file kinds* (e.g. As-Built, Signed and Sealed, CAD). Tick *viewable* for image files that should open in the drawing viewer; other kinds are listed as downloads.
2. **Dimensions**: the categories documents are tagged by. For each, choose:
   - *Parent*: makes it cascade from another dimension (Sub-discipline → Discipline)
   - *Required*: every document must have a value
   - *Multiple*: allow more than one value per document
   - *Document types*: which types it applies to (empty = all)
3. **Values**: the entries in each dimension, with an optional *code* (e.g. a contract number) and, for cascading dimensions, the parent value.
4. **Documents**: pick the type, give it a title (e.g. the drawing number), tag it with values and upload its files. Tagging a sub-value automatically tags its parents too.

In search, values in the same dimension are OR'd, different dimensions are AND'd, and picking a value also finds documents tagged with its sub-values. `seed_demo` sets up the original transit-agency configuration as a working example.

## Configuration

| Env var | Default | |
|---|---|---|
| `SITE_NAME` | `AsBuilt Viewer` | product name shown in titles, headers, the admin and the API |
| `DJANGO_SECRET_KEY` | insecure dev key | set this in production |
| `DJANGO_DEBUG` | `0` | `1` enables debug |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | comma-separated |
| `TIME_ZONE` | `UTC` | e.g. `America/Los_Angeles`; dates in the admin use it |
| `MEDIA_ROOT` | `./media` | where uploaded files are stored when not using S3 |
| `AWS_STORAGE_BUCKET_NAME` | unset (local disk) | store uploaded files in this S3 bucket, see **File storage** |
| `DJANGO_SECURE_SSL` | `0` | `1` enables HTTPS redirect, HSTS, and secure session/CSRF cookies |
| `POSTGRES_NAME`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | unset (SQLite) | use PostgreSQL instead of SQLite (`pip install "psycopg[binary]"`) |
| `ORACLE_NAME`, `ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_HOST`, `ORACLE_PORT` | unset (SQLite) | use Oracle instead of SQLite (`pip install oracledb`) |

## File storage

Uploaded files are stored on **local disk** under `MEDIA_ROOT` by default, in folders by document type, title and file kind (e.g. `drawing/a-001/as-built/A-001.jpg`). They're served at `/media/`: `config/urls_local.py` serves them from Django for local development; in production, serve `MEDIA_ROOT` from your web server. Note that local files are not behind login.

### Amazon S3

To store files in S3 instead, install the extra and set the bucket:

```sh
uv pip install --python .venv "django-storages[s3]"
export AWS_STORAGE_BUCKET_NAME=my-drawings
export AWS_S3_REGION_NAME=us-west-2
```

- **Keep the bucket private** (S3's default, with "Block all public access" on). The app gives the viewer **signed links that expire**, so only logged-in users can open files, and a copied link stops working.
- **Credentials** are found by boto3 the usual way: the `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` environment variables, `~/.aws/credentials`, or the server's IAM role (best on EC2/ECS). The app needs `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject` and `s3:ListBucket` on the bucket.
- **CORS for PDFs**: images need no setup, but the viewer reads PDFs with PDF.js, so the bucket needs a CORS rule allowing `GET` from your site's address (e.g. `https://drawings.example.org`). Without it, images still work and PDFs show a "could not be shown" message with a download link.

| Env var | Default | |
|---|---|---|
| `AWS_STORAGE_BUCKET_NAME` | unset | the bucket; setting it switches storage to S3 |
| `AWS_S3_REGION_NAME` | from your AWS config | the bucket's region |
| `AWS_LOCATION` | empty | optional folder inside the bucket, e.g. `asbuilt` |
| `AWS_QUERYSTRING_EXPIRE` | `3600` | how long file links stay valid, in seconds |
| `AWS_S3_ENDPOINT_URL` | unset | for S3-compatible services (Cloudflare R2, MinIO, Backblaze B2) |

**Moving existing files to S3:** after setting the variables above, run

```sh
.venv/bin/python manage.py copy_files_to_storage --dry-run   # see what would be copied
.venv/bin/python manage.py copy_files_to_storage
```

Files keep the same paths, so nothing in the database changes. Files already in the bucket are skipped, so it's safe to run again.

## Background

Originally built in 2018 for a city transportation agency's engineering archive, then modernized and generalized into a self-hosted, open-source Django application.

## License

MIT License — see [LICENSE](LICENSE).

Author: Feras Alazzeh
