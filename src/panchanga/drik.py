"""Swiss Ephemeris Drigganita adapter using the bundled Moshier model."""

from datetime import UTC, datetime, timedelta
from threading import Lock

from .daily import Place

EPOCH = datetime(2000, 1, 1, 12, tzinfo=UTC)
J2000 = 2451545.0
LOCK = Lock()
AYANAMSHAS = {"lahiri": "SIDM_LAHIRI", "raman": "SIDM_RAMAN", "krishnamurti": "SIDM_KRISHNAMURTI"}


def julian_day(moment: datetime) -> float:
    if moment.utcoffset() is None:
        raise ValueError("Ephemeris input must carry a time zone")
    return J2000 + (moment - EPOCH).total_seconds() / 86400


class SwissDrik:
    def __init__(self, ayanamsha: str, *, solar_horizon: str = "apparent_upper_limb"):
        import swisseph

        if ayanamsha not in AYANAMSHAS:
            raise ValueError(f"Choose an ayanamsha from {', '.join(AYANAMSHAS)}")
        if solar_horizon not in ("apparent_upper_limb", "geometric_center"):
            raise ValueError("Unknown solar horizon convention")
        self._swe = swisseph
        self._sidereal_mode = getattr(swisseph, AYANAMSHAS[ayanamsha])
        self._solar_horizon = solar_horizon
        self.profile = {
            "method": "drigganita",
            "ayanamsha": ayanamsha,
            "ephemeris": "swiss_ephemeris_moshier",
            "ephemeris_version": swisseph.version,
            "solar_horizon": solar_horizon,
            "elevation_m": 0,
        }

    def longitudes(self, moment: datetime) -> tuple[float, float]:
        swe = self._swe
        flags = swe.FLG_MOSEPH | swe.FLG_SIDEREAL
        jd = julian_day(moment)
        with LOCK:
            swe.set_sid_mode(self._sidereal_mode)
            sun, sun_flags = swe.calc_ut(jd, swe.SUN, flags)
            moon, moon_flags = swe.calc_ut(jd, swe.MOON, flags)
        if (sun_flags & flags) != flags or (moon_flags & flags) != flags:
            raise RuntimeError("Swiss Ephemeris did not use the requested calculation flags")
        return sun[0] % 360, moon[0] % 360

    def solar_event(self, after: datetime, place: Place, *, rising: bool) -> datetime | None:
        swe = self._swe
        mode = swe.CALC_RISE if rising else swe.CALC_SET
        if self._solar_horizon == "geometric_center":
            mode |= swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION
        with LOCK:
            status, times = swe.rise_trans(
                julian_day(after), swe.SUN, mode, (place.longitude, place.latitude, 0),
                1013.25, 15.0, swe.FLG_MOSEPH,
            )
        if status == -2:
            return None
        if status != 0:
            raise RuntimeError(f"Swiss Ephemeris solar event failed with status {status}")
        return EPOCH + timedelta(days=times[0] - J2000)
