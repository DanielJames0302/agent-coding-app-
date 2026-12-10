
from __future__ import annotations
from pathlib import Path
import re

import yaml

from dataclasses import dataclass


@dataclass(frozen=True)
class SkillCommand:
    name: str
    arguments: list[str]
    raw_arguments: str


@dataclass(frozen=True)
class SkillMetadata:
    name: str
    description: str
    body: str
    context: str | None
    path: Path


def substitute_skill_arguments(
    body: str,
    arguments: list[str],
    raw_arguments: str,
) -> str:
    """Expand numbered and whole-argument placeholders in a skill body."""
    def replace_numbered(match: re.Match[str]) -> str:
        index = int(match.group(1))
        return arguments[index] if index < len(arguments) else ""

    body = re.sub(r"\$(\d+)", replace_numbered, body)
    return body.replace("$ARGUMENTS", raw_arguments)


class SkillCommandParser:
    def __init__(self, catalog: SkillCatalog):
        self.catalog = catalog

    def parse(self, text: str) -> list[SkillCommand]:

        commands: list[SkillCommand] = []
        parts = text.split()

        i = 0

        while i < len(parts) and parts[i].startswith("/"):
            name = parts[i][1:]

            try:
                self.catalog.skill_resolve(name)
            except KeyError:
                break

            i += 1

        if i == 0:
            return commands
        
        raw_arguments = " ".join(parts[i:])
        arguments = raw_arguments.split()

        for part in parts[:i]:
            commands.append(
                SkillCommand(
                    name=part[1:],
                    arguments=arguments,
                    raw_arguments=raw_arguments
                )
            )
                 

        return commands


class SkillInvoker:
    def __init__(self, catalog: SkillCatalog):
        self.catalog = catalog

    def invoke(self, command: SkillCommand) -> str:
        body = self.catalog.skill_resolve(command.name)
        body = substitute_skill_arguments(
            body,
            command.arguments,
            command.raw_arguments,
        )

        skill_path = self.catalog.skill_path(command.name)
        if (skill_path / "scripts").is_dir():
            body = (
                f"Skill: {command.name} (located at {skill_path})\n"
                "Paths in the instructions below are relative to that folder.\n\n"
                + body
            )
        return body

class SkillCatalog:
    def __init__(self, root: Path = Path(".claude/skills")):
        self.root = root
        self._skills: dict[str, SkillMetadata] = {}
        self._skill_body: dict[str, str] = dict()
        self._skill_path: dict[str, Path] = dict()
        self.descriptions()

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
            self._skill_path[name] = skill_file.parent
            context = metadata.get("context")
            if not isinstance(context, str):
                context = None
            self._skills[name] = SkillMetadata(
                name=name,
                description=description,
                body=body,
                context=context,
                path=skill_file.parent,
            )
        return skills

    def skill_resolve(self, skill_name: str):
        try:
            return self._skill_body[skill_name]
        except KeyError:
            raise KeyError(f"Unknown skill: {skill_name}") from None

    def skill_path(self, skill_name: str) -> Path:
        try:
            return self._skill_path[skill_name]
        except KeyError:
            raise KeyError(f"Unknown skill: {skill_name}") from None

    def skill_context(self, skill_name: str) -> str | None:
        try:
            return self._skills[skill_name].context
        except KeyError:
            raise KeyError(f"Unknown skill: {skill_name}") from None
    def system_prompt(self) -> str | None:
        skills = self.descriptions()
        if not skills:
            return None


        lines = ["You have access to the following skills:", ""]
        lines.extend(f"- {name}: {description}" for name, description in skills)
        lines.extend([
            "",
            "If a skill matches the user's request, call the Skill tool with its name",
            "and follow the instructions it returns.",
        ])
        return "\n".join(lines)
