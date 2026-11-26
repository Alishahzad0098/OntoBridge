from collections import defaultdict
from pathlib import Path
import re
from backend.ai.providers import provider
from backend.connectors.policy import InputError
from backend.ontology.builder.alignment import related_labels, instance_anchors
from backend.ontology.content.models import FAMILIES, stable_id
from backend.ontology.schema.validation import fields, validate_semantics
from backend.ontology.verification.evidence import mint
from backend.ontology.builder.discovery import (
    Claim,
    canonical_name,
    discover,
    pretty,
    tokens,
    rule_specification,
)
from backend.ontology.builder.explore import profile, workload

STAGES = [
    "Explore sources",
    "Discover concepts",
    "Create mappings",
    "Identify relationships",
    "Extract constraints",
    "Collect evidence",
    "Resolve duplicates",
    "Validate records",
]


class Construction:
    def __init__(self, oid, wid, inputs, settings, progress):
        self.oid, self.wid, self.inputs, self.settings, self.progress = (
            oid,
            wid,
            inputs,
            settings,
            progress,
        )
        self.records = {k: {} for k in FAMILIES}
        self.physical = {}
        self.doc_terms = {}
        self.claims = []
        self.mentions = []
        self.questions = workload(inputs, settings.workload)

    def put(self, family, key, **data):
        rid = stable_id(self.oid, family, *key)
        bucket = self.records[family]
        if rid in bucket:
            old = bucket[rid]
            if family == "relations":
                old.mapping_ids = list(
                    dict.fromkeys(old.mapping_ids + data.get("mapping_ids", []))
                )
            old.evidence_ids = list(
                dict.fromkeys(old.evidence_ids + data.get("evidence_ids", []))
            )
            return old
        if len(bucket) >= 12000:
            raise InputError("Record limit reached. Narrow the source selection.")
        item = FAMILIES[family](
            id=rid, workspace_id=self.wid, domain=self.settings.domain, **data
        )
        bucket[rid] = item
        return item

    def evidence(self, s, loc, quote=None):
        ev = mint(self.oid, s, loc, quote)
        return self.records["evidence"].setdefault(ev.id, ev)

    def term(self, s, key, name, definition, typ, e, status="inferred", **extra):
        return self.put(
            "terms",
            [s["source_id"], *key],
            name=name,
            canonical_name=canonical_name(name) or name,
            definition=definition,
            semantic_type=typ,
            evidence_ids=[e.id],
            verification_status=status,
            metadata={"source_id": s["source_id"]},
            **extra,
        )

    def map(self, s, t, e, kind, key=(), **kwargs):
        context = {}
        if s["source_type"] == "database":
            context = {
                "database_name": s["metadata"].get("database_name"),
                "schema_name": s["metadata"].get("schema_name"),
            }
        elif kind == "document":
            loc = e.source_locator
            ref = next(iter(loc.get("references", [])), {})
            context = {
                "document_id": s["source_id"],
                "page_number": ref.get("page"),
                "chunk_id": loc.get("chunk_id"),
            }
        return self.put(
            "mappings",
            [s["source_id"], t.id, kind, *key],
            **context,
            name=kwargs.pop("name", t.name),
            source_id=s["source_id"],
            source_type=s["source_type"],
            term_id=t.id,
            mapping_type=kind,
            evidence_ids=kwargs.pop("evidence_ids", [e.id]),
            **kwargs,
        )

    def db_terms(self, s):
        for table, sch in s["schema_info"].items():
            e = self.evidence(s, {"kind": "schema", "table": table})
            parent = self.term(
                s,
                [table],
                pretty(table),
                f"Concept represented by {table} in {s['source_name']}.",
                "entity",
                e,
                confidence="structural inference",
            )
            self.physical[s["source_id"], table, None] = (parent, e)
            columns = {
                c["name"]: c for c in sch.get("columns", []) if isinstance(c, dict)
            }
            for name in sorted(fields(sch)):
                column = columns.get(name, {})
                desc = column.get("comment") or f"Field {name} in {table}."
                t = self.term(
                    s,
                    [table, name],
                    pretty(name),
                    desc,
                    "attribute",
                    e,
                    status="direct" if column.get("comment") else "proposed",
                    properties={
                        "table": table,
                        "field": name,
                        "data_type": column.get(
                            "type", sch.get("fields", {}).get(name)
                        ),
                        "profile": profile(s, table, name),
                    },
                    confidence="structural inference",
                )
                self.physical[s["source_id"], table, name] = (t, e)

    def document_term(self, s, claim, e):
        key = (s["source_id"], canonical_name(claim.name))
        t = self.doc_terms.get(key)
        if (
            t
            and claim.kind == "concept"
            and t.definition != claim.description
            and t.metadata.get("has_definition")
        ):
            # Keep incompatible definitions separate, even within one source.
            key = (*key, claim.description)
            t = self.doc_terms.get(key)
        if not t:
            t = self.term(
                s,
                ["document", *key[1:]],
                claim.name.strip(),
                claim.description,
                claim.semantic_type,
                e,
                status="proposed"
                if claim.author != "offline builder" or claim.kind != "concept"
                else "direct",
                confidence="AI estimate"
                if claim.author != "offline builder"
                else "direct observation",
                created_by=claim.author,
            )
            self.doc_terms[key] = t
        if claim.kind == "concept":
            t.definition = claim.description
            t.semantic_type = claim.semantic_type
            t.metadata["has_definition"] = True
        if e.id not in t.evidence_ids:
            t.evidence_ids.append(e.id)
        return t

    def model_schema(self, agent, s):
        # Send catalog descriptors only. Anchor each returned quote in the exact saved catalog.
        from backend.ontology.verification.evidence import canonical

        schema = list(s["schema_info"].items())
        for start in range(0, len(schema), 4):
            group = schema[start : start + 4]
            texts = [
                canonical({k: v for k, v in sch.items() if k in {"columns", "fields"}})[
                    :1200
                ]
                for _, sch in group
            ]
            for p in agent.propose(texts, self.questions["questions"]):
                table, sch = group[p.slot]
                # A minimized descriptor must also occur verbatim in the original schema evidence.
                if p.quote not in canonical(sch):
                    continue
                ev = self.evidence(s, {"kind": "schema", "table": table}, p.quote)
                claim = Claim(
                    p.kind,
                    p.name,
                    p.description,
                    p.quote,
                    p.target,
                    p.semantic_type,
                    self.settings.provider,
                )
                t = self.document_term(s, claim, ev)
                self.claims.append((s, t, ev, claim))
                field = next(
                    (
                        f
                        for f in fields(sch)
                        if canonical_name(f) == canonical_name(p.name)
                    ),
                    None,
                )
                nosql = "fields" in sch
                opts = (
                    {"collection_name": table, "field_paths": [field] if field else []}
                    if nosql
                    else {"table_name": table, "column_names": [field] if field else []}
                )
                kind = (
                    ("field" if field else "collection")
                    if nosql
                    else ("column" if field else "table")
                )
                self.map(
                    s,
                    t,
                    ev,
                    kind,
                    [table, p.name],
                    verification_status="proposed",
                    review_status="pending",
                    confidence="AI estimate",
                    **opts,
                )

    def read_documents(self):
        agent = provider(self.settings.provider, self.settings.share_passages)
        for s in self.inputs.values():
            if s["source_type"] != "document":
                if self.settings.provider != "offline":
                    self.model_schema(agent, s)
                continue
            chunks = s["text_chunks"]
            for start in range(0, len(chunks), 4):
                group = chunks[start : start + 4]
                claims = [discover(c["text"]) for c in group]
                for p in agent.propose(
                    [c["text"] for c in group], self.questions["questions"]
                ):
                    claims[p.slot].append(
                        Claim(
                            p.kind,
                            p.name,
                            p.description,
                            p.quote,
                            p.target,
                            p.semantic_type,
                            self.settings.provider,
                        )
                    )
                for j, (ch, batch) in enumerate(zip(group, claims)):
                    loc = {
                        "kind": "chunk",
                        "index": start + j,
                        "chunk_id": ch["original_index"],
                        "references": ch["references"],
                    }
                    if not ch["text"].strip():
                        continue
                    e = self.evidence(s, loc)
                    if not batch:
                        title = s["metadata"].get("title") or pretty(
                            Path(s["source_name"]).stem
                        )
                        title = title.strip() or s["source_name"]
                        t = self.document_term(
                            s,
                            Claim(
                                "passage",
                                title,
                                "Source passages in " + s["source_name"],
                                ch["text"],
                                semantic_type="document",
                            ),
                            e,
                        )
                        self.mentions.append((s, t, e, ch["text"]))
                    for claim in batch:
                        ev = self.evidence(s, loc, claim.quote)
                        t = self.document_term(s, claim, ev)
                        self.claims.append((s, t, ev, claim))
                        self.mentions.append((s, t, ev, claim.quote))
                self.progress(
                    "Discover concepts",
                    f"{s['source_name']} · {min(start + 4, len(chunks))}/{len(chunks)} selected chunks",
                )
            # Structured documents may contain no prose. Discover schema and column concepts once per table.
            seen = set()
            for i, row in enumerate(s["structured_records"]):
                rowloc = {
                    "kind": "record",
                    "index": i,
                    "record_index": row["original_index"],
                    "references": row["references"],
                }
                values = row["values"]
                attributes = {
                    canonical_name(k): v
                    for k, v in values.items()
                    if isinstance(v, str)
                }
                title = attributes.get("term") or attributes.get("concept")
                definition = attributes.get("definition")
                extracted = []
                if title and definition and len(title) <= 100:
                    extracted.append(Claim("concept", title, definition, definition))
                for value in attributes.values():
                    if len(value) <= 1600:
                        extracted.extend(discover(value))
                from backend.ontology.verification.evidence import passage

                original = passage(s, rowloc)
                for claim in extracted:
                    if claim.quote not in original:
                        continue
                    ev = self.evidence(s, rowloc, claim.quote)
                    term = self.document_term(s, claim, ev)
                    self.claims.append((s, term, ev, claim))
                    self.mentions.append((s, term, ev, claim.quote))
                for ref in row["references"]:
                    table = (
                        ref.get("sheet")
                        or ref.get("table")
                        or Path(s["source_name"]).stem
                    )
                    for field in row["values"]:
                        if (table, field) in seen:
                            continue
                        seen.add((table, field))
                        e = self.evidence(
                            s,
                            {
                                "kind": "record",
                                "index": i,
                                "record_index": row["original_index"],
                                "references": row["references"],
                            },
                        )
                        t = self.term(
                            s,
                            ["column", table, field],
                            pretty(field) or field,
                            f"Field {field} in {table}.",
                            "attribute",
                            e,
                            properties={"table": table, "field": field},
                        )
                        self.mentions.append((s, t, e, pretty(field)))
                if len(seen) > 1000:
                    raise InputError("Document schema exceeds the build limit")

    def make_mappings(self):
        for (sid, table, col), (t, e) in self.physical.items():
            s = self.inputs[sid]
            nosql = "fields" in s["schema_info"][table]
            kind = (
                ("field" if col else "collection")
                if nosql
                else ("column" if col else "table")
            )
            kwargs = (
                {"collection_name": table, "field_paths": [col] if col else []}
                if nosql
                else {"table_name": table, "column_names": [col] if col else []}
            )
            checked = table in s["metadata"].get("live_probes", {})
            self.map(
                s,
                t,
                e,
                kind,
                verification_status="verified" if checked else "structural",
                confidence="direct observation",
                metadata={
                    "verification_scope": "physical location",
                    "method": "read-only live probe" if checked else "captured catalog",
                },
                **kwargs,
            )
        for s, t, e, _ in self.mentions:
            self.map(
                s,
                t,
                e,
                "document",
                [e.id],
                source_locator=e.source_locator,
                verification_status="direct",
                confidence="direct observation",
            )

    def relate(self, a, b, kind, eids, **kw):
        if a.id != b.id:
            return self.put(
                "relations",
                [a.id, b.id, kind],
                name=f"{a.name} → {b.name}",
                source_term_id=a.id,
                target_term_id=b.id,
                relation_type=kind,
                evidence_ids=eids,
                **kw,
            )

    def relationships(self):
        for (sid, table, col), (t, e) in self.physical.items():
            if col:
                self.relate(
                    t,
                    self.physical[sid, table, None][0],
                    "part_of",
                    [e.id],
                    verification_status="structural",
                )
                continue
            s = self.inputs[sid]
            for fk in s["schema_info"][table].get("foreign_keys", []):
                right = fk["referred_table"]
                target = self.physical.get((sid, right, None))
                if not target:
                    continue
                j = {
                    "left_table": table,
                    "right_table": right,
                    "left_columns": fk["constrained_columns"],
                    "right_columns": fk["referred_columns"],
                }
                m = self.map(
                    s,
                    t,
                    e,
                    "table",
                    ["join", right, *j["left_columns"]],
                    name=f"{table} to {right}",
                    table_name=table,
                    join_specification=[j],
                    verification_status="structural",
                )
                self.relate(
                    t,
                    target[0],
                    "references",
                    [e.id, target[1].id],
                    mapping_ids=[m.id],
                    verification_status="structural",
                )
        for s, t, e, c in self.claims:
            if c.kind == "alias" and c.target and c.target not in t.aliases:
                t.aliases.append(c.target)
                if c.author != "offline builder":
                    t.confidence = "AI estimate"
                    t.verification_status = "proposed"
                    t.review_status = "pending"
            if c.kind == "relation" and c.target:
                other = self.document_term(
                    s,
                    Claim(
                        "mention",
                        c.target,
                        "Referenced in " + s["source_name"],
                        c.quote,
                    ),
                    e,
                )
                self.relate(
                    t,
                    other,
                    canonical_name(c.description).replace(" ", "_")
                    or "associated_with",
                    [e.id],
                    description=c.description,
                    verification_status="proposed",
                    review_status="pending",
                    created_by=c.author,
                    confidence="AI estimate"
                    if c.author != "offline builder"
                    else "direct observation",
                )

    def constraints(self):
        for (sid, table, col), (t, e) in self.physical.items():
            sch = self.inputs[sid]["schema_info"][table]
            if col:
                continue
            keys = [("primary_key", sch.get("primary_key", []))] + [
                ("unique", u.get("column_names", []))
                for u in sch.get("unique_constraints", [])
                + sch.get("unique_indexes", [])
            ]
            for typ, cols in keys:
                if cols:
                    self.put(
                        "constraints",
                        [sid, table, typ, *cols],
                        name=pretty(typ) + " · " + table,
                        description=", ".join(cols),
                        constraint_type=typ,
                        applicable_term_ids=[t.id],
                        structured_rule={"operation": "unique"},
                        metadata={"columns": cols},
                        evidence_ids=[e.id],
                        verification_status="structural",
                    )
            for c in sch.get("columns", []):
                if isinstance(c, dict) and c.get("nullable") is False:
                    self.put(
                        "constraints",
                        [sid, table, "required", c["name"]],
                        name=pretty(c["name"]) + " is required",
                        constraint_type="data_quality",
                        applicable_term_ids=[
                            self.physical[sid, table, c["name"]][0].id
                        ],
                        structured_rule={"operation": "required", "field": c["name"]},
                        evidence_ids=[e.id],
                        verification_status="structural",
                    )
        for s, t, e, c in self.claims:
            if c.kind != "rule":
                continue
            self.put(
                "constraints",
                [t.id, c.quote],
                name=c.name + " rule",
                description=c.description,
                constraint_type="business_rule",
                applicable_term_ids=[t.id],
                structured_rule=rule_specification(c.description),
                evidence_ids=[e.id],
                verification_status="proposed",
                review_status="pending",
                created_by=c.author,
                confidence="AI estimate"
                if c.author != "offline builder"
                else "direct observation",
            )

    def fuse(self):
        terms = list(self.records["terms"].values())
        indexed = defaultdict(list)
        for t in terms:
            for label in [t.name, *t.aliases]:
                indexed[frozenset(tokens(label))].append(t)
        for group in indexed.values():
            for i, a in enumerate(group):
                for b in group[i + 1 :]:
                    if a.id == b.id:
                        continue
                    if (
                        a.metadata.get("has_definition")
                        and b.metadata.get("has_definition")
                        and canonical_name(a.definition) != canonical_name(b.definition)
                    ):
                        a.metadata["conflict"] = b.id
                        b.metadata["conflict"] = a.id
                    if a.metadata["source_id"] != b.metadata["source_id"]:
                        self.align(
                            a,
                            b,
                            "Shared label or explicit alias",
                            a.evidence_ids + b.evidence_ids,
                        )
        for a, b, reason in related_labels(terms):
            self.align(a, b, reason, a.evidence_ids + b.evidence_ids)
        instance_anchors(self)
        for s, t, e, text in self.mentions:
            phrase = tokens(text)
            for (sid, table, col), (other, proof) in self.physical.items():
                if col or not tokens(table) <= phrase:
                    continue
                m = self.align(
                    t,
                    other,
                    "Source passage mentions this physical table",
                    [e.id, proof.id],
                )
                if t.semantic_type == "metric":
                    self.metric(sid, table, t, e, proof, text)
                for rule in self.records["constraints"].values():
                    if (
                        t.id in rule.applicable_term_ids
                        and m.id not in rule.applicable_mapping_ids
                    ):
                        rule.applicable_mapping_ids.append(m.id)

    def align(self, a, b, reason, eids):
        s = self.inputs[b.metadata["source_id"]]
        return self.map(
            s,
            a,
            self.records["evidence"][eids[-1]],
            "cross_source",
            [b.id],
            name=f"{a.name} ↔ {b.name}",
            target_term_id=b.id,
            evidence_ids=list(dict.fromkeys(eids)),
            description=reason,
            review_status="pending",
            verification_status="proposed",
            confidence="lexical match",
        )

    def metric(self, sid, table, t, e, proof, text):
        schema = self.inputs[sid]["schema_info"][table]
        m = re.search(r"\b(sum|average|count|min|max) of ([\w]+)", text, re.I)
        if not m:
            return
        fn, field = m[1].lower(), m[2]
        if field not in fields(schema):
            return
        spec = self.map(
            self.inputs[sid],
            t,
            proof,
            "derived_metric",
            [table, fn, field],
            table_name=table,
            column_names=[field],
            aggregation={"function": "avg" if fn == "average" else fn, "field": field},
            evidence_ids=[proof.id, e.id],
            review_status="pending",
            verification_status="proposed",
            description="Candidate aggregate from source passage",
        )
        for rule in self.records["constraints"].values():
            if t.id not in rule.applicable_term_ids:
                continue
            hit = re.search(
                r"\bwhere\s+(\w+)\s*(>=|<=|!=|=|>|<)\s*([-\w.]+)",
                rule.description,
                re.I,
            )
            if hit and hit[1] in fields(schema):
                value = hit[3].rstrip(".")
                if re.fullmatch(r"-?\d+(?:\.\d+)?", value):
                    value = float(value) if "." in value else int(value)
                cond = {
                    "field": hit[1],
                    "operator": {
                        "=": "eq",
                        "!=": "ne",
                        ">": "gt",
                        "<": "lt",
                        ">=": "ge",
                        "<=": "le",
                    }[hit[2]],
                    "value": value,
                }
                from backend.ontology.content.models import Filter, Rule

                item = Filter(**cond)
                if item not in spec.filter_conditions:
                    spec.filter_conditions.append(item)
                rule.structured_rule = Rule(operation="filter", conditions=[item])
                if spec.id not in rule.applicable_mapping_ids:
                    rule.applicable_mapping_ids.append(spec.id)
                spec.evidence_ids = list(
                    dict.fromkeys(spec.evidence_ids + rule.evidence_ids)
                )

    def build(self):
        self.progress(STAGES[0], f"{len(self.inputs)} captured sources")
        self.progress(STAGES[1], "Reading schema and source passages")
        for s in self.inputs.values():
            if s["source_type"] == "database":
                self.db_terms(s)
        self.read_documents()
        for index, fn in [
            (2, self.make_mappings),
            (3, self.relationships),
            (4, self.constraints),
        ]:
            self.progress(STAGES[index], "")
            fn()
        self.progress(
            STAGES[5], f"{len(self.records['evidence'])} source anchors collected"
        )
        self.progress(STAGES[6], "Comparing identifiers, aliases and source mentions")
        self.fuse()
        for term in self.records["terms"].values():
            labels = tokens(" ".join([term.name, *term.aliases]))
            term.metadata["workload_matches"] = [
                i
                for i, q in enumerate(self.questions["questions"])
                if labels & tokens(q)
            ]
        graph = {
            k: [v.model_dump(mode="json") for v in rows.values()]
            for k, rows in self.records.items()
        }
        self.progress(STAGES[7], "Checking typed references and captured evidence")
        report = validate_semantics(graph, self.inputs, self.wid)
        if not report["valid"]:
            raise InputError(report["errors"][0]["message"])
        if not graph["terms"]:
            raise InputError("No supported concepts in the selected sources")
        return graph
