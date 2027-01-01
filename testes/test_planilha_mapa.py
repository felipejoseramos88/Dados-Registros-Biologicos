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


    @unittest.skipUnless(TEM, "sem openpyxl e pypdf")
    def test_tipo_da_planilha_decide_o_que_e_biologico(self):
        import io, openpyxl
        from coleta_mapa import registros_concedidos
        cab = ["Nº Registro", "Processo N°", "Data de Protocolo", "Marca comercial", "Ingrediente Ativo", "Tipo", "Empresa", "Data de Aprovação", "Tempo Total de Tramitação (Dias)"]
        linha = lambda reg, marca, tipo, ano: [reg, "21016.000001/2024-11", f"{ano - 2}-03-22 00:00:00", marca, "Beauveria bassiana", tipo, "X", f"{ano}-09-21 00:00:00", "913"]
        wb = openpyxl.Workbook(); wb.remove(wb.active)
        for ano, L in {2026: [("53626", "A", "Bio"), ("39226", "NEMATON", "PF"), ("TC00126", "T", "PTE"), ("54026", "BTP", "PFN")], 2025: [("12325", "B", "Bio/Org"), ("99925", "Q", "PF/PTE")], 2024: [("77724", "V", "PF")]}.items():
            ws = wb.create_sheet(str(ano)); ws.append(cab)
            for reg, marca, tipo in L: ws.append(linha(reg, marca, tipo, ano))
        b = io.BytesIO(); wb.save(b)
        r = registros_concedidos(b.getvalue(), "https://x/Registros_31_12_2026.xlsx")
        self.assertEqual([p["registro"] for p in r["produtos"]], ["53626", "12325"])
        self.assertEqual(r["naoBiologicos"], {"39226": "PF", "54026": "PFN", "99925": "PF/PTE"})   # só os dois últimos anos, sem produto técnico
        self.assertEqual((r["arquivoDe"], r["ultimoRegistro"], r["porAno"]), ("31/12/2026", "21/09/2026", {"2025": 1, "2026": 1}))


if __name__ == "__main__":
    unittest.main()
