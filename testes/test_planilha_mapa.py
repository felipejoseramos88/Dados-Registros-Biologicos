"""Planilha de registros concedidos do MAPA: data, divisão entre formulados e técnicos e totais que o próprio MAPA publica."""
import importlib.util, pathlib, sys, types, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import resumo_mapa

TEM = all(importlib.util.find_spec(m) for m in ("openpyxl", "pypdf"))   # só a coleta do MAPA instala os leitores de planilha e de PDF


class Aba:
    def __init__(self, title, linhas): self.title, self.linhas = title, linhas
    def iter_rows(self, values_only=True): return iter(self.linhas)


class Planilha(unittest.TestCase):
    def test_tipos(self):
        self.assertTrue(all(map(resumo_mapa.produto_tecnico, ("PT", "PTN", "PTE", "Pré-Mistura", "pre mistura"))))
        self.assertFalse(any(map(resumo_mapa.produto_tecnico, ("PF", "PFN", "PF/PTE", "Bio", "Bio/Org", "BIO", ""))))

    def test_totais_que_o_mapa_publica(self):
        anos = [None] + list(range(2000, 2027))
        wb = types.SimpleNamespace(worksheets=[Aba("Resumo", [["2026"], anos, ["Produto Técnico - PT"] + [1] * 27, ["Total Produtos Técnicos (PT + PTN + PTE + Pré-Mistura)"] + [2] * 26 + [420],
                                   ["Total de Produtos Formulados de Baixo Risco (Bio + Bio/Org)"] + [3] * 26 + [142], ["Total Geral de Registros"] + [4] * 26 + ["1084"]]), Aba("2026", [])])
        t = resumo_mapa.totais_do_mapa(wb)
        self.assertEqual((t["tecnicos"]["2026"], t["bio"]["2026"], t["total"]["2026"], t["total"]["2000"]), (420, 142, 1084, 4))
        self.assertEqual(resumo_mapa.totais_do_mapa(types.SimpleNamespace(worksheets=[Aba("2026", [])])), {})

    @unittest.skipUnless(TEM, "sem openpyxl e pypdf")
    def test_data_escrita_na_pagina(self):
        from coleta_mapa import atualizado_em
        self.assertEqual(atualizado_em("Registros concedidos até 31 de dezembro de 2026 - Atualizado em 31 de dezembro de 2026."), "31/12/2026")
        self.assertEqual(atualizado_em("Filas conjuntas (atualizada em 02/12/2026)"), "02/12/2026")
        self.assertEqual(atualizado_em("Atualizado em 1º de março de 2027"), "01/03/2027")
        self.assertEqual(atualizado_em("Registros concedidos até 31 de dezembro de 2026"), "")


if __name__ == "__main__":
    unittest.main()
