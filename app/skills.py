
from pathlib import Path
import re

import yaml

from dataclasses import dataclass
from __future__ import annotations

@dataclass(frozen=True)
class SkillCommand:
    name: str
    arguments: list[str]
    raw_arguments: str

class SkillCommandParser:
    def __init__(self, catalog: SkillCatalog):
        self.catalog = catalog
    def parse(self, text: str) -> SkillCommand | None:
        if not text.startswith("/"):
            return None

        commands = []

        
        parts = text.split()

        i = 0

        n = len(parts)
        while i < n:
            part = parts[i]

            if part.startswith("/") and SkillCatalog.skill_resolve(part[1:]) == None:
                break

        raw_arguments = parts[i:] if len(parts[i:]) > 1 else ""

        for j in range(0,i):
            commands.append(
                SkillCommand(
                    name=parts[j],
                    arguments=raw_arguments,
                    raw_arguments=" ".join(raw_arguments),
                )
            ) 
                 

        return commands


class SkillInvoker:
    def __init__(self, catalog: SkillCatalog):
        self.catalog = catalog

    def invoke(self, command: SkillCommand) -> str:
        body = self.catalog.skill_resolve(command.name)

        def replace_numbered(match):
            index = int(match.group(1))
        
            return command.arguments[index] if index < len(command.arguments) else ""
         
        body = re.sub(r"\$(\d+)", replace_numbered, body)
        
        body = body.replace("$ARGUMENTS", command.raw_arguments)

        return body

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
