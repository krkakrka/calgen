"""Lithuanian public holidays (valstybinės šventės), 2027."""
from __future__ import annotations

from datetime import date

_HOLIDAYS_2027 = {
    (1, 1): "Naujieji metai",
    (2, 16): "Valstybės atkūrimo diena",
    (3, 11): "Nepriklausomybės atkūrimo diena",
    (3, 28): "Velykos",
    (3, 29): "Antroji Velykų diena",
    (5, 1): "Darbo diena",
    (5, 2): "Motinos diena",
    (6, 6): "Tėvo diena",
    (6, 24): "Joninės (Rasos)",
    (7, 6): "Valstybės diena",
    (8, 15): "Žolinė",
    (11, 1): "Visų šventųjų diena",
    (11, 2): "Vėlinės",
    (12, 24): "Kūčios",
    (12, 25): "Kalėdos",
    (12, 26): "Kalėdos",
}


def holidays(year: int) -> dict[date, str]:
    if year != 2027:
        raise ValueError(f"Holidays are only defined for 2027 (got {year}).")
    return {date(year, m, d): name for (m, d), name in _HOLIDAYS_2027.items()}
