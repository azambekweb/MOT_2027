import sys

from quiz.admin_credentials import configure_admin_credentials


if __name__ == '__main__':
    if '--configure-admin' in sys.argv[1:]:
        configure_admin_credentials()
    else:
        from manage import main

        main()
