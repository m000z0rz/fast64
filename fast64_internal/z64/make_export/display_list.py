from types import SimpleNamespace

from bpy.types import Object

from ...f3d.f3d_gbi import DLFormat
from ..f3d.operators import ootConvertMeshToC
from .object_export import ObjectExport, ObjectExportProperties


class Z64_MakeDisplayListProperties(ObjectExportProperties):
    pass


class DisplayListExport(ObjectExport):
    key = "display_list"
    label = "Display List"
    properties = Z64_MakeDisplayListProperties

    @classmethod
    def get_exported_symbols(cls, obj: Object):
        """Fast64 writes one display list per draw layer, and adds the layer to their names if there are several"""
        symbol = cls.get_symbol(obj)
        materials = [slot.material for slot in obj.material_slots]
        layers = {mat.f3d_mat.draw_layer.oot for mat in materials if mat is not None and mat.is_f3d}
        if len(layers) > 1:
            # Slots that no face uses aren't exported
            used = {face.material_index for face in obj.data.polygons}
            materials = [mat for i, mat in enumerate(materials) if i in used and mat is not None and mat.is_f3d]
            layers = dict.fromkeys(mat.f3d_mat.draw_layer.oot for mat in materials)
        if len(layers) > 1:
            return [f"{symbol}_{layer.lower()}_dl" for layer in layers]
        return [symbol]

    def export(self):
        self.select()
        # Stands in for OOTDLExportSettings
        settings = SimpleNamespace(
            isCustom=True,
            customPath=self.folder,
            folder="",
            isCustomFilename=True,
            filename=self.filename,
            customAssetIncludeDir="",
            removeVanillaData=False,
            actorOverlayName="",
            flipbookUses2DArray=False,
            flipbookArrayIndex2D=0,
        )
        # Textures are embedded in the C by choice, whatever the .blend's Save Textures setting, so that an export is
        # just a .c and a .h. Exporting PNGs instead would mean listing them in outputs() for make to convert
        ootConvertMeshToC(self.obj, self.transform(), DLFormat.Static, False, settings, self.symbol)
