"""Sahne açıları: biyofiziksel modelin girdisi (güneş ve bakış açıları).

Öncelik sırası:
  1. sahnenin granül metadata dosyası (MTD_TL.xml / metadata.xml): ESA'nın hesapladığı
     ortalama güneş açıları ve bantların ortalama bakış açıları;
  2. STAC özellikleri (view:sun_elevation, view:sun_azimuth) — yalnızca güneş;
  3. tarih, saat ve konumdan güneş konumu (NOAA yaklaşımı).
Bakış açısı okunamazsa yaklaşık bir değer kullanılır ve `approximate` işaretlenir
(Sentinel-2 neredeyse dik bakar: bakış zenit açısı 0–12°).
"""
from __future__ import annotations

import math
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from .biophys import Angles

#: Bakış açısı bilinmezken: tarama genişliğinin ortası ve güneşe dik bakış (cos(göreli azimut) = 0).
APPROX_VIEW_ZENITH = 5.0
APPROX_RELATIVE_AZIMUTH = 90.0
#: Sentinel-2 yerel güneş saatiyle ~10:30'da geçer (önbellekte saat yoksa).
OVERPASS_LOCAL_SOLAR_HOUR = 10.5


def solar_position(when: datetime, lat: float, lon: float) -> tuple[float, float]:
    """(zenit, azimut) derece; NOAA güneş hesaplayıcısının yaklaşımı (±0.5°)."""
    when = when.astimezone(timezone.utc) if when.tzinfo else when.replace(tzinfo=timezone.utc)
    doy = when.timetuple().tm_yday
    hour = when.hour + when.minute / 60 + when.second / 3600
    g = 2 * math.pi / 365 * (doy - 1 + (hour - 12) / 24)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    tst = hour * 60 + eqtime + 4 * lon                      # gerçek güneş zamanı, dk
    ha = math.radians(tst / 4 - 180)
    phi = math.radians(lat)
    cosz = math.sin(phi) * math.sin(decl) + math.cos(phi) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1.0, min(1.0, cosz)))
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(phi) - math.tan(decl) * math.cos(phi)))
    return math.degrees(zen), (az + 180) % 360


def overpass_time(day, lon: float) -> datetime:
    """Önbellekte saat yoksa: o gün yerel güneş saatiyle 10:30 (UTC)."""
    utc_hour = OVERPASS_LOCAL_SOLAR_HOUR - lon / 15
    h = int(utc_hour)
    return datetime(day.year, day.month, day.day, h, int((utc_hour - h) * 60), tzinfo=timezone.utc)


def parse_granule_metadata(xml_text: str) -> Angles | None:
    """MTD_TL.xml'den ortalama güneş açıları ve bantların ortalama bakış açıları."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    def local(tag):
        return tag.rsplit("}", 1)[-1]
    sun = None
    views = []
    for el in root.iter():
        name = local(el.tag)
        if name == "Mean_Sun_Angle":
            vals = {local(c.tag): float(c.text) for c in el if c.text}
            sun = (vals.get("ZENITH_ANGLE"), vals.get("AZIMUTH_ANGLE"))
        elif name == "Mean_Viewing_Incidence_Angle":
            vals = {local(c.tag): float(c.text) for c in el if c.text}
            if "ZENITH_ANGLE" in vals and "AZIMUTH_ANGLE" in vals:
                views.append((vals["ZENITH_ANGLE"], vals["AZIMUTH_ANGLE"]))
    if not sun or None in sun or not views:
        return None
    vz = sum(v[0] for v in views) / len(views)
    # azimut ortalaması dairesel alınır (359° ile 1°'nin ortalaması 0°)
    sx = sum(math.sin(math.radians(v[1])) for v in views)
    cx = sum(math.cos(math.radians(v[1])) for v in views)
    va = math.degrees(math.atan2(sx, cx)) % 360
    return Angles(sun[0], sun[1], vz, va)


def fetch_granule_metadata(item, timeout: float = 15.0) -> Angles | None:
    asset = item.assets.get("granule_metadata")
    if asset is None:
        return None
    try:
        with urllib.request.urlopen(asset.href, timeout=timeout) as r:
            return parse_granule_metadata(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def from_item(item, lat: float, lon: float, fetch_metadata: bool = True) -> Angles:
    """Bir sahnenin açıları: metadata → STAC özellikleri → güneş konumu hesabı."""
    if fetch_metadata:
        a = fetch_granule_metadata(item)
        if a is not None:
            return a
    props = item.properties
    elev, az = props.get("view:sun_elevation"), props.get("view:sun_azimuth")
    if elev is not None and az is not None:
        sz, sa = 90.0 - float(elev), float(az)
    else:
        sz, sa = solar_position(item.datetime, lat, lon)
    return approximate_view(sz, sa)


def approximate_view(sun_zenith: float, sun_azimuth: float) -> Angles:
    return Angles(sun_zenith, sun_azimuth, APPROX_VIEW_ZENITH,
                  (sun_azimuth - APPROX_RELATIVE_AZIMUTH) % 360, approximate=True)


def for_cached_day(day, lat: float, lon: float) -> Angles:
    """Açısı kaydedilmemiş eski önbellek günü: güneş konumu hesabı + yaklaşık bakış."""
    return approximate_view(*solar_position(overpass_time(day, lon), lat, lon))
