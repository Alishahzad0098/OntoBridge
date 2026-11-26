"""Conservative phrase patterns. Domain terminology comes from the selected sources."""

import re
from dataclasses import dataclass
from backend.ontology.builder.explore import words


def canonical_name(name):
    return " ".join(re.findall(r"[^\W_]+", name.casefold()))


def pretty(name):
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).replace("_", " ").strip()


@dataclass
class Claim:
    kind: str
    name: str
    description: str
    quote: str
    target: str = ""
    semantic_type: str = "concept"
    author: str = "offline builder"


def discover(text):
    claims = []
    for line in re.split(r"(?<=[.!?])\s+|[\r\n]+", text):
        quote = line.strip()
        sentence = quote.strip(" .;#")
        if not sentence or len(sentence) > 750:
            continue
        alias = re.fullmatch(
            r"(.{1,90}?) (?:is also known as|is synonymous with|is abbreviated as) (.{1,80})",
            sentence,
            re.I,
        )
        definition = re.fullmatch(
            r"(.{1,85}?) (?:means|refers to|is defined as|denotes|is calculated as) (.+)",
            sentence,
            re.I,
        )
        rule = re.fullmatch(
            r"(.{1,85}?) (?:must|shall|may only|must only|should only|is required to) (.+)",
            sentence,
            re.I,
        )
        relation = re.fullmatch(
            r"(.{1,85}?) (belongs to|depends on|is part of|is a type of|is derived from) (.{1,100})",
            sentence,
            re.I,
        )
        heading = re.fullmatch(
            r"(?:definition|policy|process|metric|event)\s*:\s*(.{1,80})",
            sentence,
            re.I,
        )
        if alias:
            claims.append(Claim("alias", alias[1], sentence, quote, alias[2]))
        elif definition:
            metric = bool(
                re.search(
                    r"\b(sum|count|average|total|ratio|number of)\b",
                    definition[2],
                    re.I,
                )
            )
            claims.append(
                Claim(
                    "concept",
                    definition[1],
                    definition[2],
                    quote,
                    semantic_type="metric" if metric else "concept",
                )
            )
        elif re.fullmatch(r"(.{1,85}?) is measured in (.{1,30})", sentence, re.I):
            claims.append(
                Claim(
                    "rule",
                    re.split(" is measured in ", sentence, flags=re.I)[0],
                    sentence,
                    quote,
                )
            )
        elif rule:
            claims.append(Claim("rule", rule[1], sentence, quote))
        elif relation:
            claims.append(
                Claim("relation", relation[1], relation[2], quote, relation[3])
            )
        elif heading:
            claims.append(
                Claim(
                    "concept",
                    heading[1],
                    sentence,
                    quote,
                    semantic_type=sentence.split(":")[0].lower(),
                )
            )
    return claims


def tokens(name):
    return {
        w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words(pretty(name))
    }


def rule_specification(text):
    """Compile only unambiguous declarative phrases. Preserve the rest as interpretation."""
    allowed = re.search(r"must be (?:one of|either) (.+)$", text, re.I)
    if allowed:
        values = [
            v.strip(" ' \".") for v in re.split(r",|\s+or\s+", allowed[1], flags=re.I)
        ]
        return {
            "operation": "allowed_values",
            "allowed_values": [v for v in values if v],
        }
    unit = re.search(r"(?:is|must be) measured in ([\w%/ -]{1,30})$", text, re.I)
    if unit:
        return {"operation": "unit", "unit": unit[1]}
    cardinal = re.search(r"must have (at most|at least|exactly) (\d+)\b", text, re.I)
    if cardinal:
        n = int(cardinal[2])
        return {
            "operation": "cardinality",
            "min_count": n if cardinal[1].lower() != "at most" else None,
            "max_count": n if cardinal[1].lower() != "at least" else None,
        }
    temporal = re.search(
        r"must .*?\b(within \d+ (?:hours?|days?|weeks?|months?|years?))\b", text, re.I
    )
    if temporal:
        return {"operation": "temporal", "temporal_scope": temporal[1]}
    return {"operation": "interpret"}
