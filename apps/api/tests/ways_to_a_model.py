"""Finds code that could ask a model without the limit (ADR-006)."""

from __future__ import annotations

import ast
import re

# All that code outside `floor/llm` may take from it. None of it can make a call but `asker`.
OPEN = {
    "floor.llm.ask": {"Asker", "asker", "off_because"},
    "floor.llm.ledger": {"Purpose", "Run", "State", "cost_of_run", "limits_of", "spent_in_month"},
    "floor.llm.model": {"Question"},
    "floor.llm.models": {"AiCall"},
    "floor.llm.problems": {"AiError", "Problem", "SAID"},
    "floor.llm.recordings": {"Recorder", "Replay"},
    "floor.llm.routes": {"router"},
}
# Inside it, each of these has one user.
ONLY = {"anthropic": "floor.llm.claude", "floor.llm.claude": "floor.llm.ask"}
# Packages that can call a model by themselves. `langchain_core` cannot.
CALLERS = re.compile(r"(?!langchain_core\b)\w*(anthropic|claude|langchain|litellm|openai)")


def imports(tree: ast.AST, module: str) -> set[tuple[str, str]]:
    """Every import as (module, name). The name is empty for `import module`."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {(one.name, "") for one in node.names}
        if isinstance(node, ast.ImportFrom):
            base = module.split(".")[: -node.level] if node.level else []
            whole = ".".join([*base, *([node.module] if node.module else [])])
            found |= {(whole, one.name) for one in node.names}
    return found


def ways_around(source: str, module: str) -> list[str]:
    """`module` is the file's own name, such as floor.companies.page."""
    tree = ast.parse(source)
    inside = module.startswith("floor.llm.")
    wrong = []
    for origin, name in sorted(imports(tree, module)):
        full = f"{origin}.{name}" if name else origin
        of_llm = f"{full}.".startswith("floor.llm.")
        if inside:
            for guarded, user in ONLY.items():
                if f"{full}.".startswith(f"{guarded}.") and module != user:
                    wrong.append(full)
            if CALLERS.match(origin) and origin.split(".")[0] != "anthropic":
                wrong.append(full)
        elif CALLERS.match(origin) or (of_llm and name not in OPEN.get(origin, set())):
            wrong.append(full)
        elif full == "floor":  # everything can be reached from there
            wrong.append(full)
    for node in ast.walk(tree):
        word = (
            node.attr
            if isinstance(node, ast.Attribute)
            else node.id
            if isinstance(node, ast.Name)
            else None
        )
        if word in ("import_module", "__import__"):
            wrong.append(word)
        # The key, and what an Asker keeps to itself.
        if word in ("_model", "_model_of") and module != "floor.llm.ask":
            wrong.append(word)
        if word == "anthropic_api_key" and module not in ("floor.llm.ask", "floor.core.settings"):
            wrong.append(word)
    return wrong
