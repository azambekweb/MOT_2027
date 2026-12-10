if __name__ == '__main__':
    raise SystemExit(
        'reset_db.py was disabled during the Django migration because it previously '
        'deleted all existing data. The existing database has been preserved; use '
        'manage.py migrate for non-destructive Django setup.'
    )