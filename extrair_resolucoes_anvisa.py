"""Extrai das resoluções da Gerência-Geral de Toxicologia da Anvisa (dados/dou_anvisa_bruto.json, lidas no Diário Oficial) o resultado
de cada produto biológico: marca comercial, empresa, CNPJ, processo, expediente e se foi aprovado, reprovado ou desistido.

É a única fonte pública em que a Anvisa mostra o NOME do produto ao lado do número do processo: a base aberta de petições traz só empresa,
assunto e datas. Por isso serve para confirmar a ligação entre o pedido (Ibama e MAPA) e a petição da Anvisa.

Formato do anexo, um campo por parágrafo, repetido por empresa (separadas por uma linha de traços):
    RAZÃO SOCIAL - CNPJ / marca / processo / código - assunto, expediente / classificação toxicológica
Controle: todo número de processo que aparece no anexo tem de virar um item; a diferença aparece em `controle`.
Saída: dados/dou_anvisa_toxicologia.json."""
import collections, json, os, re

ENTRADA, SAIDA = "dados/dou_anvisa_bruto.json", "dados/dou_anvisa_toxicologia.json"
PROC = re.compile(r"\b(2\d{4}\.?\d{6}/\d{4}-\d{2})\b")
SO_PROC = re.compile(r"^\W*2\d{4}\.?\d{6}/\d{4}-\d{2}\W*$")
CNPJ = re.compile(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}")
TRACOS = re.compile(r"^[-_–—\s]{8,}$")
PETICAO = re.compile(r"^(\d{4,5})\s*[-–—]\s*(.+?),?\s*(\d{6,8}/\d{2}-\d)")
# assuntos de produto biológico: pedidos de registro (os mesmos de ligar_anvisa.py) e pós-registro de origem biológica
REGISTRO = {"5064", "5081", "5082", "5083", "5084", "5086", "5087", "5089", "5090", "5141"}
BIOLOGICOS = REGISTRO | {"5138"}


def tipo_da_resolucao(texto):
    """Resultado que a resolução dá a todos os itens do anexo, pelo artigo 1º."""
    m = re.search(r"Art\.?\s*1[ºo°]?(.*?)(?:Art\.?\s*2|$)", texto, re.S | re.I)
    t = m.group(1) if m else texto[:900]
    if re.search(r"Registro Especial Tempor[áa]rio|\bRET\b", t): return "ret"
    if re.search(r"desist[êe]ncia", t, re.I): return "desistencia"
    if re.search(r"tornar? sem efeito|revogar|anular", t, re.I): return "sem efeito"
    if re.search(r"\breprovar\b|\bindeferir\b", t, re.I): return "reprovado"
    if re.search(r"\baprovar\b|\bdeferir\b", t, re.I): return "aprovado"
    return "outro"


def itens_do_anexo(paragrafos):
    """Lista de itens do anexo, na ordem em que saíram."""
    ini = next((i for i, p in enumerate(paragrafos) if re.match(r"^\W*ANEXO\b", p, re.I)), None)
    if ini is None: return []
    corpo, itens, empresa, cnpj = paragrafos[ini + 1:], [], "", ""
    for i, p in enumerate(corpo):
        c = CNPJ.search(p)
        if c and not PROC.search(p):
            cnpj = re.sub(r"\D", "", c.group(0)); empresa = re.sub(r"[\s\-–—:]+$", "", p[:c.start()]).strip(); continue
        if not SO_PROC.match(p): continue
        marca = corpo[i - 1].strip() if i and not TRACOS.match(corpo[i - 1]) and not CNPJ.search(corpo[i - 1]) else ""
        # até o próximo processo (o parágrafo antes dele já é a marca seguinte) ou até a linha de traços
        fim = next((j for j in range(i + 1, len(corpo)) if TRACOS.match(corpo[j]) or SO_PROC.match(corpo[j])), len(corpo))
        if fim < len(corpo) and SO_PROC.match(corpo[fim]): fim -= 1
        bloco = corpo[i + 1:fim]
        pets = [m.groups() for m in (PETICAO.match(x) for x in bloco) if m]
        itens.append({"empresa": empresa, "cnpj": cnpj, "marca": marca, "processo": PROC.search(p).group(1),
                      "peticoes": [[a, re.sub(r"\s+", " ", b).strip(" ,"), e] for a, b, e in pets],
                      "classificacao": " ".join(x for x in bloco if not PETICAO.match(x))})
    return itens


def extrair(bruto):
    itens, controle, tipos = [], [], collections.Counter()
    for r in bruto["resolucoes"]:
        ps = r["paragrafos"]; texto = "\n".join(ps); tipo = tipo_da_resolucao(texto); tipos[tipo] += 1
        if tipo == "ret": continue            # experimento, sem marca comercial
        todos = itens_do_anexo(ps)
        ini = next((i for i, p in enumerate(ps) if re.match(r"^\W*ANEXO\b", p, re.I)), len(ps))
        no_anexo = len(PROC.findall("\n".join(ps[ini + 1:])))
        ato = re.sub(r"(?i)^resolu[çc][ãa]o\s*-?\s*RE\s*", "RE ", re.split(r",\s*DE\b", r["identifica"], flags=re.I)[0]).strip()
        bios = [x for x in todos if any(p[0] in BIOLOGICOS for p in x["peticoes"])]
        if no_anexo != len(todos) or tipo in ("outro", "sem efeito"):
            controle.append([r["data"], ato, tipo, no_anexo, len(todos), r["arquivo"]])
        for x in bios:
            cod, assunto, exp = next(p for p in x["peticoes"] if p[0] in BIOLOGICOS)
            itens.append({"data": r["data"], "ato": ato, "resultado": tipo, "fase": "registro" if cod in REGISTRO else "pos", "empresa": x["empresa"], "cnpj": x["cnpj"],
                          "marca": x["marca"], "processo": x["processo"], "codigo": cod, "expediente": exp, "classificacao": x["classificacao"], "arquivo": r["arquivo"]})
    dia = lambda d: (d[6:], d[3:5], d[:2])
    itens.sort(key=lambda x: (dia(x["data"]), x["ato"], x["empresa"], x["marca"]))
    return {"fonte": bruto.get("fonte", ""), "periodo": bruto.get("periodo", []), "lidoAte": (bruto.get("periodo") or ["", ""])[-1],
            "resolucoes": len(bruto["resolucoes"]), "porTipo": dict(tipos),
            "resumo": {"itens": len(itens), **{f"{f}_{r}": n for (f, r), n in sorted(collections.Counter((x["fase"], x["resultado"]) for x in itens).items())}},
            "controle": controle, "itens": itens}


def main():
    if not os.path.exists(ENTRADA):
        print("sem leitura das resoluções da Anvisa; nada a extrair"); return
    s = extrair(json.load(open(ENTRADA, encoding="utf-8")))
    json.dump(s, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Resoluções da Anvisa:", s["resolucoes"], s["porTipo"], "| biológicos:", s["resumo"], "| a conferir:", s["controle"][:8])


if __name__ == "__main__":
    main()
