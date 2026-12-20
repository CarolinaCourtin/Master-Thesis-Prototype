import requests

metadata = """{
  "title": "Loi fédérale du 25 septembre 2020 sur la protection des données (LPD)",
  "entry_into_force": "2023-09-01",
  "publication": "2022-09-06",
  "languages": "DEU, ENG, FRA, ITA",
  "formats": "DOCX, HTML, PDF-A, XML"
}"""

prompt = (
    "Voici les métadonnées d'un acte juridique, au format JSON.\n"
    "Rédige un paragraphe de présentation en français, de 3 à 4 phrases.\n"
    "N'utilise QUE les informations du JSON.\n\n" + metadata
)

response = requests.post(
    "http://localhost:11434/api/generate",
    json={"model": "ministral-3:3b", "prompt": prompt, "stream": False,
          "options": {"temperature": 0.2}},
)
print(response.json()["response"])