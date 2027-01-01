"""Exploração pontual (ramo de teste): guarda neste ramo a planilha de registros do MAPA de 31/12/2026 e a de 13/08/2026, para testar a leitura."""
import time, urllib.request
UA = {"User-Agent": "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"}
BASE = "https://www.gov.br/agricultura/pt-br/assuntos/insumos-agropecuarios/insumos-agricolas/agrotoxicos/"
for origem, destino in (("RegistrosConcedidos20002026final.xlsx", "registros.xlsx"), ("RegistrosConcedidos2000202613_08_2026.xlsx", "registros_antiga.xlsx"), ("informacoes-tecnicas", "pagina_info.html"), ("filas-de-registro-de-agrotoxicos", "pagina_filas.html")):
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + origem, headers=UA), timeout=90) as r: b = r.read()
            open(destino, "wb").write(b); print(destino, len(b)); break
        except Exception as e: print("tentativa", i + 1, origem, e, flush=True); time.sleep(40 if "404" not in str(e) else 0)
