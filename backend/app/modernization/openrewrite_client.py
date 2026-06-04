"""OpenRewrite via Maven plugin (offline cache at /opt/openrewrite/m2-cache)."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.config import get_settings

logger = logging.getLogger(__name__)

_PROBE_POM = Path("/opt/openrewrite/probe-pom.xml")
_SETTINGS = Path("/opt/openrewrite/settings.xml")
_M2_CACHE = Path("/opt/openrewrite/m2-cache")


def available() -> bool:
    settings = get_settings()
    if not settings.openrewrite_enabled:
        return False
    if not shutil.which("java") or not shutil.which("mvn"):
        return False
    return _PROBE_POM.is_file() and _SETTINGS.is_file()


def _prepare_workspace(source_dir: Path, workdir: Path) -> None:
    shutil.copy(_PROBE_POM, workdir / "pom.xml")
    java_root = workdir / "src" / "main" / "java"
    java_root.mkdir(parents=True, exist_ok=True)
    for path in source_dir.iterdir():
        if path.is_file():
            shutil.copy(path, java_root / path.name)


def run_recipe(
    source_dir: Path,
    recipe: str = "org.openrewrite.FindSourceFiles",
    dry_run: bool = True,
) -> dict:
    """Run OpenRewrite dry-run using vendored Maven cache (offline)."""
    settings = get_settings()
    if not settings.openrewrite_enabled:
        return {"ok": False, "error": "OpenRewrite disabled"}

    if not available():
        return {
            "ok": False,
            "error": "OpenRewrite not available (need Java, Maven, probe POM, settings.xml)",
        }

    goal = "dryRun" if dry_run else "run"
    cmd = [
        "mvn",
        "-s",
        str(_SETTINGS),
        "-q",
        "-DskipTests",
        f"org.openrewrite.maven:rewrite-maven-plugin:6.12.0:{goal}",
        f"-Drewrite.activeRecipes={recipe}",
    ]

    env = os.environ.copy()
    env.setdefault(
        "MAVEN_OPTS",
        "-Xmx512m "
        "-Dmaven.wagon.http.ssl.insecure=true "
        "-Dmaven.wagon.http.ssl.allowall=true "
        "-Dmaven.wagon.http.ssl.ignore.validity.dates=true",
    )

    try:
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp)
            _prepare_workspace(source_dir, workdir)
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300,
                cwd=workdir,
                env=env,
            )
        return {
            "ok": proc.returncode == 0,
            "stdout": (proc.stdout or "")[-4000:],
            "stderr": (proc.stderr or "")[-2000:],
            "recipe": recipe,
            "dry_run": dry_run,
            "tool": "openrewrite-maven-plugin",
            "offline_cache": str(_M2_CACHE),
        }
    except Exception as e:
        logger.warning("OpenRewrite failed: %s", e)
        return {"ok": False, "error": str(e)}
