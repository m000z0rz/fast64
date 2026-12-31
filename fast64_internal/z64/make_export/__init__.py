"""Exports driven by make (mod-specific, not upstream Fast64).

The .blend declares what it exports and make builds it, instead of someone setting up each export and pressing a
button. Make runs two operators in the background: ``object.z64_make_list_exports`` writes a .d file naming the files
a .blend exports, and ``object.z64_make_export`` writes them.

Each type of export is a module here with a class that has:

- ``find(context)``: a classmethod returning one instance per export declared in the .blend
- ``name``: identifies the export in messages
- ``outputs()``: the absolute paths of the files it writes
- ``symbols()``: the names other code uses for the exported data, checked for duplicates
- ``export()``: writes the files

Types declared on an object also have ``key``, ``label`` and ``properties`` (see ``object_export.py``). Everything
else, such as which settings a type needs, is up to the type.
"""

from .operators import make_export_ops_register, make_export_ops_unregister
from .properties import (
    make_export_panels_register,
    make_export_panels_unregister,
    make_export_props_register,
    make_export_props_unregister,
)
