"""Génère docs/club75.xml : les événements du Club de Paris (75) Les entreprises s'engagent."""
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

URL = "https://lesentreprises-sengagent.gouv.fr/clubs/75"
SORTIE = Path("docs/club75.xml")
PARIS = ZoneInfo("Europe/Paris")
MOIS = ("janvier février mars avril mai juin juillet août septembre "
        "octobre novembre décembre").split()


def propre(t):
    return " ".join((t or "").split())


def liens_evenements(html):
    soupe = BeautifulSoup(html, "html.parser")
    liens = [urljoin(URL, a["href"]) for a in soupe.select('a[href^="/evenements/"]')]
    return list(dict.fromkeys(liens))


def donnees(soupe):
    for script in soupe.find_all("script", type="application/ld+json"):
        d = json.loads(script.string)
        if d.get("@type") == "Event":
            return d
    raise ValueError("fiche sans données d'événement")


def date_heure(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(PARIS)


def en_francais(d):
    jour = "1er" if d.day == 1 else str(d.day)
    return f"{jour} {MOIS[d.month - 1]} {d.year}"


def fiche(html, lien):
    soupe = BeautifulSoup(html, "html.parser")
    d = donnees(soupe)
    debut = date_heure(d["startDate"])
    fin = date_heure(d.get("endDate") or d["startDate"])
    date = en_francais(debut)
    if fin.date() != debut.date():
        date = f"du {date} au {en_francais(fin)}"

    # Les thématiques sont les étiquettes colorées du bloc qui porte le titre.
    etiquettes = soupe.h1.parent.select('li span[style*="--thematique"]')
    themes = ", ".join(propre(e.get_text()) for e in etiquettes)

    lieu = d.get("location") or {}
    adresse = lieu.get("address") or {}
    lieu = ", ".join(propre(x) for x in (adresse.get("streetAddress"),
                                         adresse.get("addressLocality")) if x) or propre(lieu.get("name"))

    nom = propre(d["name"])
    titre = " – ".join(x for x in (nom, date, themes, lieu) if x)
    if fin < datetime.now(PARIS):
        titre += " [passé]"
    heures = f"de {debut:%H:%M} à {fin:%H:%M}"
    resume = " | ".join(x for x in (date, heures, themes, lieu, propre(d.get("description"))) if x)
    return {"titre": titre, "resume": resume, "lien": lien, "debut": debut}


def ecrire(evenements):
    rss = ET.Element("rss", version="2.0")
    canal = ET.SubElement(rss, "channel")
    ET.SubElement(canal, "title").text = "Événements du Club de Paris (75)"
    ET.SubElement(canal, "link").text = URL
    ET.SubElement(canal, "description").text = "Flux non officiel établi à partir de la page du club"
    for e in sorted(evenements, key=lambda e: e["debut"], reverse=True):
        item = ET.SubElement(canal, "item")
        ET.SubElement(item, "title").text = e["titre"]
        ET.SubElement(item, "link").text = e["lien"]
        ET.SubElement(item, "guid").text = e["lien"]
        ET.SubElement(item, "description").text = e["resume"]
    SORTIE.parent.mkdir(exist_ok=True)
    ET.indent(rss)
    ET.ElementTree(rss).write(SORTIE, encoding="utf-8", xml_declaration=True)


def main():
    session = requests.Session()
    session.headers["User-Agent"] = "flux-rss-club75 (usage personnel)"

    def lire(url):
        reponse = session.get(url, timeout=30)
        reponse.raise_for_status()
        reponse.encoding = "utf-8"
        time.sleep(1)
        return reponse.text

    liens = liens_evenements(lire(URL))
    if not liens:
        sys.exit("Aucun événement trouvé : le flux existant est conservé.")
    evenements = [fiche(lire(lien), lien) for lien in liens]
    ecrire(evenements)
    print(f"{len(evenements)} événements écrits dans {SORTIE}")


if __name__ == "__main__":
    main()
