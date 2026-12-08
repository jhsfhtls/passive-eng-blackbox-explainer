"""AST structural complexity, assertion density, and import edge miner."""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

from peb_explainer.miners.models import ImportRecord, SymbolRecord

_LIGHT_EXTENSIONS: dict[str, str] = {
    ".yaml": "config_file",
    ".yml": "config_file",
    ".json": "config_file",
    ".sql": "sql_file",
    ".md": "doc_file",
}

_NESTING_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.With,
    ast.AsyncWith,
)


def _sha256_lines(lines: list[str], start_line: int, end_line: int) -> str:
    snippet = "\n".join(lines[max(0, start_line - 1) : end_line])
    return hashlib.sha256(snippet.encode("utf-8")).hexdigest()


def _cyclomatic_complexity(node: ast.AST) -> int:
    complexity = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.IfExp,
            ),
        ):
            complexity += 1
        elif isinstance(child, ast.comprehension):
            complexity += len(child.ifs)
        elif isinstance(child, ast.BoolOp):
            complexity += max(0, len(child.values) - 1)
    return complexity


def _max_nesting_depth(node: ast.AST, current_depth: int = 0) -> int:
    best = current_depth
    for child in ast.iter_child_nodes(node):
        next_depth = current_depth + 1 if isinstance(child, _NESTING_NODES) else current_depth
        best = max(best, _max_nesting_depth(child, next_depth))
    return best


def _count_assertions(node: ast.AST) -> int:
    count = 0
    for child in ast.walk(node):
        if isinstance(child, ast.Assert):
            count += 1
            continue
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if isinstance(func, ast.Attribute):
            if func.attr.startswith("assert") or (
                isinstance(func.value, ast.Name)
                and func.value.id == "pytest"
                and func.attr == "raises"
            ):
                count += 1
        elif isinstance(func, ast.Name) and func.id.startswith("assert"):
            count += 1
    return count


class AstComplexityMiner:
    """Extracts symbols, structural metrics, test assertions, and static imports."""

    def mine_file(
        self, repo_path: Path, rel_path: str
    ) -> tuple[list[SymbolRecord], list[ImportRecord]]:
        """Analyze a tracked source, config, or doc file without modifying target repo."""
        full_path = repo_path / rel_path
        if not full_path.is_file():
            return [], []

        text = full_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        lines = text.splitlines()
        suffix = full_path.suffix.lower()

        if suffix in _LIGHT_EXTENSIONS:
            total = max(1, len(lines))
            return [
                SymbolRecord(
                    rel_path, full_path.name, _LIGHT_EXTENSIONS[suffix], 1, total,
                    len(lines), 1, 0, 0, _sha256_lines(lines, 1, total),
                )
            ], []

        if suffix != ".py":
            return [], []

        try:
            tree = ast.parse(text, filename=rel_path)
        except SyntaxError:
            return [], []

        symbols = self._extract_python_symbols(tree, rel_path, lines)
        imports = self._extract_python_imports(tree, rel_path)
        return symbols, imports

    def _extract_python_symbols(
        self, tree: ast.Module, rel_path: str, lines: list[str]
    ) -> list[SymbolRecord]:
        symbols: list[SymbolRecord] = []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            kind = (
                "class"
                if isinstance(node, ast.ClassDef)
                else ("async_function" if isinstance(node, ast.AsyncFunctionDef) else "function")
            )
            start_line = node.lineno
            end_line = node.end_lineno if node.end_lineno is not None else start_line
            symbols.append(
                SymbolRecord(
                    rel_path, node.name, kind, start_line, end_line,
                    max(1, end_line - start_line + 1), _cyclomatic_complexity(node),
                    _max_nesting_depth(node), _count_assertions(node),
                    _sha256_lines(lines, start_line, end_line),
                )
            )
        symbols.sort(key=lambda s: (s.start_line, s.symbol_name))
        return symbols

    def _extract_python_imports(self, tree: ast.Module, rel_path: str) -> list[ImportRecord]:
        imports: list[ImportRecord] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(
                        ImportRecord(rel_path, alias.name, alias.asname or alias.name, node.lineno)
                    )
            elif isinstance(node, ast.ImportFrom):
                module_name = node.module or ""
                for alias in node.names:
                    imports.append(ImportRecord(rel_path, module_name, alias.name, node.lineno))
        imports.sort(key=lambda imp: (imp.line_number, imp.target_module, imp.imported_name))
        return imports
