from pathlib import Path

import bpy


def find_in_project(path: str) -> Path | None:
    """Looks for an optional file or folder of the project the open .blend is in, from each folder above the .blend"""
    folders = Path(bpy.data.filepath).parents if bpy.data.is_saved else []
    return next((folder / path for folder in folders if (folder / path).exists()), None)
