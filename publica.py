# -*- coding: utf-8 -*-
"""
Publica l'agenda a Facebook i Instagram, sense peu de foto. Nomes s'executa quan
l'amo respon «publica» a un avis del bot (vore .github/workflows/publica.yml).

    python publica.py            respon a la incidencia (dades a les variables d'entorn)
    python publica.py comprova   mira de qui es cada clau. No publica res.

Claus (secrets de GitHub): FB_PAGE_TOKEN i IG_TOKEN. No s'escriuen mai enlloc.
Abans de cridar cada xarxa apunta l'intent i el puja; si no sap com ha acabat,
no reintenta: aixi no publica mai dos vegades.
"""

import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from datetime import time as hora
from zoneinfo import ZoneInfo

ACI = pathlib.Path(__file__).resolve().parent
AGENDES = ACI / "docs" / "a"
API = "https://graph.facebook.com/v27.0"
PAGINA_FB = "113682718727264"      # pagina Club Frontenis Vilavella
COMPTE_IG = "17841437638462871"    # @clubfrontenisvilavella
MADRID = ZoneInfo("Europe/Madrid")
ESPERA_MAXIMA = timedelta(hours=5, minutes=45)  # un treball de GitHub dura 6 h com a molt
DUBTE = "dubte"


class Rebutjat(RuntimeError):
    """Segur que no s'ha publicat: es pot reintentar."""


def crida(url, dades=None, **params):
    """GET amb params o POST amb dades. Els errors no ensenyen mai la clau."""
    cos = None
    if dades is None:
        url += "?" + urllib.parse.urlencode(params)
    else:
        cos = urllib.parse.urlencode(dades).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=cos), timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            missatge = json.load(e)["error"]["message"]
        except Exception:
            missatge = "sense detall"
        tipus = Rebutjat if 400 <= e.code < 500 else RuntimeError
        raise tipus("Meta ha dit que no (%s): %s" % (e.code, missatge)) from None
    except Exception as e:
        raise RuntimeError("No ha contestat (%s)." % type(e).__name__) from None


def clau_pagina(clau):
    """Accepta la clau de la pagina o la de l'usuari de sistema (no caduca): d'esta ultima
    trau la de la pagina. Si no pot, torna la mateixa."""
    try:
        return crida("%s/%s" % (API, PAGINA_FB), fields="access_token", access_token=clau)["access_token"]
    except (RuntimeError, KeyError):
        return clau


def facebook(clau, imatge):
    clau = clau_pagina(clau)
    r = crida("%s/%s/photos" % (API, PAGINA_FB), {"url": imatge, "access_token": clau})
    return r.get("post_id") or r["id"]


def instagram(clau, imatge, espera=10):
    try:  # fins ací no s'ha publicat res passe el que passe
        caixa = crida("%s/%s/media" % (API, COMPTE_IG), {"image_url": imatge, "access_token": clau})["id"]
        for _ in range(30):
            estat = crida("%s/%s" % (API, caixa), fields="status_code", access_token=clau)["status_code"]
            if estat == "FINISHED":
                break
            if estat in ("ERROR", "EXPIRED"):
                raise Rebutjat("Instagram no ha acceptat la imatge (%s)." % estat)
            time.sleep(espera)
        else:
            raise Rebutjat("Instagram no ha acabat de preparar la imatge.")
    except RuntimeError as e:
        raise Rebutjat(str(e)) from None
    return crida("%s/%s/media_publish" % (API, COMPTE_IG), {"creation_id": caixa, "access_token": clau})["id"]


XARXES = [("Facebook", "FB_PAGE_TOKEN", facebook), ("Instagram", "IG_TOKEN", instagram)]


def ordre(text):
    """'publica', 'publica ara', 'cancella' o '' mirant nomes la primera linia."""
    linies = [x for x in text.strip().splitlines() if x.strip()]
    if not linies:
        return ""
    net = " ".join(re.sub(r"[^a-z ]", "", linies[0].lower()).split())
    if net in ("publica", "publica ara"):
        return net
    return "cancella" if net in ("cancella", "cancela") else ""


def ara_mateix():
    return datetime.now(MADRID)


def git(*ordres):
    subprocess.run(["git", *ordres], cwd=ACI, check=True)


def guarda(missatge):
    git("add", "docs")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ACI).returncode:
        git("commit", "--quiet", "-m", missatge)
        git("pull", "--rebase", "--quiet")
        git("push", "--quiet")


def actualitza():
    git("pull", "--rebase", "--quiet")


def comentaris(numero):
    repo = os.environ["GITHUB_REPOSITORY"]
    return json.loads(subprocess.run(
        ["gh", "api", "--paginate", "repos/%s/issues/%s/comments?per_page=100" % (repo, numero)],
        check=True, capture_output=True, text=True, encoding="utf-8").stdout)


def oberta(numero):
    return subprocess.run(["gh", "issue", "view", str(numero), "--json", "state", "-q", ".state"],
                          check=True, capture_output=True, text=True).stdout.strip() == "OPEN"


def comenta(numero, text):
    subprocess.run(["gh", "issue", "comment", str(numero), "--body", text], check=True)


def espera_hora(fins, numero, des_de, amo):
    """Espera fins a l'hora. Torna False si l'amo cancel·la."""
    while True:
        darrera = ""
        for c in comentaris(numero):
            if c["id"] > des_de and c["user"]["login"] == amo:
                darrera = ordre(c["body"]) or darrera
        if darrera == "cancella" or not oberta(numero):
            return False
        if darrera == "publica ara" or ara_mateix() >= fins:
            return True
        time.sleep(30)


def llig(cami):
    return json.loads(cami.read_text(encoding="utf-8")) if cami.exists() else {}


def publica(cos, comanda, numero, comentari, amo, web):
    """Torna (linies de resposta, tancar)."""
    m = re.search(r"<!-- agenda:((?:prova-)?\d{4}-\d\d-\d\d):(\d+) -->", cos)
    if not m:
        return ["Este avís no porta cap agenda per a publicar."], False
    clau, versio = m.group(1), m.group(2)
    fitxa = AGENDES / (clau + ".json")
    a = llig(fitxa)
    if str(a.get("versio")) != versio:
        return ["Hi ha una imatge més nova: respon a l'avís nou. No he publicat res."], True
    imatge = "%s/a/%s-%s.jpg" % (web, clau, versio)
    fins = datetime.combine(date.fromisoformat(a["dissabte"]) - timedelta(days=1), hora(12), MADRID)
    claus = {x: os.environ.get(x, "").strip() for _, x, _f in XARXES}

    if a["prova"]:
        quan = "al moment" if comanda == "publica ara" or ara_mateix() >= fins else \
            "el %d/%d a les 12:00" % (fins.day, fins.month)
        return (["PROVA: no he publicat res. Amb un avís de veritat ixiria %s:" % quan, ""] +
                ["- %s: %s" % (x, "clau posada" if claus[c] else "falta la clau") for x, c, _f in XARXES] +
                ["", imatge]), False

    fet_a = AGENDES / (clau + ".publicat.json")
    if all(llig(fet_a).get(versio, {}).get(x, DUBTE) != DUBTE for x, _c, _f in XARXES):
        return ["✔ Ja estava publicat a les dos xarxes."], True
    if ara_mateix().date().isoformat() > a["caduca"]:
        return ["Eixe cap de setmana ja ha passat: no el publique."], True

    if comanda != "publica ara" and ara_mateix() < fins:
        if fins - ara_mateix() > ESPERA_MAXIMA:
            return ["Encara és massa prompte per a esperar. Respon `publica` el divendres a partir de "
                    "les 6:15, o `publica ara`."], False
        comenta(numero, "⏳ D'acord: ix el divendres a les 12:00. Respon `cancel·la` per a aturar-ho "
                        "o `publica ara` per a no esperar.")
        if not espera_hora(fins, numero, comentari, amo):
            return ["🛑 Cancel·lat: no he publicat res."], False
        actualitza()
        if str(llig(fitxa).get("versio")) != versio:
            return ["Hi ha una imatge més nova: respon a l'avís nou. No he publicat res."], True

    fet = llig(fet_a)
    ara = fet.setdefault(versio, {})
    linies, be = [], True
    if any(v != versio and any(x != DUBTE for x in xs.values()) for v, xs in fet.items()):
        linies.append("⚠️ Ja hi havia una versió anterior publicada: esborra-la a mà.")

    def apunta():
        fet_a.write_text(json.dumps(fet, indent=1), encoding="utf-8")
        guarda("Publicacio %s v%s" % (clau, versio))

    for xarxa, variable, funcio in XARXES:
        if ara.get(xarxa) == DUBTE:
            linies.append("❓ %s: l'altra vegada no vaig saber com va acabar. Mira-ho; si no hi és, "
                          "compartix-la a mà: %s/?i=%s-%s" % (xarxa, web, clau, versio))
            be = False
        elif xarxa in ara:
            linies.append("✔ %s: ja estava publicat." % xarxa)
        elif not claus[variable]:
            linies.append("➖ %s: falta la clau, compartix-la a mà: %s/?i=%s-%s" % (xarxa, web, clau, versio))
            be = False
        else:
            ara[xarxa] = DUBTE
            apunta()  # si no es pot apuntar, ací peta i no publica
            try:
                ara[xarxa] = funcio(claus[variable], imatge)
                linies.append("✅ %s: publicat." % xarxa)
            except Rebutjat as e:
                del ara[xarxa]
                linies.append("❌ %s: %s Compartix-la a mà: %s/?i=%s-%s" % (xarxa, e, web, clau, versio))
                be = False
            except Exception as e:
                linies.append("❓ %s: %s No sé si ha eixit: mira-ho abans de compartir-la a mà: "
                              "%s/?i=%s-%s" % (xarxa, e, web, clau, versio))
                be = False
            apunta()
    return linies, be


def comprova():
    """Pregunta a Meta de qui es cada clau i quan caduca. No publica res."""
    linies, be = [], True
    for xarxa, variable, desti, camp in [("Facebook", "FB_PAGE_TOKEN", "me", "name"),
                                         ("Instagram", "IG_TOKEN", COMPTE_IG, "username")]:
        clau = os.environ.get(variable, "").strip()
        if not clau:
            linies.append("➖ %s: encara no hi ha clau." % xarxa)
            be = False
            continue
        if xarxa == "Facebook":
            clau = clau_pagina(clau)
        try:
            qui = crida("%s/%s" % (API, desti), fields="id," + camp, access_token=clau)
            if xarxa == "Facebook" and qui["id"] != PAGINA_FB:
                raise RuntimeError("la clau no és la de la pàgina del club, és de «%s»." % qui[camp])
            linies.append("✅ %s: la clau és de «%s»." % (xarxa, qui[camp]))
        except Exception as e:
            linies.append("❌ %s: %s" % (xarxa, e))
            be = False
            continue
        try:
            fi = crida(API + "/debug_token", input_token=clau, access_token=clau)["data"]["expires_at"]
            linies.append("   caduca: %s" % (datetime.fromtimestamp(fi, MADRID).strftime("%d/%m/%Y %H:%M")
                                             if fi else "mai"))
        except Exception:
            linies.append("   caducitat: no la puc llegir, mira-la al Debugger.")
    return linies, be


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["comprova"]:
        linies, be = comprova()
        print("\n".join(linies))
        sys.exit(0 if be else 1)
    env = os.environ
    usuari, repo = env["GITHUB_REPOSITORY"].split("/")
    comanda = ordre(env.get("COMENTARI_TEXT", ""))
    if comanda not in ("publica", "publica ara"):
        return
    linies, tancar = publica(env["COS"], comanda, env["NUMERO"], int(env["COMENTARI_ID"]), usuari,
                             "https://%s.github.io/%s" % (usuari, repo))
    (ACI / "resposta.md").write_text("\n".join(linies) + "\n", encoding="utf-8")
    print("\n".join(linies))
    if env.get("GITHUB_OUTPUT"):
        with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("tancar=%s\n" % str(tancar).lower())


if __name__ == "__main__":
    main()
