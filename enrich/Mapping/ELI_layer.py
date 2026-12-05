from pathlib import Path
import csv 
from rdflib import Graph, URIRef, Namespace


CURRENT_FOLDER = Path(__file__).resolve().parents[0]

ALIGNMENTS_FOLDER = CURRENT_FOLDER / "data" / "alignments"
MAPPING_FILE = ALIGNMENTS_FOLDER / "eli_layer.ttl"

JOLUX_ALIGNMENTS = ALIGNMENTS_FOLDER / "jolux_eli_mappings.csv"
CDM_ALIGNMENTS = ALIGNMENTS_FOLDER / "cdm_eli_mappings.csv"


# We also add all the alignments stated in the goldpairs (because some of them were defined only as comments in the JOLUX ontology definition, not formally !)
JOLUX_BENCHMARK_ALIGNMENTS = CURRENT_FOLDER / "data" / "resources" / "jolux_alignements_eli_annotated.csv"

SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
JOLUX = Namespace("http://data.legilux.public.lu/resource/ontology/jolux#")
CDM = Namespace("http://publications.europa.eu/ontology/cdm#")
ELI = Namespace("http://data.europa.eu/eli/ontology#")

g = Graph()
g.bind("skos", SKOS)
g.bind("jolux", JOLUX)
g.bind("cdm", CDM)
g.bind("eli", ELI)

for alignment_file in [JOLUX_ALIGNMENTS, CDM_ALIGNMENTS, JOLUX_BENCHMARK_ALIGNMENTS]:

    with open(alignment_file, encoding="utf-8") as f:
        for row in csv.DictReader(f):

            target = row["source_uri"].strip()
            link = str(row["relation"]).strip()
            eli = row["eli_uri"].strip()

            g.add((URIRef(target), SKOS[link], URIRef(eli)))

g.serialize(MAPPING_FILE, format="turtle")
print(len(g), "mappings written")