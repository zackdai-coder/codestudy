"""Skills 加载器：把 Markdown 学习方法论与知识卡片外化，按标签/关键词按需注入。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Skill:
    name: str
    title: str
    description: str
    tags: list[str] = field(default_factory=list)
    body: str = ""
    path: str = ""


class SkillLoader:
    def __init__(self, skills_dir: Path) -> None:
        self.skills_dir = skills_dir
        self._skills: dict[str, Skill] = {}
        self.reload()

    def reload(self) -> None:
        self._skills.clear()
        if not self.skills_dir.exists():
            return
        for md in sorted(self.skills_dir.glob("*.md")):
            text = md.read_text(encoding="utf-8", errors="ignore")
            meta, body = _parse_frontmatter(text)
            name = meta.get("name", md.stem)
            tags = [t.strip().lower() for t in meta.get("tags", "").split(",") if t.strip()]
            self._skills[name] = Skill(
                name=name,
                title=meta.get("title", name),
                description=meta.get("description", ""),
                tags=tags,
                body=body.strip(),
                path=md.name,
            )

    def list_skills(self) -> list[Skill]:
        return list(self._skills.values())

    def get(self, name: str) -> Skill | None:
        return self._skills.get(name)

    def match(self, query: str, limit: int = 2) -> list[Skill]:
        q = query.lower()
        scored: list[tuple[int, Skill]] = []
        for s in self._skills.values():
            score = 0
            if s.name.lower() in q:
                score += 4
            if s.title.lower() in q:
                score += 3
            for t in s.tags:
                if t and t in q:
                    score += 2
            if score > 0:
                scored.append((score, s))
        scored.sort(key=lambda x: -x[0])
        return [s for _, s in scored[:limit]]


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    return meta, parts[2]
