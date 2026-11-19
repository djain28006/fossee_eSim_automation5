"""Canonical environment fingerprinting for esim-tm."""

from dataclasses import dataclass
import hashlib
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FingerprintResult:
    """Fingerprint results containing full hash, short ID, and readable ID."""

    full_hash: str
    short_id: str
    readable_id: str
    canonical_json: str

    def __iter__(self):
        """Allow unpacking as a 3-tuple: (full_hash, short_id, readable_id)."""
        return iter((self.full_hash, self.short_id, self.readable_id))

    def to_dict(self) -> dict[str, str]:
        """Convert fingerprint result to dictionary."""
        return {
            "full_hash": self.full_hash,
            "short_id": self.short_id,
            "readable_id": self.readable_id,
            "canonical_json": self.canonical_json,
        }


def to_canonical_json(manifest: dict[str, Any]) -> str:
    """Serialize a manifest dictionary to canonical JSON.

    Deterministic serialization:
    - sort_keys=True
    - separators=(',', ':')
    - ensure_ascii=True

    Args:
        manifest: Manifest dictionary.

    Returns:
        Canonical JSON string.
    """
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def generate_readable_id(manifest: dict[str, Any]) -> str:
    """Generate a human-readable identifier from manifest components.

    Format:
        esim<ver>|<tool1><ver>|...|py<ver>|<os><os_ver>

    Examples:
        - "esim2.4|kicad-none|ngspice36|py3.10|ubuntu22.04"
        - "esim-unknown|ghdl-none|kicad-none|ngspice-none|verilator-none|py3.10|windows10"

    Args:
        manifest: Environment manifest dictionary.

    Returns:
        Pipe-separated human-readable identifier.
    """
    # 1. eSim component
    esim_val = manifest.get("esim")
    if not esim_val or esim_val in ("unknown", "not-installed", "none"):
        esim_part = "esim-unknown"
    else:
        esim_part = f"esim{esim_val}"

    # 2. Tool components (excluding python, sorted alphabetically)
    tools = manifest.get("tools", {})
    tool_parts: list[str] = []
    for tool_name, ver in sorted(tools.items()):
        if tool_name == "python":
            continue
        if not ver or ver in ("not-installed", "none", "unknown"):
            tool_parts.append(f"{tool_name}-none")
        else:
            tool_parts.append(f"{tool_name}{ver}")

    # 3. Python component
    py_ver = manifest.get("python", "none")
    py_part = f"py{py_ver}"

    # 4. OS component
    os_name = manifest.get("os", "unknown")
    os_ver = manifest.get("os_version", "")
    os_part = f"{os_name}{os_ver}"

    components = [esim_part] + tool_parts + [py_part, os_part]
    return "|".join(components)


def generate_fingerprint(manifest: dict[str, Any]) -> FingerprintResult:
    """Generate canonical SHA-256 fingerprint and identifiers for a manifest.

    Args:
        manifest: Environment manifest dictionary.

    Returns:
        FingerprintResult containing full_hash, short_id, readable_id, and canonical_json.
        Can be unpacked directly as a 3-tuple (full_hash, short_id, readable_id).
    """
    canonical_json = to_canonical_json(manifest)
    full_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    short_id = full_hash[:8]
    readable_id = generate_readable_id(manifest)

    logger.debug("Generated fingerprint: %s (%s)", short_id, readable_id)
    return FingerprintResult(
        full_hash=full_hash,
        short_id=short_id,
        readable_id=readable_id,
        canonical_json=canonical_json,
    )
