"""Conservative offline planner: unresolved qualifiers and competing definitions require clarification."""

import re
from backend.agent.data_access import SourceQuery, validate_spec
from backend.ontology.schema.validation import fields
from backend.connectors.policy import InputError


class Clarify(InputError):
    pass


def normalize(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def parse_question(text):
    text = text.strip().rstrip("?.!").strip()
    intent = "value"
    patterns = [
        ("definition", r"(?:define|describe|explain|what does)\s+(.+?)(?: mean)?$"),
        ("definition", r"how is (.+?) (?:defined|calculated|measured)$"),
        ("count", r"(?:how many|count(?: of)?)\s+(.+?)(?: are there)?$"),
        ("rows", r"(?:list|show|display)\s+(.+)$"),
        ("value", r"(?:what is|what's|calculate|compute|give me)\s+(.+)$"),
    ]
    for kind, regex in patterns:
        hit = re.fullmatch(regex, text, re.I)
        if hit:
            intent = kind
            text = hit[1]
            break
    parts = re.split(r"\s+where\s+", text, maxsplit=1, flags=re.I)
    subject = parts[0]
    extra = None
    month = None
    if len(parts) > 1:
        m = re.fullmatch(r"([\w.]+)\s*(>=|<=|!=|=|>|<)\s*(.{1,120})", parts[1])
        if not m:
            raise Clarify("Use one explicit field comparison after ‘where’.")
        value = m[3].strip().strip("'\x22")
        if re.fullmatch(r"-?\d+(?:\.\d+)?", value):
            value = float(value) if "." in value else int(value)
        extra = {
            "field": m[1],
            "operator": {
                ">=": "ge",
                "<=": "le",
                "!=": "ne",
                "=": "eq",
                ">": "gt",
                "<": "lt",
            }[m[2]],
            "value": value,
        }
    date = re.search(r"\s+(?:in|for|during)\s+(\d{4})-(0[1-9]|1[0-2])$", subject, re.I)
    if date:
        month = (int(date[1]), int(date[2]))
        subject = subject[: date.start()]
    return intent, re.sub(r"^the\s+", "", subject, flags=re.I), extra, month


def choose_term(t, subject, browse, choice):
    candidates = []
    for row in browse["items"]:
        term = t.by[row["id"]][1]
        labels = [normalize(x) for x in [term["name"], *term.get("aliases", [])]]
        if normalize(subject) in labels:
            candidates.append(term)
    if choice:
        candidates = [c for c in candidates if c["id"] == choice]
    if len(candidates) != 1:
        names = ", ".join(f"{c['name']} ({c['id']})" for c in candidates[:4])
        raise Clarify(
            "Choose a specific semantic identifier for the matching definitions: "
            + names
            if candidates
            else "No exact concept or alias matches the complete question. Choose a term from Semantic search, or specify an explicit supported filter."
        )
    if candidates[0]["metadata"].get("conflict") and not choice:
        raise Clarify("Competing definitions exist. Select the intended term ID.")
    return candidates[0]


def make_plan(t, term, context, intent, extra, month, allow_proposed, mapping_id):
    tid = term["id"]
    maps = [
        m
        for m in context["mappings"]
        if m["term_id"] == tid and m["review_status"] != "rejected"
    ]
    rules = [r for r in context["constraints"] if tid in r["applicable_term_ids"]]
    document = [m for m in maps if m["mapping_type"] == "document"]
    physical = [
        m
        for m in maps
        if m["mapping_type"]
        in {"derived_metric", "column", "table", "collection", "field"}
    ]
    if mapping_id:
        physical = [m for m in physical if m["id"] == mapping_id]
    if mapping_id and not physical:
        raise Clarify("The selected mapping does not retrieve this concept.")
    agg = [m for m in physical if m["mapping_type"] == "derived_metric"]
    if intent == "definition" or (
        not physical
        and document
        and intent == "value"
        and term["semantic_type"] != "metric"
    ):
        if extra or month:
            raise Clarify("A definition cannot be filtered by source rows.")
        return {
            "kind": "passage",
            "mapping_ids": [m["id"] for m in document],
            "constraints": rules,
            "query": None,
        }
    selected = agg or physical
    if not mapping_id and len(selected) > 1 and intent in {"count", "rows", "value"}:
        plain = [m for m in selected if not m["join_specification"]]
        if len(plain) == 1 and not agg:
            selected = plain
    if len(selected) != 1:
        raise Clarify(
            "Choose a single physical mapping in Semantic search before querying."
        )
    m = selected[0]
    for rule in t.graph["constraints"]:
        if (
            rule["review_status"] == "rejected"
            and m["id"] in rule["applicable_mapping_ids"]
        ):
            if any(
                f in m["filter_conditions"]
                for f in rule["structured_rule"]["conditions"]
            ):
                raise Clarify(
                    "The mapping still contains a rejected policy condition. Review its definition before querying."
                )
    selected_rules = {r["id"]: r for r in rules}
    for r in context["constraints"]:
        if m["id"] in r["applicable_mapping_ids"]:
            selected_rules[r["id"]] = r
    rules = list(selected_rules.values())
    if not allow_proposed and any(
        r["verification_status"] in {"proposed", "inferred"}
        and r["review_status"] != "approved"
        for r in [m, *[c for c in rules if c["constraint_type"] == "business_rule"]]
    ):
        raise Clarify(
            "This calculation uses a proposed mapping or rule. Review it in Studio or explicitly allow proposed knowledge."
        )
    s = t.v.inputs[m["source_id"]]
    table = m["table_name"] or m["collection_name"]
    catalog = s["schema_info"]
    filters = list(m["filter_conditions"])
    aggregate = m["aggregation"]
    if (
        intent == "count"
        and aggregate
        and aggregate["function"] not in {"count", "count_distinct"}
    ):
        raise Clarify("A count conflicts with this concept’s mapped aggregation.")
    if intent == "count" and not aggregate:
        aggregate = {"function": "count", "field": None}
    applied = []
    for r in rules:
        rule = r["structured_rule"]
        op = rule["operation"]
        if op == "filter":
            for clause in rule["conditions"]:
                if clause not in filters:
                    filters.append(clause)
            applied.append(r["id"])
        elif op == "aggregate":
            if aggregate and rule["aggregate"] != aggregate:
                raise Clarify("Conflicting aggregation rules require review.")
            aggregate = rule["aggregate"]
            applied.append(r["id"])
        elif r["constraint_type"] == "business_rule" and op not in {"unit"}:
            raise Clarify(
                "An applicable policy requires interpretation before a source query can run."
            )
    if extra:
        filters.append(extra)
    if month:
        names = [
            c["name"]
            for c in catalog[table].get("columns", [])
            if isinstance(c, dict) and re.search("DATE|TIME", c["type"], re.I)
        ]
        if len(names) != 1:
            raise Clarify("The period needs a single unambiguous date field.")
        y, n = month
        filters.extend(
            [
                {"field": names[0], "operator": "ge", "value": f"{y:04}-{n:02}-01"},
                {
                    "field": names[0],
                    "operator": "lt",
                    "value": f"{y + (n == 12):04}-{1 if n == 12 else n + 1:02}-01",
                },
            ]
        )
    cols = m["column_names"] or m["field_paths"] or sorted(fields(catalog[table]))[:12]
    if m["join_specification"] and not aggregate:
        for j in m["join_specification"]:
            cols = cols + [
                j["right_table"] + "." + name
                for name in sorted(fields(catalog[j["right_table"]]))[:3]
            ]
    q = SourceQuery(
        source_id=m["source_id"],
        table=table,
        columns=cols[:15],
        filters=filters,
        aggregate=aggregate,
        joins=m["join_specification"],
    )
    validate_spec(q, catalog)
    return {
        "kind": "aggregate" if aggregate else "rows",
        "mapping_ids": [m["id"]],
        "constraints": rules,
        "applied": applied,
        "query": q,
    }
