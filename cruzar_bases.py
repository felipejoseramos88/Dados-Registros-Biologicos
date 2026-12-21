"""
Cruzamento das bases de registro de biológicos (tabela de chaves) e conferência.

Lê os arquivos gerados pelas coletas em dados/ e liga o mesmo produto entre as fontes:
  - Diário Oficial (atos da CGAA): pedidos de registro e registros concedidos
  - planilha de registros concedidos do MAPA
  - filas conjuntas CGAA (bioinsumos, orgânicos e pós-registro)
  - listas de distribuição de processos do MAPA
  - Agrofit (produtos em vigor)

Chaves, da mais forte para a mais fraca:
  A  número de processo MAPA ou número de registro iguais (ligação confirmada)
  B  mesma empresa e mesma marca comercial, sem processo em comum (ligação provável, marcada)
  C  mesma marca com empresa diferente: não liga; vai para a conferência

Gera:
  dados/chaves_produtos.json  um registro por produto, com todos os processos, registro, nomes, fontes e situação atual
  dados/conferencia.json      divergências, ligações por nome, atualidade de cada fonte e resumo
"""
import json, os, re, unicodedata
from datetime import datetime, timezone, timedelta

D = "dados/"
BRT = timezone(timedelta(hours=-3))
AGORA = datetime.now(BRT)
HOJE = AGORA.strftime("%d/%m/%Y")
FILAS_ENTRADA = {"Bioinsumos", "Orgânicos"}


def ler(nome):
    p = D + nome
    return json.load(open(p)) if os.path.exists(p) else None


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


def norm_proc(s):
    m = re.search(r"(2\d{4})\D?(\d{6})\D*(\d{4})\D*(\d{2})", s or "")
    return f"{m.group(1)}.{m.group(2)}/{m.group(3)}-{m.group(4)}" if m else ""


def processos(s):
    return [norm_proc(m.group(0)) for m in re.finditer(r"2\d{4}\D?\d{6}\s*/\s*\d{4}\s*-?\s*\d{2}", s or "")]


def norm_reg(s):
    s = re.sub(r"\D", "", str(s or ""))
    return s.lstrip("0")


PARADAS = {"LTDA", "SA", "S", "A", "ME", "EPP", "EIRELI", "DE", "DO", "DA", "DOS", "DAS", "E", "INDUSTRIA", "COMERCIO",
           "IND", "COM", "BRASIL", "DO BRASIL", "PRODUTOS", "HOLDING", "AGRO", "AGRICOLA", "AGRICOLAS", "TECNOLOGIA",
           "TECNOLOGIAS", "BIOTECNOLOGIA", "BIOLOGICOS", "BIOLOGICO", "SOLUCOES", "IMPORTACAO", "EXPORTACAO", "CIA", "COMPANHIA"}


def norm_empresa(s):
    t = re.sub(r"[^A-Z0-9 ]", " ", sem_acento(s).upper())
    toks = [x for x in t.split() if x not in PARADAS]
    return toks[0] if toks else ""


def norm_marca(s):
    t = re.sub(r"[^A-Z0-9]", "", sem_acento((s or "").split(";")[0]).upper())
    return t


def data_ord(d):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", d or "")
    return f"{m.group(3)}{m.group(2)}{m.group(1)}" if m else ""


# ------------------------------------------------------------------ registros de cada fonte
recs = []


def add(fonte, procs, registro, empresa, marca, agente, data, situacao, extra=None):
    procs = [p for p in dict.fromkeys(procs) if p]
    recs.append({"fonte": fonte, "processos": procs, "registro": norm_reg(registro), "empresa": (empresa or "").strip(),
                 "empresaChave": norm_empresa(empresa), "cnpj8": (extra or {}).pop("cnpj8", ""), "marca": (marca or "").strip(),
                 "marcaChave": norm_marca(marca), "agente": (agente or "").strip(), "data": data or "", "situacao": situacao,
                 **(extra or {})})


datas = {}
dou = ler("dou_registros_cgaa.json")
if dou:
    per = (ler("dou_atos_cgaa_bruto.json") or {}).get("periodo") or dou.get("periodo") or []
    datas["Diário Oficial"] = ("/".join(reversed(per[-1].split("-"))) if per else
                               max((c["publicacao"] for c in dou["concedidos"] + dou["pedidos"]), key=data_ord, default=""))
    for c in dou["concedidos"]:
        if c.get("biologico") and not c.get("tecnico"):
            add("Diário Oficial · registro concedido", [c["processo"]], c["registro"], c["titular"], c["marca"], c["agente"],
                c["publicacao"], "registrado", {"cnpj8": c.get("cnpj8", ""), "ato": c["ato"]})
    for p in dou["pedidos"]:
        if p.get("biologico"):
            add("Diário Oficial · pedido de registro", [p["processo"]], "", p["requerente"], p["marca"], p["ingrediente"],
                p["publicacao"], "pedido publicado", {"ato": p["ato"], "protocolo": p["protocolo"], "classe": p["classe"]})

pl = ler("mapa_registros_concedidos_bio.json")
if pl:
    datas["Planilha de registros do MAPA"] = pl.get("arquivoDe", "")
    for r in pl["produtos"]:
        add("Planilha de registros do MAPA", processos(r["processo"]), r["registro"], r["empresa"], r["marca"],
            r["ingrediente"], r["aprovacao"], "registrado", {"tipo": r["tipo"], "dias": r.get("dias", "")})

fi = ler("mapa_filas_cgaa.json")
ctrl = ler("mapa_documentos.json") or {}
if fi:
    pag = [v for k, v in (ctrl.get("paginas") or {}).items() if "filas" in k]
    datas["Filas conjuntas CGAA"] = (pag[0].split()[0] if pag and pag[0] else fi.get("lidoEm", ""))
    for it in fi["itens"]:
        situ = ("na fila " if it["fila"] in FILAS_ENTRADA else "pós-registro ") + it["fila"] + (f" · {it['status']}" if it["status"] else "")
        add("Filas conjuntas CGAA", processos(it.get("processosTexto") or it["processo"]), it.get("registro", ""),
            it["empresa"], it["marca"], it["ingrediente"], datas["Filas conjuntas CGAA"], situ,
            {"fila": it["fila"], "status": it["status"], "ordem": it["ordem"]})

di = ler("mapa_distribuicao.json")
if di:
    datas["Distribuição de processos"] = di.get("lidoEm", "")
    for lista in di["listas"]:
        for it in lista["itens"]:
            add("Distribuição de processos", [it["processo"]], "", "", "", it["descricao"], "", "distribuído para análise",
                {"lista": lista["titulo"], "descricao": it["descricao"]})

ag = ler("agrofit_bio_produtos.json")
if ag:
    datas["Agrofit"] = (ag.get("lidoEm") or "").split()[0]
    cols = ag["colunas"]
    for p in ag["produtos"]:
        x = dict(zip(cols, p))
        add("Agrofit", [], x.get("registro"), x.get("titular"), x.get("marca"), x.get("ingrediente ativo"), "", "em vigor no Agrofit")

# ------------------------------------------------------------------ ligação (união por chave)
pai = list(range(len(recs)))
nivel_b = set()


def raiz(i):
    while pai[i] != i:
        pai[i] = pai[pai[i]]
        i = pai[i]
    return i


def unir(i, j):
    a, b = raiz(i), raiz(j)
    if a != b:
        pai[b] = a


por_proc, por_reg = {}, {}
for i, r in enumerate(recs):
    for p in r["processos"]:
        por_proc.setdefault(p, []).append(i)
    if r["registro"]:
        por_reg.setdefault(r["registro"], []).append(i)
for idx in list(por_proc.values()) + list(por_reg.values()):
    for j in idx[1:]:
        unir(idx[0], j)

# B: mesma empresa + mesma marca, sem chave em comum
grupos = {}
for i in range(len(recs)):
    grupos.setdefault(raiz(i), []).append(i)
chave_nome = {}
for g, idx in grupos.items():
    for i in idx:
        r = recs[i]
        if r["empresaChave"] and len(r["marcaChave"]) >= 4:
            chave_nome.setdefault((r["empresaChave"], r["marcaChave"]), set()).add(g)
ligacoes_b = []
for (emp, marca), gs in chave_nome.items():
    gs = sorted(gs)
    for g in gs[1:]:
        if raiz(g) != raiz(gs[0]):
            ligacoes_b.append({"empresa": emp, "marca": marca})
            nivel_b.add(raiz(gs[0]))
            unir(gs[0], g)
            nivel_b.add(raiz(gs[0]))

# C: mesma marca, empresas diferentes (não liga)
grupos = {}
for i in range(len(recs)):
    grupos.setdefault(raiz(i), []).append(i)
marca_grupos = {}
for g, idx in grupos.items():
    for i in idx:
        r = recs[i]
        if len(r["marcaChave"]) >= 5:
            marca_grupos.setdefault(r["marcaChave"], {})[g] = r["empresaChave"]
possiveis_c = [{"marca": m, "empresas": sorted(set(v.values()))} for m, v in marca_grupos.items()
               if len(v) > 1 and len(set(v.values())) > 1][:200]

# ------------------------------------------------------------------ produtos
PRIORIDADE = ["registrado", "em vigor no Agrofit", "na fila", "distribuído para análise", "pedido publicado", "pós-registro"]


def peso(s):
    for k, p in enumerate(PRIORIDADE):
        if s.startswith(p):
            return k
    return 99


produtos, ids = [], {}
for g, idx in grupos.items():
    rs = [recs[i] for i in idx]
    procs = sorted({p for r in rs for p in r["processos"]})
    regs = sorted({r["registro"] for r in rs if r["registro"]})
    empresas = sorted({r["empresa"] for r in rs if r["empresa"]})
    marcas = sorted({r["marca"] for r in rs if r["marca"]})
    agente = next((r["agente"] for r in rs if r["agente"] and r["fonte"] != "Distribuição de processos"), "")
    fontes = sorted({r["fonte"].split(" · ")[0] for r in rs})
    entrada = [r for r in rs if not r["situacao"].startswith("pós-registro")]
    base = entrada or rs
    atual = sorted(base, key=lambda r: (peso(r["situacao"]), -int(data_ord(r["data"]) or 0)))[0]
    reg_dou = next((r for r in rs if r["fonte"] == "Diário Oficial · registro concedido"), None)
    reg_pl = next((r for r in rs if r["fonte"] == "Planilha de registros do MAPA"), None)
    pid = (procs[0] if procs else ("REG " + regs[0] if regs else "NOME " + (marcas[0] if marcas else str(g))))
    item = {"_g": g, "id": pid, "processos": procs, "registro": regs[0] if len(regs) == 1 else regs, "empresas": empresas,
            "cnpj8": sorted({r["cnpj8"] for r in rs if r["cnpj8"]}), "marcas": marcas, "agente": agente,
            "situacaoAtual": atual["situacao"], "dataSituacao": atual["data"],
            "registradoEm": (reg_dou or reg_pl or {}).get("data", ""),
            "nivel": "B" if g in nivel_b else ("A" if len(fontes) > 1 else "fonte única"),
            "fontes": fontes, "etapas": [{"fonte": r["fonte"], "situacao": r["situacao"], "data": r["data"],
                                          **({"processos": r["processos"]} if r["processos"] else {}),
                                          **({"registro": r["registro"]} if r["registro"] else {})} for r in rs]}
    produtos.append(item)
produtos.sort(key=lambda p: (-int(data_ord(p["dataSituacao"]) or 0), p["id"]))
grupos_idx = grupos

# ------------------------------------------------------------------ conferência
def idade(d):
    o = data_ord(d)
    if not o:
        return None
    return (AGORA.date() - datetime.strptime(o, "%Y%m%d").date()).days


LIMITE = {"Diário Oficial": 5, "Agrofit": 3, "Filas conjuntas CGAA": 45, "Planilha de registros do MAPA": 90,
          "Distribuição de processos": 180}
frescor = [{"fonte": f, "data": d, "dias": idade(d), "limiteDias": LIMITE.get(f),
            "alerta": (idade(d) or 0) > LIMITE.get(f, 9999)} for f, d in datas.items()]

registrado_na_fila, fora_agrofit, divergencia_empresa, pedido_sem_fila = [], [], [], []
for p in produtos:
    srcs = {e["fonte"] for e in p["etapas"]}
    registrado = any(e["situacao"] == "registrado" for e in p["etapas"])
    na_fila = [e for e in p["etapas"] if e["situacao"].startswith("na fila")]
    if registrado and na_fila:
        registrado_na_fila.append({"id": p["id"], "marcas": p["marcas"], "empresas": p["empresas"], "registro": p["registro"],
                                   "registradoEm": p["registradoEm"], "fila": na_fila[0]["situacao"]})
    if registrado and "Agrofit" not in srcs and (idade(p["registradoEm"]) or 9999) <= 400:
        fora_agrofit.append({"id": p["id"], "marcas": p["marcas"], "registro": p["registro"], "registradoEm": p["registradoEm"]})
    # a planilha do MAPA traz às vezes a consultoria de registro no campo empresa: fica fora desta checagem
    chaves = {r["empresaChave"] for r in (recs[i] for i in grupos_idx[p["_g"]])
              if r["fonte"] != "Planilha de registros do MAPA"} - {""}
    if len(chaves) > 1 and p["nivel"] != "B":
        divergencia_empresa.append({"id": p["id"], "empresas": p["empresas"], "fontes": p["fontes"]})
    if srcs == {"Diário Oficial · pedido de registro"}:
        pedido_sem_fila.append({"id": p["id"], "marcas": p["marcas"], "empresas": p["empresas"], "pedidoEm": p["dataSituacao"]})

biocaz = [p for p in produtos if any("BIOCAZ" in sem_acento(e).upper() for e in p["empresas"])]
conf = {
    "geradoEm": AGORA.strftime("%d/%m/%Y %Hh%M"),
    "resumo": {"produtos": len(produtos), "registrosLidos": len(recs),
               "nivelA": sum(1 for p in produtos if p["nivel"] == "A"),
               "nivelB": sum(1 for p in produtos if p["nivel"] == "B"),
               "fonteUnica": sum(1 for p in produtos if p["nivel"] == "fonte única"),
               "registradoAindaNaFila": len(registrado_na_fila), "registradoForaDoAgrofit": len(fora_agrofit),
               "divergenciaDeEmpresa": len(divergencia_empresa), "pedidoAindaSemFila": len(pedido_sem_fila),
               "possiveisMesmaMarca": len(possiveis_c), "fontesComAlerta": [f["fonte"] for f in frescor if f["alerta"]]},
    "frescor": frescor,
    "registradoAindaNaFila": registrado_na_fila,
    "registradoForaDoAgrofit": fora_agrofit,
    "divergenciaDeEmpresa": divergencia_empresa[:200],
    "pedidoAindaSemFila": pedido_sem_fila,
    "ligacoesPorNome": ligacoes_b[:200],
    "possiveisMesmaMarca": possiveis_c,
    "biocaz": [{"id": p["id"], "marcas": p["marcas"], "situacaoAtual": p["situacaoAtual"], "data": p["dataSituacao"],
                "fontes": p["fontes"]} for p in biocaz],
    "regras": "Ligação A: processo MAPA ou registro iguais. B: mesma empresa e mesma marca, sem processo em comum (marcada). "
              "C: mesma marca com empresas diferentes, não liga. Situação atual: registro > Agrofit > fila > distribuição > pedido.",
}
for p in produtos:
    p.pop("_g", None)
json.dump({"geradoEm": conf["geradoEm"], "fontes": datas, "produtos": produtos},
          open(D + "chaves_produtos.json", "w"), ensure_ascii=False, indent=1)
json.dump(conf, open(D + "conferencia.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(conf["resumo"], ensure_ascii=False))
