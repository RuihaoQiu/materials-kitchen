"""MPtrj: Figshare release metadata and file manifest."""

from materials_kitchen.sources.base import MarkerSource


class Mptrj(MarkerSource):
    marker = b"mptrj"
    extra_hosts = frozenset({"api.figshare.com", "figshare.com", "ndownloader.figshare.com"})
