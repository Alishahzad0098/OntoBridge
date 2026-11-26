import io
import json
import zipfile
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import OWL, PROV, RDF, RDFS, SKOS
from backend.ontology.schema.registry import REFERENCES, export_schema
from backend.ontology.tools.retrieval import SemanticTools
from backend.ontology.verification.evidence import canonical, hash_value

OB = Namespace("urn:ontobridge:vocab:")
CLASSES = {
    "terms": "Term",
    "mappings": "Mapping",
    "relations": "Relation",
    "constraints": "Constraint",
    "evidence": "Evidence",
}


def projection(v):
    graph = Graph()
    graph.bind("ob", OB)
    graph.bind("prov", PROV)
    graph.bind("skos", SKOS)
    ns = Namespace(f"urn:ontobridge:{v.workspace_id}:{v.ontology_id}:")
    version = ns[v.id]
    graph.add((version, RDF.type, OWL.Ontology))
    graph.add(
        (
            version,
            OWL.versionInfo,
            Literal("ontology_v" + str(v.number) if v.number is not None else v.status),
        )
    )
    for family, rows in v.graph.items():
        cls = OB[CLASSES[family]]
        graph.add((cls, RDF.type, OWL.Class))
        for row in rows:
            subj = ns[row["id"]]
            graph.add((subj, RDF.type, cls))
            graph.add((subj, RDFS.label, Literal(row["name"])))
            graph.add((subj, OB.inVersion, version))
            graph.add(
                (subj, OB.verificationStatus, Literal(row["verification_status"]))
            )
            graph.add((subj, OB.reviewStatus, Literal(row["review_status"])))
            graph.add((subj, OB.record, Literal(canonical(row), datatype=RDF.JSON)))
            for field in REFERENCES[family]:
                refs = row.get(field)
                for target in (
                    refs if isinstance(refs, list) else [refs] if refs else []
                ):
                    graph.add(
                        (
                            subj,
                            PROV.wasDerivedFrom
                            if field == "evidence_ids"
                            else OB[field],
                            ns[target],
                        )
                    )
            if family == "relations":
                graph.add((subj, OB.relationType, Literal(row["relation_type"])))
            if family == "constraints":
                graph.add(
                    (
                        subj,
                        OB.structuredRule,
                        Literal(canonical(row["structured_rule"]), datatype=RDF.JSON),
                    )
                )
            if family == "mappings":
                graph.add((subj, OB.mappingType, Literal(row["mapping_type"])))
            if family == "terms":
                graph.add((subj, RDF.type, SKOS.Concept))
                graph.add((subj, SKOS.definition, Literal(row["definition"])))
                for alias in row["aliases"]:
                    graph.add((subj, SKOS.altLabel, Literal(alias)))
            if "source_id" in row:
                graph.add(
                    (
                        subj,
                        PROV.hadPrimarySource,
                        URIRef("urn:ontobridge:source:" + row["source_id"]),
                    )
                )
    return graph


def shacl(v):
    from pyshacl import validate

    shapes = Graph().parse(
        data="""@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix ob: <urn:ontobridge:vocab:> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
ob:TermShape a sh:NodeShape ; sh:targetClass ob:Term ;
sh:property [sh:path skos:definition ; sh:minCount 1] ;
sh:property [sh:path prov:wasDerivedFrom ; sh:minCount 1 ; sh:class ob:Evidence] .
ob:MappingShape a sh:NodeShape ; sh:targetClass ob:Mapping ;
sh:property [sh:path ob:term_id ; sh:minCount 1 ; sh:class ob:Term] .""",
        format="turtle",
    )
    conforms, _, report = validate(projection(v), shacl_graph=shapes)
    return {"conforms": bool(conforms), "report": str(report)}


def export(p, v, fmt):
    manifest = SemanticTools(v, p.active).get_semantic_manifest()
    schema = v.schema_snapshot or export_schema()
    manifest["record_hashes"] = {
        family: hash_value(rows) for family, rows in v.graph.items()
    }
    if fmt == "json":
        return (
            canonical(
                {"manifest": manifest, "records": v.graph, "schema": schema}
            ).encode(),
            "application/json",
            "json",
        )
    if fmt == "zip":
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
            root = f"workspaces/{p.workspace_id}/ontologies/{p.id}/"

            def write(path, data):
                z.writestr(root + path, json.dumps(data, ensure_ascii=False, indent=2))

            write(
                "project.json",
                {"id": p.id, "name": p.name, "description": p.description},
            )
            write("active.json", {"active_version_id": p.active})
            folder = "versions/" + manifest["version"] + "/"
            for family, rows in v.graph.items():
                write(folder + family + ".json", rows)
            write(folder + "schema.json", schema)
            write(
                folder + "manifest.json",
                {**manifest, "parent_id": v.parent_id, "configuration": v.config},
            )
        return buffer.getvalue(), "application/zip", "zip"
    formats = {
        "ttl": ("turtle", "text/turtle"),
        "rdf": ("xml", "application/rdf+xml"),
        "owl": ("xml", "application/rdf+xml"),
        "jsonld": ("json-ld", "application/ld+json"),
    }
    serializer, mime = formats[fmt]
    return projection(v).serialize(format=serializer, encoding="utf-8"), mime, fmt
