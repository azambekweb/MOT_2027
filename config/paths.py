import os
import shutil
import sys
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent.parent


def local_data_dir():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'MarkaziOnlayniTest'


def application_data_dir():
    if getattr(sys, 'frozen', False):
        return local_data_dir()
    return PROJECT_DIR / 'instance'


def database_file():
    override = os.environ.get('MARKAZI_DATABASE_PATH')
    if override:
        database_path = Path(override)
        database_path.parent.mkdir(parents=True, exist_ok=True)
        return database_path
    data_dir = application_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    database_path = data_dir / 'test_center.db'
    if getattr(sys, 'frozen', False) and not database_path.exists():
        bundled_database = PROJECT_DIR / 'instance' / 'test_center.db'
        if bundled_database.exists():
            shutil.copy2(bundled_database, database_path)
    return database_path


def credentials_file():
    return local_data_dir() / 'admin_credentials.json'
