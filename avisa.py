# -*- coding: utf-8 -*-
"""
Al nuvol, despres de desplegar la pagina: obri una incidencia (que arriba per
correu) per cada agenda nova, i tanca els avisos antics de la mateixa jornada.
No publica res.
"""

import json
import os
import pathlib
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

ACI = pathlib.Path(__file__).resolve().parent
AGENDES = ACI / "docs" / "a"


def gh(*ordres):
    return subprocess.run(["gh", *ordres], check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout


def marca(clau, versio=None):
    return "<!-- agenda:%s:%s" % (clau, "" if versio is None else "%d -->" % versio)


def avis(clau, a, web, usuari):
    """(titol, cos)"""
    if a["versio"] > 1:
        titol = "❗ HA CANVIAT: agenda %s" % a["cap"]
    else:
        titol = "📅 Agenda llesta: %s" % a["cap"]
    if a["prova"]:
        titol = "PROVA · " + titol
    imatge = "%s/a/%s-%d.jpg" % (web, clau, a["versio"])
    cos = [marca(clau, a["versio"]), "@%s" % usuari, ""]
    if a["sense_data"]:
        cos += ["> ⚠️ **SENSE DATA: %s.** La imatge ix amb el rètol groc." % ", ".join(a["sense_data"]), ""]
    if a["versio"] > 1:
        cos += ["> ⚠️ Substituïx l'avís anterior. Si aquella ja s'havia publicat, esborra-la a mà.", ""]
    cos += ["![agenda](%s)" % imatge, ""]
    cos += ["- " + x for x in a["partits"]]
    cos += ["", "Honor i Primera: preval el que diu l'APP de la federació.", "",
            "**Respon `publica`** i ix el divendres a les 12:00 (si ja han passat, al moment).",
            "`publica ara` no espera · `cancel·la` l'atura. Si no respons, no ix.", "",
            "[Obrir al mòbil per a compartir a mà](%s/?i=%s-%d)" % (web, clau, a["versio"])]
    return titol, "\n".join(cos) + "\n"


def main():
    usuari, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    web = "https://%s.github.io/%s" % (usuari, repo)
    avui = datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
    existents = json.loads(gh("issue", "list", "--state", "all", "--limit", "300",
                              "--json", "number,body,state"))
    for fitxa in sorted(AGENDES.glob("*.json")):
        if fitxa.name.endswith(".publicat.json"):
            continue
        clau = fitxa.stem
        a = json.loads(fitxa.read_text(encoding="utf-8"))
        if not a["prova"] and avui > a["caduca"]:
            continue
        if any(marca(clau, a["versio"]) in i["body"] for i in existents):
            continue
        for i in existents:
            if i["state"] == "OPEN" and marca(clau) in i["body"]:
                gh("issue", "close", str(i["number"]), "--comment",
                   "Hi ha una imatge més nova: este avís ja no val.")
        titol, cos = avis(clau, a, web, usuari)
        (ACI / "avis.md").write_text(cos, encoding="utf-8")
        gh("issue", "create", "--title", titol, "--body-file", str(ACI / "avis.md"), "--assignee", usuari)
        print("avisat:", titol)


if __name__ == "__main__":
    main()
