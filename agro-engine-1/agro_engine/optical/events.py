"""Detection of sudden drops in the NDVI series and classification by likely cause.
It is not a definitive diagnosis; it shows where to look in the field."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum

from ..config import DROP_MAX_GAP, MIN_DROP, PATCHY_SPREAD
from .series import Observation


class DropKind(str, Enum):
    SUDDEN = "ani"
    RIPENING_ACCELERATED = "olgunlasma_hizlanan"
    RIPENING = "olgunlasma"
    RIPENING_ONSET = "olgunlasma_baslangici"
    HARVEST = "hasat"
    TRANSIENT = "gecici"

    @property
    def label(self) -> str:
        return {
            DropKind.SUDDEN: "ani düşüş: dolu, sel, don ya da hastalık olabilir",
            DropKind.RIPENING_ACCELERATED: "olgunlaşma sırasında hızlanan düşüş: hasar olabilir",
            DropKind.RIPENING: "olgunlaşma / kuruma (doğal düşüş)",
            DropKind.RIPENING_ONSET: "düzenli düşüşün başlangıcı: olgunlaşma olabilir",
            DropKind.HARVEST: "hasat ya da biçim olabilir",
            DropKind.TRANSIENT: "geçici: bulut / pus kalıntısı olabilir",
        }[self]

    @property
    def suspicious(self) -> bool:
        """Types that may be damage (candidates for mapping)."""
        return self in (DropKind.SUDDEN, DropKind.RIPENING_ACCELERATED)


@dataclass
class DropEvent:
    before: date
    after: date
    ndvi_before: float
    ndvi_after: float
    drop: float
    patchy: bool        # distribution within the field increased: typical for hail/flood
    kind: DropKind


def detect_drops(obs: list[Observation], min_drop: float = MIN_DROP,
                 max_gap: int = DROP_MAX_GAP) -> list[DropEvent]:
    """Finds the intervals between two consecutive usable observations in which NDVI dropped by more than `min_drop`,
    and classifies them by the slope before/after."""
    pts = [(o.day, o.ndvi, o.ndvi_spread) for o in obs if o.usable]
    events = []
    for i in range(1, len(pts)):
        (d0, v0, s0), (d1, v1, s1) = pts[i - 1], pts[i]
        gap = (d1 - d0).days
        drop = v0 - v1
        if gap > max_gap or drop < min_drop:
            continue
        rate = -drop / gap
        kind = DropKind.SUDDEN
        if i >= 2:
            dp, vp, _ = pts[i - 2]
            if (d0 - dp).days <= 30:
                prior = (v0 - vp) / max((d0 - dp).days, 1)
                if prior < -0.003:  # the drop had already started
                    kind = (DropKind.RIPENING_ACCELERATED if rate < 2 * prior
                            else DropKind.RIPENING)
        nxt = pts[i + 1] if i + 1 < len(pts) else None
        if kind is DropKind.SUDDEN and nxt and (nxt[0] - d1).days <= 30:
            next_rate = (nxt[1] - v1) / max((nxt[0] - d1).days, 1)
            if next_rate <= 0.5 * rate:  # continues to fall at the same rate
                kind = DropKind.RIPENING_ONSET
        if v1 < 0.30 and (nxt is None or nxt[1] < 0.30):
            kind = DropKind.HARVEST
        if nxt and (nxt[0] - d1).days <= 15 and nxt[1] - v1 > 0.7 * drop:
            kind = DropKind.TRANSIENT
        events.append(DropEvent(d0, d1, v0, v1, drop, (s1 - s0) >= PATCHY_SPREAD, kind))
    return events


def pick_event(events: list[DropEvent]) -> DropEvent | None:
    """The event to map: first the largest of the types that may be damage."""
    pool = [e for e in events if e.kind.suspicious] or events
    return max(pool, key=lambda e: e.drop) if pool else None
