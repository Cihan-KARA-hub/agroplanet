"""Sentinel-2 L2A sahne araması (Element84 Earth Search, ücretsiz, hesap gerekmez)."""
from __future__ import annotations

from datetime import date

from ..config import S2_COLLECTION, S2_STAC_URL


def search_items(bbox, start: str, end: str, max_cloud: float):
    import pystac_client
    catalog = pystac_client.Client.open(S2_STAC_URL)
    return list(catalog.search(collections=[S2_COLLECTION], bbox=bbox,
                               datetime=f"{start}/{end}",
                               query={"eo:cloud_cover": {"lt": max_cloud}}).items())


def boa_offset_dn(props: dict) -> float:
    """Yansıma = (DN + offset) / 10000. 2022'den sonraki işleme sürümünde (>= 04.00)
    ESA değerlere +1000 ekledi; Earth Search bunu kendisi düzelttiyse özellikte belirtir."""
    if props.get("earthsearch:boa_offset_applied") is True:
        return 0.0
    pb = props.get("s2:processing_baseline")
    try:
        if pb is not None and float(pb) >= 4.0:
            return -1000.0
    except (TypeError, ValueError):
        pass
    return 0.0


def offsets_by_day(items) -> dict[date, float]:
    out: dict[date, float] = {}
    for it in items:
        out.setdefault(it.datetime.date(), boa_offset_dn(it.properties))
    return out
