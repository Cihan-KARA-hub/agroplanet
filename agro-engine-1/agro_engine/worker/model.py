"""Worker'ın işlediği tarla ve sezonlar (app şemasından okunan hâliyle)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from ..core.crops import CROPS, Crop
from ..field.geometry import FieldGeom

#: Sezon penceresi: ekimden önce çıplak toprağı, hasattan sonra anızı da görmek için pay.
SEASON_PAD_BEFORE = timedelta(days=30)
SEASON_PAD_AFTER = timedelta(days=20)
#: Girilen sezon uzunluğunun ürünün tablo uzunluğuna oranı bu aralıkta değilse tarihler şüphelidir.
SEASON_LENGTH_RANGE = (0.6, 1.5)
#: Sezonu olmayan tarlada geriye ne kadar bakılır.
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
        """Ürün parametreleri. Evre uzunlukları: girilmişse onlar, hasat ya da beklenen bitiş
        biliniyorsa tablo bu sezona ölçeklenir, ikisi de yoksa tablo olduğu gibi."""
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
        """Girilen sezon uzunluğu ürün için akla yatkın mı? Değilse (ör. ekim yılı yanlış girilmiş)
        evreler tarihe uydurulmaz: tek bir yanlış tarih bütün su dengesini sessizce bozmasın."""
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
        """Sezonun son günü: hasat, yoksa beklenen bitiş, yoksa ürünün sezon uzunluğu."""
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
        """Bütün sezonları kapsayan tarih aralığı (uydu ve hava bir kez çekilir)."""
        if not self.seasons:
            return today - DEFAULT_LOOKBACK, today
        windows = [s.window(today) for s in self.seasons]
        return min(w[0] for w in windows), max(w[1] for w in windows)

    def season_on(self, day: date) -> SeasonTarget | None:
        return next((s for s in self.seasons if s.covers(day)), None)
