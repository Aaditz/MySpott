"""Where picture files are kept.

Today: a folder on this computer (see local.py). The rest of the app only uses get_storage()
and its few methods (save, read, exists, delete, delete_prefix), so a cloud service can replace
the folder later without touching the pages.
"""

from .local import LocalStorage, StorageError


def get_storage():
    """The storage the app is set up to use."""
    from flask import current_app

    return LocalStorage(current_app.config["IMAGE_STORAGE_PATH"])


__all__ = ["LocalStorage", "StorageError", "get_storage"]