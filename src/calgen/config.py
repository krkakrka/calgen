"""Load config.yaml. Paths in the config are resolved relative to the config file."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class Person:
    id: str
    name: str
    month: int
    day: int
    weight: float
    portrait: Path  # photos/people/<id>/portrait.jpg (may not exist)


@dataclass
class Config:
    root: Path
    raw: dict
    people: list[Person]

    @property
    def cal(self) -> dict:
        return self.raw["calendar"]

    @property
    def year(self) -> int:
        return int(self.cal["year"])

    @property
    def seed(self) -> int:
        return int(self.cal.get("seed", 42))


def load_config(path: str | Path) -> Config:
    path = Path(path).resolve()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    root = path.parent
    people = []
    for p in raw.get("people", []):
        mm, dd = (int(x) for x in str(p["birthday"]).split("-"))
        people.append(
            Person(
                id=p["id"],
                name=p["name"],
                month=mm,
                day=dd,
                weight=float(p.get("weight", 1.0)),
                portrait=root / "photos" / "people" / p["id"] / "portrait.jpg",
            )
        )
    return Config(root=root, raw=raw, people=people)
