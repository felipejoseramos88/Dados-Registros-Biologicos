"""Resoluções da Anvisa no Diário Oficial (testes/exemplos/resolucoes_anvisa.json, um exemplo real de cada formato) e a ligação delas com os
pedidos de registro. O resultado esperado foi escrito lendo a resolução, não copiando a saída do programa."""
import datetime, json, os, sys, unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import extrair_resolucoes_anvisa as er, ligar_anvisa as la

# resolução, resultado, fase, marca, processo, expediente, CNPJ
ITENS = [
    ("RE nº 4.646", "aprovado", "pos", "CROMOBAC; CHROMOTRIX", "25351.950527/2024-11", "0673707/26-1", "08899707000193"),
    ("RE nº 4.646", "aprovado", "pos", "METASHOCK; METATRIX", "25351.110428/2023-13", "0906563/26-7", "08899707000193"),
    ("RE nº 4.646", "aprovado", "pos", "BTP 007-19", "25351.080735/2022-73", "0031712/26-6", "07483401000199"),
    ("RE nº 4.210", "reprovado", "registro", "BEAUVERIA BIOMIX WP", "25351.040594/2025-07", "0372757/25-1", "72948037000157"),
    ("RE N° 3.562", "desistencia", "registro", "BVR - 01", "25351.120503/2025-16", "0924444/25-8", "61150348001393"),
    ("RE N° 3.562", "desistencia", "registro", "MTR - 01", "25351.120471/2025-41", "0924403/25-0", "61150348001393"),
    ("RE N° 3.562", "desistencia", "registro", "THRC - 01", "25351.120472/2025-95", "0924404/25-6", "61150348001393"),
    ("RE Nº 3.681", "aprovado", "pos", "BV-BIO SC", "25351.840467/2023-31", "0527139/26-2", "31638886000127"),      # número do processo sem pontuação
    ("RE Nº 3.681", "aprovado", "pos", "FORCETY SC", "25351.840266/2023-33", "0527015/26-1", "31638886000127"),
    ("RE Nº 3.681", "aprovado", "pos", "T-SHIELD SC", "25351.840266/2023-33", "0526991/26-7", "31638886000127"),
    ("RE Nº 3.681", "aprovado", "pos", "AMANÁ", "25351.422952/2024-15", "0711198/26-8", "23255514000274"),
    ("RE Nº 3.681", "aprovado", "pos", "GLADIADOR", "25351.142997/2024-09", "0724200/26-6", "23255514000274"),
    ("RE nº 3.676", "aprovado", "registro", "IM 01/23", "25351.203690/2025-64", "1460122/25-9", "29194673000101"),
]


class Resolucoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(RAIZ, "testes", "exemplos", "resolucoes_anvisa.json"), encoding="utf-8") as f: cls.bruto = json.load(f)
        cls.d = er.extrair(cls.bruto)

    def test_itens_de_biologicos(self):
        self.assertEqual(sorted((x["ato"], x["resultado"], x["fase"], x["marca"], x["processo"], x["expediente"], x["cnpj"]) for x in self.d["itens"]), sorted(ITENS))

    def test_tipo_de_cada_resolucao(self):
        self.assertEqual(self.d["porTipo"], {"aprovado": 4, "reprovado": 1, "desistencia": 1, "ret": 1, "consulta pública": 1, "retificação": 1}); self.assertEqual(self.d["controle"], [])

    def test_campos_no_mesmo_paragrafo(self):
        """RE 3.676 traz marca, processo e petição em um parágrafo só (VICSA); a RE 4.270, processo e petição (DICAMBA 480 SL GHARDA)."""
        for numero, marca, processo, expediente in (("3.676", "VICSA", "25351.499721/2020-68", "1753344/20-4"), ("4.270", "DICAMBA 480 SL GHARDA", "25351.415179/2020-07", "1493673/20-3")):
            itens, soltas = er.itens_do_anexo(next(r["paragrafos"] for r in self.bruto["resolucoes"] if numero in r["identifica"]))
            x = next(x for x in itens if x["marca"] == marca); self.assertEqual((x["processo"], x["peticoes"][0][0], x["peticoes"][0][2], soltas), (processo, "5065", expediente, 0))

    def test_peticao_de_biologico_sem_processo_aparece_no_controle(self):
        r = json.loads(json.dumps(next(r for r in self.bruto["resolucoes"] if "4.210" in r["identifica"]))); r["paragrafos"] = [p for p in r["paragrafos"] if "25351.040594" not in p]
        d = er.extrair({"resolucoes": [r]}); self.assertEqual(d["itens"], []); self.assertEqual(d["controle"][0][3:], [0, 0, r["arquivo"], 1])


D = datetime.date
def pet(dia, situacao="Aguardando análise", codigo="5086", e="A"): return {"dia": dia, "codigo": codigo, "organico": codigo == "5064", "situacao": situacao, "raiz": e, "e": e}
def ped(*datas, organico=False, tipo="microbiológico", e="A"): return {"datas": list(datas), "organico": organico, "tipo": tipo, "e": e}


class Ligacao(unittest.TestCase):
    def ligar(self, pedidos, pets): return la.ligar(pedidos, pets, lambda p, q: p["e"] == q["e"])

    def test_nome_publicado(self):
        self.assertEqual(la.mesmo_nome("CROMOBAC; CHROMOTRIX", "Chromotrix"), "igual"); self.assertEqual(la.mesmo_nome("BIO FURÃO", "Bio Furao"), "igual")
        self.assertEqual(la.mesmo_nome("EMC", "EMC/NT 5-24"), "parte")
        for a, b in (("NM 02/23", "NM 02/03"), ("DEF-MIC-066-23A", "DEF-MIC-067-23A-1"), ("BI2021-04", "BF 2021-04")): self.assertEqual(la.mesmo_nome(a, b), "", (a, b))

    def test_par_unico(self):
        self.assertEqual(self.ligar([ped(D(2026, 11, 16))], [pet(D(2026, 11, 18))]), [("par", 7, [0], [0])])
        self.assertEqual(self.ligar([ped(D(2026, 11, 16))], [pet(D(2026, 12, 10))])[0][:2], ("par", 30))

    def test_duas_peticoes_possiveis(self):
        perto = [pet(D(2026, 11, 16)), pet(D(2026, 11, 17))]
        self.assertEqual([s[0] for s in self.ligar([ped(D(2026, 11, 16)), ped(D(2026, 11, 17))], perto)], ["grupo", "grupo"])          # mesma situação: ela é certa, o processo não
        perto[1]["situacao"] = "Em análise"; self.assertEqual(self.ligar([ped(D(2026, 11, 16))], perto)[0][0], "duvida")                # situações diferentes: não liga
        self.assertEqual({s[0] for s in self.ligar([ped(D(2026, 11, 16)), ped(D(2026, 11, 16))], perto[:1])}, {"duvida"})               # mais pedidos que petições: não liga

    def test_motivos(self):
        dia = D(2026, 11, 16)
        self.assertEqual(self.ligar([ped(dia, e="B")], [pet(dia)])[0][0], "empresa"); self.assertEqual(self.ligar([ped()], [pet(dia)])[0][0], "data")
        self.assertEqual(self.ligar([ped(dia, organico=True)], [pet(dia)])[0][0], "categoria"); self.assertEqual(self.ligar([ped(dia)], [pet(dia, codigo="5089")])[0][0], "categoria")
        self.assertEqual(self.ligar([ped(dia)], [pet(D(2026, 12, 26))])[0][:2], ("longe", 40))
        self.assertEqual(self.ligar([ped(dia)], [pet(dia, "Publicado indeferimento"), pet(D(2027, 3, 1))])[0][0], "outra")

    def test_resultado_publicado_vale_sobre_a_fila(self):
        q = {"processo": "25351.040594/2025-07", "situacao": "Aguardando análise", "publicacao": "", "posicao": "3/9"}
        la.resultado_publicado([q], [{"fase": "registro", "resultado": "reprovado", "processo": q["processo"], "marca": "BEAUVERIA BIOMIX WP", "ato": "RE nº 4.210", "data": "26/10/2026"}])
        self.assertEqual((q["situacao"], q["publicacao"], q["posicao"], q["nome"]), ("Publicado indeferimento", "26/10/2026", "", "BEAUVERIA BIOMIX WP"))

    def test_data_de_protocolo_fora_do_ano_do_processo_nao_serve(self):
        self.assertIsNone(la.data_do_processo("28/06/2025", "21016.001234/2024-11")); self.assertEqual(la.data_do_processo("10/01/2025", "21016.001234/2024-11"), D(2025, 1, 10))


if __name__ == "__main__": unittest.main()
