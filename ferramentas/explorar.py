"""Teste: copia a planilha de registros concedidos do MAPA para este ramo, para desenvolver o resumo."""
import sys, os
sys.path.insert(0, os.getcwd())
import coleta_mapa as c
info, quando = c.links(c.PAG_INFO)
for t, h in info:
    nome = h.rsplit("/", 1)[-1]
    if nome.lower().startswith("registrosconcedidos") and nome.lower().endswith(".xlsx"):
        b = c.baixar(h); open("registros.xlsx", "wb").write(b); print(nome, len(b), quando)
