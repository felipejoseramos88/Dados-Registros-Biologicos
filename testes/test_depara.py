"""De-para dos pedidos: registro achado pela marca que o Ibama mostra no pós-registro (testes/exemplos/pos_registro_ibama.json, linhas reais)."""
import copy, json, os, subprocess, sys, tempfile, unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# pedido -> registro, data, marca no registro, começo da fonte. Conferido nas bases em 30/12/2026
REGISTRADOS = {
    "GNC004B": ("8725", "01/04/2025", "DULIA PRO", "Planilha de registros do MAPA"),
    "COGREGGA PRO": ("34425", "26/08/2025", "GLADIADOR", "Planilha de registros do MAPA"),                 # a planilha ainda traz GNC006B; o Agrofit, Gladiador
    "BTP 170-21": ("23325", "", "QUORUM", "Agrofit"),
    "HARVESTHOLD FRESH": ("28725", "", "", "Pós-registro no Diário Oficial, ato nº 70"),
    "OXYMAX": ("26726", "", "", "Pós-registro no Diário Oficial, ato nº 64"),
    "SANKARI": ("33424", "", "", "Pós-registro no Diário Oficial, ato nº 53"),
    "SIGOLI": ("37624", "", "", "Pós-registro no Diário Oficial, ato nº 53"),
}


class PosRegistro(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(RAIZ, "testes", "exemplos", "pos_registro_ibama.json"), encoding="utf-8") as f: cls.bases = {k: v for k, v in json.load(f).items() if not k.startswith("_")}

    def rodar(self, bases):
        with tempfile.TemporaryDirectory() as pasta:
            for nome, doc in bases.items():
                with open(os.path.join(pasta, nome), "w", encoding="utf-8") as f: json.dump(doc, f, ensure_ascii=False)
            r = subprocess.run([sys.executable, "depara_registros.py", pasta + os.sep], cwd=RAIZ, capture_output=True, text=True)
            if r.returncode: raise AssertionError(r.stderr[-2000:])
            with open(os.path.join(pasta, "depara_registros.json"), encoding="utf-8") as f: d = json.load(f)
        nome = {x[6]: x[1] for x in bases["ibama_fila_processos.json"]["pendentes"]}
        return {nome[x[0]]: dict(zip(d["colunas"], x)) for x in d["itens"]}

    def test_registro_pela_marca_de_hoje(self):
        d = self.rodar(self.bases)
        for pedido, (registro, data, marca, fonte) in REGISTRADOS.items():
            with self.subTest(pedido=pedido):
                x = d[pedido]; self.assertEqual((x["registroNumero"], x["registroData"], x["registroMarca"], x["registroRegra"]), (registro, data, marca, "pós-registro")); self.assertTrue(x["registroFonte"].startswith(fonte), x["registroFonte"])

    def test_estar_no_pos_registro_nao_basta(self):
        d = self.rodar(self.bases)
        for pedido in ("SHANEMA, TENSHI, NUC", "DEF-MIC-067-23A"): self.assertEqual((d[pedido]["registro"], d[pedido]["registroNumero"]), ("", ""))

    def test_registro_mais_antigo_que_o_pedido_nao_serve(self):
        """A mesma marca pode ter um registro antigo e um pedido novo: o número tem de ser do ano do protocolo em diante."""
        b = copy.deepcopy(self.bases)
        for r in b["ibama_fila_processos.json"]["pendentes"]:
            if r[1] == "SIGOLI": r[7] = 2026
        self.assertEqual(self.rodar(b)["SIGOLI"]["registroNumero"], "")

    def test_dois_numeros_para_a_mesma_marca_nao_ligam(self):
        b = copy.deepcopy(self.bases); outro = {**b["dou_registros_cgaa.json"]["posRegistro"][0], "registro": "40125", "produto": "Sigoli"}
        b["dou_registros_cgaa.json"]["posRegistro"].append(outro); self.assertEqual(self.rodar(b)["SIGOLI"]["registroNumero"], "")

    def test_agente_pela_planilha_do_ibama(self):
        x = self.rodar(self.bases)["GNC004B"]; self.assertEqual((x["agente"], x["agenteFonte"], x["agenteRegra"]), ("Bacillus", "Planilha do Ibama", "processo"))


if __name__ == "__main__": unittest.main()
