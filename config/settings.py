import os
try:  # LDAP is optional (only needed for Active Directory login, see below)
    import ldap
    from django_auth_ldap.config import LDAPSearch
except ImportError:
    ldap = None

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'dev-insecure-change-me')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DJANGO_DEBUG', '0') == '1'

ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

if os.environ.get('DJANGO_SECURE_SSL', '0') == '1':
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_SECURE_HSTS_SECONDS', '31536000'))
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Application definition

INSTALLED_APPS = [
    # django-unfold must come before the admin
    'unfold.apps.BasicAppConfig',  # not 'unfold', which would replace our admin site (main/sites.py)
    'unfold.contrib.filters',
    'main.sites.ArchiveAdminConfig',  # the Django admin (styled by unfold), see main/sites.py
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'main',
    'rest_framework',
    'django_filters',
    'asbuilt',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')]
        ,
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'asbuilt.context_processors.site',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases


# Database: SQLite by default; set POSTGRES_* for PostgreSQL or ORACLE_* for Oracle.
if os.environ.get('POSTGRES_NAME'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ['POSTGRES_NAME'],
            'USER': os.environ.get('POSTGRES_USER', ''),
            'PASSWORD': os.environ.get('POSTGRES_PASSWORD', ''),
            'HOST': os.environ.get('POSTGRES_HOST', 'localhost'),
            'PORT': os.environ.get('POSTGRES_PORT', '5432'),
        }
    }
elif os.environ.get('ORACLE_NAME'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.oracle',
            'NAME': os.environ['ORACLE_NAME'],
            'USER': os.environ.get('ORACLE_USER', ''),
            'PASSWORD': os.environ.get('ORACLE_PASSWORD', ''),
            'HOST': os.environ.get('ORACLE_HOST', ''),
            'PORT': os.environ.get('ORACLE_PORT', ''),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': os.path.join(BASE_DIR, 'db.sqlite3'),
        }
    }

# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Optional LDAP / Active Directory auth (django-auth-ldap). Configure via env vars, e.g.:
# AUTH_LDAP_SERVER_URI, AUTH_LDAP_BIND_DN, AUTH_LDAP_USER_SEARCH, AUTH_LDAP_REQUIRE_GROUP


REST_FRAMEWORK = {
    'DEFAULT_FILTER_BACKENDS': (
        'rest_framework.filters.SearchFilter',
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.OrderingFilter',
    ),
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework.authentication.BasicAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
}

# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = os.environ.get('TIME_ZONE', 'UTC')  # e.g. America/Los_Angeles


USE_TZ = True

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

# global variable for login
LOGIN_URL = '/login/'
LOGOUT_REDIRECT_URL = '/login/'
LOGIN_REDIRECT_URL = '/asbuilt-viewer/'

# deal with 404


# url for static files
STATIC_URL = '/static/'

# were all static files are located
STATICFILES_DIRS = [
    os.path.join(BASE_DIR, "static")
]

# when we run python mamage.py collectstatic
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')


# Uploaded files: stored on local disk under MEDIA_ROOT by default, or in Amazon S3 (or an
# S3-compatible service) when AWS_STORAGE_BUCKET_NAME is set. See "File storage" in the README.
MEDIA_URL = '/media/'
MEDIA_ROOT = os.environ.get('MEDIA_ROOT', os.path.join(BASE_DIR, 'media'))

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

AWS_STORAGE_BUCKET_NAME = os.environ.get('AWS_STORAGE_BUCKET_NAME')
if AWS_STORAGE_BUCKET_NAME:
    # Credentials are not read here: boto3 finds them itself (AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY
    # environment variables, ~/.aws, or the server's IAM role).
    STORAGES['default'] = {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': AWS_STORAGE_BUCKET_NAME,
            'region_name': os.environ.get('AWS_S3_REGION_NAME') or None,
            # S3-compatible services (Cloudflare R2, MinIO, ...) need their endpoint
            'endpoint_url': os.environ.get('AWS_S3_ENDPOINT_URL') or None,
            # optional folder inside the bucket
            'location': os.environ.get('AWS_LOCATION', ''),
            # keep the bucket private: files are only reachable through signed links that expire
            'default_acl': None,
            'querystring_auth': True,
            'querystring_expire': int(os.environ.get('AWS_QUERYSTRING_EXPIRE', 3600)),
            'signature_version': 's3v4',
            # never overwrite an existing file with the same name; add a suffix instead
            'file_overwrite': False,
        },
    }



# run command before before doing pip install -r requirements.txt

# sudo yum install python-devel openldap-devel

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

# Product name shown in page titles, headers, the admin and the API browser
SITE_NAME = os.environ.get('SITE_NAME', 'AsBuilt Viewer')


# ------------------------------------------------------------------ admin (django-unfold)

from django.templatetags.static import static  # noqa: E402
from django.urls import reverse_lazy  # noqa: E402


def _admin_link(model):
    return reverse_lazy(f'admin:main_{model}_changelist')


UNFOLD = {
    'SITE_TITLE': SITE_NAME + ' Admin',
    'SITE_HEADER': SITE_NAME,
    'SITE_SUBHEADER': 'Admin',
    'SITE_URL': '/asbuilt-viewer/',
    'SITE_ICON': lambda request: static('asbuilt/img/logo.svg'),
    'SITE_FAVICONS': [{'rel': 'icon', 'type': 'image/svg+xml', 'href': lambda request: static('asbuilt/img/logo.svg')}],
    'SHOW_HISTORY': True,
    'SHOW_VIEW_ON_SITE': True,
    'STYLES': [lambda request: static('asbuilt/css/admin.css')],
    'COLORS': {
        # the app's blue (#0477BD is 600)
        'primary': {
            '50': '#eef7fd', '100': '#d6ebf9', '200': '#b0d8f3', '300': '#7cbde9', '400': '#3f9bdb',
            '500': '#1a85cc', '600': '#0477bd', '700': '#056199', '800': '#0a527e', '900': '#0e4569', '950': '#0a2c45',
        },
    },
    'SIDEBAR': {
        'show_search': True,
        'show_all_applications': False,
        'navigation': [
            {
                'title': 'Documents',
                'items': [
                    {'title': 'Documents', 'icon': 'description', 'link': _admin_link('document')},
                    {'title': 'Upload documents', 'icon': 'upload_file',
                     'link': reverse_lazy('admin:main_document_bulk_upload')},
                    {'title': 'Open the viewer', 'icon': 'travel_explore', 'link': '/asbuilt-viewer/'},
                ],
            },
            {
                'title': 'Setup',
                'collapsible': True,
                'items': [
                    {'title': 'Document types', 'icon': 'category', 'link': _admin_link('documenttype')},
                    {'title': 'Dimensions', 'icon': 'label', 'link': _admin_link('dimension')},
                    {'title': 'Tag values', 'icon': 'sell', 'link': _admin_link('value')},
                ],
            },
            {
                'title': 'Users & access',
                'collapsible': True,
                'items': [
                    {'title': 'Users', 'icon': 'person', 'link': reverse_lazy('admin:auth_user_changelist')},
                    {'title': 'Groups', 'icon': 'group', 'link': reverse_lazy('admin:auth_group_changelist')},
                ],
            },
        ],
    },
}
