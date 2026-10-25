"""EffectCraft policy around the product-owned SDK session and file receipts."""

from __future__ import annotations

import threading
from pathlib import Path

from .host import resolve_cli
from .image import validate_render_png
from .policy import REVIEWED_TOOLS, prepare_call
from .project import validate_static_project
from .sdk import ManagedMcpSession, NativeOutcomeUnknown, StdioMcpConfig
from .workspace import Workspace, logical_name


class EffectCraftNativeSession:
    def __init__(self, *, cli, workspace, timeout=30):
        self._operation_lock = threading.RLock()
        self.binary, self.binary_source = resolve_cli(cli)
        if self.binary is None:
            raise FileNotFoundError("EffectCraft CLI not found; configure EFFECTCRAFT_CLI or cli explicitly")
        self.workspace = Workspace(Path(workspace))
        self._staged: set[str] = set()
        root = str(self.workspace.private)
        self.client = ManagedMcpSession(
            StdioMcpConfig(
                product="effectcraft",
                binary=self.binary,
                args=["mcp", "--empty", "--automation-read-root", root, "--automation-write-root", root],
                cwd=self.workspace.private,
                timeout=timeout,
            )
        )

    @property
    def state(self):
        return self.client.state

    @property
    def server_info(self):
        return self.client.server_info

    def list_tools(self):
        return [dict(tool, adapter_callable=tool["name"] in REVIEWED_TOOLS) for tool in self.client.list_tools()]

    def describe_tool(self, name):
        return dict(self.client.describe_tool(name), adapter_callable=name in REVIEWED_TOOLS)

    def stage_input(self, source, name=None):
        with self._operation_lock:
            return self._stage_input(source, name)

    def _stage_input(self, source, name=None):
        if self.state not in {"new", "ready"}:
            raise RuntimeError("cannot stage a project in a closed or indeterminate session")
        selected = logical_name(name if name is not None else Path(source).name)
        if not selected.lower().endswith(".ecproj"):
            raise ValueError("EffectCraft currently stages only .ecproj project inputs")
        receipt = self.workspace.stage(Path(source), selected)
        receipt["project_admission"] = validate_static_project(
            self.workspace.read_private(selected, limit=8 * 1024 * 1024)
        )
        self._staged.add(selected)
        return receipt

    def call(self, name, arguments=None):
        # The public-file check and copy belong to the same operation as the
        # serialized native request; SDK wire serialization alone is not enough.
        with self._operation_lock:
            return self._call(name, arguments)

    def _call(self, name, arguments=None):
        prepared = prepare_call(name, arguments if arguments is not None else {}, self.workspace, self._staged)
        if name == "open_project":
            validate_static_project(
                self.workspace.read_private(Path(prepared.arguments["path"]).name, limit=8 * 1024 * 1024)
            )
        native = self.client.call(name, prepared.arguments)
        result = {"ok": not native.get("isError", False), "outcome": "completed", "native": native}
        if prepared.publication and result["ok"]:
            try:
                snapshot = self.workspace.read_private(prepared.publication, limit=8 * 1024 * 1024)
                if prepared.publication.lower().endswith(".ecproj"):
                    result["project_admission"] = validate_static_project(snapshot)
                else:
                    result["image_admission"] = validate_render_png(snapshot)
                result["published"] = self.workspace.publish_snapshot(prepared.publication, snapshot)
                if prepared.publication.lower().endswith(".ecproj"):
                    self._staged.add(prepared.publication)
            except BaseException as exc:
                self.client.invalidate("native write completed but output publication failed")
                error = NativeOutcomeUnknown(
                    "native write completed but publication failed; inspect owned private artifacts"
                )
                error.native_result = native
                raise error from exc
        return result

    def close(self):
        with self._operation_lock:
            self.client.close()
