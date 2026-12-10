import os
import secrets

from django.contrib.messages import constants as message_constants

from .paths import PROJECT_DIR, application_data_dir, database_file


BASE_DIR = PROJECT_DIR
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    data_dir = application_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    secret_path = data_dir / '.secret_key'
    try:
        SECRET_KEY = secret_path.read_text(encoding='utf-8').strip()
    except FileNotFoundError:
        SECRET_KEY = secrets.token_hex(32)
        secret_path.write_text(SECRET_KEY, encoding='utf-8')

DEBUG = True
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'

INSTALLED_APPS = [
    'django.contrib.messages',
    'django.contrib.sessions',
    'django.contrib.staticfiles',
    'quiz.apps.QuizConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'quiz.middleware.AdminSessionRedirectMiddleware',
    'quiz.middleware.FlaskCsrfFieldCompatibilityMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.jinja2.Jinja2',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': False,
        'OPTIONS': {
            'environment': 'quiz.jinja2.environment',
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.messages.context_processors.messages',
                'quiz.context_processors.flask_compat',
            ],
        },
    },
]

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': database_file(),
        'OPTIONS': {'timeout': 30},
    }
}

LANGUAGE_CODE = 'tg'
TIME_ZONE = 'Asia/Dushanbe'
USE_I18N = True
USE_TZ = False

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
MESSAGE_TAGS = {
    message_constants.ERROR: 'danger',
}
