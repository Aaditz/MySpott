"""Keeps picture files in a folder on this computer.

Every file has a "key" like listings/12/3f9a.jpg. The key never comes from what a visitor typed,
and it is checked strictly, so nobody can reach files outside the storage folder.
"""

import os
import re
import shutil
import tempfile
from pathlib import Path

# Lower-case letters, digits, "_", "-" and "." in each part; parts joined by "/".
_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.\-]*(/[a-z0-9][a-z0-9_.\-]*)*$")


class StorageError(Exception):
    """A file could not be saved, found or removed."""


class LocalStorage:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def _path(self, key):
        if not isinstance(key, str) or len(key) > 200 or ".." in key or not _KEY_PATTERN.match(key):
            raise StorageError("That is not a valid file name.")
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise StorageError("That is not a valid file name.")
        return path

    def save(self, key, data):
        """Store the bytes under `key`, replacing any file that is already there."""
        if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
            raise StorageError("There is nothing to save.")
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".part")
        try:
            with os.fdopen(handle, "wb") as temp_file:
                temp_file.write(data)
            os.replace(temp_name, path)  # the file appears complete, or not at all
        except OSError as error:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise StorageError("The file could not be saved.") from error

    def read(self, key):
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise StorageError("That file was not found.") from None
        except OSError as error:
            raise StorageError("The file could not be read.") from error

    def exists(self, key):
        return self._path(key).is_file()

    def delete(self, key):
        """Remove a file. A file that is already gone is fine."""
        try:
            self._path(key).unlink()
        except FileNotFoundError:
            pass
        except OSError as error:
            raise StorageError("The file could not be removed.") from error

    def delete_prefix(self, prefix):
        """Remove a whole folder, such as all the pictures of one listing."""
        folder = self._path(prefix)
        if folder.is_dir():
            shutil.rmtree(folder)