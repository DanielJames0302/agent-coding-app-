from pathlib import Path

import yaml

class SkillCatalog:
    def __init__(self, root: Path = Path(".claude/skills")):
        self.root = root
        self._skills = []
        self._skill_body: dict[str, str] = dict()

    def descriptions(self) -> list[tuple[str, str]]:
        skills = []

        for skill_file in sorted(self.root.glob("*/SKILL.md")):
            text = skill_file.read_text(encoding="utf-8")

            if not text.startswith("---\n"):
                continue

            parts = text.split("---", 2)
            if len(parts) < 3:
                continue

            metadata = yaml.safe_load(parts[1])
            if not isinstance(metadata, dict):
                continue


            name = metadata.get("name", skill_file.parent.name)
            description = metadata.get("description")
            if not isinstance(name, str) or not isinstance(description, str):
                continue

            skills.append((name, description))

            body = parts[2].lstrip("\r\n")

            self._skill_body[name] = body
        return skills

    def skill_resolve(self, skill_name: str):
        try:
            return self._skill_body[skill_name]
        except KeyError:
            raise KeyError(f"Unknown skill: {skill_name}") from None

    def system_prompt(self) -> str | None:
        skills = self.descriptions()
        if not skills:
            return None


        lines = ["You have access to the following skills:", ""]
        lines.extend(f"- {name}: {description}" for name, description in skills)
        return "\n".join(lines)
