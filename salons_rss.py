"""Génère docs/feed.xml à partir de la liste des salons de la CCI Paris Île-de-France."""
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

URL = "https://www.cci-paris-idf.fr/evenements-salons/salons-foires-paris-ile-de-france"
PREFIXE = urlsplit(URL).path + "/"
SORTIE = Path("docs/feed.xml")
MAX_PAGES = 40

MOIS = {m: i for i, m in enumerate(
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(), 1)}
M = "(?:" + "|".join(MOIS) + ")"
DATES = re.compile(
    rf"\b(?:Du\s+(\d{{1,2}})(?:er)?(?:\s+({M}))?(?:\s+(\d{{4}}))?\s+au\s+|Le\s+)"
    rf"(\d{{1,2}})(?:er)?\s+({M})\s+(\d{{4}})", re.IGNORECASE)


def texte(noeud):
    return " ".join(noeud.get_text(" ", strip=True).split())


def debut(m):
    jour1, mois1, an1, jour2, mois2, an2 = m.groups()
    mois_fin = MOIS[mois2.lower()]
    mois = MOIS[mois1.lower()] if mois1 else mois_fin
    annee = int(an1) if an1 else int(an2) - (mois > mois_fin)
    return date(annee, mois, int(jour1 or jour2))


def chemin(a):
    return urlsplit(urljoin(URL, a["href"])).path


def extraire(html):
    """Renvoie {lien: évènement} pour une page de la liste."""
    soupe = BeautifulSoup(html, "html.parser")
    resultats = {}
    for a in soupe.find_all("a", href=True):
        cible = chemin(a)
        if not cible.startswith(PREFIXE):
            continue
        # Remonter jusqu'au bloc qui contient la date, sans englober un autre salon.
        bloc = a
        while bloc is not None:
            autres = {chemin(x) for x in bloc.find_all("a", href=True)
                      if chemin(x).startswith(PREFIXE)}
            if autres - {cible}:
                break
            m = DATES.search(texte(bloc))
            if m:
                titre = bloc.find(["h2", "h3", "h4"])
                titre = texte(titre) if titre else texte(a)
                if not titre:
                    break
                lien = urljoin(URL, a["href"])
                resultats[lien] = {"titre": titre, "dates": m.group(0), "debut": debut(m),
                                   "resume": texte(bloc), "lien": lien}
                break
            bloc = bloc.parent
    return resultats


def collecter():
    session = requests.Session()
    session.headers["User-Agent"] = "flux-rss-salons (usage personnel)"
    tous = {}
    for page in range(MAX_PAGES):
        reponse = session.get(URL, params={"page": page} if page else None, timeout=30)
        reponse.raise_for_status()
        nouveaux = {k: v for k, v in extraire(reponse.text).items() if k not in tous}
        print(f"page {page + 1} : {len(nouveaux)} salon(s)")
        if not nouveaux:
            break
        tous.update(nouveaux)
        time.sleep(2)
    return sorted(tous.values(), key=lambda e: (e["debut"], e["titre"]))


def ecrire(evenements):
    rss = ET.Element("rss", version="2.0")
    canal = ET.SubElement(rss, "channel")
    ET.SubElement(canal, "title").text = "Salons et foires à Paris Île-de-France"
    ET.SubElement(canal, "link").text = URL
    ET.SubElement(canal, "description").text = "Flux non officiel établi à partir du site de la CCI"
    for e in evenements:
        item = ET.SubElement(canal, "item")
        ET.SubElement(item, "title").text = f"{e['titre']} ({e['dates']})"
        ET.SubElement(item, "link").text = e["lien"]
        ET.SubElement(item, "guid", isPermaLink="false").text = f"{e['lien']}#{e['debut']}"
        ET.SubElement(item, "description").text = e["resume"]
    SORTIE.parent.mkdir(exist_ok=True)
    ET.indent(rss)
    ET.ElementTree(rss).write(SORTIE, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    evenements = collecter()
    if not evenements:
        sys.exit("Aucun salon trouvé : le flux existant est conservé.")
    ecrire(evenements)
    print(f"{len(evenements)} salons écrits dans {SORTIE}")
