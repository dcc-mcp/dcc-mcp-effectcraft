"""Independent EffectCraft Core MCP alpha save/reopen -> AssetSync -> PdfCraft.

The unchanged authored contract is adapted from the MIT Craft a118abb
acceptance example; only this independent package is exercised here.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

try:
    from .effectcraft_case_client import McpClient
    from .effectcraft_oracle import validate_alpha_pixels
    from .fetch_qualification_runtime import LICENSES, PROFILE
except ImportError:  # Direct command-line execution exposes this scripts directory.
    from effectcraft_case_client import McpClient
    from effectcraft_oracle import validate_alpha_pixels
    from fetch_qualification_runtime import LICENSES, PROFILE

ROOT = Path(__file__).resolve().parents[1]
CLI_BYTES = 75079168
CLI_SHA256 = "5ca0e385679a70997d19e6b13945fd2d8e10c89ca0230d339f1ce70563891a95"
PDF_SOURCE_COMMIT = "63e2cbd35c5b25a3b79b3fdedfcbd84c0c64fe5d"
PDF_CLI_SHA256 = "2283260fc06a2cadc32c2836fcdd29ed2996418ab3c03291e01a3d20328d157e"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def check(report, condition, name):
    report["checks"].append({"name": name, "ok": bool(condition)})
    require(condition, name)


def detail(value):
    return value["result"] if isinstance(value, dict) and "result" in value else value


def exception_receipt(exc):
    receipt = {"type": type(exc).__name__, "message": str(exc)[:1500]}
    if exc.args and isinstance(exc.args[0], dict):
        receipt["mcp_response"] = exc.args[0]
    if hasattr(exc, "response"):
        receipt["mcp_response"] = exc.response
    if hasattr(exc, "http_evidence"):
        receipt["http_response"] = exc.http_evidence
    return receipt


def validate_adapter_source(expected):
    repo_root = Path(__file__).resolve().parents[1]
    actual = subprocess.check_output(["git", "-C", str(repo_root), "rev-parse", "HEAD"], text=True, timeout=20).strip()
    require(actual == expected, "adapter source commit differs from tested checkout")
    tracked_dirty = subprocess.check_output(
        ["git", "-C", str(repo_root), "status", "--porcelain", "--untracked-files=no"], text=True, timeout=20
    ).strip()
    require(tracked_dirty == "", "adapter source checkout has modified tracked files")
    # Limit untracked checks to adapter code so CI checkouts/outputs at repo root
    # (for example pdfcraft-proof/, runtime/, and evidence/) do not trigger false failures.
    untracked_source = subprocess.check_output(
        ["git", "-C", str(repo_root), "status", "--porcelain", "--untracked-files=all", "--", "src", "scripts"],
        text=True,
        timeout=20,
    ).strip()
    require(untracked_source == "", "adapter source checkout has untracked source or script files")
    return actual


def validate_runtime_provenance(provenance, cli):
    expected = ("storytold/effectcraft", "v0.16.0", "9581b53c3f8945683252af0eb5fac79e0e43aed4")
    actual = tuple(provenance.get(key) for key in ("repository", "tag", "source_commit"))
    require(actual == expected, "EffectCraft qualification provenance must match the audited official source/tag")
    for key in ("archive", "archive_bytes", "archive_sha256", "checksum_file_sha256", "cli_member"):
        require(provenance.get(key) == PROFILE[key], "EffectCraft fixed runtime provenance differs: " + key)
    for key, name in (
        ("license_mit_sha256", "LICENSE-MIT"),
        ("license_apache_sha256", "LICENSE-APACHE"),
        ("notice_sha256", "NOTICE"),
    ):
        require(provenance.get(key) == LICENSES[name], "EffectCraft fixed source license differs: " + key)
    require(provenance.get("cli_sha256") == CLI_SHA256, "EffectCraft CLI provenance differs from the fixed profile")
    require(provenance.get("cli_bytes") == CLI_BYTES, "EffectCraft CLI size provenance differs")
    require(
        cli.stat().st_size == CLI_BYTES and digest(cli) == CLI_SHA256, "official audited EffectCraft CLI hash differs"
    )


def load_pdf_helpers(source):
    """Load only the pinned consumer's test oracle, without changing sys.path."""
    path = source / "scripts/native_asset_handoff_acceptance.py"
    spec = importlib.util.spec_from_file_location("_effectcraft_pinned_pdf_oracles", path)
    require(spec is not None and spec.loader is not None, "pinned PdfCraft oracle unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def select_tool_name(names, suffix):
    selected = [item for item in names if item == suffix or item.endswith("__" + suffix)]
    require(len(selected) == 1, "one typed Skill action required: " + suffix)
    return selected[0]


def native_json(result):
    require(
        result.get("ok") is True and result.get("outcome") == "completed", "native call did not complete successfully"
    )
    texts = [block["text"] for block in result["native"].get("content", []) if block["type"] == "text"]
    require(len(texts) == 1, "one native metadata JSON reply required")
    return json.loads(texts[0])


def initialize(client, product, report):
    discovery = {"product": product}
    report.setdefault("core_discovery", []).append(discovery)
    initialized = client.request(
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "effectcraft-alpha-handoff", "version": "1"},
        },
    )
    discovery["initialize"] = initialized
    discovery["initialized_notification"] = client.request("notifications/initialized", {}, notification=True)
    check(report, initialized["serverInfo"]["name"] == "dcc-mcp-" + product, "genuine Core MCP identity: " + product)
    loaded = client.call("load_skill", {"skill_name": product + "-core"})
    discovery["load_skill"] = loaded
    check(report, loaded.get("loaded") is True, "packaged Skill loaded: " + product)
    tool_rows = client.tools()
    discovery["tools_list"] = tool_rows
    names = [row["name"] for row in tool_rows]

    def name(suffix):
        return select_tool_name(names, suffix)

    return name


def effect_phase(args, directory, inputs, create, report):
    from dcc_mcp_effectcraft import EffectCraftMcpServer

    directory.mkdir(mode=0o700)
    source_png = directory / "alpha.png"
    phase = {"create": create, "calls": [], "passed": False}
    report.setdefault("effectcraft_phases", []).append(phase)
    with tempfile.TemporaryDirectory(prefix="core-registry-", dir=directory) as registry:
        instance = EffectCraftMcpServer(
            cli=args.effectcraft_cli, workspace=directory, input_paths=inputs, registry_dir=registry
        )
        port, client = None, None
        try:
            handle = instance.start(install_atexit_hook=False)
            port = handle.port
            client = McpClient(handle.mcp_url())
            name = initialize(client, "effectcraft", report)
            advertised = detail(client.call(name("native_tools"), {}))
            phase.update(
                native_identity=instance.native.server_info,
                core_instance_id=instance.instance_id,
                input_receipts=instance.input_receipts,
                advertised=advertised,
                core_http_port=port,
            )
            check(
                report,
                advertised["server_info"]["name"] == "effectcraft",
                "official native EffectCraft identity read through Core",
            )

            def call(tool, arguments):
                attempt = {"tool": tool, "arguments": arguments}
                phase["calls"].append(attempt)
                try:
                    result = detail(client.call(name("native_call"), {"name": tool, "arguments": arguments}))
                    attempt["result"] = result
                    payload = native_json(result)
                    check(report, True, "native completed: " + tool)
                    if "published" in result:
                        receipt = result["published"]
                        path = Path(receipt["path"])
                        check(
                            report,
                            path.parent == directory
                            and path.stat().st_size == receipt["bytes"]
                            and digest(path) == receipt["sha256"],
                            "new output bytes/hash match publication receipt",
                        )
                    return payload
                except BaseException as exc:
                    attempt["error"] = exception_receipt(exc)
                    raise

            if create:
                call(
                    "command_run",
                    {
                        "id": "comp.new",
                        "params": {"name": "InteropAlpha", "width": 320, "height": 200, "frameRate": 30, "duration": 1},
                    },
                )
                layer = call(
                    "command_run",
                    {
                        "id": "layer.newSolid",
                        "params": {"name": "Red Solid", "width": 96, "height": 64, "color": "#ff0000"},
                    },
                )["layer"]
                call("set_property", {"layer": layer, "path": "transform/opacity", "value": 50})
            else:
                call("open_project", {"path": "original.ecproj"})
            comp = call("get_comp", {"comp": "InteropAlpha"})
            check(
                report,
                (comp["width"], comp["height"], comp["frameRate"], comp["duration"]) == (320, 200, 30, 1),
                "actual reopened composition geometry and timing match authored contract",
            )
            check(
                report,
                len(comp["layers"]) == 1 and comp["layers"][0]["name"] == "Red Solid",
                "actual composition retains exactly the authored solid layer",
            )
            rendered = call(
                "render_frame",
                {
                    "comp": "InteropAlpha",
                    "path": "alpha.png",
                    "time": 0,
                    "max_side": 320,
                    "inline": False,
                    "transparent": True,
                },
            )
            check(
                report,
                (rendered["width"], rendered["height"], rendered["time"]) == (320, 200, 0),
                "native frame metadata confirms exact geometry and frame zero",
            )
            call("save_project", {"path": "original.ecproj" if create else "reopened.ecproj"})
            phase["passed"] = True
        except BaseException as exc:
            phase["error"] = exception_receipt(exc)
            raise
        finally:
            primary_failure = sys.exc_info()[0] is not None
            if client is not None:
                phase["requests"] = client.counter
            try:
                instance.stop()
                check(report, instance.native.state == "closed", "owned EffectCraft native session closed")
                if port is not None:
                    with socket.socket() as probe:
                        check(
                            report, probe.connect_ex(("127.0.0.1", port)) != 0, "owned EffectCraft Core listener closed"
                        )
            except BaseException as exc:
                phase["passed"] = False
                phase["cleanup_error"] = exception_receipt(exc)
                report.setdefault("cleanup_errors", []).append(phase["cleanup_error"])
                if not primary_failure:
                    raise
    return source_png


def verify_alpha(path, report, pdf_oracles):
    from PIL import Image

    metadata = pdf_oracles.inspect_png(path.read_bytes())
    require(metadata["mode"] == "RGBA" and metadata["bit_depth"] == 8, "this contract requires untagged RGBA8")
    with Image.open(path) as image:
        check(report, image.mode == "RGBA" and image.size == (320, 200), "independent PNG decoder confirms RGBA320x200")
        rgba = image.tobytes()
        metadata["full_pixel_oracle"] = validate_alpha_pixels(rgba, *image.size)
        check(
            report,
            True,
            "full authored solid geometry, straight-alpha RGB and transparent exterior verified over every pixel",
        )
    return {
        "width": 320,
        "height": 200,
        "mode": "RGBA",
        "role": "effectcraft-half-alpha",
        "rgb": bytes(value for index, value in enumerate(rgba) if index % 4 != 3),
        "alpha": rgba[3::4],
        "rgba": rgba,
        "metadata": metadata,
    }


def asset_sync(path, args, report):
    from dcc_mcp_core import AssetSyncRevision, FileAssetSyncStore
    from dcc_mcp_core.asset_sync import AssetSyncConflictError

    before = digest(path)
    store = FileAssetSyncStore(args.output / "asset-sync-store")
    revision = store.publish(
        path,
        channel_id="effectcraft-pdfcraft",
        asset_id="alpha-frame",
        format="png",
        mime="image/png",
        expected_head_revision=0,
        source_instance_id=report["effectcraft_phases"][-1].get("core_instance_id"),
        metadata={"producer": "EffectCraft", "case": "original static solid, half alpha"},
    )
    manifest = revision.to_dict()
    serialized = json.dumps(manifest)
    check(
        report,
        str(args.output) not in serialized and '"path"' not in serialized and '"source_path"' not in serialized,
        "Core AssetSync revision is path-free",
    )
    check(
        report,
        revision.revision == 1 and revision.digest == "sha256:" + before,
        "Core AssetSync publish revision1 matches PNG digest",
    )
    consumer_root = args.output / "operator-owned-pdf-input"
    consumer_root.mkdir(mode=0o700)
    materialized = store.materialize(AssetSyncRevision.from_dict(manifest), consumer_root)
    check(
        report,
        materialized.parent == consumer_root and digest(materialized) == before,
        "Core AssetSync materializes exact bytes into operator-owned consumer root",
    )
    check(report, digest(path) == before, "Core AssetSync leaves producer PNG unchanged")
    try:
        store.publish(
            path,
            channel_id="effectcraft-pdfcraft",
            asset_id="alpha-frame",
            format="png",
            mime="image/png",
            expected_head_revision=0,
        )
    except AssetSyncConflictError as exc:
        conflict = {"type": type(exc).__name__, "message": str(exc)}
    else:
        raise ValueError("stale expected revision must conflict")
    check(
        report,
        store.read_head("effectcraft-pdfcraft", "alpha-frame").to_dict() == manifest,
        "Core AssetSync rejects stale expected revision without changing head",
    )
    report["asset_sync"] = {
        "manifest": manifest,
        "consumer_relative_path": str(materialized.relative_to(args.output)),
        "source_unchanged": True,
        "stale_revision_conflict": conflict,
    }
    return materialized


def pdf_consumer(args, materialized, expected, report, pdf_oracles):
    from dcc_mcp_pdfcraft import PdfCraftMcpServer
    from PIL import Image
    from pypdf import PdfReader

    directory = args.output / "pdf-consumer"
    directory.mkdir(mode=0o700)
    pdf, preview = directory / "effectcraft-alpha-handoff.pdf", directory / "native-page-1.png"
    original_sha = digest(materialized)
    create = [
        {"tool": "doc_create", "args": {"from": "images", "paths": [str(materialized)], "dpi": 72}},
        {"tool": "doc_info", "args": {"doc": 1}},
        {"tool": "doc_save", "args": {"doc": 1, "path": str(pdf)}},
        {"tool": "doc_close", "args": {"doc": 1}},
    ]
    reopen = [
        {"tool": "doc_open", "args": {"path": str(pdf)}},
        {"tool": "doc_info", "args": {"doc": 1}},
        {"tool": "page_render", "args": {"doc": 1, "page": 1, "dpi": 72}, "out": str(preview)},
        {"tool": "doc_close", "args": {"doc": 1}},
    ]
    results = []
    report["pdf_batches"] = results
    attempts = []
    report["pdf_batch_attempts"] = attempts
    with tempfile.TemporaryDirectory(prefix="pdf-registry-", dir=directory) as registry:
        instance = PdfCraftMcpServer(
            cli_binary=str(args.pdfcraft_cli),
            root=str(args.output),
            registry_dir=registry,
            port=0,
            gateway_port=0,
            enable_gateway_failover=False,
            enable_file_logging=False,
            enable_job_persistence=False,
            enable_telemetry=False,
            enable_checkpoint_persistence=False,
            enable_checkpoint_tools=False,
        )
        port = None
        try:
            handle = instance.start(install_atexit_hook=False)
            port = handle.port
            client = McpClient(handle.mcp_url())
            name = initialize(client, "pdfcraft", report)
            pdf_sha = None
            for steps in (create, reopen):
                attempt = {"steps_requested": steps}
                attempts.append(attempt)
                try:
                    result = detail(client.call(name("execute_pdfcraft_batch"), {"steps": steps}))
                    attempt["result"] = result
                    results.append(result)
                except BaseException as exc:
                    attempt["error"] = exception_receipt(exc)
                    raise
                check(
                    report,
                    len(result["steps"]) == len(steps),
                    "real PdfCraft native batch completed all requested steps",
                )
                if pdf_sha is None:
                    pdf_sha = digest(pdf)
            check(report, digest(pdf) == pdf_sha, "fresh-process PDF readback leaves saved PDF bytes unchanged")
        except BaseException as exc:
            report["pdf_consumer_error"] = exception_receipt(exc)
            raise
        finally:
            primary_failure = sys.exc_info()[0] is not None
            try:
                instance.stop()
                if port is not None:
                    with socket.socket() as probe:
                        check(report, probe.connect_ex(("127.0.0.1", port)) != 0, "owned PdfCraft Core listener closed")
            except BaseException as exc:
                report["pdf_cleanup_error"] = exception_receipt(exc)
                report.setdefault("cleanup_errors", []).append(report["pdf_cleanup_error"])
                if not primary_failure:
                    raise
    reader = PdfReader(pdf)
    check(
        report,
        len(reader.pages) == 1 and not reader.is_encrypted,
        "independent PDF reader confirms one unencrypted page",
    )
    geometry = pdf_oracles.validate_geometry(reader.pages[0], 320, 200)
    xobjects = reader.pages[0]["/Resources"]["/XObject"].get_object()
    require(len(xobjects) == 1, "one image XObject required")
    planes = pdf_oracles.validate_image(next(iter(xobjects.values())), expected)
    check(report, planes["soft_mask"] is True, "PDF retains exact source RGB and separate alpha soft-mask planes")
    with Image.open(preview) as image:
        require(image.size == (320, 200), "native PDF preview geometry differs")
        native = pdf_oracles.compare_preview(image.convert("RGBA").tobytes(), expected["rgba"], 320, 200)
    poppler = shutil.which("pdftoppm")
    require(poppler is not None, "independent Poppler validator required")
    version_text = subprocess.run([poppler, "-v"], check=True, capture_output=True, text=True, timeout=20)
    raw_prefix = directory / "independent-page-1-4x"
    subprocess.run(
        [
            poppler,
            "-f",
            "1",
            "-l",
            "1",
            "-singlefile",
            "-r",
            "288",
            "-aa",
            "no",
            "-aaVector",
            "no",
            "-png",
            str(pdf),
            str(raw_prefix),
        ],
        check=True,
        timeout=60,
    )
    raw_png = raw_prefix.with_suffix(".png")
    with Image.open(raw_png) as image:
        require(image.size == (1280, 800), "independent4x raster geometry differs")
        sampled = pdf_oracles.sample_cell_centers(image.convert("RGBA").tobytes(), 320, 200)
    independent = pdf_oracles.compare_preview(sampled, expected["rgba"], 320, 200)
    Image.frombytes("RGBA", (320, 200), sampled).save(directory / "independent-page-1.png")
    check(report, digest(materialized) == original_sha, "real PdfCraft consumption leaves materialized PNG unchanged")
    report["pdf_contract"] = {
        "geometry": geometry,
        "planes": planes,
        "native_white_preview": native,
        "independent_white_preview": independent,
        "independent_renderer": {
            "version": (version_text.stdout + version_text.stderr).splitlines()[0],
            "binary_sha256": digest(poppler),
            "raster_dpi": 288,
            "sampling": "all source-grid cells at fixed(4*x+2,4*y+2); no filtering or edge exclusion",
            "raw_png_sha256": digest(raw_png),
        },
        "maximum_rgb_mae_unchanged": 2,
        "icc_ocio_or_scene_linear_verified": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--effectcraft-cli", type=Path, required=True)
    parser.add_argument("--effectcraft-provenance", type=Path, required=True)
    parser.add_argument("--pdfcraft-cli", type=Path, required=True)
    parser.add_argument("--pdfcraft-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--adapter-source-commit", default=os.environ.get("DCC_MCP_QUALIFICATION_SOURCE_COMMIT"))
    args = parser.parse_args(argv)
    require(
        sys.platform == "linux" and platform.machine().lower() in {"x86_64", "amd64"},
        "this pinned native qualification requires Linux x86_64 POSIX no-follow publication",
    )
    args.effectcraft_cli, args.pdfcraft_cli = args.effectcraft_cli.resolve(), args.pdfcraft_cli.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    args.pdfcraft_source = args.pdfcraft_source.resolve()
    report = {
        "passed": False,
        "checks": [],
        "transport": "actual Core MCP HTTP -> packaged Skills -> official SDK -> owned headless CLI",
        "versions": {},
        "runtime": None,
        "sample_label": "Interoperability acceptance example, not final promotional material",
        "case_source": {
            "repository": "dcc-mcp/dcc-mcp-effectcraft",
            "script_sha256": digest(Path(__file__)),
            "source_commit": args.adapter_source_commit,
        },
        "gateway_registration_verified": False,
        "predeclared_oracle": {
            "composition": [320, 200],
            "frame_rate": 30,
            "duration_seconds": 1,
            "solid": [96, 64],
            "solid_color": "#ff0000",
            "opacity_percent": 50,
            "center_straight_rgba": [255, 0, 0, 128],
            "center_quantization_tolerance": 1,
            "outside_alpha": 0,
            "solid_bounds": [112, 68, 208, 132],
            "all_pixels_checked": True,
            "boundary_band_pixels": 1,
            "coverage": "96*64*128 total alpha, plus/minus one8bitquantizationunit per support pixel",
            "pdf_white_preview_rgb_mae_ceiling": 2,
        },
        "native_gui_verified": False,
        "publisher_or_upload_performed": False,
    }
    try:
        provenance = json.loads(args.effectcraft_provenance.read_text(encoding="utf-8"))
        report["runtime"] = provenance
        validate_runtime_provenance(provenance, args.effectcraft_cli)
        check(report, True, "audited official source/tag and extracted CLI hash match qualification provenance")
        require(
            args.adapter_source_commit is not None and re.fullmatch(r"[0-9a-f]{40}", args.adapter_source_commit),
            "independent adapter source commit is required",
        )
        validate_adapter_source(args.adapter_source_commit)
        import dcc_mcp_effectcraft

        source_root = (Path(__file__).resolve().parents[1] / "src").resolve()
        require(
            source_root in Path(dcc_mcp_effectcraft.__file__).resolve().parents,
            "imported dcc_mcp_effectcraft is outside tested checkout",
        )
        actual_pdf_source = subprocess.check_output(
            ["git", "-C", str(args.pdfcraft_source), "rev-parse", "HEAD"], text=True, timeout=20
        ).strip()
        require(actual_pdf_source == PDF_SOURCE_COMMIT, "PdfCraft consumer source differs from pinned checkout")
        require(
            digest(args.pdfcraft_cli) == PDF_CLI_SHA256,
            "PdfCraft consumer CLI differs from its pinned qualified release",
        )
        report["pdf_consumer_source"] = {"commit": actual_pdf_source, "cli_sha256": digest(args.pdfcraft_cli)}
        pdf_oracles = load_pdf_helpers(args.pdfcraft_source)
        report["versions"] = {
            name: version(name) for name in ("dcc-mcp-core", "dcc-mcp-effectcraft", "dcc-mcp-pdfcraft", "mcp")
        }
        first = effect_phase(args, args.output / "create", {}, True, report)
        original_project = args.output / "create/original.ecproj"
        original_sha = digest(original_project)
        document = json.loads(original_project.read_text(encoding="utf-8"))
        solid_items = [item["kind"] for item in document["items"].values() if item["kind"]["type"] == "Solid"]
        check(
            report,
            len(solid_items) == 1 and (solid_items[0]["width"], solid_items[0]["height"]) == (96, 64),
            "independent native JSON readback confirms exact96x64 solid source geometry",
        )
        original = verify_alpha(first, report, pdf_oracles)
        fresh = effect_phase(args, args.output / "reopen", {"original.ecproj": original_project}, False, report)
        reopened = verify_alpha(fresh, report, pdf_oracles)
        check(
            report,
            original["rgba"] == reopened["rgba"],
            "fresh-session reopened project renders identical decoded RGBA bytes",
        )
        check(report, digest(first) == digest(fresh), "fresh-session PNG bytes remain identical")
        check(
            report,
            digest(original_project) == digest(args.output / "reopen/reopened.ecproj"),
            "fresh-session project bytes remain identical",
        )
        check(
            report,
            digest(original_project) == original_sha,
            "original saved project remains unchanged after fresh reopen",
        )
        report["alpha_frame"] = {
            "png": reopened["metadata"],
            "decoded_rgba_sha256": hashlib.sha256(reopened["rgba"]).hexdigest(),
            "decoded_rgb_sha256": hashlib.sha256(reopened["rgb"]).hexdigest(),
            "decoded_alpha_sha256": hashlib.sha256(reopened["alpha"]).hexdigest(),
        }
        materialized = asset_sync(fresh, args, report)
        pdf_consumer(args, materialized, reopened, report, pdf_oracles)
        check(
            report,
            digest(fresh) == reopened["metadata"]["sha256"],
            "producer PNG remains unchanged through the complete consumer workflow",
        )
        report["artifacts"] = [
            {
                "path": str(path.relative_to(args.output)).replace(os.sep, "/"),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
            for folder in (args.output / "create", args.output / "reopen", args.output / "pdf-consumer")
            for path in sorted(folder.iterdir())
            if path.is_file()
        ]
        report["native_effectcraft_steps"] = sum(len(phase["calls"]) for phase in report["effectcraft_phases"])
        report["pdfcraft_consumer_steps"] = sum(len(batch["steps"]) for batch in report["pdf_batches"])
        report["passed"] = True
    except BaseException as exc:
        report["error"] = exception_receipt(exc)
        raise
    finally:
        report["native_effectcraft_calls_attempted"] = sum(
            len(phase["calls"]) for phase in report.get("effectcraft_phases", [])
        )
        (args.output / "native-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"passed": report["passed"], "checks": len(report["checks"])}))


if __name__ == "__main__":
    main()
