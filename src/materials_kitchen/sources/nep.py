"""Published NEP models: the pinned upstream model listing."""

from materials_kitchen.sources.base import MarkerSource


class Nep(MarkerSource):
    marker = b"nep"
    rejects_html = True
