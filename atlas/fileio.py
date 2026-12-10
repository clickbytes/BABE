"""Publish complete local atlas artifacts."""

import os
import tempfile


def atomic_write(destination, content):
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as file:
        temporary = destination.parent / os.path.basename(file.name)
        try:
            file.write(content)
            file.close()
            os.replace(temporary, destination)
        finally:
            file.close()
            temporary.unlink(missing_ok=True)
