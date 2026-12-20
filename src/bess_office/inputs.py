"""Load and align the model inputs: PV, demand and day-ahead prices.

Used by main.py, scripts/check_bat8.py and the tests, so all of them run on
exactly the same quarter-hourly data.
"""

from dataclasses import dataclass

import pandas as pd

from bess_office.config import CONFIG
from bess_office.fetch_load import derive_peak_kwh_per_quarter, get_relative_profile
from bess_office.fetch_prices import get_day_ahead_prices
from bess_office.fetch_pv import get_pv_profile


@dataclass
class Inputs:
    """Aligned model inputs, all on the same quarter-hourly index."""

    pv_kwh: pd.Series  # PV generation, kWh per quarter-hour
    load_kwh: pd.Series  # building demand, kWh per quarter-hour
    prices_eur_mwh: pd.Series  # day-ahead price, EUR/MWh
    peak_kwh_per_quarter: float  # scale of the load profile (DATA-8)


def load_inputs() -> Inputs:
    """
    Load PV, demand and prices for the configured year and align them to
    quarter-hours.

    Returns
    -------
    Inputs
        pv_kwh, load_kwh and prices_eur_mwh on one shared, tz-aware
        (Europe/Amsterdam) quarter-hourly index, plus the load scale
        peak_kwh_per_quarter.
    """
    # PV: hourly from PVGIS, interpolated to quarter-hours rather than
    # averaging the load to hours, so the quarter-hour peak is kept (DATA-2).
    pv = get_pv_profile()  # power in W
    pv_quarter_w = pv.resample("15min").interpolate("linear")  # still W
    # Convert to energy only now: interpolating power is physically correct,
    # and kWh needs the final timestep length.
    pv_quarter = pv_quarter_w * CONFIG.sim.timestep_hours / 1000  # kWh per quarter-hour

    # Load: profile shape (Liander, already quarter-hourly) times the scale
    # derived from area and intensity (DATA-8). The scale depends on both the
    # building and this profile's shape, so it is derived here, not stored.
    relative_profile = get_relative_profile()
    peak_kwh_per_quarter = derive_peak_kwh_per_quarter(
        area_m2=CONFIG.building.area_m2,
        annual_kwh_per_m2=CONFIG.building.annual_kwh_per_m2,
        relative_profile=relative_profile,
    )
    load = relative_profile * peak_kwh_per_quarter

    # Prices: hourly in 2023 (before the 15-minute market of October 2025), so
    # each hour's price is held constant over its quarter-hours, not
    # interpolated (DATA-2).
    prices = get_day_ahead_prices(
        pd.Timestamp(f"{CONFIG.pv.year}-01-01", tz="Europe/Amsterdam"),
        pd.Timestamp(f"{CONFIG.pv.year + 1}-01-01", tz="Europe/Amsterdam"),
    )
    prices_quarter = prices.resample("15min").ffill()

    # Align: keep only the quarter-hours present in both PV and load (they can
    # differ at the year's edges and around the clock changes), then match the
    # prices to that index.
    pv_quarter, load = pv_quarter.align(load, join="inner")
    prices_quarter = prices_quarter.reindex(load.index, method="ffill")

    return Inputs(
        pv_kwh=pv_quarter,
        load_kwh=load,
        prices_eur_mwh=prices_quarter,
        peak_kwh_per_quarter=peak_kwh_per_quarter,
    )
