# legal-data

Scripts and data used to retrieve the Swiss (Fedlex) and EU (EUR-Lex) laws of the study as RDF statements.

## Structure

```
master-thesis-prototype/
└── legal-data/
    ├── Fedlex/
    │   ├── fedlex_base_data_extraction.py
    │   ├── fedlex_articles_enrich.py
    │   ├── json/              fedlex_laws.json, fedlex_consolidations.json,
    │   │                      fedlex_articles_abroges.json, fedlex_articles_text.json
    │   ├── ttl/               fedlex_base_data.ttl, fedlex_data_enriched_articles.ttl, fedlex_data_enriched_eurovoc.ttl
    │   └── XML_Fedlex_laws/   French XML of the version of each law in force today + download_log.json
    └── EUR-Lex/
        ├── eurlex_base_data_extraction.py
        ├── add_eurlex_articles.py
        ├── json/              eurlex_laws.json, eurlex_base_data_log.json
        ├── ttl/               eurlex_base_data.ttl, eurlex_data_enriched_articles.ttl
        └── XML_Eurlex_laws/   French Formex/HTML of each act + articles_log.json
```

Each script reads and writes only inside its own folder, so it can be run from anywhere.

## Requirements

Python 3.8+ with `requests`, `rdflib`, `SPARQLWrapper`.

## Fedlex (Swiss law)

Input `Fedlex/json/fedlex_laws.json` : hand-picked laws, each with its OC (original act) and CC (consolidated law) URI.

1. `python Fedlex/fedlex_base_data_extraction.py`
   - downloads the Turtle description of each law (CC + OC)
   - finds its consolidations on the Fedlex SPARQL endpoint and saves it to `json/fedlex_consolidations.json`
   - downloads them too and save them into the graph `ttl/fedlex_base_data.ttl`
2. `python Fedlex/fedlex_articles_enrich.py`
   - downloads the French XML (Akoma Ntoso) of the version of each law in force today into `XML_Fedlex_laws/` :
     - the latest Consolidation of the CC (`Consolidation jolux:isMemberOf <CC URI>`, with the latest `jolux:dateApplicability` that is not in the future)
     - if a CC version is not available, the code uses the OC or the FGA version of the law (LeID)
     - a law is downloaded again only when a newer version is available (see `download_log.json`)
   - adds the articles missing from Fedlex (top-level articles only, no annexes), with URIs `<CC URI>/art_<n>` (`<FGA URI>/art_<n>` for LeID)
     - article ids follow Fedlex : `art_12a`, `art_12abis`
     - grouped repealed articles ("Art. 7 à 10") are split into individual articles (`art_7`, `art_8`,..., `art_10`)
     - repealed articles are kept, as in the already available articles found in the original Fedlex knowledge base
   - saves base data + added articles in the sperate knowledge file `ttl/fedlex_data_enriched_articles.ttl`
   - saves the French text of every article (number, heading, text, footnotes, repealed or not) in the filde `json/fedlex_articles_text.json`

`json/fedlex_articles_abroges.json` is a hand-made list of the repealed articles of each law, checked against the official CC page. It is only used to mark the articles as repealed in the text file.

| Key | Law | SR |
|---|---|---|
| `nlpd` | Loi fédérale sur la protection des données | 235.1 |
| `opdo` | Ordonnance sur la protection des données | 235.11 |
| `ocpd` | Ordonnance sur les certifications en matière de protection des données | 235.13 |
| `lsi` | Loi sur la sécurité de l'information | 128 |
| `ocys` | Ordonnance sur la cybersécurité | 128.51 |
| `conv_budapest` | Convention sur la cybercriminalité | 0.311.43 |
| `scse` | Loi sur la signature électronique | 943.03 |
| `lmeta` | Loi sur l'utilisation des moyens électroniques (autorités) | 172.019 |
| `ltc` | Loi sur les télécommunications | 784.10 |
| `lscpt` | Loi sur la surveillance de la correspondance | 780.1 |
| `lcd` | Loi contre la concurrence déloyale | 241 |
| `lda` | Loi sur le droit d'auteur | 231.1 |
| `LeID` | Loi sur l'e-ID (FGA identifier only, no CC or OC) | - |
| `osi` | Ordonnance sur la sécurité de l'information | 128.1 |

## EUR-Lex (EU law)

Input `EUR-Lex/json/eurlex_laws.json` : hand-picked acts (matched to the Swiss laws by subject), with CELEX, ELI and Cellar URIs.

1. `python EUR-Lex/eurlex_base_data_extraction.py` : queries the Cellar SPARQL endpoint (paged, 5,000 rows per page) and saves the statements in the graph `ttl/eurlex_base_data.ttl`
   - `get_eurlex_base_resources()`: all incoming and outgoing triples of each act (counts in `json/eurlex_base_data_log.json`)
   - `add_eurlex_expressions_manifestations_items()`: expressions, manifestations and items (all languages by default)
   - `add_eurlex_consolidations()`: consolidated versions and their expressions, manifestations and items
2. `python EUR-Lex/add_eurlex_articles.py`
   - downloads the French text of each act (Formex 4, else XHTML/HTML) and saves them in the folder `XML_Eurlex_laws/`
   - extracts the articles and adds them with the ELI ontology, with URIs `<act URI>/art_<n>`
   - saves base data + articles and saves them in the graph `ttl/eurlex_data_enriched_articles.ttl`

| Key | Act | CELEX |
|---|---|---|
| `rgpd` | Règlement (UE) 2016/679 (RGPD) | 32016R0679 |
| `directive_police_justice` | Directive (UE) 2016/680 | 32016L0680 |
| `reglement_protection_donnees_institutions_ue` | Règlement (UE) 2018/1725 | 32018R1725 |
| `reglement_cybersecurite_institutions_ue` | Règlement (UE, Euratom) 2023/2841 | 32023R2841 |
| `nis2` | Directive (UE) 2022/2555 (NIS2) | 32022L2555 |
| `nis2_execution` | Règlement d'exécution (UE) 2024/2690 | 32024R2690 |
| `cybersecurity_act` | Règlement (UE) 2019/881 | 32019R0881 |
| `directive_attaques_systemes_information` | Directive 2013/40/UE | 32013L0040 |
| `eidas` | Règlement (UE) n° 910/2014 (eIDAS) | 32014R0910 |
| `eidas2` | Règlement (UE) 2024/1183 | 32024R1183 |
| `europe_interoperable` | Règlement (UE) 2024/903 | 32024R0903 |
| `donnees_ouvertes` | Directive (UE) 2019/1024 | 32019L1024 |
| `code_communications_electroniques` | Directive (UE) 2018/1972 | 32018L1972 |
| `internet_ouvert` | Règlement (UE) 2015/2120 | 32015R2120 |
| `vie_privee_communications_electroniques` | Directive 2002/58/CE | 32002L0058 |
| `preuves_electroniques` | Règlement (UE) 2023/1543 | 32023R1543 |
| `pratiques_commerciales_deloyales` | Directive 2005/29/CE | 32005L0029 |
| `commerce_electronique` | Directive 2000/31/CE | 32000L0031 |
| `droit_auteur_marche_unique_numerique` | Directive (UE) 2019/790 | 32019L0790 |
| `societe_information_droit_auteur` | Directive 2001/29/CE | 32001L0029 |
| `programmes_ordinateur` | Directive 2009/24/CE | 32009L0024 |
| `bases_de_donnees` | Directive 96/9/CE | 31996L0009 |

## Notes

- The enriched files are kept separate from the base files, so original and added data never mix (they can go into separate named graphs in GraphDB).
- Cellar may answer scripts with HTTP 403, so `add_eurlex_articles.py` sends browser-like headers.

## Sources

- Fedlex: https://www.fedlex.admin.ch — SPARQL: https://fedlex.data.admin.ch/sparqlendpoint
- JOLux ontology: http://data.legilux.public.lu/resource/ontology/jolux#
- Akoma Ntoso: http://docs.oasis-open.org/legaldocml/ns/akn/3.0
- EUR-Lex: https://eur-lex.europa.eu — SPARQL: https://publications.europa.eu/webapi/rdf/sparql
- CDM ontology: http://publications.europa.eu/ontology/cdm#
- ELI ontology: http://data.europa.eu/eli/ontology#
- EU Vocabularies: https://op.europa.eu/en/web/eu-vocabularies
- Formex: https://op.europa.eu/en/web/eu-vocabularies/formex