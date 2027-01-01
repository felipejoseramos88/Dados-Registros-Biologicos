"""Monta dados/painel_registros.json: o recorte que a aba Registros da plataforma usa (Diário Oficial, planilha
de registros do MAPA, filas CGAA, conferência e índice de busca da tabela de chaves). Roda depois do cruzamento."""
import json, sys, re
D = sys.argv[1] if len(sys.argv) > 1 else "dados/"
def L(n): return json.load(open(D + n))
def o(d):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", d or ""); return f"{m.group(3)}{m.group(2)}{m.group(1)}" if m else ""
dou, bruto = L("dou_registros_cgaa.json"), L("dou_atos_cgaa_bruto.json")
pl, conf, ch = L("mapa_registros_concedidos_bio.json"), L("conferencia.json"), L("chaves_produtos.json")
fi = L("mapa_filas_cgaa.json")
from identidade import AGENTES
from mapa_filas_painel import mapa_filas
from alvos_registros import resumo as _alvos_resumo
import blocos_registros as blocos
from blocos_sipeagro_anvisa import anvisa, inoculantes
from identidade import Empresas
from resumo_registros import registros
dp = json.load(open(D + "depara_registros.json")) if __import__("os").path.exists(D + "depara_registros.json") else None
def _alvos_compacto(cc):
    r = _alvos_resumo(cc)
    r["semAlvo"] = [c["registro"] for c in cc if not __import__("alvos_registros").alvos_do_texto(c.get("indicacao"))]
    r["alvos"] = [[a, comum, classe, nreg, [x[0] for x in regs]] for a, comum, classe, nreg, regs in r["alvos"]]
    return r
per = bruto.get("periodo") or []
br = lambda s: "/".join(reversed(s.split("-"))) if s else ""
import os as _os
lac = L("dou_registros_lacuna.json") if _os.path.exists(D + "dou_registros_lacuna.json") else None
_lac_conc = [c for c in (lac or {}).get("concedidos", []) if c["biologico"] and not c.get("tecnico")]
_regs_dou = {c["registro"].lstrip("0") for c in dou["concedidos"]}
# quando a planilha do MAPA alcançar um registro já lido no Diário Oficial, ele conta uma vez só, pela planilha
_regs_pl = {re.sub(r"\D", "", p["registro"]).lstrip("0") for p in pl["produtos"]}
# o Diário Oficial não traz o tipo do produto. Quando a planilha chega e classifica o registro como PF ou PFN, ele deixa de contar como biológico
_nao_bio = pl.get("naoBiologicos") or {}
# biológicos publicados no Diário Oficial, estejam ou não na planilha: base dos alvos, que só o Diário Oficial informa
dou_bio = [c for c in dou["concedidos"] if c["biologico"] and not c.get("tecnico") and c["registro"].lstrip("0") not in _nao_bio]
conc = sorted([c for c in dou_bio if c["registro"].lstrip("0") not in _regs_pl]
              + [c for c in _lac_conc if c["registro"].lstrip("0") not in _regs_dou | _regs_pl | set(_nao_bio)],
              key=lambda c: (o(c["publicacao"]), c["item"]), reverse=True)
ped = sorted([p for p in dou["pedidos"] if p["biologico"]], key=lambda p: (o(p["publicacao"]), p["item"]), reverse=True)
# registros da planilha listados um a um: os do ano atual e os do anterior, a partir de 2026 (antes disso vai só a contagem por ano)
ANO = int(conf["geradoEm"][6:10])
pl_ano = {a: L for a, L in ((a, sorted([p for p in pl["produtos"] if p["aprovacao"].endswith(f"/{a}")], key=lambda p: o(p["aprovacao"]), reverse=True))
                            for a in range(max(2026, ANO - 1), ANO + 1)) if L}
douAno = {}
for c in conc: douAno[c["publicacao"][-4:]] = douAno.get(c["publicacao"][-4:], 0) + 1
def sub(p):
    s = p["situacaoAtual"]
    if s.startswith("na fila") or s.startswith("distribuído") or s.startswith("pedido"): return "entrando"
    ano = (p.get("registradoEm") or "")[-4:]
    if s == "registrado" and ano.isdigit() and ano >= "2025": return "registrado"
    return "mercado"
import unicodedata
def curto(s, n):
    s = re.sub(r"(?:\s+|,\s*)(LTDA\.?|S/?A\.?|S\.A\.?|EIRELI|ME|EPP)\b.*$", "", s or "", flags=re.I).strip(" ,.-–")
    s = re.sub(r"\s+-\s+[^-]+/[A-Z]{2}$", "", s)
    return s[:n]
sits = []
def sit(s):
    if s not in sits: sits.append(s)
    return sits.index(s)
BIO = re.compile(AGENTES + r"|Bradyrhizobium|Azospirillum|v[íi]rus|baculo|extrato|óleo|ferom|feromônio|microb|biol[oó]g|RNA|Ascophyllum|Ecklonia", re.I)
def bio(p):
    so_alvo = all("Inclusão de Alvo" in e["situacao"] for e in p["etapas"])
    return not so_alvo or bool(BIO.search(p["agente"] + " " + " ".join(p["marcas"])))
ch["produtos"] = [p for p in ch["produtos"] if bio(p)]
idx = [[p["id"], " / ".join(dict.fromkeys(m.strip() for m in p["marcas"]))[:70], curto((p["empresas"] or [""])[0], 40), p["agente"][:60],
        sit(p["situacaoAtual"]), p["dataSituacao"], p["registro"] if isinstance(p["registro"], str) else ", ".join(p["registro"]),
        sub(p)[0]] + ([1] if p["nivel"] == "B" else []) for p in ch["produtos"]]
def pos_reg():
    bios, tit = set(), {}
    try:
        ag = L("agrofit_bio_produtos.json"); ci = ag["colunas"].index("titular")
        for p in ag["produtos"]:
            k = str(p[0]).lstrip("0"); bios.add(k)
            tit[k] = re.sub(r"\s*[-–]\s*[^-–]*/[A-Z]{2}.*$|\s+(Ltda|S/?A|S\.A\.).*$", "", p[ci], flags=re.I).strip(" .,")
    except Exception:
        pass
    for p in pl["produtos"]:
        tit.setdefault(re.sub(r"\D", "", p["registro"]).lstrip("0"), p["empresa"])
    for c in dou["concedidos"]:
        tit[c["registro"].lstrip("0")] = re.sub(r"\s+(Ltda|S/?A|S\.A\.|Ind[úu]stria).*$", "", c["titular"], flags=re.I).strip(" .,")
    bios |= {re.sub(r"\D", "", p["registro"]).lstrip("0") for p in pl["produtos"]}
    bios |= {c["registro"].lstrip("0") for c in dou["concedidos"] if c["biologico"]}
    P = dou.get("posRegistro", [])
    GEN = re.compile(AGENTES + r"|agente microbiológico|agente biológico de controle", re.I)
    B = [p for p in P if p["registro"].lstrip("0") in bios or GEN.search(p["produto"] + " " + p["resumo"])]
    B.sort(key=lambda p: (o(p["publicacao"]), -p["item"]), reverse=True)
    tipos = {}
    for p in B: tipos[p["tipo"]] = tipos.get(p["tipo"], 0) + 1
    return {"total": len(P), "atos": len({p["ato"] for p in P}), "porTipo": dict(sorted(tipos.items(), key=lambda kv: -kv[1])),
            "bio": [[p["publicacao"], p["tipo"], p["produto"], p["registro"], p["resumo"], p["processo"], p["ato"],
                     tit.get(p["registro"].lstrip("0"), "")] for p in B]}

# empresa de cada petição da Anvisa (coleta_anvisa_empresas.py) e petição de cada pedido em andamento (ligar_anvisa.py)
ANV_EMP = L("anvisa_empresas.json") if _os.path.exists(D + "anvisa_empresas.json") else None
ANV_DEP = L("depara_anvisa.json") if _os.path.exists(D + "depara_anvisa.json") else None
COL_ANVISA = ["situacao", "posicao", "processo", "entrada", "publicacao", "regra", "peticoes"]


def _com_anvisa():
    """Acrescenta ao de-para, só nos pedidos em andamento, a situação na Anvisa ou o motivo de ela não ser conhecida."""
    if not (dp and ANV_DEP): return
    C = {c: i for i, c in enumerate(ANV_DEP["colunas"])}
    por_chave = {r[C["chave"]]: [r[C[c]] for c in COL_ANVISA] for r in ANV_DEP["pedidos"]}
    for x in dp["itens"]:
        if not x[5] and not x[16] and x[0] in por_chave: x += por_chave[x[0]]
    for p in dp["pedidosSemFila"]:
        if p[6] in por_chave: p += por_chave[p[6]]
    dp["colunas"] = dp["colunas"] + ["anvisa" + c[0].upper() + c[1:] for c in COL_ANVISA]
    dp["anvisa"] = {"filaDe": ANV_DEP["filaDe"], "arquivoDe": ANV_DEP["arquivoDe"], "diarioAte": ANV_DEP.get("diarioAte", ""), "resumo": ANV_DEP["resumo"], "regras": ANV_DEP["regras"]}


_com_anvisa()
# registros da planilha do MAPA e do Diário Oficial somados: ranking, grupos, meses e tempo de tramitação
SOMA = registros(pl["produtos"], conc, L("agrofit_bio_produtos.json"), Empresas(D), br(per[-1]) if per else "")


def _mapa():
    """Resumo da planilha do MAPA com a soma do Diário Oficial. Na virada do ano, enquanto a planilha não traz a aba nova, completa o que a tela
    lê do ano corrente e põe a média geral no ano anterior ao dele."""
    m, ano = L("mapa_registros_resumo.json"), SOMA["ano"]
    todos = m.pop("diasTodos", {}); m.pop("totaisDoMapa", None)   # só para a conferência
    m.setdefault(f"bio{ano}", {"ate": m["atualizadoEm"], "bio": 0, "bioOrg": 0, "total": 0, "pf": 0, "pt": 0})
    if todos.get(str(ano - 1)): m["diasGeral"] = [[f"{ano - 1}, todos os registros", todos[str(ano - 1)]]] + m["diasGeral"][1:]
    return m | {"comDiario": SOMA}


def _tramitacao():
    """Dias entre o protocolo no MAPA e o registro, no ano corrente, com o ano anterior para comparar. Recalculado a cada cruzamento."""
    p, ano = SOMA["prazo"], str(SOMA["ano"])
    return {"ano": SOMA["ano"], **p[ano], "ate": SOMA["ate"], "anterior": {"ano": SOMA["ano"] - 1, **p[str(SOMA["ano"] - 1)]}} if ano in p and str(SOMA["ano"] - 1) in p else {}


def _lista_mapa():
    """Data da lista das filas conjuntas, como o MAPA escreve na página ("atualizada em dd/mm/aaaa")."""
    docs = L("mapa_documentos.json").get("documentos", {}).values()
    return next((d["publicadoEm"] for d in docs if d.get("tipo") == "filas" and d.get("publicadoEm")), "")


def _fila():
    """Fila consolidada Ibama × MAPA. Vai dentro do arquivo base, junto com o de-para feito sobre ela: assim a leitura do
    Ibama e o de-para chegam sempre juntos à plataforma. Os já registrados vão no de-para, com a prova de cada um.
    As uniões e as mudanças do dia ficam só em dados/ibama_fila_processos.json."""
    if not __import__("os").path.exists(D + "ibama_fila_processos.json"): return None
    f = L("ibama_fila_processos.json"); p = f.get("painel") or {}
    planilha, agro = L("ibama_planilha.json"), L("agrofit_bio_produtos.json")
    datas = {"mapa": _lista_mapa(), "dou": br(per[-1]) if per else ""}
    cruz, diverg = blocos.cruzamento(f, dp, fi, datas)
    return {"biocaz": blocos.biocaz(planilha, f, dp, fi, dou, dou["concedidos"] + (lac or {}).get("concedidos", []), pl, agro, datas, L("depara_manual.json").get("notasBiocaz", []),
                                    ANV_DEP, ANV_EMP),
            "ibamaDetalhe": blocos.ibama_detalhe(planilha), "mapaCruzamento": cruz, "divergencias": diverg,
            "posRegistroMapa": blocos.pos_registro_mapa(fi, agro),
            "lidoEm": f["lidoEm"], "colunas": f["colunas"],
            "fontes": f["fontes"] + [f"MAPA · planilha de registros concedidos de {pl['arquivoDe']}", f"MAPA · Agrofit, dados abertos, lido em {agro['lidoEm'][:10]}",
                                     f"Diário Oficial da União, atos da CGAA lidos até {datas['dou']}"], "etapas": f["etapas"],
            "pendentes": f["pendentes"], "encerrados": f.get("encerrados", []), **({"tramitacao": _tramitacao()} if _tramitacao() else {}),
            **{k: v for k, v in p.items() if k not in ("lidoEm", "filas", "tramitacao")}, "leituras": (f.get("leituras") or [])[-12:]}


# inoculantes e biofertilizantes (SIPEAGRO, conferidos com a Embrapa) e fila da Anvisa: o resumo vai no arquivo base e as
# linhas em partes próprias; a plataforma junta os dois
ino, ino_linhas = inoculantes(L("sipeagro_produtos_bio.json"), L("embrapa_inoculantes.json") if _os.path.exists(D + "embrapa_inoculantes.json") else None)
anv = anvisa(L("anvisa_toxicologia_bio.json"), ANV_EMP)
anv_linhas = anv.pop("linhas")

snap = {
 "versao": 1, "geradoEm": conf["geradoEm"],
 "blocos": {"inoculantes": ino, "anvisa": anv, **({"mapa": _mapa()} if _os.path.exists(D + "mapa_registros_resumo.json") else {})},
 "dou": {"lidoAte": br(per[-1]) if per else "", "desde": br(per[0]) if per else "",
         "atos": [a for a in dou["atos"] if a["tipo"] in ("concessao", "pedido")],
         "concedidos": [[c["publicacao"], c["ato"], c["registro"], c["marca"], c["titular"], c["agente"], c["processo"]] for c in conc],
         "pedidos": [[p["publicacao"], p["protocolo"], p["requerente"], p["marca"], p["ingrediente"][:140], p["classe"], p["processo"], p["ato"]] for p in ped]},
 "planilha": {"arquivoDe": pl["arquivoDe"], "ultimoRegistro": pl["ultimoRegistro"], "porAno": pl["porAno"],
              **{f"ano{a}": [[p["aprovacao"], p["registro"], p["marca"], p["empresa"], p["ingrediente"][:120], p["processo"], p["dias"]] for p in L]
                 for a, L in pl_ano.items()}},
 "douAno": douAno,
 "filas": {"lidoEm": fi["lidoEm"], "resumo": fi["resumo"]},
 # atualizadoEm: data que o MAPA escreve na lista; lidoEm: dia em que o arquivo mudou; conferidoEm: última conferência da página
 "mapaFilas": mapa_filas(fi | {"atualizadoEm": _lista_mapa(), "conferidoEm": L("mapa_documentos.json").get("conferidoEm", "")[:10]}),
 "alvos": _alvos_compacto(dou_bio),
 "depara": ({k: dp.get(k) for k in ("lidoIbama", "regras", "resumo", "divergencias", "ambiguos", "parecidos", "colunas",
                                               "pedidosSemFila", "registrados", "colunasRegistrados", "manuais", "anvisa")} if dp else None),
 # a conferência manual do intervalo só interessa enquanto a planilha do MAPA termina antes dele
 "lacuna": ({k: lac[k] for k in ("periodo", "conferidoEm", "metodo", "resultado")} | {"novos": len(_lac_conc)}) if lac and o(pl["ultimoRegistro"]) < o(lac["periodo"][-10:]) else None,
 "conferencia": {k: conf[k] for k in ("resumo", "frescor", "registradoAindaNaFila", "registradoForaDoAgrofit", "pedidoAindaSemFila", "biocaz", "regras")},
 "situacoes": sits, "indice": idx,
 "posRegistro": pos_reg(),
 "fila": _fila(),
 "execucoes": (L("execucoes.json") if __import__("os").path.exists(D + "execucoes.json") else None),
}
s = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))

# partes de até ~55 KB para a base de dados da página (cada documento da base tem limite de tamanho)
import os
os.makedirs(D + "painel", exist_ok=True)
for velho in [n for n in os.listdir(D + "painel") if n.startswith("registros_")]:
    os.remove(D + "painel/" + velho)
LIM = 55000        # partes do índice, do pós-registro, do de-para e dos pedidos
LIM_BASE = 240000  # arquivo base, com a fila consolidada e os já registrados (o documento da base aceita até 256 KB)
FOLGA = int(_os.environ.get("FOLGA_BASE") or 228000)  # acima disso, as linhas da fila saem do arquivo base e vão em partes próprias
def partes(lista, nome, lim=LIM, **junto):
    """Divide a lista em arquivos de até `lim` bytes; `junto` vai no primeiro (dicionários de valores repetidos)."""
    grupos, atual, tam = [], [], 0
    for item in lista:
        t = len(json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode()) + 1
        if atual and tam + t > lim: grupos.append(atual); atual, tam = [], 0
        atual.append(item); tam += t
    if atual: grupos.append(atual)
    for i, b in enumerate(grupos, 1):
        json.dump({"geradoEm": snap["geradoEm"], "parte": i, **(junto if i == 1 else {}), "itens": b}, open(D + f"painel/registros_{nome}_{i}.json", "w"),
                  ensure_ascii=False, separators=(",", ":"))
    return len(grupos)
pos = snap["posRegistro"]
pos_bio = [x[:4] + [x[4][:300]] + x[5:] for x in pos["bio"]]
base = {k: v for k, v in snap.items() if k not in ("indice", "posRegistro")}
base["posRegistro"] = {k: v for k, v in pos.items() if k != "bio"}
base["dou"] = {k: v for k, v in snap["dou"].items() if k != "pedidos"}
base["partes"] = {"indice": partes(snap["indice"], "indice"), "pos": partes(pos_bio, "pos"),
                  "depara": partes(dp["itens"] if dp else [], "depara"), "pedidos": partes(snap["dou"]["pedidos"], "pedidos"),
                  "ino": partes(ino_linhas["itens"], "ino", 110000, dic=ino_linhas["dic"]), "anv": partes(anv_linhas, "anv")}
b = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
if len(b.encode()) > FOLGA and (base["fila"] or {}).get("pendentes"):
    # perto do limite do documento: a plataforma e o app já leem a fila em partes, com o mesmo geradoEm do arquivo base
    base["partes"]["fila"] = partes(base["fila"]["pendentes"], "fila")
    base["fila"] = {k: v for k, v in base["fila"].items() if k != "pendentes"}
    b = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
    print("fila em", base["partes"]["fila"], "partes; arquivo base com", len(b.encode()), "bytes")
if len(b.encode()) > LIM_BASE:
    raise SystemExit(f"parte base grande demais: {len(b.encode())} bytes")
open(D + "painel/registros_base.json", "w").write(b)
open(sys.argv[2] if len(sys.argv) > 2 else D + "painel_registros.json", "w").write(s)
print(len(s), "bytes ·", len(conc), "concedidos ·", len(ped), "pedidos ·", *(f"{len(L)} planilha {a} ·" for a, L in pl_ano.items()), len(idx), "produtos", "· DOU até", snap["dou"]["lidoAte"])
