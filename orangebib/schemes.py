"""Keyword rules of the classifier widgets as editable text.

A scheme is a dict ``category -> list of keywords``. In text form each line is

    Category name: keyword one; keyword two; keyword*

Lines starting with # and empty lines are ignored. No Qt and no Orange here.
"""
from __future__ import annotations

import copy
from typing import Dict, List, Tuple

Scheme = Dict[str, List[str]]


def scheme_to_text(scheme: Scheme) -> str:
    return "\n".join(f"{cat}: {'; '.join(str(k) for k in kws)}" for cat, kws in scheme.items())


def text_to_scheme(text: str) -> Tuple[Scheme, List[str]]:
    """Parse the text form. Returns (scheme, problems); a line with a problem
    is skipped and described in ``problems``."""
    scheme: Scheme = {}
    problems: List[str] = []
    for number, raw in enumerate(str(text or "").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            problems.append(f"line {number}: no ':' between the category and its keywords")
            continue
        cat, _, rest = line.partition(":")
        cat = cat.strip()
        keywords = []
        for part in rest.replace("|", ";").split(";"):
            kw = part.strip()
            if kw and kw.lower() not in {k.lower() for k in keywords}:
                keywords.append(kw)
        if not cat:
            problems.append(f"line {number}: the category has no name")
        elif not keywords:
            problems.append(f"line {number}: '{cat}' has no keywords")
        elif cat in scheme:
            scheme[cat].extend(k for k in keywords if k not in scheme[cat])
        else:
            scheme[cat] = keywords
    return scheme, problems


def effective_schemes(defaults: Dict[str, Scheme], custom: Dict[str, str]) -> Dict[str, Scheme]:
    """The schemes to use: the user's text where there is one that parses to
    at least one category, the built-in scheme otherwise."""
    out: Dict[str, Scheme] = {}
    for name, scheme in defaults.items():
        text = (custom or {}).get(name)
        parsed = text_to_scheme(text)[0] if text else {}
        out[name] = parsed if parsed else copy.deepcopy(scheme)
    return out


def schemes_to_file_text(schemes: Dict[str, Scheme]) -> str:
    """All schemes in one text file, each under a [Scheme name] heading."""
    return "\n\n".join(f"[{name}]\n{scheme_to_text(s)}" for name, s in schemes.items()) + "\n"


def file_text_to_custom(text: str, names: List[str]) -> Dict[str, str]:
    """Split a file written by ``schemes_to_file_text`` back into one text per
    scheme. Headings that are not among ``names`` are ignored; a file without
    headings is taken as the first scheme."""
    blocks: Dict[str, List[str]] = {}
    current = None
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            blocks.setdefault(current, [])
        elif current is None:
            blocks.setdefault("", []).append(raw)
        else:
            blocks[current].append(raw)
    out: Dict[str, str] = {}
    lower = {n.lower(): n for n in names}
    for head, lines in blocks.items():
        body = "\n".join(lines).strip()
        if not body:
            continue
        if head == "" and names:
            out.setdefault(names[0], body)
        elif head.lower() in lower:
            out[lower[head.lower()]] = body
    return out


# ---------------------------------------------------------------------------
# Rule trees: groups > categories > subcategories, each with search patterns
# ---------------------------------------------------------------------------
#
# A node is a dict {"name", "patterns", "children", "checked"}. The top-level
# nodes are groups (Theories, Research design ...). A pattern is a keyword
# (whole words, case ignored, * for any ending) or, when it starts with
# "re:", a regular expression.

import re as _re


def make_node(name: str, patterns=None, children=None, checked: bool = True) -> dict:
    return {"name": str(name).strip(), "patterns": [str(p).strip() for p in (patterns or [])
                                                    if str(p).strip()],
            "children": list(children or []), "checked": bool(checked)}


def make_tree(defaults: Dict[str, Scheme], checked_groups=None) -> List[dict]:
    """Rule tree from schemes {group: {category: [keywords]}}. All groups are
    ticked unless ``checked_groups`` names the ones that should be."""
    tree = []
    for group, scheme in defaults.items():
        on = checked_groups is None or group in checked_groups
        tree.append(make_node(group, [], [make_node(cat, kws, [], on)
                                          for cat, kws in scheme.items()], on))
    return tree


def compile_pattern(pattern: str):
    """Compiled regular expression of one pattern; raises re.error for a
    faulty regular expression."""
    p = str(pattern).strip()
    if p.lower().startswith("re:"):
        return _re.compile(p[3:].strip(), _re.IGNORECASE)
    esc = _re.escape(p).replace(r"\*", r"\w*")
    return _re.compile(r"(?<!\w)" + esc + r"(?!\w)", _re.IGNORECASE)


def check_patterns(patterns) -> List[str]:
    """Problems with the patterns (faulty regular expressions), [] when fine."""
    problems = []
    for p in patterns:
        if not str(p).strip():
            continue
        try:
            compile_pattern(p)
        except _re.error as exc:
            problems.append(f"'{p}': {exc}")
    return problems


def _compiled(patterns):
    out = []
    for p in patterns:
        if str(p).strip():
            try:
                out.append(compile_pattern(p))
            except _re.error:
                pass                      # reported by check_patterns
    return out


def classify_tree(tree: List[dict], texts) -> List[dict]:
    """Documents matched by every ticked category of the tree.

    Returns, in the order of the tree, one entry per ticked category and
    subcategory: {"group", "path" (tuple of names below the group), "label",
    "level" (1 = category, 2 = subcategory ...), "rows" (set of indices into
    ``texts``)}. A category also contains the documents of its ticked
    subcategories. Categories without any document are still listed."""
    texts = ["" if t is None else str(t) for t in texts]
    out: List[dict] = []

    def visit(node, group, path, level):
        rows = set()
        pats = _compiled(node.get("patterns") or [])
        if pats:
            for i, t in enumerate(texts):
                if t and any(p.search(t) for p in pats):
                    rows.add(i)
        entry = {"group": group, "path": tuple(path), "level": level, "rows": rows,
                 "label": f"{group}: " + " > ".join(path)}
        out.append(entry)
        for child in node.get("children") or []:
            if child.get("checked", True):
                rows |= visit(child, group, path + [child["name"]], level + 1)
        entry["rows"] = rows
        return rows

    for group in tree:
        if not group.get("checked", True):
            continue
        for cat in group.get("children") or []:
            if cat.get("checked", True):
                visit(cat, group["name"], [cat["name"]], 1)
    return out


def tree_to_text(tree: List[dict]) -> str:
    """The tree as editable text: [Group] headings, one category per line,
    subcategories indented by two spaces per level. A leading '-' marks an
    unticked line."""
    lines: List[str] = []

    def write(node, depth):
        mark = "" if node.get("checked", True) else "- "
        lines.append("  " * depth + mark + f"{node['name']}: " + "; ".join(node.get("patterns") or []))
        for child in node.get("children") or []:
            write(child, depth + 1)

    for group in tree:
        if lines:
            lines.append("")
        lines.append(("" if group.get("checked", True) else "- ") + f"[{group['name']}]")
        for cat in group.get("children") or []:
            write(cat, 0)
    return "\n".join(lines) + "\n"


def text_to_tree(text: str) -> Tuple[List[dict], List[str]]:
    """Parse the text written by ``tree_to_text``. Returns (tree, problems).
    Patterns are separated by ';' ('|' is kept, it belongs to regular
    expressions). Lines before the first [Group] go to a group "Categories"."""
    tree: List[dict] = []
    problems: List[str] = []
    stack: List[Tuple[int, dict]] = []
    group = None
    for number, raw in enumerate(str(text or "").splitlines(), start=1):
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" \t"))
        line = raw.strip()
        checked = True
        if line.startswith("- "):
            checked, line = False, line[2:].strip()
        if line.startswith("[") and line.endswith("]"):
            group = make_node(line[1:-1], [], [], checked)
            tree.append(group)
            stack = []
            continue
        if ":" not in line:
            problems.append(f"line {number}: no ':' after the category name")
            continue
        name, _, rest = line.partition(":")
        if name.strip().lower() == "re":            # a pattern line without a name
            problems.append(f"line {number}: the category has no name")
            continue
        node = make_node(name, [p for p in rest.split(";")], [], checked)
        if not node["name"]:
            problems.append(f"line {number}: the category has no name")
            continue
        problems += [f"line {number}: {p}" for p in check_patterns(node["patterns"])]
        if group is None:
            group = make_node("Categories")
            tree.append(group)
        depth = indent // 2
        while stack and stack[-1][0] >= depth:
            stack.pop()
        (stack[-1][1] if stack else group)["children"].append(node)
        stack.append((depth, node))
    return tree, problems
