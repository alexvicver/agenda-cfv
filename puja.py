# -*- coding: utf-8 -*-
"""
S'executa al PC despres de generar_agenda.py: passa la imatge a JPG (Instagram
no vol PNG) i la puja al repositori. L'avis per correu el fa el nuvol.

    python puja.py            la imatge de la jornada que hi ha a generar_agenda.py
    python puja.py --prova    el mateix, pero com a PROVA (no es pot publicar)

Si la imatge ha canviat des de l'ultima pujada, ix un avis nou «HA CANVIAT» i
l'antic deixa de valer. Si es la mateixa, no fa res.
"""

import datetime
import hashlib
import io
import json
import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True
ACI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ACI.parent))
import generar_agenda as agenda  # noqa: E402
from PIL import Image  # noqa: E402

AGENDES = ACI / "docs" / "a"


def git(*ordres):
    subprocess.run(["git", *ordres], cwd=ACI, check=True)


def linia(p):
    if p.get("descansa"):
        return "%s: descansa" % p["equip"]
    quan = "SENSE DATA (ajornat)" if p.get("sense_data") else "%s, %s" % (p["dia"], p["hora"])
    nota = " · %s" % p["nota"] if p.get("nota") else ""
    return "%s vs %s (%s): %s%s" % (p["equip"], p["rival"], "local" if p["local"] else "fora", quan, nota)


def main():
    prova = "--prova" in sys.argv[1:]
    sys.stdout.reconfigure(encoding="utf-8")
    dissabte = datetime.date.fromisoformat(agenda.NOM_FITXER)
    png = pathlib.Path(agenda.SORTIDA) / (agenda.NOM_FITXER + ".png")
    if not png.exists():
        sys.exit("ERROR: no hi ha la imatge %s. Executa abans generar_agenda.py." % png)
    if not prova and png.stat().st_mtime < pathlib.Path(agenda.__file__).stat().st_mtime:
        sys.exit("ERROR: generar_agenda.py es mes nou que la imatge. Torna'l a executar.")

    dades = io.BytesIO()
    Image.open(png).convert("RGB").save(dades, "JPEG", quality=95)
    dades = dades.getvalue()
    sha = hashlib.sha256(dades).hexdigest()

    git("pull", "--rebase", "--quiet")
    AGENDES.mkdir(parents=True, exist_ok=True)
    clau = ("prova-" if prova else "") + agenda.NOM_FITXER
    fitxa = AGENDES / (clau + ".json")
    abans = json.loads(fitxa.read_text(encoding="utf-8")) if fitxa.exists() else {}
    if abans.get("sha") == sha:
        print("Esta imatge ja estava pujada: no faig res.")
    else:
        versio = abans.get("versio", 0) + 1
        (AGENDES / ("%s-%d.jpg" % (clau, versio))).write_bytes(dades)
        fitxa.write_text(json.dumps({
            "versio": versio,
            "sha": sha,
            "prova": prova,
            "cap": agenda.CAP_SETMANA,
            "dissabte": agenda.NOM_FITXER,
            "caduca": (dissabte + datetime.timedelta(days=1)).isoformat(),
            "partits": [linia(p) for p in agenda.PARTITS],
            "sense_data": [p["equip"] for p in agenda.PARTITS if p.get("sense_data")],
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        git("add", "docs")
        git("commit", "--quiet", "-m", "Agenda %s v%d" % (clau, versio))
    # tambe quan no hi ha res nou: per si l'altra vegada va fallar la pujada
    git("push", "--quiet")
    print("Fet. L'avis arribara per correu d'aci a un parell de minuts.")


if __name__ == "__main__":
    main()
