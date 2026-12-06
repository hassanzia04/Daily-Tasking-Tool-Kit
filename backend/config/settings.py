import environ
import os
from pathlib import Path

env = environ.Env(
    DEBUG=(bool, False)
)

BASE_DIR = Path(__file__).resolve().parent.parent

environ.Env.read_env(os.path.join(BASE_DIR, '.env'))

SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['localhost', '127.0.0.1'])

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third party
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    # Local apps
    'apps.core',
    'apps.fleet',
    'apps.drivers',
    'apps.projects',
    'apps.operations',
    'apps.documents',
    'apps.preventive',
    'apps.kpis',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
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
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

DATABASES = {
    'default': env.db(
        'DATABASE_URL',
        default='postgres://postgres:password@localhost:5432/trucking_ops'
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Muscat'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Driver/vehicle documents (civil IDs, medical reports…) — never under MEDIA_ROOT,
# only served through the login-checked /api/documents/ endpoints.
PRIVATE_MEDIA_ROOT = env('PRIVATE_MEDIA_ROOT', default=os.path.join(BASE_DIR, 'private_media'))

# OCI Object Storage for driver/vehicle documents — same settings as the FFD
# Tracker app. Leave OCI_NAMESPACE empty to keep files on local disk (dev).
# Auth is Instance Principals: no access keys here.
OCI_NAMESPACE = env('OCI_NAMESPACE', default='')
OCI_BUCKET_NAME = env('OCI_BUCKET_NAME', default='transport-documents')
OCI_REGION = env('OCI_REGION', default='me-dubai-1')
OCI_OBJECT_PREFIX = env('OCI_OBJECT_PREFIX', default='')   # e.g. "transport/" if the bucket is shared

# AI document reader
ANTHROPIC_API_KEY = env('ANTHROPIC_API_KEY', default='')
DOCUMENT_AI_MODEL = env('DOCUMENT_AI_MODEL', default='claude-sonnet-5-5')
DOCUMENT_AI_MAX_PAGES_PER_CALL = env.int('DOCUMENT_AI_MAX_PAGES_PER_CALL', default=20)
DOCUMENT_UPLOAD_MAX_MB = env.int('DOCUMENT_UPLOAD_MAX_MB', default=40)

# IVMS odometers for the preventive maintenance plan. Leave MIX_USERNAME empty
# to run without MiX (trucks then use manual km readings only).
MIX_API_URL = env('MIX_API_URL', default='https://api-fmweb.om.mixtelematics.com/WebServices')
MIX_USERNAME = env('MIX_USERNAME', default='')
MIX_PASSWORD = env('MIX_PASSWORD', default='')
MIX_ORGANISATION_ID = env('MIX_ORGANISATION_ID', default='')
MIX_TIME_ZONE = env('MIX_TIME_ZONE', default='UTC')   # zone MiX trip times are reported in
# CueTrans IVMS (Bahwan CyberTek) — trucks not on MiX. Leave CUETRANS_USERNAME empty to skip.
CUETRANS_API_URL = env('CUETRANS_API_URL', default='https://api.cuetrans.com/ivms.api')
CUETRANS_API_KEY = env('CUETRANS_API_KEY', default='')
CUETRANS_USERNAME = env('CUETRANS_USERNAME', default='')
CUETRANS_PASSWORD = env('CUETRANS_PASSWORD', default='')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
        'apps.core.permissions.RoleWriteAccess',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 500,
}

# Email
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = env('EMAIL_HOST', default='smtp.gmail.com')
EMAIL_PORT = env.int('EMAIL_PORT', default=587)
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL',
                         default='Daily Tasking Report <m.Hassan@almadinalogistics.com>')

# CORS — allows React dev server to talk to Django
CORS_ALLOWED_ORIGINS = env.list(
    'CORS_ALLOWED_ORIGINS',
    default=['http://localhost:3000']
)
