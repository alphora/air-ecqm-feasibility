"""Build the knowledge bases the cqf-skills plugin skills need (see ADR-0011).

The ``fhir`` and ``cql`` plugins from ``cqframework/cqf-skills`` ship build scripts that
download FHIR packages and the CQL specification and turn them into local Markdown. They
are not run at install time, so this script runs them once. It does the following:

* finds the installed plugin folders under ``~/.claude/plugins/cache/cqf-skills/`` (or
  ``$CLAUDE_CONFIG_DIR/plugins/...``), using the version folder that matches the ``ref``
  pinned in ``.claude/settings.json``;
* skips each knowledge base that is already built, unless ``--force`` is given;
* runs the skill's own ``.sh`` script with ``bash`` (Git Bash on Windows), with ``PYTHON``
  set to the interpreter running this script so the skills never fall back to a missing or
  Microsoft Store ``python3``.

Usage::

    uv run python scripts/build_skill_kbs.py            # build what is missing
    uv run python scripts/build_skill_kbs.py --force    # rebuild everything
    uv run python scripts/build_skill_kbs.py --check    # report only; exit 1 if any missing

Exit codes: 0 all built; 1 something is missing (``--check``) or a build failed;
2 the plugins or bash could not be found.

``scripts/build-skill-kbs.ps1`` does the same without bash.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Callable, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = REPO_ROOT / ".claude" / "settings.json"
MARKETPLACE = "cqf-skills"


@dataclass(frozen=True)
class Skill:
    """One skill whose knowledge base must be built."""

    name: str
    plugin: str
    script: str  # relative to the skill folder
    built_markers: tuple[str, ...]  # relative to the skill folder; all must exist
    produces: str


SKILLS: tuple[Skill, ...] = (
    Skill(
        "usqualitycore",
        "fhir",
        "scripts/build-kb.sh",
        ("resources/profiles/0.5.0/README.md",),
        "US Quality Core 0.5.0 profiles",
    ),
    Skill(
        "uscore",
        "fhir",
        "scripts/build-kb.sh",
        ("resources/profiles/6.1.0/README.md", "resources/profiles/9.0.0/README.md"),
        "US Core 6.1.0 and 9.0.0 profiles",
    ),
    Skill(
        "cql",
        "cql",
        "scripts/fetch-spec.sh",
        (
            "resources/spec/1.4/INDEX.md",
            "resources/spec/1.5.3/INDEX.md",
            "resources/spec/2.0.0/INDEX.md",
            "resources/spec/cql-tests/REF",
        ),
        "CQL 1.4, 1.5.3 and 2.0.0 specifications and conformance tests",
    ),
    Skill(
        "cql-ig",
        "cql",
        "scripts/build-kb.sh",
        ("resources/profiles/concise/VERSIONS",),
        "Using CQL With FHIR IG profiles",
    ),
)


class SetupError(Exception):
    """Plugins or bash are missing; the message tells the user what to do."""


# --- Plugin discovery -------------------------------------------------------------------


def read_pinned_ref(settings_path: Path = SETTINGS_PATH) -> str | None:
    """Return the cqf-skills ``ref`` pinned in ``.claude/settings.json``, or None."""
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        ref = data["extraKnownMarketplaces"][MARKETPLACE]["source"]["ref"]
    except (KeyError, TypeError):
        return None
    return ref if isinstance(ref, str) and ref else None


def plugin_cache_root(environ: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    """Folder holding the installed cqf-skills plugins."""
    environ = os.environ if environ is None else environ
    config = environ.get("CLAUDE_CONFIG_DIR")
    base = Path(config) if config else (home or Path.home()) / ".claude"
    return base / "plugins" / "cache" / MARKETPLACE


def ref_matches(version_dir: str, ref: str) -> bool:
    """True if a version folder name is a prefix of the pinned ref (or equal to it)."""
    return len(version_dir) >= 7 and ref.startswith(version_dir)


def find_plugin_dir(plugin: str, ref: str | None, cache_root: Path) -> Path:
    """Return the installed folder of ``plugin`` for the pinned ref.

    Without a pin, the only version folder (or the newest one) is used.
    """
    plugin_root = cache_root / plugin
    if not plugin_root.is_dir():
        raise SetupError(
            f"The plugin '{plugin}@{MARKETPLACE}' is not installed (looked in {plugin_root}). "
            f"Run: claude plugin install {plugin}@{MARKETPLACE} --scope project "
            "(see docs/setup.md)."
        )
    versions = sorted(p for p in plugin_root.iterdir() if p.is_dir())
    if ref:
        for version in versions:
            if ref_matches(version.name, ref):
                return version
        found = ", ".join(v.name for v in versions) or "none"
        raise SetupError(
            f"The plugin '{plugin}@{MARKETPLACE}' is installed, but not at the pinned "
            f"version {ref[:12]} (found: {found}). Run: claude plugin marketplace update "
            f"{MARKETPLACE}, then reinstall the plugin (see docs/setup.md)."
        )
    if not versions:
        raise SetupError(f"No version of '{plugin}@{MARKETPLACE}' found in {plugin_root}.")
    return max(versions, key=lambda p: p.stat().st_mtime)


def skill_dir(skill: Skill, ref: str | None, cache_root: Path) -> Path:
    path = find_plugin_dir(skill.plugin, ref, cache_root) / "skills" / skill.name
    if not path.is_dir():
        raise SetupError(f"Skill folder not found: {path}")
    return path


def is_built(skill: Skill, folder: Path) -> bool:
    return all((folder / marker).is_file() for marker in skill.built_markers)


# --- bash discovery and environment -----------------------------------------------------


def _is_wsl_launcher(path: str) -> bool:
    """The Windows WSL launcher (System32\\bash.exe) is not Git Bash and must not be used."""
    return "system32" in path.replace("\\", "/").lower().split("/")


def find_bash(
    os_name: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
    environ: Mapping[str, str] | None = None,
    exists: Callable[[str], bool] = os.path.isfile,
) -> str:
    """Find a bash to run the skills' scripts, or raise SetupError.

    On Windows, Git Bash is preferred over anything on PATH, because PATH may list the WSL
    launcher first. Candidates: ``Program Files\\Git``, the Git found through ``git.exe``,
    then ``bash`` on PATH (unless it is the WSL launcher).
    """
    os_name = os.name if os_name is None else os_name
    environ = os.environ if environ is None else environ
    if os_name != "nt":
        found = which("bash")
        if found:
            return found
        raise SetupError("bash was not found on PATH.")

    candidates: list[str] = []
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LocalAppData"):
        root = environ.get(var)
        if not root:
            continue
        sub = ("Programs", "Git") if var == "LocalAppData" else ("Git",)
        candidates.append(str(PureWindowsPath(root, *sub, "bin", "bash.exe")))
    candidates.append(r"C:\Program Files\Git\bin\bash.exe")
    git = which("git")
    if git:
        # ...\Git\cmd\git.exe or ...\Git\mingw64\bin\git.exe -> ...\Git\bin\bash.exe
        git_path = PureWindowsPath(git)
        for parent in git_path.parents:
            if parent.name.lower() == "git":
                candidates.append(str(parent / "bin" / "bash.exe"))
                break
    for candidate in candidates:
        if exists(candidate):
            return candidate
    on_path = which("bash")
    if on_path and not _is_wsl_launcher(on_path):
        return on_path
    raise SetupError(
        "Git Bash was not found. These scripts need Git for Windows with Git Bash. "
        "Install it (winget install --id Git.Git -e --source winget), open a new terminal "
        "and try again. See docs/setup.md, or use scripts\\build-skill-kbs.ps1 instead."
    )


def python_for_bash(python: str, os_name: str | None = None) -> str:
    """The interpreter path to pass as ``PYTHON``.

    Git Bash accepts Windows paths in a quoted variable, but forward slashes avoid any
    backslash handling in scripts, so ``C:\\x\\python.exe`` becomes ``C:/x/python.exe``.
    """
    os_name = os.name if os_name is None else os_name
    return python.replace("\\", "/") if os_name == "nt" else python


def build_env(
    python: str | None = None,
    environ: Mapping[str, str] | None = None,
    os_name: str | None = None,
) -> dict[str, str]:
    """Environment for the skill scripts: PYTHON is the uv interpreter, UTF-8 forced."""
    env = dict(os.environ if environ is None else environ)
    env["PYTHON"] = python_for_bash(python or sys.executable, os_name)
    env["PYTHONUTF8"] = "1"
    return env


# --- Running ------------------------------------------------------------------------------


def run_skill_script(bash: str, skill: Skill, folder: Path, env: Mapping[str, str]) -> int:
    """Run the skill's script from its own folder (relative path avoids path conversion)."""
    return subprocess.run([bash, skill.script], cwd=folder, env=dict(env), check=False).returncode


def count_files(folder: Path) -> tuple[int, int]:
    files = [p for p in folder.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--force", action="store_true", help="rebuild even if already built")
    parser.add_argument(
        "--check", action="store_true", help="only report built/missing; exit 1 if any missing"
    )
    args = parser.parse_args(argv)

    ref = read_pinned_ref()
    cache_root = plugin_cache_root()
    print(f"cqf-skills pinned commit: {ref or '(none pinned)'}")

    # Locate every skill folder first.
    folders: dict[str, Path | None] = {}
    problems: list[str] = []
    for skill in SKILLS:
        try:
            folders[skill.name] = skill_dir(skill, ref, cache_root)
        except SetupError as err:
            folders[skill.name] = None
            if str(err) not in problems:
                problems.append(str(err))

    if args.check:
        missing = 0
        for skill in SKILLS:
            folder = folders[skill.name]
            if folder is None:
                state = "MISSING (plugin not installed)"
            elif is_built(skill, folder):
                state = "built"
            else:
                state = "MISSING (not built)"
            if state != "built":
                missing += 1
            print(f"  {skill.name:<14} {state}")
        for problem in problems:
            print(f"  {problem}")
        if missing:
            print("Run: uv run python scripts/build_skill_kbs.py")
            return 1
        print("All skill knowledge bases are built.")
        return 0

    if problems:
        for problem in problems:
            print(f"Error: {problem}", file=sys.stderr)
        return 2
    try:
        bash = find_bash()
    except SetupError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2
    env = build_env()
    print(f"Using bash: {bash}")
    print(f"Using Python: {env['PYTHON']}")

    failed = []
    for skill in SKILLS:
        folder = folders[skill.name]
        assert folder is not None
        if is_built(skill, folder) and not args.force:
            print(f"[skip] {skill.name}: already built ({skill.produces}). Use --force to rebuild.")
            continue
        print(f"[build] {skill.name}: {skill.produces}. This downloads files and can take a minute.")
        start = time.monotonic()
        code = run_skill_script(bash, skill, folder, env)
        elapsed = time.monotonic() - start
        if code != 0 or not is_built(skill, folder):
            print(f"[FAILED] {skill.name} (exit code {code}) after {elapsed:.0f} s", file=sys.stderr)
            failed.append(skill.name)
            continue
        n_files, n_bytes = count_files(folder / "resources")
        print(f"[done] {skill.name}: {n_files} files, {n_bytes / 1e6:.1f} MB, {elapsed:.0f} s")
    if failed:
        print(
            f"Failed: {', '.join(failed)}. Check your internet connection and proxy, "
            "then run this again.",
            file=sys.stderr,
        )
        return 1
    print("All skill knowledge bases are built.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
