"""实例登记表：id / 名称 / 备注 / profile 路径 / 创建时间。"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import ids


@dataclass
class Instance:
    id: str
    name: str
    note: str
    profile: str
    created_at: str

    @classmethod
    def from_dict(cls, data: dict) -> "Instance":
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            note=str(data.get("note", "")),
            profile=str(data.get("profile", "")),
            created_at=str(data.get("createdAt", "")),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "note": self.note,
            "profile": self.profile,
            "createdAt": self.created_at,
        }


@dataclass
class Registry:
    path: Path
    instances: dict[str, Instance] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "Registry":
        reg = cls(path=path)
        if not path.exists():
            return reg
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data.get("instances", {}).values():
            inst = Instance.from_dict(item)
            reg.instances[inst.id] = inst
        return reg

    def save(self) -> None:
        payload = {
            "version": 1,
            "instances": {k: v.to_dict() for k, v in self.instances.items()},
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def get(self, instance_id: str) -> Instance | None:
        return self.instances.get(instance_id)

    def add(self, name: str, note: str, profile: Path) -> Instance:
        inst = Instance(
            id=ids.new_id(set(self.instances)),
            name=name,
            note=note,
            profile=str(profile),
            created_at=datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        )
        profile.mkdir(parents=True, exist_ok=True)
        self.instances[inst.id] = inst
        self.save()
        return inst

    def remove(self, instance_id: str) -> Instance | None:
        inst = self.instances.pop(instance_id, None)
        if inst:
            self.save()
        return inst

    def update(self, instance_id: str, name: str | None = None, note: str | None = None) -> Instance | None:
        inst = self.instances.get(instance_id)
        if not inst:
            return None
        if name is not None:
            inst.name = name
        if note is not None:
            inst.note = note
        self.save()
        return inst

    def __len__(self) -> int:
        return len(self.instances)

    def values(self) -> list[Instance]:
        return list(self.instances.values())


__all__ = ["Instance", "Registry", "asdict"]
