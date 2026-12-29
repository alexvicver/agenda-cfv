# -*- coding: utf-8 -*-
"""Proves de publica.py sense xarxa ni GitHub:  python test_publica.py"""

import json
import os
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime

sys.dont_write_bytecode = True
import publica as p  # noqa: E402

COS = "<!-- agenda:2027-01-09:1 -->"


class Proves(unittest.TestCase):
    def setUp(self):
        p.AGENDES = pathlib.Path(tempfile.mkdtemp())
        self.fitxa(versio=1)
        os.environ.update(FB_PAGE_TOKEN="x", IG_TOKEN="y")
        self.ara = datetime(2027, 1, 8, 13, 0, tzinfo=p.MADRID)
        self.crides, self.comentaris, self.errors = [], [], {}
        p.ara_mateix = lambda: self.ara
        p.guarda = p.actualitza = lambda *a: None
        p.comenta = lambda *a: None
        p.oberta = lambda n: True
        p.comentaris = lambda n: self.comentaris
        p.XARXES = [(x, c, self.falsa(x)) for x, c in (("Facebook", "FB_PAGE_TOKEN"), ("Instagram", "IG_TOKEN"))]

    def fitxa(self, versio):
        (p.AGENDES / "2027-01-09.json").write_text(json.dumps(
            dict(versio=versio, prova=False, dissabte="2027-01-09", caduca="2027-01-10")), encoding="utf-8")

    def falsa(self, xarxa):
        def f(clau, imatge):
            self.crides.append(xarxa)
            if xarxa in self.errors:
                raise self.errors[xarxa]
            return "id-" + xarxa
        return f

    def publica(self, comanda="publica"):
        return p.publica(COS, comanda, "1", 100, "amo", "https://web")

    def test_ordres(self):
        for text, val in [("publica", "publica"), ("Publica.\n\n> citat", "publica"), ("publica ara", "publica ara"),
                          ("cancel·la", "cancella"), ("publicada ja?", ""), ("publica demà", ""), ("", "")]:
            self.assertEqual(p.ordre(text), val, text)

    def test_no_duplica(self):
        self.assertTrue(self.publica()[1])
        self.publica()
        self.assertEqual(self.crides, ["Facebook", "Instagram"])

    def test_error_segur_es_reintenta(self):
        self.errors = {"Instagram": p.Rebutjat("no.")}
        linies, tancar = self.publica()
        self.assertFalse(tancar)
        self.assertIn("a mà", " ".join(linies))
        self.errors = {}
        self.publica()
        self.assertEqual(self.crides, ["Facebook", "Instagram", "Instagram"])

    def test_dubte_no_es_reintenta(self):
        self.errors = {"Facebook": RuntimeError("tall.")}
        self.publica()
        self.errors = {}
        self.assertFalse(self.publica()[1])
        self.assertEqual(self.crides, ["Facebook", "Instagram"])

    def test_massa_prompte(self):
        self.ara = datetime(2027, 1, 8, 5, 0, tzinfo=p.MADRID)
        self.publica()
        self.assertEqual(self.crides, [])

    def test_cancella_durant_l_espera(self):
        self.ara = datetime(2027, 1, 8, 9, 30, tzinfo=p.MADRID)
        self.comentaris = [dict(id=101, user=dict(login="amo"), body="cancel·la")]
        self.publica()
        self.assertEqual(self.crides, [])

    def test_un_altre_no_pot_cancellar_ni_publicar_ara(self):
        self.ara = datetime(2027, 1, 8, 11, 0, tzinfo=p.MADRID)
        self.comentaris = [dict(id=101, user=dict(login="foraster"), body="cancel·la")]
        p.time.sleep = lambda s: setattr(self, "ara", datetime(2027, 1, 8, 12, 0, tzinfo=p.MADRID))
        self.publica()
        self.assertEqual(len(self.crides), 2)

    def test_imatge_antiga_no_val(self):
        self.fitxa(versio=2)
        self.publica()
        self.assertEqual(self.crides, [])

    def test_caducat(self):
        self.ara = datetime(2027, 1, 11, 9, 0, tzinfo=p.MADRID)
        self.publica()
        self.assertEqual(self.crides, [])

    def test_clau_de_sistema_o_de_pagina(self):
        p.crida = lambda url, **k: {"access_token": "de-pagina"}
        self.assertEqual(p.clau_pagina("de-sistema"), "de-pagina")

        def falla(url, **k):
            raise p.Rebutjat("no")
        p.crida = falla
        self.assertEqual(p.clau_pagina("la-mateixa"), "la-mateixa")


if __name__ == "__main__":
    unittest.main()
