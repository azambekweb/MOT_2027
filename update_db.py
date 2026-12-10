import os

from django.core.management import call_command


os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

if __name__ == '__main__':
    call_command('migrate', interactive=False)