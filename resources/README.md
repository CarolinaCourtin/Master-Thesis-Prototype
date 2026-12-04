# resources

Ontologies and vocabularies documentation used to describe and load the legal data. These files were downloaded as is from their official sources.

## Structure

```
thesis/
└── resources/
    ├── jolux-ontology-owl/   JOLux ontology (Fedlex)
    ├── cdm-4.17.0/           CDM ontology (EUR-Lex / Cellar)
    ├── ELI-release/          ELI ontology (articles of the EU acts)
    └── Eurovoc/              EuroVoc thesaurus (subject descriptors)
```

## jolux-ontology-owl : JOLux

Ontology used by Fedlex to describe Swiss law (acts, consolidations, expressions, manifestations, subdivisions).

| File | Content |
|---|---|
| `jolux.ttl` | JOLux ontology |
| `eli-v1.1.owl` | ELI 1.1, imported by JOLux |
| `event.owl`, `prov.ttl`, `skos.owl`, `skos-xl.ttl` | Other ontologies imported by JOLux |
| `catalog-v001.xml` | Protégé catalogue linking the imports to the local files |

## cdm-4.17.0 : CDM

Common Data Model of the EU Publications Office (version 4.17.0), used by Cellar to describe EU law (works, expressions, manifestations, items).

| File | Content |
|---|---|
| `cdm.rdf` | Main CDM ontology |
| `cdm_*.rdf`, `cdmplus.rdf` | CDM modules (annotations, datatypes, indexation, cataloguing...) |
| `dcat.rdf`, `euvoc.rdf`, `org.rdf`, `owl.rdf`, `rdfs.rdf`, `skos.rdf`, `skos-xl.rdf`, `vcard.rdf`, `wgs84_pos.rdf` | Ontologies imported by CDM |
| `import.rdf`, `ont-policy.rdf` | Import configuration |

## ELI-release : ELI

European Legislation Identifier ontology (version 1.5). CDM does not model articles, so ELI is used to add them to the EUR-Lex data (`eli:LegalResourceSubdivision`, `eli:is_part_of`, `eli:type_subdivision`).

| File | Content |
|---|---|
| `eli.owl` | ELI 1.5 ontology |
| `eli-sdo.ttl` | Mapping of ELI to schema.org |
| `ELI-validation-rules/` | SHACL shapes (core, ranges, recommended), also as `.zip` |
| `eli.xlsx`, `ELI-sdo.xlsx` | Ontology and schema.org mapping as tables |
| `ELI-release-note.pdf` / `.docx`, `eli-diagrams.pptx` | Documentation |
| `catalog-v001.xml` | Protégé catalogue |

## Eurovoc : EuroVoc

Multilingual thesaurus of the EU, used by EUR-Lex (and some Fedlex resources) to index acts by subject.

| File | Content |
|---|---|
| `eurovoc_in_skos_core_concepts.rdf` | EuroVoc concepts in SKOS core |
| `eurovoc-skos-ap-eu.rdf` | EuroVoc in the SKOS application profile, EU version |
| `eurovoc-skos-ap-act.rdf` | EuroVoc in the SKOS application profile, ACT version |
| `ATTO_SKOS_FD_300.rdf` | EuroVoc as authority table `fd_300` (SKOS) |
| `eurovoc_metadata.ttl` | Simplified dataset description (DCAT / VoID / LIME) |
| `eurovoc_export_en.xlsx` | English export of the thesaurus |
| `EuroVoc-Handbook.pdf` | Documentation |

## Sources

- JOLux: http://data.legilux.public.lu/resource/ontology/jolux#
- CDM: http://publications.europa.eu/ontology/cdm#
- ELI: http://data.europa.eu/eli/ontology#
- EuroVoc and EU Vocabularies: https://op.europa.eu/en/web/eu-vocabularies