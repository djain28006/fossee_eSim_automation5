"""Function selection, usage tracking, and tool relevance calculations."""

import logging
from pathlib import Path
from typing import Any, Optional, Sequence

from esim_tm.config import load_functions

logger = logging.getLogger(__name__)


def load_function_definitions(config_dir: Optional[Path | str] = None) -> dict[str, dict[str, float]]:
    """Load validated functions from config/functions.toml.

    Args:
        config_dir: Optional configuration directory.

    Returns:
        Dictionary mapping function names to tool weight dictionaries.
    """
    return load_functions(config_dir)


def resolve_selected_functions(
    cli_flag: Optional[str | Sequence[str]] = None,
    overrides: Optional[dict[str, Any]] = None,
    functions_cfg: Optional[dict[str, Any]] = None,
) -> list[str]:
    """Resolve the list of selected functions.

    Priority:
    1. CLI flag (--functions)
    2. User override key 'selected_functions' in esim-tm.toml
    3. Default: all available functions defined in functions.toml

    Args:
        cli_flag: Comma-separated string or list of function names from CLI.
        overrides: User overrides dictionary.
        functions_cfg: Available functions configuration.

    Returns:
        List of selected function names.

    Raises:
        ValueError: If an unknown function name is requested.
    """
    functions_cfg = functions_cfg or load_function_definitions()
    available_functions = set(functions_cfg.keys())

    selected: list[str] = []

    if cli_flag:
        if isinstance(cli_flag, str):
            selected = [f.strip() for f in cli_flag.split(",") if f.strip()]
        else:
            selected = [str(f).strip() for f in cli_flag if str(f).strip()]
    elif overrides and "selected_functions" in overrides:
        raw_selected = overrides["selected_functions"]
        if isinstance(raw_selected, list):
            selected = [str(f).strip() for f in raw_selected if str(f).strip()]
        elif isinstance(raw_selected, str):
            selected = [f.strip() for f in raw_selected.split(",") if f.strip()]

    if not selected:
        selected = sorted(available_functions)

    # Validate that all selected functions exist in configuration
    invalid = [fn for fn in selected if fn not in available_functions]
    if invalid:
        raise ValueError(
            f"Unknown function(s): {invalid}. Available functions: {sorted(available_functions)}"
        )

    return selected


def usage(function: str, selected_functions: Sequence[str]) -> float:
    """Return function usage indicator: 1.0 if selected, else 0.0.

    Args:
        function: Function name to evaluate.
        selected_functions: Sequence of active/selected function names.

    Returns:
        1.0 if function is selected, else 0.0.
    """
    return 1.0 if function in selected_functions else 0.0


def relevance(
    tool: str,
    selected_functions: Sequence[str],
    functions_cfg: Optional[dict[str, dict[str, float]]] = None,
) -> float:
    """Calculate the relevance of a tool across the selected functions.

    Relevance is the sum of weights of that tool over selected functions:
        relevance(tool, selected) = sum_f usage(f) * weight(f, tool)

    Args:
        tool: Name of the tool.
        selected_functions: Active functions.
        functions_cfg: Functions configuration mapping function names to tool weights.

    Returns:
        Total relevance score as a float.
    """
    functions_cfg = functions_cfg or load_function_definitions()
    total = 0.0
    for fn in selected_functions:
        if fn in functions_cfg:
            total += float(functions_cfg[fn].get(tool, 0.0))
    return round(total, 6)
