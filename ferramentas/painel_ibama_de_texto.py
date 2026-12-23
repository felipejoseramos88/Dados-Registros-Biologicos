"""Converte a leitura do painel público Bioinsumos do Ibama (Power BI) em dados/ibama_painel.json.

A leitura é feita no navegador, tabela a tabela, nas páginas "Fila Biológicos" e "Fila Fitorg" do painel. Cada fila vira
um arquivo de texto com uma linha por pedido, campos separados por "|", na ordem em que o painel mostra:

    posição|nome do produto|requerente|situação|nº do processo Ibama

(posição vazia quando o painel não mostra posição, como nos concluídos). As contagens por situação lidas no gráfico de
rosca da mesma página entram como conferência: o arquivo só é gravado se as linhas somarem exatamente essas contagens.

Uso:
    python ferramentas/painel_ibama_de_texto.py DD/MM/AAAA biologicos.txt fitorg.txt \
        --contagens-bio "Aguardando análise técnica=27;Cancelado=2;..." --contagens-fitorg "..."

Grava dados/ibama_painel.json (leitura mais recente) e dados/ibama_painel/AAAA-MM-DD.json (histórico das leituras).
"""
import argparse, json, os, re, sys, collections

URL = ("https://app.powerbi.com/view?r=eyJrIjoiOGZjNjgwMWQtMzFlNC00NjU1LTllMDktZjQ2NTU3NGIxY2Q1IiwidCI6IjZhZTNmNWU3LTU0MTkt"
       "NDJhNy04MDc1LThjMTQ5MGM3MmIyNSJ9")
PAGINAS = {"Biológicos": "e748f6b222133b4a8d58", "Fitorg": "4c168a57107860339c40"}
SITUACOES = {"Aguardando análise técnica", "Para análise da Coordenação", "Em exigência", "Em análise",
             "Concluído", "Indeferido", "Cancelado"}
PROC = re.compile(r"^02001\.\d{6}/\d{4}-\d{2}$")


def ler(arq):
    linhas, erros = [], []
    for i, l in enumerate(open(arq, encoding="utf-8"), 1):
        l = l.rstrip("\n")
        if not l.strip():
            continue
        c = l.split("|")
        if len(c) != 5:
            erros.append(f"{arq}:{i} com {len(c)} campos"); continue
        pos, prod, emp, sit, proc = (x.strip() for x in c)
        if sit not in SITUACOES: erros.append(f"{arq}:{i} situação desconhecida: {sit}")
        if not PROC.match(proc): erros.append(f"{arq}:{i} processo fora do padrão: {proc}")
        if pos and not pos.isdigit(): erros.append(f"{arq}:{i} posição inválida: {pos}")
        linhas.append([int(pos) if pos else None, prod, emp, sit, proc])
    dup = [k for k, n in collections.Counter(x[4] for x in linhas).items() if n > 1]
    if dup: erros.append(f"{arq}: processos repetidos {dup}")
    return linhas, erros


def contagens(txt):
    if not txt: return None
    return {k.strip(): int(v) for k, v in (p.split("=") for p in txt.split(";") if p.strip())}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("data"); a.add_argument("bio"); a.add_argument("fitorg")
    a.add_argument("--contagens-bio"); a.add_argument("--contagens-fitorg")
    a.add_argument("--dados", default="dados/")
    x = a.parse_args()
    if not re.match(r"^\d{2}/\d{2}/\d{4}$", x.data): sys.exit("data no formato DD/MM/AAAA")
    filas, erros = {}, []
    for nome, arq, cont in (("Biológicos", x.bio, x.contagens_bio), ("Fitorg", x.fitorg, x.contagens_fitorg)):
        L, e = ler(arq); erros += e
        c = dict(collections.Counter(r[3] for r in L))
        esperado = contagens(cont)
        if esperado is not None and c != esperado:
            erros.append(f"{nome}: linhas lidas {c} diferentes das contagens do gráfico {esperado}")
        filas[nome] = {"pagina": URL + "&pageName=" + PAGINAS[nome], "total": len(L), "contagens": c,
                       "contagensGrafico": esperado, "colunas": ["posicao", "produto", "empresa", "situacao", "processo"],
                       "linhas": L}
    if erros:
        sys.exit("Leitura não gravada:\n" + "\n".join(erros))
    d, m, y = x.data.split("/")
    doc = {"lidoEm": x.data, "lidoIso": f"{y}-{m}-{d}",
           "fonte": "Ibama · Painel Bioinsumos (Power BI público), páginas Fila Biológicos e Fila Fitorg, lido em " + x.data,
           "metodo": "Tabela de cada página lida linha a linha no navegador (modo foco, rolagem completa); contagens por "
                     "situação conferidas com o gráfico de rosca da mesma página.",
           "filas": filas}
    os.makedirs(x.dados + "ibama_painel", exist_ok=True)
    for caminho in (x.dados + "ibama_painel.json", x.dados + f"ibama_painel/{y}-{m}-{d}.json"):
        json.dump(doc, open(caminho, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print({k: (v["total"], v["contagens"]) for k, v in filas.items()})


if __name__ == "__main__":
    main()
