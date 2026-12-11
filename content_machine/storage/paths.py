"""Runtime directory tree under ~/.content_machine (plan v2 §1).

CONTENT_MACHINE_HOME overrides the root (used by tests).

Seed knowledge files (``knowledge/*.md`` in the repo) propagate to runtime
copies when the *seed* changes: each copy records the seed's sha256 in a
``<name>.seed-sha256`` sidecar, and ``sync_seed`` re-copies (saving the
outgoing file as ``<name>.bak``) only when the current seed hash differs from
the recorded one. Runtime edits (e.g. ``ProfileManager.update_profile``) are
therefore preserved while the seed is unchanged. Governed rules themselves
live in the SQLite lessons table (DB is the source of truth once seeded).
"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SEED_DIR = REPO_ROOT / "knowledge"
SUBDIRS = ("knowledge", "archive", "projects")


def home_root() -> Path:
    env = os.environ.get("CONTENT_MACHINE_HOME")
    return Path(env) if env else Path.home() / ".content_machine"


def ensure_tree(copy_seeds: bool = True) -> dict[str, Path]:
    root = home_root()
    root.mkdir(parents=True, exist_ok=True)
    dirs = {"root": root}
    for name in SUBDIRS:
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        dirs[name] = d
    if copy_seeds and SEED_DIR.is_dir():
        for seed in sorted(SEED_DIR.glob("*.md")):
            sync_seed(seed, dirs["knowledge"] / seed.name)
    return dirs


SEED_HASH_SUFFIX = ".seed-sha256"


def _sidecar(runtime_file: Path) -> Path:
    return runtime_file.with_name(runtime_file.name + SEED_HASH_SUFFIX)


def record_seed_hash(seed_file: Path, runtime_file: Path) -> None:
    """Record the seed's sha256 next to ``runtime_file`` (the seed version it came from)."""
    _sidecar(runtime_file).write_text(_sha256(seed_file), encoding="utf-8")


def sync_seed(seed_file: Path, runtime_file: Path) -> None:
    """Propagate ``seed_file`` to ``runtime_file`` when the *seed* has changed.

    The seed's sha256 is recorded in a ``<name>.seed-sha256`` sidecar whenever
    it is copied. The runtime file is re-copied only when the current seed
    hash differs from the recorded one, so user edits to the runtime copy
    survive while the seed is unchanged, yet a repo seed edit still reaches
    the prompts (the old size-half heuristic silently kept stale copies
    forever). The outgoing runtime copy is kept as ``<name>.bak``.

    Legacy runtime files with no sidecar are refreshed (with ``.bak``) when
    their content differs from the seed, then the sidecar is written.

    Under ``DEMO_MODE=1`` syncing is skipped entirely: public demo homes
    carry synthetic persona/knowledge files (see ``demo_seed``) that the
    real-author seeds must never overwrite.
    """
    if os.environ.get("DEMO_MODE") == "1":
        return
    if not seed_file.is_file():
        return
    seed_hash = _sha256(seed_file)
    sidecar = _sidecar(runtime_file)
    if not runtime_file.is_file():
        runtime_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(seed_file, runtime_file)
    else:
        try:
            recorded = sidecar.read_text(encoding="utf-8").strip() if sidecar.is_file() else None
        except OSError:
            recorded = None
        if recorded is None:
            stale = _sha256(runtime_file) != seed_hash  # legacy: compare content
        else:
            stale = recorded != seed_hash  # seed changed since last copy
        if stale and _sha256(runtime_file) != seed_hash:
            shutil.copyfile(runtime_file, runtime_file.with_name(runtime_file.name + ".bak"))
            shutil.copyfile(seed_file, runtime_file)
        if recorded == seed_hash:
            return
    sidecar.write_text(seed_hash, encoding="utf-8")


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def project_dir(slug: str, create: bool = True) -> Path:
    """projects/{slug}/ with iterations/ and distribution/ subdirs."""
    if not slug or "/" in slug or "\\" in slug or slug.startswith("."):
        raise ValueError(f"unsafe project slug: {slug!r}")
    d = home_root() / "projects" / slug
    if create:
        (d / "iterations").mkdir(parents=True, exist_ok=True)
        (d / "distribution").mkdir(parents=True, exist_ok=True)
    return d
