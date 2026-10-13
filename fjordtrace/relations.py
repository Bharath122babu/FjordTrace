"""Official legal-entity graph edges; never infer brand/domain ownership."""
from __future__ import annotations
from .core import valid_org


def exact_group_edges(body: dict, org: str) -> list[tuple[dict, str]]:
    if not isinstance(body, dict) or str(body.get("organisasjonsnummer", "")) != org:
        raise ValueError("Group root does not identify the requested company")
    edges = []
    def visit(node, path, parent):
        if not isinstance(node, dict):
            raise ValueError("Malformed group node")
        child = str(node.get("organisasjonsnummer", ""))
        declared_parent = str(node.get("parentOrganisasjonsnummer", ""))
        if not valid_org(child) or declared_parent != parent or child == parent:
            raise ValueError("Unproved group relationship")
        if parent == org:
            edges.append(({"relationship": "registered_subsidiary", "parent_orgnr": parent,
                           "child_orgnr": child, "child_name": node.get("navn"),
                           "effective_date": node.get("dato"), "reported_basis": node.get("grunnlag"),
                           "scope": "legal_entities_only"}, path))
        children = node.get("children", [])
        if not isinstance(children, list):
            raise ValueError("Malformed child list")
        for index, nested in enumerate(children):
            visit(nested, f"{path}.children[{index}]", child)
    children = body.get("children", [])
    if not isinstance(children, list):
        raise ValueError("Malformed group response")
    for index, node in enumerate(children):
        visit(node, f"$.children[{index}]", org)
    return edges
