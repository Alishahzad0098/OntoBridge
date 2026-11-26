"""A small SELECT grammar compiled to RDFLib over the in-memory authorized version."""

import re
from rdflib.namespace import RDF, RDFS, PROV, SKOS
from backend.connectors.policy import InputError
from backend.ontology.interoperability.exporter import projection, OB

TERM = r"\?[A-Za-z][A-Za-z0-9_]{0,31}"
IRI = r"(?:ob|rdf|rdfs|skos|prov):[A-Za-z][A-Za-z0-9_]*"


def query(v, text):
    match = re.fullmatch(
        r"\s*SELECT\s+("
        + TERM
        + r"(?:\s+"
        + TERM
        + r"){0,3})\s+WHERE\s*\{([^{}]{1,1200})\}\s*LIMIT\s+(\d{1,3})\s*",
        text,
        re.I,
    )
    if not match or not 1 <= int(match[3]) <= 100:
        raise InputError(
            "Use a basic SELECT with connected triple patterns and LIMIT 1–100."
        )
    triples = [s.strip() for s in match[2].strip().rstrip(".").split(".")]
    if not 1 <= len(triples) <= 3:
        raise InputError("Choose one to three connected triple patterns.")
    seen = set()
    for triple in triples:
        m = re.fullmatch(
            "(" + TERM + ")" + r"\s+(a|" + IRI + r")\s+(" + TERM + "|" + IRI + ")",
            triple,
        )
        if not m:
            raise InputError("Only local named predicates and variables are supported.")
        variables = {x for x in m.groups() if x.startswith("?")}
        if seen and not variables & seen:
            raise InputError("Triple patterns must share a variable.")
        seen.update(variables)
    if set(match[1].split()) - seen:
        raise InputError("Unbound return variable.")
    result = projection(v).query(
        "SELECT "
        + match[1]
        + " WHERE { "
        + " . ".join(triples)
        + " } LIMIT "
        + str(int(match[3])),
        initNs={"ob": OB, "rdf": RDF, "rdfs": RDFS, "prov": PROV, "skos": SKOS},
    )
    return [{str(k): str(value) for k, value in row.asdict().items()} for row in result]
