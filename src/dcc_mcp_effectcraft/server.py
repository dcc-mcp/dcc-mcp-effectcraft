"""Core service for an owned EffectCraft CPU/headless session."""

from __future__ import annotations

import logging
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from dcc_mcp_core import AdapterReadinessBinder, DccServerOptions, HostExecutionBridge
from dcc_mcp_core.server import run_skill_script
from dcc_mcp_core.server_base import DccServerBase
from dcc_mcp_core.skills_helper import skill_error

from . import __version__
from .native import EffectCraftNativeSession
from .sdk import NativeOutcomeUnknown

logger = logging.getLogger(__name__)
active_server: ContextVar[EffectCraftMcpServer | None] = ContextVar("effectcraft_server", default=None)


class EffectCraftMcpServer(DccServerBase):
    def __init__(
        self,
        *,
        cli=None,
        workspace,
        input_paths=None,
        timeout=30,
        port=None,
        registry_dir=None,
        enable_gateway_failover=False,
        enable_file_logging=False,
        enable_job_persistence=False,
        enable_telemetry=False,
        enable_checkpoint_persistence=False,
        enable_checkpoint_tools=False,
    ):
        self.native = EffectCraftNativeSession(cli=cli, workspace=workspace, timeout=timeout)
        self.cleanup_errors: list[BaseException] = []
        try:
            self.input_receipts = [
                self.native.stage_input(source, name) for name, source in (input_paths or {}).items()
            ]
            options = DccServerOptions.from_env(
                "effectcraft",
                Path(__file__).resolve().parent / "skills",
                server_name="dcc-mcp-effectcraft",
                server_version=__version__,
                port=port,
                instance_type="standalone",
                execution_bridge=HostExecutionBridge(runner=self._run_skill, default_thread_affinity="any"),
                gateway_port=0,
                gateway_remote_host="127.0.0.1",
                gateway_remote_port=0,
                registry_dir=registry_dir,
                enable_gateway_failover=enable_gateway_failover,
                enable_file_logging=enable_file_logging,
                enable_job_persistence=enable_job_persistence,
                enable_telemetry=enable_telemetry,
                enable_checkpoint_persistence=enable_checkpoint_persistence,
                enable_checkpoint_tools=enable_checkpoint_tools,
            )
            super().__init__(options)
            self.register_builtin_actions(include_bundled=False)
        except BaseException as exc:
            self._close_native(exc)
            raise

    def _close_native(self, primary_error: BaseException | None = None) -> None:
        try:
            self.native.close()
        except BaseException as cleanup_error:
            if primary_error is None:
                raise
            self.cleanup_errors.append(cleanup_error)
            logger.exception("EffectCraft native teardown failed after lifecycle error", exc_info=cleanup_error)

    def _run_skill(self, script_path: str, params: Any):
        token = active_server.set(self)
        try:
            return run_skill_script(script_path, params)
        finally:
            active_server.reset(token)

    def start(self, **kwargs):
        if self._handle is not None:
            return self._handle
        try:
            self.native.list_tools()
            self._readiness = AdapterReadinessBinder.bind_headless(
                self, dcc_ready_probe=lambda: self.native.state == "ready"
            )
            return super().start(**kwargs)
        except BaseException as exc:
            self._close_native(exc)
            raise

    def stop(self, **kwargs):
        primary_error: BaseException | None = None
        try:
            return super().stop(**kwargs)
        except BaseException as exc:
            primary_error = exc
            raise
        finally:
            self._close_native(primary_error)


def dispatch(action, **params):
    instance = active_server.get()
    if instance is None:
        raise RuntimeError("EffectCraft action requires its owning Core server context")
    if action == "native_tools":
        try:
            return {"tools": instance.native.list_tools(), "server_info": instance.native.server_info}
        finally:
            if hasattr(instance, "_readiness"):
                instance._readiness.refresh_dcc_ready()
    if action == "native_describe":
        try:
            return instance.native.describe_tool(params["name"])
        finally:
            if hasattr(instance, "_readiness"):
                instance._readiness.refresh_dcc_ready()
    if action == "native_call":
        try:
            return instance.native.call(params["name"], params.get("arguments", {}))
        except NativeOutcomeUnknown as exc:
            return skill_error(
                str(exc),
                error="native_outcome_unknown",
                _meta={
                    "dcc.native_outcome": {
                        "outcome": "unknown",
                        "replay_allowed": False,
                        "native_result": getattr(exc, "native_result", None),
                        "failure_evidence_index": getattr(exc, "failure_evidence_index", None),
                        "rejection_reason": getattr(exc, "rejection_reason", None),
                    }
                },
            )
        finally:
            if hasattr(instance, "_readiness"):
                instance._readiness.refresh_dcc_ready()
    raise ValueError("unknown adapter action")
