"""Leitura dos atos da CGAA/MAPA no Diário Oficial: um exemplo real de cada formato (testes/exemplos/atos_cgaa.json) e o que tem de sair dele.
O resultado esperado foi escrito lendo o texto do ato, não copiando a saída do programa."""
import json, os, subprocess, sys, tempfile, unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# ato, publicação, item, titular, marca, registro, processo, protocolo, produto técnico, agente biológico
REGISTROS = [
    ("58", "17/09/2026", 2, "UBY Agroquímica", "LABIM 41", "32626", "21016.002509/2025-54", "", False, "Bacillus velezensis, cepa CMRP6330"),                       # "2-a)", sem data de protocolo
    ("65", "26/10/2026", 25, "Lemma Agronegócios", "PHYTALIX® TÉCNICO", "TC28626", "21000.034367/2024-82", "14/06/2024", True, ""),                                   # "25-a."
    ("65", "26/10/2026", 45, "Ascenza Brasil", "SULFENTRAZONA TRADECORP TÉCNICO II", "TC30626", "21000.028784/2018-48", "03/08/2018", True, ""),                      # "45--a."
    ("65", "26/10/2026", 57, "Proregistros", "DICLOSULAM TECHNICAL WYNCA", "TC31826", "21000.053573/2020-68", "19/06/2020", True, ""),                                # "57a."
    ("65", "26/10/2026", 68, "UPL do Brasil", "ATRAZINA TÉCNICO UPL BR", "TC32926", "21000.016396/2023-81", "02/03/2022", True, ""),                                  # "68.-a."
    ("68", "28/10/2026", 23, "Apoena Biosoluções", "FORBLEND PLUS", "39726", "21016.001257/2025-46", "19/02/2025", False, "Bacillus velezensis cepa DC88"),            # "23-a)"
    ("77", "11/12/2026", 1, "Total Biotecnologia", "BIOTRIO PLUS", "45326", "21016.001437/2025-28", "28/02/2025", False, "Bacillus subtilis, isolado CNPSo 2720"),     # "01-a)", "nº45326"
    ("82", "22/12/2026", 1, "Agriconnection", "CHLORPIRIFOS TÉCNICO 975 AGCN", "TC33426", "21000.008233/2020-82", "04/02/2020", True, ""),
    ("82", "22/12/2026", 74, "Solagro", "CIPERMETRINA TÉCNICO HERANBA", "TC40826", "21000.015751/2025-67", "28/02/2025", True, ""),
    ("83", "23/12/2026", 7, "Sinon do Brasil", "INTRO", "53126", "21000.005498/2019-95", "31/01/2019", False, ""),                                                    # "07- a)"
    ("83", "23/12/2026", 11, "Iharabras", "KOUKEN", "53526", "21016.005031/2025-14", "24/07/2025", False, "Trichoderma yunnanense, cepa IHA02"),                    # "11 - a)", agente escrito no nome comum
]
# ato, item, requerente, marca, processo, protocolo
PEDIDOS = [("61", 8, "PROPHYTO COMÉRCIO E SERVIÇOS", "Promisin TM SL 200", "21016.004427/2026-25", "19/06/2026"), ("71", 2, "Syngenta", "A25797A", "", "26/06/2026")]


class AtosMapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as pasta:
            saida = os.path.join(pasta, "saida.json")
            r = subprocess.run([sys.executable, "extrair_atos_cgaa.py", "testes/exemplos/atos_cgaa.json", saida], cwd=RAIZ, capture_output=True, text=True)
            if r.returncode: raise AssertionError(r.stderr[-2000:])
            with open(saida, encoding="utf-8") as f: cls.d = json.load(f)

    def test_registros_concedidos(self):
        lidos = {(x["ato"], x["publicacao"], x["item"]): x for x in self.d["concedidos"]}
        self.assertEqual(sorted(lidos), sorted((r[0], r[1], r[2]) for r in REGISTROS))
        for ato, dia, item, titular, marca, registro, processo, protocolo, tecnico, agente in REGISTROS:
            x = lidos[(ato, dia, item)]
            with self.subTest(marca=marca):
                self.assertTrue(x["titular"].startswith(titular), x["titular"])
                self.assertEqual((x["marca"], x["registro"], x["processo"], x["protocolo"], x["tecnico"]), (marca, registro, processo, protocolo, tecnico))
                self.assertTrue(x["agente"].startswith(agente) if agente else not x["agente"], x["agente"]); self.assertEqual(x["biologico"], bool(agente))

    def test_pedidos(self):
        lidos = {(x["ato"], x["item"]): x for x in self.d["pedidos"]}
        self.assertEqual(sorted(lidos), sorted((p[0], p[1]) for p in PEDIDOS))
        for ato, item, requerente, marca, processo, protocolo in PEDIDOS:
            x = lidos[(ato, item)]
            with self.subTest(marca=marca):
                self.assertTrue(x["requerente"].startswith(requerente)); self.assertEqual((x["marca"], x["protocolo"]), (marca, protocolo))
                if processo: self.assertEqual(x["processo"], processo)

    def test_todo_item_do_texto_foi_lido(self):
        for a in self.d["atos"]:
            if a["tipo"] in ("concessao", "pedido"): self.assertEqual(a["itensLidos"], a["itensTexto"], a["identifica"])

    def test_item_sem_efeito_sai_da_conta(self):
        """Ato 60, item 106, desfaz o item 52 do ato 54; ato 72, item 179, desfaz o item 1 do ato 71, que repetia o ato 61."""
        fora = {(x["tipo"], x["ato"], x["publicacao"], x["item"]): x["semEfeito"] for x in self.d["semEfeito"]}
        self.assertEqual(fora[("pedido", "54", "10/09/2026", 52)], {"em": "28/09/2026", "ato": "60", "item": 106})
        self.assertEqual(fora[("pedido", "71", "10/11/2026", 1)], {"em": "18/11/2026", "ato": "72", "item": 179})

    def test_ato_inteiro_sem_efeito_vale_para_a_edicao_citada(self):
        """Ato 86, item 30: "Torna sem efeito o Ato nº 82 [...] publicado no DOU Edição Nº 241 de 23/12/2026". A edição de 22/12 continua valendo."""
        fora = {(x["ato"], x["publicacao"], x["item"]): x["semEfeito"] for x in self.d["semEfeito"]}
        self.assertEqual(fora[("82", "23/12/2026", 1)], {"em": "30/12/2026", "ato": "86", "item": 30})
        self.assertNotIn(("82", "22/12/2026", 1), fora)
        vale = next(x for x in self.d["concedidos"] if x["marca"] == "CHLORPIRIFOS TÉCNICO 975 AGCN"); self.assertEqual((vale["publicacao"], vale.get("republicadoEm")), ("22/12/2026", None))
        a59 = next(x for x in self.d["atosDesfeitos"] if x["ato"] == "59"); self.assertEqual((a59["assinatura"], a59["edicao"], a59["peloAto"]), ("17/09/2026", "", "80"))

    def test_pedidos_cancelados_transferidos_e_com_marca_nova(self):
        p = {(x["ato"], x["item"], x["produto"]): x for x in self.d["pleitos"]}
        t = [x for x in p.values() if x["ato"] == "53"]
        self.assertEqual([(x["produto"], x["processo"]) for x in sorted(t, key=lambda x: x["processo"])],
                         [("CLORANTRANILIPROLE SC SOLUS II", "21016.003516/2026-54"), ("CLORANTRANILIPROLE 350 WG SL TR", "21016.004997/2026-15"), ("CIPROCONAZOL + PICOXISTROBINA SC SOLUS II", "21016.007517/2025-97"),
                          ("ZETA-CIPERMETRINA EC SOLUS III", "21016.007550/2025-17"), ("DIFENOCONAZOL + CIPROCONAZOL EC SOLUS II", "21016.008750/2025-97")])
        self.assertEqual({(x["tipo"], x["empresaNova"]) for x in t}, {("Transferência de titularidade", "Tudo Rural Agronegócios do Brasil Ltda")})
        g = p[("70", 9, "Garanhão EC")]; self.assertEqual((g["tipo"], g["marcaNova"], g["processo"]), ("Marca incluída", "Coveiro TR", "21000.018232/2022-16"))
        q = p[("74", 153, "QUID 250 WG")]; self.assertEqual((q["tipo"], q["semEfeito"]), ("Cancelamento", {"em": "04/12/2026", "ato": "76", "item": 189}))   # cancelamento desfeito

    def test_retificacao_vale_no_lugar_do_texto_original(self):
        p = {(x["ato"], x["item"]): x for x in self.d["pleitos"]}
        c = p[("19", 130)]; self.assertEqual((c["tipo"], c["produto"], c["processo"], c["publicacao"], c["retificadoEm"]), ("Cancelamento", "BBC-03", "21016.002973/2025-41", "01/04/2026", "14/09/2026"))
        m = p[("37", 180)]; self.assertEqual((m["tipo"], m["produto"], m["marcaNova"]), ("Troca de marca", "BOARD 5OO WG", "BLOCK 500 WG"))

    def test_marca_retirada_de_produto_registrado(self):
        x = next(x for x in self.d["posRegistro"] if x["ato"] == "60"); self.assertEqual((x["item"], x["tipo"], x["registro"]), (138, "Marca retirada ou trocada", "41824"))


if __name__ == "__main__": unittest.main()
