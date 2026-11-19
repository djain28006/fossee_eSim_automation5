"""Version parsing, normalisation, and comparison utilities."""

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)


def normalise(raw: Optional[str], granularity: str = "minor") -> str:
    """Normalise a raw version string to major or minor granularity.

    Strips leading 'v', keeping 'major.minor' for granularity='minor'
    or 'major' only for granularity='major'. If minor component is not
    present (e.g. '36'), the major version is returned.

    Examples:
        - "36" -> "36" (minor)
        - "8.0.4" -> "8.0" (minor), "8" (major)
        - "v3.0.0" -> "3.0" (minor), "3" (major)

    Args:
        raw: Raw version string to normalise.
        granularity: Target granularity ('minor' or 'major'). Default is 'minor'.

    Returns:
        Normalised version string. Tolerates non-standard strings without crashing.
    """
    if raw is None:
        return ""
    if not isinstance(raw, str):
        return str(raw)

    cleaned = raw.strip()
    if not cleaned:
        return ""

    # Preserve special sentinel strings as-is
    sentinels = {"not-installed", "unknown", "none"}
    if cleaned.lower() in sentinels:
        return cleaned.lower()

    # Strip leading 'v' or 'V' if followed by a digit
    if (cleaned.startswith("v") or cleaned.startswith("V")) and len(cleaned) > 1 and cleaned[1].isdigit():
        cleaned = cleaned[1:].strip()

    try:
        # Match standard numeric version segments: major.minor.patch...
        match = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?.*$", cleaned)
        if match:
            major = match.group(1)
            minor = match.group(2)
            if granularity == "major":
                return major
            if minor is not None:
                return f"{major}.{minor}"
            return major

        # If anchored match failed, extract version pattern from string
        any_ver = re.search(r"(\d+(?:\.\d+)*)", cleaned)
        if any_ver:
            parts = any_ver.group(1).split(".")
            if granularity == "major":
                return parts[0]
            if len(parts) >= 2:
                return f"{parts[0]}.{parts[1]}"
            return parts[0]

        return cleaned
    except Exception as exc:
        logger.debug("Failed to normalise version string %r: %s", raw, exc)
        return cleaned


def _parse_version_components(ver: Optional[str]) -> tuple:
    """Safely parse version string into a comparable tuple of tokens.

    Args:
        ver: Version string to parse.

    Returns:
        A tuple of comparable tokens.
    """
    if not ver:
        return ()

    text = str(ver).strip()
    if (text.startswith("v") or text.startswith("V")) and len(text) > 1 and text[1].isdigit():
        text = text[1:].strip()

    tokens = re.findall(r"\d+|\D+", text)
    parsed: list[tuple[int, int | str]] = []
    for token in tokens:
        if token.isdigit():
            parsed.append((0, int(token)))
        else:
            cleaned_token = token.strip(".")
            if cleaned_token:
                parsed.append((1, cleaned_token))

    # Strip trailing numeric zeros: e.g. 8.0 == 8.0.0
    while len(parsed) > 1 and parsed[-1] == (0, 0):
        parsed.pop()

    return tuple(parsed)


def compare(ver1: Optional[str], ver2: Optional[str]) -> int:
    """Compare two version strings safely.

    Args:
        ver1: First version string.
        ver2: Second version string.

    Returns:
        -1 if ver1 < ver2, 0 if ver1 == ver2, 1 if ver1 > ver2.
        Tolerates odd or unparseable strings without raising exceptions.
    """
    try:
        tokens1 = _parse_version_components(ver1)
        tokens2 = _parse_version_components(ver2)
        if tokens1 < tokens2:
            return -1
        if tokens1 > tokens2:
            return 1
        return 0
    except Exception as exc:
        logger.debug("Exception comparing versions %r and %r: %s", ver1, ver2, exc)
        # Fall back to string comparison without crashing
        s1 = str(ver1 or "")
        s2 = str(ver2 or "")
        if s1 < s2:
            return -1
        if s1 > s2:
            return 1
        return 0


# Alias for backward compatibility / explicit naming
normalise_version = normalise
