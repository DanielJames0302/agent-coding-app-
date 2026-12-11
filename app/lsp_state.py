from pathlib import Path
from urllib.parse import unquote, urlparse
import os

class LSPState:
    def __init__(self, client):
        self.client = client
        self.cursor = 0
        self.opened_documents = {}
        self.current_reports = {}
        self.report_versions = {}
        self.shown = {}

    def sync_file(self, path: Path):
        path = path.resolve()
        uri = path.as_uri()
        language = self.client.extension_to_language.get(path.suffix)

        if language is None:
            return 

        content = path.read_text(encoding="utf-8")
        previous = self.opened_documents.get(uri)

        if previous is None:
            version = 1
            self.client.notify("textDocument/didOpen", {
                "textDocument": {
                    "uri": uri,
                    "languageId": language,
                    "version": version,
                    "text": content,
                }
            })
        elif previous[1] != content:
            version = previous[0] + 1
            self.client.notify("textDocument/didChange", {
                "textDocument": {"uri": uri, "version": version},
                "contentChanges": [{"text": content}],
            })
        else:
            return

        self.opened_documents[uri] = (version, content)


    def poll(self):
        batch = self.client.notifications(after=self.cursor, timeout_ms=0)
        self.cursor = batch["cursor"]

        for notification in batch["notifications"]:
            if notification["method"] != "textDocument/publishDiagnostics":
                    continue


            params = notification["params"]
            uri = params["uri"]

            report_version = params.get("version")
            opened = self.opened_documents.get(uri)
            previous_version = self.report_versions.get(uri)

            if (
                report_version is not None
                and opened is not None
                and report_version < opened[0]
            ):
                continue
            if report_version is not None and previous_version is not None and report_version < previous_version:
                continue

            self.current_reports[uri] = params["diagnostics"]
            if report_version is not None:
                self.report_versions[uri] = report_version

        lines = []
        for uri, diagnostics in self.current_reports.items():
                previous_keys = self.shown.get(uri, set())
                current_keys = set()

                path = Path(unquote(urlparse(uri).path))
                relative_path = os.path.relpath(path, Path.cwd())

                for diagnostic in diagnostics:
                    start = diagnostic["range"]["start"]
                    end = diagnostic["range"]["end"]
                    key = (
                        diagnostic["message"],
                        diagnostic.get("severity"),
                        start["line"],
                        start["character"],
                        end["line"],
                        end["character"],
                    )
                    current_keys.add(key)

                    if key not in previous_keys:
                        lines.append(
                            f"{relative_path}: "
                            f"[Line {start['line'] + 1}:{start['character'] + 1}] "
                            f"{diagnostic['message']}"
                        )

                self.shown[uri] = current_keys

        if not lines:
            return ""

        return (
            "<new-diagnostics>"
            "The following new diagnostic issues were detected:\n"
            + "\n".join(lines)
            + "</new-diagnostics>"
        )
