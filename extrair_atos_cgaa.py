"""Extrai dos atos da CGAA/MAPA (Diário Oficial, via INLABS) os registros concedidos, os pedidos de registro
publicados (art. 14 do Decreto 4.074/2002), as alterações de pós-registro e o que muda em pedidos ainda sem registro
("pleitos": cancelamento, troca de marca e transferência de titularidade). Marca os biológicos.

Leitura completa: em cada ato, o número de itens do texto é contado por uma marca que não depende da numeração
("Certificado com registro" nas concessões, "Motivo da solicitação" nos pedidos) e guardado ao lado do número de itens
lidos (itensTexto e itensLidos). validar_dados.py reprova ato de concessão ou de pedidos lido com zero itens e avisa
quando falta algum.

Item tornado sem efeito por ato posterior não conta como registro nem como pedido: sai de "concedidos" e de "pedidos" e fica em
"semEfeito", com o ato que o desfez. Quando o ato desfeito é o inteiro, vale a edição do Diário Oficial citada no texto; se os mesmos
itens também saíram em outra edição que continua valendo, eles contam por ela.

Biológico, em registro concedido ou pedido (campo criterio):
  agente       · o ato informa o agente biológico em "Nome científico", "Nome comum" ou "Ingrediente ativo";
  classe       · a classe de uso informada no pedido é de produto biológico, bioquímico ou semioquímico;
  ingrediente  · todos os ingredientes já constam como "Bio" na planilha de registros concedidos do MAPA (é onde entram
                 feromônios, reguladores de crescimento, extratos e outros produtos de baixo impacto);
  fila MAPA    · o processo está ou esteve na fila de bioinsumos ou de orgânicos da CGAA, ou já é acompanhado na fila
                 consolidada pelas listas de distribuição de biológicos e baixo impacto;
  fila Ibama   · o produto está na fila de bioinsumos do Ibama, com a mesma empresa e o mesmo ano de processo.
Um processo já marcado continua marcado nas leituras seguintes, mesmo que saia da fila que serviu de prova.

Entrada: dados/dou_atos_cgaa_bruto.json  ·  Saída: dados/dou_registros_cgaa.json"""
import json, os, re, sys
from identidade import AGENTE, EXTRATO, Empresas, ano_processo, n, ordem, processos

ENT = sys.argv[1] if len(sys.argv) > 1 else "dados/dou_atos_cgaa_bruto.json"
SAI = sys.argv[2] if len(sys.argv) > 2 else "dados/dou_registros_cgaa.json"
D = os.path.join(os.path.dirname(SAI) or ".", "")
CLASSE_BIO = re.compile(r"microbiol|macrobiol|biol[oó]gic|bioqu[ií]mic|semioqu[ií]mic|ferom[oô]n|extrato", re.I)
NUM_ATO = re.compile(r"ATO\s+N[ºo°]\s*(\d+)", re.I)
NAO = re.compile(r"n[ãa]o (?:se )?aplic|^\W*$", re.I)
MESES = {m: i for i, m in enumerate("janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(), 1)}
# início de item de concessão. O Diário Oficial varia a grafia: "1-a)", "01 - a)", "45--a.", "68.-a.", "7a."
ITEM_CONC = re.compile(r"\s0?(\d{1,3})\s*\.?\s*[-–—]{0,2}\s*a\s*[\)\.]\s*(?=Titular|Nome do requerente|Requerente|[^:]{3,170}?CNPJ)")
ITEM_PED = re.compile(r"\s0?(\d{1,3})\s*\.{1,2}\s*Motivo da solicita[çc][ãa]o:\s*")
ITEM_POS = re.compile(r"\s(?=\d{1,3}\s*\.{1,2}\s*(?:De\s?ac\s?ordo|Torna(?:mos)?\b))")
# data do protocolo no MAPA, escrita logo depois do número do processo: "protocolado em 18/07/2025", "Data de protocolo do processo 30/06/2025"
PROT_CONC = re.compile(r"processo n[ºo°]\s*[\d.]+/\d{4}-\d{2}\s*[.,;]?\s*(?:protocolad\w*(?:\s+em)?|Data de protocolo(?:\s+do processo)?)\s*[.:]?\s*"
                       r"(\d{2})/(\d{2})[/ ]\s?(\d{4}|\d{2})\b", re.I)
FIM_ATO = re.compile(r"\s(?=JOS[ÉE] VICTOR TORRES|RETIFICA[ÇC][ÕO]ES|Retifica[çc][õo]es)")


def limpa(s):
    return re.sub(r"\s+", " ", (s or "")).strip(" .;")


def ler(nome):
    p = D + nome
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def indicacao(it, ate):
    """Indicação de uso completa (até 1.500 caracteres), sem o texto de classificação que às vezes vem colado."""
    t = campo(it, r"Indica[çc][ãa]o de uso(?: aprovada)?", ate)
    t = re.sub(r"^Indica[çc][ãa]o de uso:\s*", "", t, flags=re.I)
    t = re.split(r"\s*(?:[a-m]\)\s*)?Classifica[çc][ãa]o toxicol[oó]gica", t, flags=re.I)[0]
    return limpa(t)[:1500]


def campo(txt, rotulos, ate):
    m = re.search(r"(?:%s)\s*:?\s*(.*?)(?=\s(?:%s)|$)" % (rotulos, ate), txt, re.S | re.I)
    return limpa(m.group(1)) if m else ""


def dd(s):
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    return f"{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else ""


def protocolo_concessao(it):
    """Data de protocolo do pedido no texto da concessão. Alguns atos escrevem o ano com dois dígitos ou deixam a data em branco."""
    m = PROT_CONC.search(it)
    if not m: return ""
    d, mes, ano = m.groups()
    ano = ano if len(ano) == 4 else "20" + ano
    return f"{d}/{mes}/{ano}" if 1 <= int(d) <= 31 and 1 <= int(mes) <= 12 else ""


def data_extenso(s):
    m = re.search(r"(\d{1,2})º? de ([a-zç]+) de (\d{4})", s or "", re.I)
    return f"{int(m.group(1)):02d}/{MESES[m.group(2).lower()]:02d}/{m.group(3)}" if m and m.group(2).lower() in MESES else ""


def ato_desfeito(texto):
    """Ato inteiro tornado sem efeito: (número, data de assinatura, data da edição do Diário Oficial, quando o texto diz)."""
    m = re.search(r"sem efeito\s+o Ato\s*(?:n[ºo°])?\s*(\d+)\s*,?\s*de\s+(\d{1,2}º? de [a-zç]+ de \d{4})(.*)", texto, re.I | re.S)
    if not m: return None
    ed = re.match(r".{0,40}?publicad[oa].{0,60}?(\d{2}/\d{2}/\d{4}|\d{1,2}º? de [a-zç]+ de \d{4})", m.group(3), re.I | re.S)
    return m.group(1), data_extenso(m.group(2)), (dd(ed.group(1)) or data_extenso(ed.group(1))) if ed else ""


def cnpj8(s):
    m = re.search(r"(\d{2})\.?(\d{3})\.?(\d{3})/\d{4}-?\d{2}", s or "")
    return "".join(m.groups()) if m else ""


def tipo_pos(s):
    s = s.lower()
    if re.search(r"inclus\w+ d\w+ marcas? comerciai?s?", s): return "Nova marca comercial"
    if re.search(r"exclus\w+ d\w+ marcas? comerciai?s?", s) or "alteração da marca" in s: return "Marca retirada ou trocada"
    if re.search(r"(inclus|amplia)\w* d\w+ (cultura|alvo|praga|indica|modalidade)", s): return "Nova cultura ou alvo"
    if re.search(r"exclus\w+ d\w+ (cultura|alvo|praga|indica)", s): return "Cultura ou alvo excluído"
    if re.search(r"(formulador|fabricante|manipulador)", s): return "Fábrica incluída ou excluída"
    if "titular" in s: return "Transferência de titularidade"
    if "cancel" in s: return "Cancelamento"
    if "importa" in s: return "Importação (empresa autorizada ou excluída)"
    if re.search(r"(inclus|exclus)\w+ d\w+ produtos? técnicos?", s): return "Fonte do ingrediente ativo incluída ou excluída"
    if re.search(r"recomenda[çc]\w+ de uso|dose|intervalo|modo de aplica", s): return "Recomendação de uso alterada"
    if re.search(r"composi[çc][ãa]o|concentra|formula[çc][ãa]o", s): return "Alteração de composição ou formulação"
    if re.search(r"classifica", s): return "Reclassificação"
    return "Outras alterações"


def ler_pleito(corpo, base, item):
    """Item que trata de pedido ainda sem registro ("pleito de registro"). Um item pode citar vários pedidos."""
    if not re.search(r"\bpleitos? de registro", corpo, re.I): return []
    if re.search(r"cancela", corpo, re.I): tipo = "Cancelamento"
    elif re.search(r"titularidade", corpo, re.I): tipo = "Transferência de titularidade"
    elif re.search(r"altera[çc][ãa]o da marca", corpo, re.I): tipo = "Troca de marca"
    elif re.search(r"inclus[ãa]o da marca", corpo, re.I): tipo = "Marca incluída"
    else: tipo = "Outra alteração"
    nova = re.search(r"para (?:a )?marca comercial\s+(.+?)(?:,\s*(?:conforme|em atendimento)|\.\s*$|$)", corpo, re.I) \
        or re.search(r"inclus[ãa]o da marca comercial\s+(.+?),", corpo, re.I)
    para = re.search(r"para a empresa\s+(.+?)\s*,\s*CNPJ", corpo, re.I)
    # o pedido vem logo depois do nome do produto; o processo da solicitação vem depois de "conforme" ou "através do"
    trecho = re.split(r",?\s*(?:conforme (?:o )?processo|em atendimento|para (?:a )?marca comercial|da empresa)", corpo, flags=re.I)[0]
    trecho = re.sub(r"^.*?\bpleitos? de registro\s*(?:d[eo]s?|da)?\s*(?:marca comercial do\s+)?(?:produtos?(?: formulados?| t[ée]cnicos?)?)?\s*", "", trecho, flags=re.I | re.S)
    solic = re.search(r"(?:conforme|em atendimento)(.*)$", corpo, re.I | re.S)
    out = []
    for m in re.finditer(r"(.+?)\s*,?\s*(?:processo n[ºo°]\s*:?\s*)?(\d{2}\s?\d{3}\s?\.\s?\d{6}\s?/\s?\d{4}\s?-\s?\d{2})\s*,?\s*(?:e\s+)?", trecho, re.S):
        out.append({**base, "item": item, "tipo": tipo, "produto": limpa(m.group(1).strip(" ,"))[:200], "processo": processos(m.group(2))[0],
                    "marcaNova": limpa(nova.group(1))[:200] if nova and tipo in ("Troca de marca", "Marca incluída") else "",
                    "empresaNova": limpa(para.group(1))[:120] if para and tipo == "Transferência de titularidade" else "",
                    "solicitacao": (processos(solic.group(1)) or [""])[0] if solic else "", "texto": corpo[:420]})
    return out


def resumo_item(texto):
    """Texto do item sem a fórmula de abertura ("De acordo com o Art. 22 ... de 2002,")."""
    corpo = limpa(re.sub(r"^De ac\s?ordo com.{0,200}?janeiro de 2002\s*,?\s*(?:e Ato n[ºo°] ?\d+, de .{0,40}? de \d{4}\s*,\s*)?", "", texto, flags=re.S))
    return corpo[:1].upper() + corpo[1:]


concedidos, pedidos, atos, posreg, pleitos = [], [], [], [], []
anulacoes, atos_desfeitos, retificacoes = [], [], []
bruto = json.load(open(ENT, encoding="utf-8"))
for a in bruto["atos"]:
    if "Agrot" not in a["categoria"]:
        continue
    t, num = a["texto"], (NUM_ATO.search(a["identifica"]) or [None, ""])[1]
    base = {"ato": num, "publicacao": a["data"], "fonte": "DOU seção 1 · INLABS"}
    tipo, no_texto, lidos = "outro", None, None
    if re.search(r"resumo dos registros .{0,60}concedidos", t[:600], re.I):
        tipo = "concessao"
        partes = ITEM_CONC.split(" " + t)
        ate = r"[b-m]\s?[\)\.]\s"
        no_texto, lidos = len(re.findall(r"Certificado\s+com\s+registro", t, re.I)), (len(partes) - 1) // 2
        for i in range(1, len(partes) - 1, 2):
            it = partes[i + 1]
            cient = campo(it, r"Nome cient[ií]fico(?:, no caso de agente biol[oó]gico)?", ate)
            comum = campo(it, r"Nomes? comu(?:m|ns)(?: do ingrediente ativo)?", ate) \
                or campo(it, r"Nome qu[ií]mico e comum(?: do ingrediente ativo)?", ate)
            titular = campo(it, r"Nome do requerente ou titular|Titular do registro", ate) \
                or limpa((re.match(r"(.{3,200}?)\s*[bc]\s?[\)\.]\s*Marca comercial", it, re.S) or [None, ""])[1])
            reg = re.search(r"[Rr]egistro n[ºo°]\s*(?:TC(?=TC))?([A-Z]{0,3}\d+)", it)
            proc = re.search(r"processo n[ºo°]\s*([\d.]+/\d{4}-\d{2})", it)
            agente = cient if not NAO.search(cient) else comum if AGENTE.search(comum) or EXTRATO.search(comum) else ""
            concedidos.append({**base, "item": int(partes[i]), "titular": re.sub(r"\s*\(CNPJ.*", "", titular),
                "cnpj8": cnpj8(titular), "marca": campo(it, r"Marca comercial", ate),
                "registro": reg.group(1) if reg else "", "processo": proc.group(1) if proc else "", "protocolo": protocolo_concessao(it),
                "tecnico": "técnico" in t[:500].lower(), "agente": agente, "comum": "" if NAO.search(comum) else comum[:300],
                "indicacao": indicacao(it, ate), "biologico": bool(agente), "criterio": "agente" if agente else ""})
    elif "Motivo da solicita" in t[:1500]:
        tipo = "pedido"
        partes = ITEM_PED.split(" " + t)
        no_texto, lidos = len(re.findall(r"Motivo da solicita[çc][ãa]o", t, re.I)), (len(partes) - 1) // 2
        ate = r"Requerente:|Marca comercial:|Ingrediente [Aa]tivo:|Classe de [Uu]so:|Indica[çc][ãa]o de uso|Processo n"
        for i in range(1, len(partes) - 1, 2):
            it = "Motivo: " + partes[i + 1]
            motivo = campo(it, r"Motivo", ate)
            classe = campo(it, r"Classe de [Uu]so", ate)
            ia = campo(it, r"Ingrediente [Aa]tivo", ate)
            proc = re.search(r"Processo n[ºo°]\s*:?\s*([\d.]+/\d{4}-\d{2})", it)
            crit = "agente" if AGENTE.search(ia) else "classe" if CLASSE_BIO.search(classe) else ""
            pedidos.append({**base, "item": int(partes[i]), "motivo": re.sub(r"\s*\(.*", "", motivo),
                "protocolo": dd(motivo), "requerente": campo(it, r"Requerente", ate),
                "marca": re.split(r"\s+Nome (?:comum|qu[íi]mico)\s*:", campo(it, r"Marca comercial", ate))[0],
                "ingrediente": ia[:300], "classe": classe,
                "processo": proc.group(1) if proc else "", "biologico": bool(crit), "criterio": crit})
    elif "pós registro" in t[:600].lower() or "pós-registro" in t[:600].lower():
        tipo = "pos_registro"
        corpo_ato = FIM_ATO.split(" " + t)[0]
        itens = [re.match(r"\s*(\d{1,3})\s*\.{1,2}\s*(.*)", it, re.S) for it in ITEM_POS.split(" " + corpo_ato)[1:]]
        itens = [(int(m.group(1)), m.group(2)) for m in itens if m]
        no_texto, lidos = max([i for i, _ in itens] or [0]), len({i for i, _ in itens})
        for item, texto in itens:
            if texto.startswith("Torna"):
                pelo, inteiro = {"em": base["publicacao"], "peloAto": num, "peloItem": item}, ato_desfeito(texto)
                if inteiro: atos_desfeitos.append({"ato": inteiro[0], "assinatura": inteiro[1], "edicao": inteiro[2], **pelo}); continue
                alvo = re.search(r"Ato\s*(?:n[ºo°])?\s*(\d+)|\bdo\s+(\d+)\s*,", texto)
                for x in re.findall(r"\d+", (re.search(r"ite(?:m|ns)\s*([\d\s,e]+)", texto) or [None, ""])[1]):
                    if alvo: anulacoes.append({"ato": alvo.group(1) or alvo.group(2), "item": int(x), **pelo})
                continue
            corpo = resumo_item(texto)
            pleitos += ler_pleito(corpo, base, item)
            reg = re.search(r"produtos? formulados?\s+[^;]+?,\s*registros? n[ºo°]\s*(\d+)", texto) or re.search(r"registros? n[ºo°]\s*(\d+)", texto)
            if not reg:
                continue
            prod = re.search(r"(?:no|do|ao|o) produto(?: formulado| técnico)?\s+(.+?),\s*registros? n[ºo°]", corpo)
            proc = re.search(r"processo n[ºo°]\s*([\d.]+/\d{4}-\d{2})", corpo)
            posreg.append({**base, "item": item, "tipo": tipo_pos(corpo), "registro": reg.group(1),
                           "produto": limpa(prod.group(1))[:200] if prod else "", "processo": proc.group(1) if proc else "",
                           "resumo": corpo[:420]})
        # retificações publicadas junto: vale o texto depois de "leia-se", com a data e o ato originais
        for m in re.finditer(r"No DOU de (.{8,40}?\d{4}),? em Ato n[ºo°]\s*(\d+)(.*?)(?=\sNo DOU de |$)", t, re.S):
            it, novo = re.search(r"item\s*(\d+)", m.group(3)), re.split(r"leia-se\s*:", m.group(3), maxsplit=1)
            if it and len(novo) == 2:
                corpo = resumo_item(re.sub(r"^[\s.…\"“]+", "", novo[1]))
                retificacoes.append({"ato": m.group(2), "item": int(it.group(1)), "publicacao": data_extenso(m.group(1)),
                                     "retificadoEm": base["publicacao"], "retificadoPeloAto": num, "corpo": corpo})
    atos.append({**base, "identifica": a["identifica"], "tipo": tipo,
                 **({"itensTexto": no_texto, "itensLidos": lidos} if no_texto is not None else {})})

# retificações de itens sobre pedidos: o texto corrigido substitui o original (ou entra, se o original é anterior à coleta)
for r in retificacoes:
    novos = ler_pleito(r["corpo"], {"ato": r["ato"], "publicacao": r["publicacao"], "fonte": "DOU seção 1 · INLABS",
                                    "retificadoEm": r["retificadoEm"], "retificadoPeloAto": r["retificadoPeloAto"]}, r["item"])
    antes = len(pleitos)
    pleitos = [p for p in pleitos if not (p["ato"] == r["ato"] and p["item"] == r["item"] and p["publicacao"] == r["publicacao"])]
    if novos or len(pleitos) < antes: pleitos += novos
# itens tornados sem efeito por ato posterior, um a um ou com o ato inteiro
por_ato = lambda x: {"em": x["em"], "ato": x["peloAto"], "item": x["peloItem"]}
for x in anulacoes:
    for p in pleitos + posreg + concedidos + pedidos:
        if p["ato"] == x["ato"] and p["item"] == x["item"] and ordem(p["publicacao"]) < ordem(x["em"]): p["semEfeito"] = por_ato(x)
for x in atos_desfeitos:
    x["achado"] = False
    for a in atos:
        if a["ato"] == x["ato"] and data_extenso(a["identifica"]) == x["assinatura"] and x["edicao"] in ("", a["publicacao"]) and ordem(a["publicacao"]) < ordem(x["em"]):
            x["achado"] = True; a["semEfeito"] = por_ato(x)
            for p in pleitos + posreg + concedidos + pedidos:
                if (p["ato"], p["publicacao"]) == (a["ato"], a["publicacao"]): p["semEfeito"] = por_ato(x)
sem_efeito = [{"tipo": tp, **p} for tp, lista in (("registro", concedidos), ("pedido", pedidos)) for p in lista if p.get("semEfeito")]
concedidos, pedidos = ([p for p in lista if not p.get("semEfeito")] for lista in (concedidos, pedidos))
pleitos.sort(key=lambda p: (ordem(p["publicacao"]), p["item"]))
# ato publicado de novo em outra edição (mesmo número e mesma data de assinatura): cada item conta uma vez
def sem_repeticao(lista):
    ident = {(a["ato"], a["publicacao"]): a["identifica"].strip().upper() for a in atos}
    vistos, out = {}, []
    for x in sorted(lista, key=lambda x: (ordem(x["publicacao"]), x["item"])):
        k = (ident.get((x["ato"], x["publicacao"])), x["item"], x["marca"], x["processo"])
        if k in vistos: vistos[k].setdefault("republicadoEm", x["publicacao"]); continue
        vistos[k] = x; out.append(x)
    return out
concedidos, pedidos = sem_repeticao(concedidos), sem_repeticao(pedidos)

# ------------------------------------------------------------------ produtos biológicos sem o agente escrito no ato
pl, filas, painel, consolidada = (ler(x) for x in ("mapa_registros_concedidos_bio.json", "mapa_filas_cgaa.json", "ibama_painel.json",
                                                    "ibama_fila_processos.json"))
ingredientes_bio = {n(x) for p in pl.get("produtos", []) for x in re.split(r"[;+]", p["ingrediente"]) if n(x)}
na_fila_mapa = {pr for x in filas.get("itens", []) if x["fila"] in ("Bioinsumos", "Orgânicos")
                for pr in processos((x.get("processosTexto") or "") + " " + (x.get("processo") or ""))}
na_fila_mapa |= {r[8] for r in consolidada.get("pendentes", []) if r[8]}
emp = Empresas(D)
na_fila_ibama = {}
for f in painel.get("filas", {}).values():
    for _, prod, empresa, _, proc in f["linhas"]:
        for nome in emp.marcas(prod, empresa):
            na_fila_ibama.setdefault((nome, ano_processo(proc)), []).append(empresa)
try:
    anterior = {(tp, x["processo"]): x.get("criterio") or "" for tp in ("concedidos", "pedidos")
                for x in json.load(open(SAI, encoding="utf-8")).get(tp, []) if x.get("biologico") and x["processo"]}
except (FileNotFoundError, ValueError):
    anterior = {}


def criterio_bio(tp, x, ingrediente, empresa):
    ings = [n(y) for y in re.split(r"[;+]", re.sub(r"\(\s*GA\d?\s*\)", "", ingrediente)) if n(y)]
    if ings and all(y in ingredientes_bio for y in ings): return "ingrediente"
    if x["processo"] in na_fila_mapa: return "fila MAPA"
    ano = ano_processo(x["processo"])
    for nome in emp.marcas(x["marca"], empresa):
        if len(nome) >= 4 and any(emp.mesma(e, empresa) for e in na_fila_ibama.get((nome, ano), [])): return "fila Ibama"
    return anterior.get((tp, x["processo"]), "") if x["processo"] else ""


for tp, lista, c_ing, c_emp in (("concedidos", concedidos, "comum", "titular"), ("pedidos", pedidos, "ingrediente", "requerente")):
    for x in lista:
        if x["biologico"]: continue
        x["criterio"] = criterio_bio(tp, x, x[c_ing], x[c_emp])
        x["biologico"] = bool(x["criterio"])
        if tp == "concedidos" and x["biologico"]: x["agente"] = x["comum"][:300]

bio_c = [c for c in concedidos if c["biologico"] and not c["tecnico"]]
bio_p = [p for p in pedidos if p["biologico"]]
saida = {"periodo": bruto["periodo"], "atos": atos,
         "resumo": {"concedidos": len(concedidos), "concedidosBio": len(bio_c), "pedidos": len(pedidos), "pedidosBio": len(bio_p),
                    "posRegistro": len(posreg), "pleitos": len(pleitos), "semEfeito": len(sem_efeito)},
         "posRegistro": posreg, "pleitos": pleitos, "semEfeito": sem_efeito, "atosDesfeitos": atos_desfeitos,
         "concedidos": concedidos, "pedidos": pedidos}
json.dump(saida, open(SAI, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(saida["resumo"], ensure_ascii=False))
for a in atos:
    if a.get("itensTexto") and a["itensLidos"] < a["itensTexto"]:
        print(f"atenção: ato {a['ato']} de {a['publicacao']} ({a['tipo']}): {a['itensLidos']} de {a['itensTexto']} itens lidos")
