"""Convert the VEA csv files to parquet, once, and check the result.

- load_profiles_tabsep.csv -> load_profiles.parquet (float32, kW)
- hlt_profiles_tabsep.csv  -> hlt_profiles.parquet  (int8, 1 = high-load time)

Layout: one column per site (id as text), one row per quarter-hour, index in
Europe/Amsterdam (csv's are in fixed UTC+1, see INDEX). The csv's are left in
place. Exploration only: nothing here is part of the model in src/.

Run from the repo root:  uv run python scripts/convert_vea.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

VEA_DIR = Path(__file__).parent.parent / "data" / "vea"
N_SITES = 5359
N_QUARTERS = 35136  # 2016 is een schrikkeljaar: 366 x 96
CHUNK_ROWS = 250  # bedrijven per stuk bij het lezen van de csv

# Tijdzone: de csv's staan het hele jaar in wintertijd (UTC+1), zonder klokwissel. Gevonden door:
# - load: op 27 maart begint de werkdag in de data een uur eerder, op 30 oktober weer een uur
#   later (bij ~96% van de bedrijven met een duidelijk dagprofiel). Dus een vaste tijd.
# - hlt: de vensters verspringen op dezelfde dagen, ook precies een uur. Dus dezelfde tijd als load.
# - UTC+1 en niet UTC: de wintervensters rond postcode 31-33 en 37 zijn op het kwartier gelijk aan
#   die van Westfalen Weser Netz voor 2016 (MS 10:30-16:00 en 16:15-18:00 kloktijd,
#   https://www.ww-netz.com/fileadmin/WWN/Wir/Unternehmen/Netzdaten/Strom/Netzentgelte/HLZF_2016.pdf).
#   Voor load: de middagdip ligt in de winter rond 12:15, en verlichting volgt de zon bij UTC+1.
# Daarom eerst vastleggen als UTC+1 (heet "Etc/GMT-1", met omgekeerd teken) en dan omrekenen naar
# lokale tijd. Duitsland en Nederland hebben dezelfde klok. 27 maart heeft nu 92 kwartieren en
# 30 oktober 100; het totaal blijft 366 x 96.
INDEX = pd.date_range("2016-01-01 00:00", periods=N_QUARTERS, freq="15min", tz="Etc/GMT-1", name="time").tz_convert(
    "Europe/Amsterdam"
)


def read_chunks(csv: Path):
    """Read the csv per block of sites, without the empty last column (trailing tab)."""
    for chunk in pd.read_csv(csv, sep="\t", index_col="id", chunksize=CHUNK_ROWS, dtype=np.float32):
        yield chunk.loc[:, ~chunk.columns.str.startswith("Unnamed")]


def convert(csv: Path, parquet: Path, dtype: type) -> None:
    """
    Transpose a csv (row per site) into a parquet file (column per site).

    Raises
    ------
    ValueError
        If the number of sites or quarter-hours is not as expected, or if an
        hlt value is not -1, 0 or 1 (checked before the cast to int8, which
        would otherwise hide such values).
    """
    values = np.empty((N_QUARTERS, N_SITES), dtype=dtype)
    ids: list[str] = []
    for chunk in read_chunks(csv):
        if chunk.shape[1] != N_QUARTERS:
            raise ValueError(f"{csv.name}: {chunk.shape[1]} kwartieren, verwacht {N_QUARTERS}")
        block = chunk.to_numpy()
        # -1 komt voor bij 4 bedrijven; betekenis nog onbekend, dus ruw bewaard.
        if dtype is np.int8 and not np.isin(block, (-1, 0, 1)).all():
            raise ValueError(f"{csv.name}: waarden anders dan -1, 0 of 1 gevonden")
        start = len(ids)
        values[:, start : start + len(chunk)] = block.T.astype(dtype)
        ids += [str(int(i)) for i in chunk.index]
        print(f"  {csv.name}: {len(ids)} bedrijven", end="\r")
    if len(ids) != N_SITES:
        raise ValueError(f"{csv.name}: {len(ids)} bedrijven, verwacht {N_SITES}")
    pd.DataFrame(values, index=INDEX, columns=ids).to_parquet(parquet)
    print(f"\n  opgeslagen: {parquet.name}")


def check(seed: int = 0, n: int = 5) -> None:
    """Compare parquet with csv for n random sites: count, sum and peak. Print what differs."""
    load = pd.read_parquet(VEA_DIR / "load_profiles.parquet")
    hlt = pd.read_parquet(VEA_DIR / "hlt_profiles.parquet")
    problems = []

    for name, df in (("load", load), ("hlt", hlt)):
        if df.shape != (N_QUARTERS, N_SITES):
            problems.append(f"{name}: vorm {df.shape}, verwacht {(N_QUARTERS, N_SITES)}")
    if not hlt.isin([-1, 0, 1]).all().all():
        problems.append("hlt: waarden anders dan -1, 0 of 1")
    # Gemeld, geen fout: bij deze bedrijven staat naast 0 en 1 ook -1.
    with_minus_one = hlt.columns[(hlt == -1).any()].tolist()
    print(f"  hlt: {len(with_minus_one)} bedrijven met waarde -1: {with_minus_one}")

    ids = np.random.default_rng(seed).choice(load.columns, size=n, replace=False)
    rows = {int(i) + 1 for i in ids}  # +1: regel 0 is de kopregel (id's lopen 0..5358)
    csv = pd.read_csv(
        VEA_DIR / "load_profiles_tabsep.csv", sep="\t", index_col="id", skiprows=lambda r: r > 0 and r not in rows
    )
    csv = csv.loc[:, ~csv.columns.str.startswith("Unnamed")]
    for site in ids:
        from_csv = csv.loc[int(site)].astype("float64")
        from_parquet = load[site].astype("float64")
        same = (
            from_csv.count() == from_parquet.count()
            and np.isclose(from_csv.sum(), from_parquet.sum(), rtol=1e-6)
            and np.isclose(from_csv.max(), from_parquet.max(), rtol=1e-6)
        )
        print(
            f"  id {site:>5}: n {from_csv.count()} / {from_parquet.count()}, "
            f"som {from_csv.sum():,.1f} / {from_parquet.sum():,.1f}, "
            f"piek {from_csv.max():,.2f} / {from_parquet.max():,.2f} kW  {'ok' if same else 'VERSCHIL'}"
        )
        if not same:
            problems.append(f"id {site}: csv en parquet verschillen")

    print("Controle: alles klopt." if not problems else "Controle: PROBLEMEN\n  " + "\n  ".join(problems))


if __name__ == "__main__":
    convert(VEA_DIR / "load_profiles_tabsep.csv", VEA_DIR / "load_profiles.parquet", np.float32)
    convert(VEA_DIR / "hlt_profiles_tabsep.csv", VEA_DIR / "hlt_profiles.parquet", np.int8)
    print("Controle (csv tegen parquet, 5 willekeurige bedrijven):")
    check()
