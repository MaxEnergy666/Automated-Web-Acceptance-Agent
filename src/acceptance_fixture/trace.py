"""Keep native Playwright action timings without exporting cookies, DOM, payloads or sources."""

import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


def public_events(archive, run_id):
    with archive.open("trace.trace") as stream:
        for line in stream:
            event = json.loads(line)
            kind = event.get("type")
            if kind == "context-options":
                keys = ("version", "origin", "browserName", "playwrightVersion", "platform", "wallTime",
                        "monotonicTime", "contextId", "sdkLanguage")
                clean = {k: event[k] for k in keys if k in event}
                clean.update(title=run_id, options={})
            elif kind in ("before", "input", "after"):
                keys = ("callId", "parentId", "startTime", "endTime", "time", "class", "method", "pageId", "stepId")
                clean = {k: event[k] for k in keys if k in event}
                if kind == "before":
                    clean["params"] = {}
                if "error" in event:
                    clean["error"] = {"name": "ActionError", "message": "See the recorded step"}
            else:
                continue
            yield json.dumps({"type": kind, **clean}, ensure_ascii=False).encode() + b"\n"


@contextmanager
def record_trace(context, folder):
    with TemporaryDirectory(prefix="fixture-trace-") as workspace:
        raw = Path(workspace) / "private.zip"
        context.tracing.start(title=folder.name, screenshots=False, snapshots=False, sources=False)
        try:
            yield
        finally:
            context.tracing.stop(path=raw)
            pending = folder / "trace.tmp"
            try:
                with ZipFile(raw) as source, ZipFile(pending, "w", ZIP_DEFLATED) as archive:
                    with archive.open("trace.trace", "w") as out:
                        for event in public_events(source, folder.name):
                            out.write(event)
                    archive.writestr("trace.network", b"")
                pending.replace(folder / "trace.zip")
            finally:
                pending.unlink(missing_ok=True)
