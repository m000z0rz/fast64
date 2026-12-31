from types import SimpleNamespace

from ...f3d.f3d_gbi import DLFormat
from ..f3d.operators import ootConvertMeshToC
from .object_export import ObjectExport, ObjectExportProperties


class Z64_MakeDisplayListProperties(ObjectExportProperties):
    pass


class DisplayListExport(ObjectExport):
    key = "display_list"
    label = "Display List"
    properties = Z64_MakeDisplayListProperties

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
        # Textures are always embedded: PNGs next to the C files would be outputs make doesn't know about
        ootConvertMeshToC(self.obj, self.transform(), DLFormat.Static, False, settings)
