import getpass
import json
import os
import secrets
import sys
import tempfile
import warnings

from werkzeug.security import generate_password_hash

from config.paths import credentials_file


def load_admin_credentials():
    environment_names = ('ADMIN_USERNAME', 'ADMIN_PASSWORD_HASH', 'ADMIN_PASSWORD')
    if any(name in os.environ for name in environment_names):
        return (
            os.environ.get('ADMIN_USERNAME', 'admin'),
            os.environ.get('ADMIN_PASSWORD_HASH'),
            os.environ.get('ADMIN_PASSWORD'),
            True,
        )

    try:
        with credentials_file().open('r', encoding='utf-8') as config_file:
            credentials = json.load(config_file)
    except FileNotFoundError:
        return 'admin', None, None, False

    if not isinstance(credentials, dict):
        raise ValueError('Admin credentials file must contain a JSON object.')
    username = credentials.get('username')
    password_hash = credentials.get('password_hash')
    if not isinstance(username, str) or not username.strip():
        raise ValueError('Admin username is missing from the credentials file.')
    if not isinstance(password_hash, str) or not password_hash:
        raise ValueError('Admin password hash is missing from the credentials file.')
    return username, password_hash, None, False


def configure_admin_credentials():
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise RuntimeError('Run admin setup in an interactive terminal so the password stays hidden.')

    username = input('Admin username [admin]: ').strip() or 'admin'
    path = credentials_file()
    if path.exists():
        replace = input('Credentials already exist. Type YES to replace them: ').strip()
        if replace != 'YES':
            print('Existing admin credentials were not changed.')
            return

    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass('Admin password (at least 12 characters): ')
            confirmation = getpass.getpass('Confirm admin password: ')
    except (OSError, getpass.GetPassWarning, EOFError) as exc:
        raise RuntimeError('Secure password input is unavailable; credentials were not saved.') from exc

    if len(password) < 12:
        raise ValueError('Admin password must contain at least 12 characters.')
    if not secrets.compare_digest(password, confirmation):
        raise ValueError('Passwords do not match.')

    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_path = tempfile.mkstemp(prefix='.admin_credentials_', dir=path.parent)
    try:
        with os.fdopen(file_descriptor, 'w', encoding='utf-8') as config_file:
            json.dump(
                {'username': username, 'password_hash': generate_password_hash(password)},
                config_file,
                ensure_ascii=False,
            )
        os.replace(temporary_path, path)
    except OSError:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise

    print(f'Admin credentials saved to: {path}')
