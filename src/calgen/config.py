"""Load config.yaml. Paths in the config are resolved relative to the config file."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Person:
    id: str
    name: str
    month: int
    day: int
    weight: float
    portrait: Path  # photos/people/<id>/portrait.<ext> (may not exist)


@dataclass
class FamilyDay:
    """A birthday or an anniversary shown in the grid and the sidebar."""
    kind: str           # "birthday" | "anniversary"
    key: str            # person id or event id (used for file names)
    month: int
    day: int
    label: str          # person name or anniversary label
    photo: Path         # circle photo chosen by the user; may not exist
    people: list[str] = field(default_factory=list)  # person ids in the photo


@dataclass
class Config:
    root: Path
    raw: dict
    people: list[Person]
    anniversaries: list[FamilyDay]

    @property
    def cal(self) -> dict:
        return self.raw["calendar"]

    @property
    def year(self) -> int:
        return int(self.cal["year"])

    @property
    def seed(self) -> int:
        return int(self.cal.get("seed", 42))

    def family_days(self, month: int) -> list[FamilyDay]:
        days = [FamilyDay("birthday", p.id, p.month, p.day, p.name, p.portrait, [p.id])
                for p in self.people if p.month == month]
        days += [a for a in self.anniversaries if a.month == month]
        return sorted(days, key=lambda d: d.day)


IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".heic")


def find_image(base: Path) -> Path:
    """`base` without extension -> the first existing image file, else base + '.jpg'."""
    for ext in IMAGE_EXTS:
        for cand in (base.with_suffix(ext), base.with_suffix(ext.upper())):
            if cand.exists():
                return cand
    return base.with_suffix(".jpg")


def _mmdd(value) -> tuple[int, int]:
    mm, dd = (int(x) for x in str(value).split("-"))
    return mm, dd


def _check_unique(section: str, ids: list[str]) -> None:
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(f"duplicate id(s) in {section}: {', '.join(dupes)} (each id must be unique)")


def load_config(path: str | Path) -> Config:
    path = Path(path).resolve()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    root = path.parent
    people = []
    for p in raw.get("people", []):
        mm, dd = _mmdd(p["birthday"])
        people.append(
            Person(
                id=p["id"],
                name=p["name"],
                month=mm,
                day=dd,
                weight=float(p.get("weight", 1.0)),
                portrait=find_image(root / "photos" / "people" / p["id"] / "portrait"),
            )
        )
    anniversaries = []
    _check_unique("people", [p.id for p in people])
    _check_unique("anniversaries", [a["id"] for a in raw.get("anniversaries") or []])
    names = {p.id: p.name for p in people}
    for a in raw.get("anniversaries") or []:
        mm, dd = _mmdd(a["date"])
        ids = list(a.get("people") or [])
        unknown = [i for i in ids if i not in names]
        if unknown:
            raise ValueError(f"anniversary {a['id']!r}: unknown people {unknown}")
        label = a.get("label") or " ir ".join(names[i] for i in ids) or a["id"]
        photo = find_image(root / "photos" / "anniversaries" / a["id"] / "portrait")
        anniversaries.append(FamilyDay("anniversary", a["id"], mm, dd, label, photo, ids))
    return Config(root=root, raw=raw, people=people, anniversaries=anniversaries)
