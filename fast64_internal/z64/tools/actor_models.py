"""
Shows the models of actors in place of their empties, for projects that have a folder with models of their actors.

Each collection in the folder's .blend files is a model. Its name says which actors it is for: "ACTOR_OBJ_TSUBO" for
all with that ID, and "ACTOR_OBJ_TSUBO & 0x0180 = 0x0080" for the ones where (params & 0x0180) == 0x0080.

The empties instance the collections, which exports ignore. A timer keeps them up to date, as that covers every way in
which actors change, like undo and duplicating. The models are never saved in the scene's .blend.
"""

import re

from pathlib import Path
from typing import NamedTuple

import bpy

from bpy.app.handlers import persistent
from bpy.types import Collection, Library, Object

from ..utility import getEvalParamsInt
from .project_files import find_in_project

ACTOR_MODELS_FOLDER = "mod_assets/stand_ins/actors"
UPDATE_INTERVAL = 0.5  # seconds


class ActorModel(NamedTuple):
    mask: int
    value: int
    collection: str
    file: Path


class ModelFile(NamedTuple):
    modified: int
    models: dict[str, list[ActorModel]]  # by actor ID


model_files: dict[Path, ModelFile] = {}


def library_path(library: Library) -> Path:
    return Path(bpy.path.abspath(library.filepath)).resolve()


def read_model_file(file: Path) -> dict[str, list[ActorModel]]:
    with bpy.data.libraries.load(str(file), link=True) as (available, _):
        names = list(available.collections)
    models = {}
    for name in names:
        match = re.fullmatch(r"(\w+)(?: & (0x[0-9A-Fa-f]+) = (0x[0-9A-Fa-f]+))?", name)
        if match is not None:
            mask, value = (int(number or "0", 0) for number in match.groups()[1:])
            models.setdefault(match[1], []).append(ActorModel(mask, value, name, file))
    return models


def update_model_files():
    """Reads new and changed files"""
    folder = find_in_project(ACTOR_MODELS_FOLDER)
    files = {file: file.stat().st_mtime_ns for file in sorted(folder.glob("*.blend"))} if folder is not None else {}
    for file in model_files.keys() - files.keys():
        del model_files[file]
    for file, modified in files.items():
        if file in model_files and model_files[file].modified == modified:
            continue
        for library in bpy.data.libraries:
            if library_path(library) == file.resolve():
                library.reload()
        model_files[file] = ModelFile(modified, read_model_file(file))


def find_model(obj: Object) -> ActorModel | None:
    if obj.ootEmptyType == "Actor":
        actor = obj.ootActorProperty
    elif obj.ootEmptyType == "Transition Actor":
        actor = obj.ootTransitionActorProperty.actor
    else:
        return None

    is_custom = actor.actor_id == "Custom"
    actor_id = actor.actor_id_custom.strip() if is_custom else actor.actor_id
    models = [model for file in model_files.values() for model in file.models.get(actor_id, [])]
    if not models:
        return None

    has_params = bpy.context.scene.fast64.oot.can_use_new_actor_panel() and not is_custom
    try:
        params = getEvalParamsInt(actor.params if has_params else actor.params_custom)
    except Exception:
        params = None
    if params is None:
        # Only a model for all params is sure to be right
        matches = [model for model in models if model.mask == 0]
    else:
        matches = [model for model in models if params & model.mask == model.value]
    return max(matches, key=lambda model: model.mask.bit_count(), default=None)


def is_actor_model(collection: Collection | None) -> bool:
    if collection is None or collection.library is None:
        return False
    return library_path(collection.library).parent.as_posix().endswith(f"/{ACTOR_MODELS_FOLDER}")


def link_model(model: ActorModel) -> Collection | None:
    for collection in bpy.data.collections:
        if collection.name == model.collection and is_actor_model(collection) and not collection.is_missing:
            return collection
    with bpy.data.libraries.load(str(model.file), link=True) as (_, data):
        data.collections = [model.collection]
    return data.collections[0]


def show_models(show: bool):
    for obj in bpy.data.objects:
        if obj.type != "EMPTY" or obj.library is not None:
            continue
        current = obj.instance_collection
        if current is not None and not is_actor_model(current):
            continue  # The user's own

        model = find_model(obj) if show else None
        if model is None:
            if current is not None:
                obj.instance_collection = None
                obj.instance_type = "NONE"
        elif current is None or current.name != model.collection or current.is_missing:
            collection = link_model(model)
            if collection is not None:
                obj.instance_collection = collection
                obj.instance_type = "COLLECTION"


def update_actor_models():
    show = bpy.context.scene.fast64.oot.show_actor_models
    if show:
        update_model_files()
    show_models(show)


def update_timer():
    try:
        if not bpy.app.is_job_running("RENDER"):
            update_actor_models()
    except Exception as e:
        # The models are only an aid, so go on without them
        print(f"Could not update the actor models: {e}")
    return UPDATE_INTERVAL


@persistent
def hide_before_save(_):
    show_models(False)


@persistent
def show_after_save(_):
    # Only if it didn't run in the background, like the timer
    if bpy.app.timers.is_registered(update_timer):
        update_timer()


def actor_models_register():
    bpy.app.handlers.save_pre.append(hide_before_save)
    bpy.app.handlers.save_post.append(show_after_save)
    bpy.app.handlers.save_post_fail.append(show_after_save)
    if not bpy.app.background:
        bpy.app.timers.register(update_timer, first_interval=UPDATE_INTERVAL, persistent=True)


def actor_models_unregister():
    if bpy.app.timers.is_registered(update_timer):
        bpy.app.timers.unregister(update_timer)
    bpy.app.handlers.save_post_fail.remove(show_after_save)
    bpy.app.handlers.save_post.remove(show_after_save)
    bpy.app.handlers.save_pre.remove(hide_before_save)
