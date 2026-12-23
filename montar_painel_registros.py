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
from mapa_filas_painel import mapa_filas
from alvos_registros import resumo as _alvos_resumo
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
conc = sorted([c for c in dou["concedidos"] if c["biologico"] and not c.get("tecnico")] + [c for c in _lac_conc if c["registro"].lstrip("0") not in _regs_dou],
              key=lambda c: (o(c["publicacao"]), c["item"]), reverse=True)
ped = sorted([p for p in dou["pedidos"] if p["biologico"]], key=lambda p: (o(p["publicacao"]), p["item"]), reverse=True)
pl26 = sorted([p for p in pl["produtos"] if p["aprovacao"].endswith("/2026")], key=lambda p: o(p["aprovacao"]), reverse=True)
douAno = {}
for c in conc: douAno[c["publicacao"][-4:]] = douAno.get(c["publicacao"][-4:], 0) + 1
def sub(p):
    s = p["situacaoAtual"]
    if s.startswith("na fila") or s.startswith("distribuído") or s.startswith("pedido"): return "entrando"
    if s == "registrado" and (p.get("registradoEm") or "")[-4:] in ("2025", "2026"): return "registrado"
    return "mercado"
import unicodedata
def curto(s, n):
    s = re.sub(r"\s*(LTDA\.?|S/?A\.?|S\.A\.?|EIRELI|ME|EPP)\b.*$", "", s or "", flags=re.I).strip(" ,.-–")
    s = re.sub(r"\s+-\s+[^-]+/[A-Z]{2}$", "", s)
    return s[:n]
sits = []
def sit(s):
    if s not in sits: sits.append(s)
    return sits.index(s)
BIO = re.compile(r"Bacillus|Trichoderma|Beauveria|Metarhizium|Cordyceps|Isaria|Purpureocillium|Pochonia|Paecilomyces|Pseudomonas|"
                 r"Streptomyces|Clonostachys|Chromobacterium|Burkholderia|Bradyrhizobium|Azospirillum|v[íi]rus|baculo|Trichogramma|Cotesia|"
                 r"Neoseiulus|Phytoseiulus|Orius|Steinernema|Heterorhabditis|extrato|óleo|ferom|feromônio|Saccharomyces|Hirsutella|Lecanicillium|"
                 r"Akanthomyces|microb|biol[oó]g|Willaertia|RNA|Melaleuca|Azadirachta|Quillaja|Reynoutria|Ascophyllum|Ecklonia", re.I)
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
    GEN = re.compile(r"Bacillus|Trichoderma|Beauveria|Metarhizium|Cordyceps|Isaria|Purpureocillium|Pochonia|Paecilomyces|Pseudomonas|"
                     r"Streptomyces|Clonostachys|Chromobacterium|Burkholderia|baculov|Trichogramma|Cotesia|Neoseiulus|Phytoseiulus|Steinernema|"
                     r"Heterorhabditis|Hirsutella|Lecanicillium|Akanthomyces|agente microbiológico|agente biológico de controle", re.I)
    B = [p for p in P if p["registro"].lstrip("0") in bios or GEN.search(p["produto"] + " " + p["resumo"])]
    B.sort(key=lambda p: (o(p["publicacao"]), -p["item"]), reverse=True)
    tipos = {}
    for p in B: tipos[p["tipo"]] = tipos.get(p["tipo"], 0) + 1
    return {"total": len(P), "atos": len({p["ato"] for p in P}), "porTipo": dict(sorted(tipos.items(), key=lambda kv: -kv[1])),
            "bio": [[p["publicacao"], p["tipo"], p["produto"], p["registro"], p["resumo"], p["processo"], p["ato"],
                     tit.get(p["registro"].lstrip("0"), "")] for p in B]}

def _fila():
    """Fila consolidada Ibama x MAPA, para a plataforma usar quando for mais nova que a que a página traz."""
    if not __import__("os").path.exists(D + "ibama_fila_processos.json"): return None
    f = L("ibama_fila_processos.json"); p = f.get("painel") or {}
    return {"lidoEm": f["lidoEm"], "fontes": f["fontes"], "colunas": f["colunas"], "etapas": f["etapas"],
            "pendentes": f["pendentes"], **{k: v for k, v in p.items() if k not in ("lidoEm", "filas")},
            "painelIbama": p.get("filas"), "mudancas": f.get("mudancas"), "leituras": (f.get("leituras") or [])[-12:]}


snap = {
 "versao": 1, "geradoEm": conf["geradoEm"],
 "dou": {"lidoAte": br(per[-1]) if per else "", "desde": br(per[0]) if per else "",
         "atos": [a for a in dou["atos"] if a["tipo"] in ("concessao", "pedido")],
         "concedidos": [[c["publicacao"], c["ato"], c["registro"], c["marca"], c["titular"], c["agente"], c["processo"]] for c in conc],
         "pedidos": [[p["publicacao"], p["protocolo"], p["requerente"], p["marca"], p["ingrediente"][:140], p["classe"], p["processo"], p["ato"]] for p in ped]},
 "planilha": {"arquivoDe": pl["arquivoDe"], "ultimoRegistro": pl["ultimoRegistro"], "porAno": pl["porAno"],
              "ano2026": [[p["aprovacao"], p["registro"], p["marca"], p["empresa"], p["ingrediente"][:120], p["processo"], p["dias"]] for p in pl26]},
 "douAno": douAno,
 "filas": {"lidoEm": fi["lidoEm"], "resumo": fi["resumo"]},
 "mapaFilas": mapa_filas(fi),
 "alvos": _alvos_compacto(conc),
 "depara": ({k: dp.get(k) for k in ("lidoIbama", "regras", "resumo", "divergencias", "ambiguos", "colunas", "pedidosSemFila")} if dp else None),
 "lacuna": ({k: lac[k] for k in ("periodo", "conferidoEm", "metodo", "resultado")} | {"novos": len(_lac_conc)}) if lac else None,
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
LIM = 55000
def partes(lista, nome):
    blocos, atual = [], []
    for item in lista:
        atual.append(item)
        if len(json.dumps(atual, ensure_ascii=False, separators=(",", ":")).encode()) > LIM:
            atual.pop(); blocos.append(atual); atual = [item]
    if atual: blocos.append(atual)
    for i, b in enumerate(blocos, 1):
        json.dump({"geradoEm": snap["geradoEm"], "parte": i, "itens": b}, open(D + f"painel/registros_{nome}_{i}.json", "w"),
                  ensure_ascii=False, separators=(",", ":"))
    return len(blocos)
pos = snap["posRegistro"]
pos_bio = [x[:4] + [x[4][:300]] + x[5:] for x in pos["bio"]]
base = {k: v for k, v in snap.items() if k not in ("indice", "posRegistro", "fila")}
if snap["fila"]: base["fila"] = {k: v for k, v in snap["fila"].items() if k != "pendentes"}
base["posRegistro"] = {k: v for k, v in pos.items() if k != "bio"}
base["dou"] = {k: v for k, v in snap["dou"].items() if k != "pedidos"}
base["partes"] = {"indice": partes(snap["indice"], "indice"), "pos": partes(pos_bio, "pos"),
                  "depara": partes(dp["itens"] if dp else [], "depara"), "pedidos": partes(snap["dou"]["pedidos"], "pedidos"),
                  "fila": partes(snap["fila"]["pendentes"] if snap["fila"] else [], "fila")}
b = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
if len(b.encode()) > LIM:
    raise SystemExit(f"parte base grande demais: {len(b.encode())} bytes")
open(D + "painel/registros_base.json", "w").write(b)
open(sys.argv[2] if len(sys.argv) > 2 else D + "painel_registros.json", "w").write(s)
print(len(s), "bytes ·", len(conc), "concedidos ·", len(ped), "pedidos ·", len(pl26), "planilha 2026 ·", len(idx), "produtos", "· DOU até", snap["dou"]["lidoAte"])
