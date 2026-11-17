"""Sentinel-1 RTC scene search (Microsoft Planetary Computer, free)."""
from __future__ import annotations

from ..config import S1_COLLECTION, S1_STAC_URL


def search_items(bbox, start: str, end: str):
    """Unsigned scenes. Because download permissions (SAS) expire within a few hours, the signature is obtained with `signed`
    just before each pass is downloaded; so as not to get 403 on long downloads."""
    import pystac_client
    cat = pystac_client.Client.open(S1_STAC_URL)
    return list(cat.search(collections=[S1_COLLECTION], bbox=bbox,
                           datetime=f"{start}/{end}").items())


def needs_signing(item) -> bool:
    return any("blob.core.windows.net" in a.href for a in item.assets.values())


def signed(items):
    """Returns Planetary Computer scenes with a fresh signature (the library caches the token
    and renews it when it expires). Scenes that are local or from another source are returned as they are."""
    if not any(needs_signing(it) for it in items):
        return list(items)
    import planetary_computer
    return [planetary_computer.sign(it) if needs_signing(it) else it for it in items]


def orbit_key(item) -> str:
    p = item.properties
    state = (p.get("sat:orbit_state") or "?")[:3]
    return f"{state}{p.get('sat:relative_orbit', '?')}"


def acq_key(item) -> str:
    """A pass's identifier: date + orbit. Neighbouring frames from the same orbit on the same day
    count as a single pass."""
    return f"{item.datetime:%Y-%m-%d}_{orbit_key(item)}"
