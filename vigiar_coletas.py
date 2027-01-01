"""Vigia das coletas: uma vez por dia útil, confere se cada fonte foi lida dentro do prazo e se o último cruzamento passou nos testes de qualidade.

É a única execução deste repositório que gera e-mail do GitHub, e só quando alguém precisa olhar: o atraso passou do prazo normal da fonte, ou
seja, as novas tentativas automáticas não bastaram. Cada problema gera um e-mail quando aparece e outro a cada sete dias enquanto continuar aberto
(os avisos já dados ficam em dados/situacao_coletas/vigia.json).

O prazo é contado pela data de leitura que o próprio arquivo de dados traz, não pelo resultado das execuções.

Escreve para os passos seguintes: avisar=sim ou nao, titulo (o nome que aparece no e-mail) e repetir (coletas semanais e mensais que ficaram sem
leitura e são disparadas de novo no mesmo dia).
"""
import json, os, pathlib, re, sys
from datetime import date, datetime, timedelta, timezone

# fonte, arquivo, campo com a data da leitura, prazo em dias corridos, coleta (nome em dados/situacao_coletas)
FONTES = [
    ("Ibama, planilha de processos", "ibama_planilha.json", "lidoEm", 5, "ibama"),
    ("Diário Oficial", "dou_atos_cgaa_bruto.json", "diasLidos", 7, "coleta_dou"),          # não há edição em feriado e fim de semana
    ("MAPA, planilha de registros e filas", "mapa_documentos.json", "conferidoEm", 5, "mapa"),
    ("Agrofit", "agrofit_bio_produtos.json", "lidoEm", 5, "agrofit"),
    ("Anvisa, fila de avaliação", "anvisa_toxicologia_bio.json", "lidoEm", 5, "anvisa"),
    ("SIPEAGRO, produtos", "sipeagro_produtos_bio.json", "lidoEm", 7, "sipeagro_produtos"),
    ("SIPEAGRO, estabelecimentos", "sipeagro_bio.json", "lidoEm", 14, "sipeagro"),
    ("Importação de fertilizantes", "comex_fertilizantes.json", "lidoEm", 24, "comex"),
    ("Território", "territorio.json", "lidoEm", 24, "territorio"),
    ("Embrapa, catálogo de inoculantes", "embrapa_inoculantes.json", "lidoEm", 40, "embrapa"),
    ("Receita Federal, cadastro CNPJ", "cnpj_receita.json", "lidoEm", 60, "cnpj"),
    ("Cruzamento das bases", "painel/registros_base.json", "geradoEm", 5, "cruzamento"),
]
# coletas que não rodam todo dia: coleta -> workflow que é disparado de novo quando a última leitura falhou
REPETIR = {"sipeagro": "sipeagro.yml", "comex": "territorio.yml", "territorio": "territorio.yml", "embrapa": "embrapa.yml"}
LEMBRETE = 7   # dias entre um e-mail e outro sobre o mesmo problema


def dia(v):
    v = str(max(v) if isinstance(v, list) and v else v or "")
    if m := re.match(r"(\d{4})-(\d{2})-(\d{2})", v): return date(*map(int, m.groups()))
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", v)
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def conferir(pasta, hoje):
    """(linhas do quadro, problemas {nome: texto}, workflows a repetir)"""
    ler = lambda f: json.loads((pasta / f).read_text(encoding="utf-8")) if (pasta / f).exists() else {}
    linhas, problemas, repetir = [], {}, []
    for nome, arquivo, campo, prazo, coleta in FONTES:
        d, s = dia(ler(arquivo).get(campo)), ler(f"situacao_coletas/{coleta}.json")
        atraso, falhando = (hoje - d).days if d else None, bool(s.get("falhasSeguidas"))
        linhas.append((nome, f"{d:%d/%m/%Y}" if d else "sem data", "—" if atraso is None else str(atraso), str(prazo), f"sem resposta desde {s['desde']}" if falhando else "em dia"))
        if falhando and coleta in REPETIR and REPETIR[coleta] not in repetir: repetir.append(REPETIR[coleta])
        if atraso is None or atraso > prazo:
            problemas[nome] = (f"{nome}: " + (f"última leitura em {d:%d/%m/%Y}, há {atraso} dias (prazo normal de {prazo})" if d else f"{arquivo} sem data de leitura")
                               + (f". Motivo: {s['motivo']}" if falhando else ""))
    v = ler("validacao.json")
    if v.get("status") == "falha":
        problemas["Testes de qualidade"] = (f"Testes de qualidade reprovaram o cruzamento de {v.get('geradoEm', '')}; a plataforma segue com a última versão boa. "
                                            + "; ".join(f"{x['verificacao']}: {x['detalhe'][:200]}" for x in v["verificacoes"] if x["status"] == "falha"))
    return linhas, problemas, repetir


def decidir(problemas, abertos, hoje):
    """(problemas que geram e-mail hoje, lista de abertos atualizada). Problema resolvido sai da lista; se voltar, avisa de novo."""
    avisar = [n for n in problemas if n not in abertos or (hoje - date.fromisoformat(abertos[n]["avisadoEm"])).days >= LEMBRETE]
    return avisar, {n: {"desde": abertos.get(n, {}).get("desde", hoje.isoformat()), "avisadoEm": hoje.isoformat() if n in avisar else abertos[n]["avisadoEm"]} for n in problemas}


def main(pasta=pathlib.Path("dados")):
    hoje, estado = datetime.now(timezone(timedelta(hours=-3))).date(), pasta / "situacao_coletas" / "vigia.json"
    linhas, problemas, repetir = conferir(pasta, hoje)
    abertos = json.loads(estado.read_text(encoding="utf-8")) if estado.exists() else {}
    avisar, novos = decidir(problemas, abertos, hoje)
    if novos != abertos:
        estado.parent.mkdir(parents=True, exist_ok=True)
        estado.write_text(json.dumps(novos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    texto = ("## Precisa de atenção\n" + "\n".join(f"- {t}" for t in problemas.values()) if problemas else "## Todas as fontes dentro do prazo") + "\n\n"
    texto += "| Fonte | Última leitura | Dias | Prazo | Situação |\n|---|---|---|---|---|\n" + "\n".join("| " + " | ".join(l) + " |" for l in linhas) + "\n"
    print(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f: f.write(texto)
    titulo = f"{avisar[0]}: fora do prazo" if len(avisar) == 1 else f"{len(avisar)} fontes fora do prazo" if avisar else ""
    if avisar == ["Testes de qualidade"]: titulo = "Testes de qualidade reprovaram o cruzamento"
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"avisar={'sim' if avisar else 'nao'}\ntitulo={titulo}\nrepetir={' '.join(repetir)}\ntexto={re.sub(r'\s+', ' ', ' | '.join(problemas[n] for n in avisar))}\n")
    return avisar


if __name__ == "__main__":
    main(*(pathlib.Path(a) for a in sys.argv[1:2]))
