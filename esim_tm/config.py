"""Configuration loading and validation for esim-tm."""

import logging
import math
from pathlib import Path
from typing import Any, Optional

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11 fallback
    import tomli as tomllib  # type: ignore[no-redef]

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_DIR_NAME = "config"
DEFAULT_USER_OVERRIDE_FILENAME = "esim-tm.toml"


def get_project_root() -> Path:
    """Return the root path of the project."""
    return Path(__file__).resolve().parent.parent


def get_default_config_dir() -> Path:
    """Locate the default configuration directory."""
    cwd_config = Path.cwd() / DEFAULT_CONFIG_DIR_NAME
    if cwd_config.is_dir():
        return cwd_config

    root_config = get_project_root() / DEFAULT_CONFIG_DIR_NAME
    return root_config


def get_default_override_path() -> Path:
    """Locate the default user override file path."""
    cwd_override = Path.cwd() / DEFAULT_USER_OVERRIDE_FILENAME
    if cwd_override.is_file():
        return cwd_override

    return get_project_root() / DEFAULT_USER_OVERRIDE_FILENAME


def load_toml(path: Path | str) -> dict[str, Any]:
    """Read and parse a TOML file.

    Args:
        path: Path to the TOML file.

    Returns:
        Parsed dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If parsing the TOML content fails.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")

    try:
        with file_path.open("rb") as f:
            return tomllib.load(f)
    except Exception as exc:
        raise ValueError(f"Failed to parse TOML file {file_path}: {exc}") from exc


def load_settings(config_dir: Optional[Path | str] = None) -> dict[str, Any]:
    """Load settings.toml configuration.

    Args:
        config_dir: Optional directory containing configuration files.

    Returns:
        Dictionary of settings.
    """
    base_dir = Path(config_dir) if config_dir else get_default_config_dir()
    settings_path = base_dir / "settings.toml"
    settings = load_toml(settings_path)
    logger.debug("Loaded settings from %s", settings_path)
    return settings


def load_user_override(override_path: Optional[Path | str] = None) -> dict[str, Any]:
    """Load user override configuration if present.

    Args:
        override_path: Optional path to the override file.

    Returns:
        Dictionary of overrides or empty dictionary if file does not exist.
    """
    path = Path(override_path) if override_path else get_default_override_path()
    if not path.is_file():
        logger.debug("No user override file found at %s", path)
        return {}

    logger.info("Found user override file at %s", path)
    return load_toml(path)


def _merge_tool_overrides(tools: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Merge user overrides into tools configuration.

    Supports both formats in esim-tm.toml:
    1. [tools.ngspice] path = "/path/to/bin"
    2. [tools] ngspice = "/path/to/bin" or [ngspice] path = "/path/to/bin"

    Args:
        tools: Base tools configuration.
        overrides: User override dictionary.

    Returns:
        Merged tools configuration dictionary.
    """
    merged = {name: dict(cfg) for name, cfg in tools.items()}
    tool_overrides = overrides.get("tools", {})

    for tool_name, tool_cfg in merged.items():
        # Check override in [tools.<tool_name>]
        if isinstance(tool_overrides, dict) and tool_name in tool_overrides:
            val = tool_overrides[tool_name]
            if isinstance(val, dict):
                tool_cfg.update(val)
            elif isinstance(val, str):
                tool_cfg["path"] = val

        # Check top-level override e.g. [ngspice]
        if tool_name in overrides and isinstance(overrides[tool_name], dict):
            tool_cfg.update(overrides[tool_name])

    return merged


def load_tools(
    config_dir: Optional[Path | str] = None,
    override_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Load tools.toml and merge user overrides if present.

    Args:
        config_dir: Optional configuration directory.
        override_path: Optional user override path.

    Returns:
        Dictionary mapping tool names to their configuration.
    """
    base_dir = Path(config_dir) if config_dir else get_default_config_dir()
    tools_path = base_dir / "tools.toml"
    tools = load_toml(tools_path)
    logger.debug("Loaded tools from %s", tools_path)

    overrides = load_user_override(override_path)
    if overrides:
        tools = _merge_tool_overrides(tools, overrides)
        logger.debug("Applied user overrides to tools configuration")

    return tools


def validate_functions(functions: dict[str, Any], tools: dict[str, Any]) -> None:
    """Validate functions configuration.

    Checks:
    1. Weights per function must sum to 1.0 (with float tolerance).
    2. All tools referenced in each function must exist in tools.toml.

    Args:
        functions: Functions configuration dictionary.
        tools: Tools configuration dictionary.

    Raises:
        ValueError: If weights do not sum to 1.0 or an unconfigured tool is referenced.
    """
    for fn_name, fn_tools in functions.items():
        if not isinstance(fn_tools, dict):
            continue

        total_weight = 0.0
        for tool_name, weight in fn_tools.items():
            if not isinstance(weight, (int, float)):
                raise ValueError(
                    f"Weight for tool '{tool_name}' in function '{fn_name}' must be numeric (got {weight!r})"
                )
            if tool_name not in tools:
                raise ValueError(
                    f"Tool '{tool_name}' referenced in function '{fn_name}' is not defined in tools.toml"
                )
            total_weight += float(weight)

        if not math.isclose(total_weight, 1.0, abs_tol=1e-5):
            raise ValueError(
                f"Weights for function '{fn_name}' do not sum to 1.0 (got {total_weight:.4f})"
            )


def load_functions(
    config_dir: Optional[Path | str] = None,
    tools_config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Load and validate functions.toml.

    Args:
        config_dir: Optional configuration directory.
        tools_config: Optional tools configuration for cross-validation.

    Returns:
        Validated functions configuration dictionary.
    """
    base_dir = Path(config_dir) if config_dir else get_default_config_dir()
    functions_path = base_dir / "functions.toml"
    functions = load_toml(functions_path)
    logger.debug("Loaded functions from %s", functions_path)

    if tools_config is None:
        tools_config = load_tools(config_dir)

    validate_functions(functions, tools_config)
    return functions


def validate_matching(matching: dict[str, Any]) -> None:
    """Validate matching configuration.

    Checks:
    1. 'field_weights' exists and its weights sum to 1.0.
    2. Required field weight keys are present: os, arch, python, esim, tools.
    3. 'mismatch' exists and contains required penalty keys: same, minor_diff, major_diff, missing.

    Args:
        matching: Matching configuration dictionary.

    Raises:
        ValueError: If matching configuration is invalid.
    """
    field_weights = matching.get("field_weights")
    if not isinstance(field_weights, dict):
        raise ValueError("Missing or invalid 'field_weights' section in matching configuration")

    required_fields = {"os", "arch", "python", "esim", "tools"}
    missing_fields = required_fields - set(field_weights.keys())
    if missing_fields:
        raise ValueError(f"Missing required field weights in matching configuration: {missing_fields}")

    total_weight = sum(float(w) for w in field_weights.values())
    if not math.isclose(total_weight, 1.0, abs_tol=1e-5):
        raise ValueError(f"Field weights in matching configuration do not sum to 1.0 (got {total_weight:.4f})")

    mismatch = matching.get("mismatch")
    if not isinstance(mismatch, dict):
        raise ValueError("Missing or invalid 'mismatch' section in matching configuration")

    required_mismatch = {"same", "minor_diff", "major_diff", "missing"}
    missing_mismatch = required_mismatch - set(mismatch.keys())
    if missing_mismatch:
        raise ValueError(f"Missing required mismatch scoring rules: {missing_mismatch}")


def load_matching_config(config_dir: Optional[Path | str] = None) -> dict[str, Any]:
    """Load and validate matching.toml.

    Args:
        config_dir: Optional configuration directory.

    Returns:
        Validated matching configuration dictionary.
    """
    base_dir = Path(config_dir) if config_dir else get_default_config_dir()
    matching_path = base_dir / "matching.toml"
    matching = load_toml(matching_path)
    logger.debug("Loaded matching config from %s", matching_path)
    validate_matching(matching)
    return matching


def validate_mandatory(
    mandatory: dict[str, Any],
    tools_config: dict[str, Any],
    functions_config: dict[str, Any],
) -> dict[str, list[str]]:
    """Validate mandatory.toml against tools.toml and functions.toml.

    Args:
        mandatory: Parsed mandatory configuration.
        tools_config: Tools configuration dictionary.
        functions_config: Functions configuration dictionary.

    Returns:
        Normalised dictionary mapping function names to lists of mandatory tool names.

    Raises:
        ValueError: If any function or tool is not defined in their respective configs.
    """
    normalised: dict[str, list[str]] = {}

    for fn_name, tools_val in mandatory.items():
        if fn_name not in functions_config:
            raise ValueError(f"Function '{fn_name}' in mandatory.toml is not defined in functions.toml")

        if isinstance(tools_val, dict):
            tool_list = tools_val.get("mandatory", [])
        elif isinstance(tools_val, list):
            tool_list = tools_val
        else:
            raise ValueError(f"Invalid format for function '{fn_name}' in mandatory.toml: expected list of tools")

        clean_list: list[str] = []
        for tool in tool_list:
            tool_str = str(tool).strip()
            if tool_str not in tools_config:
                raise ValueError(
                    f"Tool '{tool_str}' in mandatory.toml for function '{fn_name}' is not defined in tools.toml"
                )
            clean_list.append(tool_str)

        normalised[fn_name] = clean_list

    return normalised


def load_mandatory_config(
    config_dir: Optional[Path | str] = None,
    tools_config: Optional[dict[str, Any]] = None,
    functions_config: Optional[dict[str, Any]] = None,
) -> dict[str, list[str]]:
    """Load and validate mandatory.toml.

    Args:
        config_dir: Optional configuration directory.
        tools_config: Optional tools configuration for cross-validation.
        functions_config: Optional functions configuration for cross-validation.

    Returns:
        Validated dictionary mapping function names to lists of mandatory tool names.
    """
    base_dir = Path(config_dir) if config_dir else get_default_config_dir()
    mandatory_path = base_dir / "mandatory.toml"
    raw_mandatory = load_toml(mandatory_path)
    logger.debug("Loaded mandatory config from %s", mandatory_path)

    if tools_config is None:
        tools_config = load_tools(config_dir)
    if functions_config is None:
        functions_config = load_functions(config_dir, tools_config)

    return validate_mandatory(raw_mandatory, tools_config, functions_config)


def load_gears_order(config_dir: Optional[Path | str] = None) -> list[str]:
    """Load tool ordering for gear visualization from config/gears.toml.

    Args:
        config_dir: Optional directory containing configuration files.

    Returns:
        List of tool names in visualization order.
    """
    base_dir = Path(config_dir) if config_dir else get_default_config_dir()
    gears_path = base_dir / "gears.toml"
    if gears_path.is_file():
        try:
            data = load_toml(gears_path)
            order = data.get("order", [])
            if isinstance(order, list) and order:
                return [str(t) for t in order]
        except Exception as exc:
            logger.debug("Failed loading gears.toml: %s", exc)
    return ["ngspice", "kicad", "ghdl", "verilator", "python"]
