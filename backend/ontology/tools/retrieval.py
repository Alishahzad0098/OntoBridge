"""Workspace-scoped semantic retrieval. No HTTP, MCP or credential dependencies."""

from backend.ontology.builder.discovery import tokens
from backend.ontology.schema.registry import REFERENCES
from backend.ontology.content.models import FAMILIES
from backend.ontology.schema.validation import validate_semantics
from backend.ontology.verification.evidence import verify


class SemanticTools:
    @classmethod
    def for_user(cls, db, user_id, workspace_id, ontology_id, version="active"):
        from sqlalchemy import select
        from backend.database.models import Workspace
        from backend.ontology.storage import repository as repo

        if not db.scalar(
            select(Workspace.id).where(
                Workspace.id == workspace_id, Workspace.owner == user_id
            )
        ):
            raise repo.Missing("Workspace not found.")
        project = repo.project(db, workspace_id, ontology_id)
        v = repo.edition(db, project, version)
        if v.status not in {"draft", "candidate", "published"}:
            raise repo.Conflict("Version has no content.")
        return cls(v, project.active, db)

    def __init__(self, version, active, db=None):
        self.db = db
        self.v = version
        self.active = active
        self.graph = version.graph
        self.by = {r["id"]: (k, r) for k, rows in self.graph.items() for r in rows}

    def get_semantic_manifest(self):
        return {
            "version_id": self.v.id,
            "version": f"ontology_v{self.v.number}"
            if self.v.number is not None
            else self.v.status,
            "active_version_id": self.active,
            "schema_version": self.v.schema_version,
            "domains": sorted(
                {r.get("domain") for _, r in self.by.values() if r.get("domain")}
            ),
            "counts": {k: len(v) for k, v in self.graph.items()},
            "record_types": list(FAMILIES),
            "content_hash": self.v.digest,
            "capabilities": [
                "browse_semantics",
                "resolve_semantics",
                "get_semantic_evidence",
                "validate_semantics",
                "compare_ontology_versions",
            ],
        }

    def browse_semantics(
        self,
        query="",
        family="terms",
        domain="",
        semantic_type="",
        offset=0,
        limit=25,
        include_rejected=False,
    ):
        matched = []
        wanted = tokens(query)
        for r in self.graph.get(family, []):
            if (
                r["review_status"] == "rejected"
                and not include_rejected
                or domain
                and domain != r["domain"]
                or semantic_type
                and semantic_type != r.get("semantic_type")
            ):
                continue
            labels = [r["name"], *r.get("aliases", [])]
            desc = r.get("definition") or r["description"] or r.get("excerpt", "")
            label_tokens = tokens(" ".join(labels))
            body_tokens = tokens(
                desc + " " + r["domain"] + " " + r.get("semantic_type", "")
            )
            exact = query.casefold() in [label.casefold() for label in labels]
            score = (
                10 * int(exact)
                + 4 * len(wanted & label_tokens)
                + len(wanted & body_tokens)
            )
            if not query:
                score = len(r.get("metadata", {}).get("workload_matches", []))
            if (
                query
                and score == 0
                and query.casefold() not in " ".join(labels).casefold()
            ):
                continue
            matched.append(
                (
                    score,
                    {
                        "id": r["id"],
                        "name": r["name"],
                        "summary": desc[:200],
                        "aliases": r.get("aliases", []),
                        "kind": family,
                        "type": r.get("semantic_type")
                        or r.get("mapping_type")
                        or r.get("relation_type")
                        or r.get("constraint_type")
                        or r.get("verification_method"),
                        "review_status": r["review_status"],
                        "verification_status": r["verification_status"],
                        "domain": r["domain"],
                    },
                )
            )
        matched.sort(key=lambda v: (-v[0], v[1]["name"].casefold(), v[1]["id"]))
        return {
            "total": len(matched),
            "items": [x for _, x in matched[offset : offset + limit]],
        }

    def resolve_semantics(self, ids, depth=1, limit=60, include_rejected=False):
        # Bidirectional structural references. Include evidence for all returned assertions within budget.
        links = {rid: [] for rid in self.by}
        for rid, (family, r) in self.by.items():
            if r["review_status"] == "rejected" and not include_rejected:
                continue
            for field in REFERENCES[family]:
                values = r.get(field)
                for other in (
                    values if isinstance(values, list) else [values] if values else []
                ):
                    if other in links:
                        links[rid].append(other)
                        links[other].append(rid)
        result = {k: [] for k in FAMILIES}
        queue = [(i, 0) for i in dict.fromkeys(ids)]
        visited = set()
        while queue and len(visited) < limit:
            rid, level = queue.pop(0)
            if rid in visited or rid not in self.by:
                continue
            family, r = self.by[rid]
            if r["review_status"] == "rejected" and not include_rejected:
                continue
            visited.add(rid)
            result[family].append(r)
            if level < depth:
                queue.extend((n, level + 1) for n in links[rid] if n not in visited)
            elif level == depth and level and family != "evidence":
                concrete = list(r["evidence_ids"])
                if family == "relations":
                    concrete.extend([r["source_term_id"], r["target_term_id"]])
                if family == "mappings" and r.get("target_term_id"):
                    concrete.append(r["target_term_id"])
                queue.extend((n, level + 1) for n in concrete if n not in visited)
        return {
            "records": result,
            "missing": [i for i in ids if i not in self.by],
            "truncated": any(i not in visited for i, _ in queue),
        }

    def get_semantic_evidence(self, rid):
        entry = self.by.get(rid)
        if not entry or entry[0] != "evidence":
            return None
        e = entry[1]
        result = {
            "record": e,
            "matches_captured_source": verify(e, self.v.inputs.get(e["source_id"], {})),
        }

        if self.db is not None:
            from sqlalchemy import select
            from backend.database.models import Snapshot
            from backend.ontology.verification.evidence import current_source_match

            snap = self.db.scalar(
                select(Snapshot).where(
                    Snapshot.source_id == e["source_id"],
                    Snapshot.workspace_id == self.v.workspace_id,
                )
            )
            result["current_source"] = current_source_match(
                e, self.v.inputs[e["source_id"]], snap.payload if snap else None
            )
        return result

    def validate_semantics(self):
        return validate_semantics(self.graph, self.v.inputs, self.v.workspace_id)


def compare_ontology_versions(left, right):
    result = {}
    for family in FAMILIES:
        a = {r["id"]: r for r in left.graph[family]}
        b = {r["id"]: r for r in right.graph[family]}
        modified = []
        for rid in sorted(a.keys() & b.keys()):
            changes = {
                k: {"before": a[rid].get(k), "after": v}
                for k, v in b[rid].items()
                if k != "created_at" and a[rid].get(k) != v
            }
            if changes:
                modified.append({"id": rid, "changes": changes})
        result[family] = {
            "added": sorted(b.keys() - a.keys()),
            "removed": sorted(a.keys() - b.keys()),
            "modified": modified,
        }
    return result
