
import json
import os
import subprocess

from pathlib import Path
from urllib.parse import unquote, urlparse

from app.skills import SkillCommand, SkillInvoker, substitute_skill_arguments


class Tool:

    def schema(self) -> dict:
        raise NotImplementedError
    
    def execute(self, arguments: dict) -> str:
        raise NotImplementedError



class ReadTool(Tool):
    name = "Read"

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": "Read and return the contents of a file",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string"}
                    },
                    "required": ["file_path"],
                },
            },
        }

    def execute(self, arguments: dict) -> str:
        with open(arguments["file_path"], encoding="utf-8") as file:
            file_content = file.read()
            return str(file_content)


class WriteTool(Tool):
    name = "Write"

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": "Write",
                "description": "Write content to a file",
                "parameters": {
                "type": "object",
                "required": ["file_path", "content"],
                "properties": {
                    "file_path": {
                    "type": "string",
                    "description": "The path of the file to write to"
                    },
                    "content": {
                    "type": "string",
                    "description": "The content to write to the file"
                    }
                }
                }
            }
        }

    def execute(self, arguments: dict) -> str:
        with open(arguments["file_path"], 'w', encoding="utf-8") as file:
            file.write(arguments["content"])
            return f"Successfully wrote to {arguments["file_path"]}"

class BashTool(Tool):
    name = "Bash"

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": "Bash",
                "description": "Execute a shell command",
                "parameters": {
                "type": "object",
                "required": ["command"],
                "properties": {
                    "command": {
                    "type": "string",
                    "description": "The command to execute"
                    }
                }
                }
            }
        }

    def execute(self, arguments: dict) -> str:
        command = arguments["command"]
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True
        )

        return result.stdout if result.stdout else result.stderr


class SkillTool(Tool):
    name = "Skill"

    def __init__(self, skill_invoker: SkillInvoker, run_subagent=None):
        self._skill_invoker = skill_invoker
        self._run_subagent = run_subagent

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
            "name": "Skill",
            "description": "Load a skill's instructions into the conversation",
            "parameters": {
                "type": "object",
                "required": ["name"],
                "properties": {
                "name": { "type": "string", "description": "The name of the skill to use" },
                "args": { "type": "string", "description": "Optional arguments for the skill" }
                }
            }
            }
        }

    def execute(self, arguments: dict) -> str:
        name = arguments["name"]
        raw_arguments = arguments.get("args", "")
        skill_command = SkillCommand(
            name=name,
            arguments=raw_arguments.split(),
            raw_arguments=raw_arguments,
        )
        body = self._skill_invoker.invoke(skill_command)

        catalog = self._skill_invoker.catalog
        if catalog.skill_context(name) == "fork":
            if self._run_subagent is None:
                raise RuntimeError("Skill tool has no subagent runner")
            messages = [{"role": "user", "content": body}]
            answer = self._run_subagent(messages)
            return f"Skill {name} ran in a separate context and returned: {answer}"

        return body


class LSPTool(Tool):
    name = "LSP"

    def __init__(self, client):
        self.client = client
        self.opened_documents = {}

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": "LSP",
                "description": (
                    "Find where a symbol is defined or list its references. "
                    "Line and character are 1-based."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "operation": {
                            "type": "string",
                            "enum": ["goToDefinition", "findReferences"],
                        },
                        "filePath": {
                            "type": "string",
                            "description": "Absolute path, or relative to the current working directory.",
                        },
                        "line": {"type": "integer", "minimum": 1},
                        "character": {"type": "integer", "minimum": 1},
                    },
                    "required": ["operation", "filePath", "line", "character"],
                },
            },
        }

    def go_to_definition(self, arguments: dict, uri: str):
        result = self.client.request("textDocument/definition", {
                    "textDocument": {"uri": uri},
                    "position": {
                        "line": arguments["line"] - 1,
                        "character": arguments["character"] - 1,
                    },
                })
        if not result:
            return "No definition found"

        locations = result if isinstance(result, list) else [result]
        definitions = []
        for location in locations:
            # LocationLink uses targetUri/targetSelectionRange; Location uses uri/range.
            target_uri = location.get("targetUri", location.get("uri"))
            target_range = location.get("targetSelectionRange", location.get("range"))
            start = target_range["start"]
            parsed_uri = urlparse(target_uri)
            definition_path = Path(unquote(parsed_uri.path))
            relative_path = os.path.relpath(definition_path, Path.cwd())
            definitions.append(
                f"Defined in {relative_path}:{start['line'] + 1}:{start['character'] + 1}"
            )
        return "\n".join(definitions)


    def find_references(self, arguments: dict, uri: str):
        result = self.client.request("textDocument/references", {
                            "textDocument": {"uri": uri},
                            "position": {
                                "line": arguments["line"] - 1,
                                "character": arguments["character"] - 1,
                            },
                            "context": {
                                "includeDeclaration": True
                            }
                        })

        if not result:
            return "No references found"


        locations = result if isinstance(result, list) else [result]
        references_by_file = dict()
        for location in locations:
            # LocationLink uses targetUri/targetSelectionRange; Location uses uri/range.
            target_uri = location.get("targetUri", location.get("uri"))
            target_range = location.get("targetSelectionRange", location.get("range"))
            start = target_range["start"]
            parsed_uri = urlparse(target_uri)
            definition_path = Path(unquote(parsed_uri.path))
            relative_path = os.path.relpath(definition_path, Path.cwd())
            ref_line = start['line'] + 1
            ref_character = start['character'] + 1

            references_by_file.setdefault(relative_path, []).append((ref_line, ref_character))

        total_references = len(locations)
        total_files = len(references_by_file.keys())

        output = [f"Found {total_references} references across {total_files} files:"]
        for key, value in references_by_file.items():
            output.append(f"{key}:")

            for line, character in value:
                output.append(f"Line {line}:{character}")

        return "\n".join(output)
        
    def execute(self, arguments: dict) -> str:
        path = Path(arguments["filePath"]).resolve()
        uri = path.as_uri()
        language = self.client.extension_to_language.get(path.suffix)
        if language is None:
            return f"No language server configured for {path.suffix or path.name}"

        content = path.read_text(encoding="utf-8")
        document = self.opened_documents.get(uri)
        if document is None:
            self.client.notify("textDocument/didOpen", {
                "textDocument": {
                    "uri": uri, "languageId": language, "version": 1, "text": content,
                }
            })
            self.opened_documents[uri] = (1, content)
        elif document[1] != content:
            version = document[0] + 1
            self.client.notify("textDocument/didChange", {
                "textDocument": {"uri": uri, "version": version},
                "contentChanges": [{"text": content}],
            })
            self.opened_documents[uri] = (version, content)

        operation = arguments["operation"]
        if operation == "goToDefinition":
            return self.go_to_definition(arguments, uri)

        elif operation == "findReferences":
            return self.find_references(arguments, uri)

        return ""

class ToolRegistry:
    def __init__(self):
        self._tools: dict[str,Tool] = dict()

    def get_tools(self):
        result = []
        for _, tool in self._tools.items():
            result.append(tool.schema())

        return result

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def dispatch(self, tool_call):
        name = tool_call.function.name
        arguments = json.loads(tool_call.function.arguments)
        tool = self._tools[name]

        result = tool.execute(arguments)
        return {
            "role": "tool",
            "tool_call_id": tool_call.id,
            "content": result
        }
