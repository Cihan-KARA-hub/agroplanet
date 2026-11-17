"""Sentinel-1 RTC sahne araması (Microsoft Planetary Computer, ücretsiz)."""
from __future__ import annotations

from ..config import S1_COLLECTION, S1_STAC_URL


def search_items(bbox, start: str, end: str):
    """İmzasız sahneler. İndirme izinleri (SAS) birkaç saatte dolduğu için imza, her geçiş
    indirilmeden hemen önce `signed` ile alınır; uzun indirmelerde 403 almamak için."""
    import pystac_client
    cat = pystac_client.Client.open(S1_STAC_URL)
    return list(cat.search(collections=[S1_COLLECTION], bbox=bbox,
                           datetime=f"{start}/{end}").items())


def needs_signing(item) -> bool:
    return any("blob.core.windows.net" in a.href for a in item.assets.values())


def signed(items):
    """Planetary Computer sahnelerini taze imzayla döndürür (kütüphane jetonu önbelleğe alır,
    süresi dolunca yeniler). Yerel ya da başka kaynaklı sahneler olduğu gibi döner."""
    if not any(needs_signing(it) for it in items):
        return list(items)
    import planetary_computer
    return [planetary_computer.sign(it) if needs_signing(it) else it for it in items]


def orbit_key(item) -> str:
    p = item.properties
    state = (p.get("sat:orbit_state") or "?")[:3]
    return f"{state}{p.get('sat:relative_orbit', '?')}"


def acq_key(item) -> str:
    """Bir geçişin kimliği: tarih + yörünge. Aynı gün aynı yörüngeden gelen komşu
    çerçeveler tek geçiş sayılır."""
    return f"{item.datetime:%Y-%m-%d}_{orbit_key(item)}"
