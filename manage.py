import os
import sys
import threading
import webbrowser


def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    from django.core.management import execute_from_command_line

    if len(sys.argv) == 1:
        execute_from_command_line([
            sys.argv[0],
            'migrate',
            '--noinput',
            '--verbosity=0',
        ])
        threading.Timer(1.0, lambda: webbrowser.open('http://127.0.0.1:5000')).start()
        execute_from_command_line([
            sys.argv[0],
            'runserver',
            '127.0.0.1:5000',
            '--noreload',
        ])
        return

    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
