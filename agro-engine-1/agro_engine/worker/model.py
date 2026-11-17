"""The fields and seasons the worker processes (as read from the app schema)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from ..core.crops import CROPS, Crop
from ..field.geometry import FieldGeom

#: Season window: margin to also see bare soil before sowing and stubble after harvest.
SEASON_PAD_BEFORE = timedelta(days=30)
SEASON_PAD_AFTER = timedelta(days=20)
#: If the ratio of the entered season length to the crop's table length is not in this range, the dates are suspect.
SEASON_LENGTH_RANGE = (0.6, 1.5)
#: How far back to look for a field with no season.
DEFAULT_LOOKBACK = timedelta(days=365)


@dataclass(frozen=True)
class IrrigationRecord:
    day: date
    gross_mm: float
    method: str | None


@dataclass
class SeasonTarget:
    id: int
    crop_code: str
    planting: date
    expected_end: date | None
    harvest: date | None
    stage_days: list[int] | None
    irrigations: list[IrrigationRecord] = field(default_factory=list)

    @property
    def crop(self) -> Crop:
        """Crop parameters. Stage lengths: if entered, those; if the harvest or expected end
        is known, the table is scaled to this season; if neither, the table as it is."""
        c = CROPS[self.crop_code]
        if self.stage_days:
            return c.with_stages(*self.stage_days)
        known = self.harvest or self.expected_end
        if known and self.length_plausible:
            return c.fitted_to((known - self.planting).days + 1)
        return c

    @property
    def length_days(self) -> int | None:
        known = self.harvest or self.expected_end
        return (known - self.planting).days + 1 if known else None

    @property
    def length_plausible(self) -> bool:
        """Is the entered season length plausible for the crop? If not (e.g. the sowing year was entered wrongly)
        the stages are not fitted to the dates: so that a single wrong date does not silently corrupt the whole water balance."""
        n = self.length_days
        if n is None:
            return True
        base = CROPS[self.crop_code].season_length
        lo, hi = SEASON_LENGTH_RANGE
        return lo * base <= n <= hi * base

    @property
    def date_warning(self) -> str | None:
        if self.length_plausible:
            return None
        return (f"UYARI: sezon {self.length_days} gün, {CROPS[self.crop_code].name.lower()} için beklenen "
                f"~{CROPS[self.crop_code].season_length} gün; ekim ve hasat tarihlerini kontrol et "
                f"(evreler tablodan alındı)")

    @property
    def end(self) -> date:
        """The last day of the season: harvest, otherwise the expected end, otherwise the crop's season length."""
        if self.harvest:
            return self.harvest
        if self.expected_end:
            return self.expected_end
        return self.planting + timedelta(days=CROPS[self.crop_code].season_length - 1)

    @property
    def is_open(self) -> bool:
        return self.harvest is None

    def window(self, today: date) -> tuple[date, date]:
        return self.planting - SEASON_PAD_BEFORE, min(self.end + SEASON_PAD_AFTER, today)

    def covers(self, day: date) -> bool:
        return self.planting <= day <= self.end


@dataclass
class FieldTarget:
    id: int
    name: str
    geom: FieldGeom
    soil: str | None
    irrigation_method: str | None
    seasons: list[SeasonTarget] = field(default_factory=list)

    def window(self, today: date) -> tuple[date, date]:
        """The date range covering all seasons (satellite and weather are fetched once)."""
        if not self.seasons:
            return today - DEFAULT_LOOKBACK, today
        windows = [s.window(today) for s in self.seasons]
        return min(w[0] for w in windows), max(w[1] for w in windows)

    def season_on(self, day: date) -> SeasonTarget | None:
        return next((s for s in self.seasons if s.covers(day)), None)
