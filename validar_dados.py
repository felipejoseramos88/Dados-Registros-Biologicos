"""Testes de qualidade dos dados antes de a plataforma recebê-los.

Roda no workflow de cruzamento, depois de montar o recorte da aba Registros. Compara cada base com a versão já
gravada no repositório (HEAD) e confere formato, integridade do de-para e tamanho das partes. Resultado em
dados/validacao.json, com status "ok", "alerta" ou "falha".

Em "falha", o workflow devolve dados/painel, dados/painel_registros.json, o de-para e a fila consolidada à última versão
boa (a plataforma continua com os dados anteriores, todos da mesma data), grava só o validacao.json e termina com erro
(o GitHub avisa por e-mail quem mantém o repositório). Em "alerta", os dados seguem e o aviso fica registrado.
"""
import json, os, re, subprocess, sys, datetime

D = "dados/"
DATA = re.compile(r"^\d{2}/\d{2}/\d{4}$")
res = []

def ok(nome, det=""): res.append({"verificacao": nome, "status": "ok", "detalhe": det})
def alerta(nome, det): res.append({"verificacao": nome, "status": "alerta", "detalhe": det})
def falha(nome, det): res.append({"verificacao": nome, "status": "falha", "detalhe": det})

def atual(arq):
    try: return json.load(open(D + arq, encoding="utf-8"))
    except FileNotFoundError: return None
def anterior(arq):
    try: return json.loads(subprocess.run(["git", "show", f"HEAD:{D}{arq}"], capture_output=True, text=True, check=True).stdout)
    except Exception: return None

# 1. todo arquivo JSON de dados/ precisa abrir
quebrados = []
for raiz, _, nomes in os.walk(D):
    for nm in nomes:
        if nm.endswith(".json"):
            try: json.load(open(os.path.join(raiz, nm), encoding="utf-8"))
            except Exception as e: quebrados.append(f"{os.path.join(raiz, nm)}: {e}")
falha("Arquivos JSON válidos", "; ".join(quebrados)) if quebrados else ok("Arquivos JSON válidos")

# 2. quedas bruscas em relação à última versão gravada
METRICAS = [
    ("dou_registros_cgaa.json", "registros concedidos no Diário Oficial", lambda d: len(d.get("concedidos", [])), 0.02, "falha"),
    ("dou_registros_cgaa.json", "pedidos de registro no Diário Oficial", lambda d: len(d.get("pedidos", [])), 0.02, "falha"),
    ("mapa_registros_concedidos_bio.json", "produtos da planilha de registros do MAPA", lambda d: len(d.get("produtos", [])), 0.05, "falha"),
    ("mapa_filas_cgaa.json", "itens das filas conjuntas da CGAA", lambda d: len(d.get("itens", [])), 0.30, "falha"),
    ("agrofit_bio.json", "biológicos no Agrofit", lambda d: d.get("biologicos") or 0, 0.10, "falha"),
    ("sipeagro_produtos_bio.json", "produtos no SIPEAGRO", lambda d: len(d.get("produtos", [])), 0.10, "alerta"),
    ("depara_registros.json", "vínculos do de-para pelo número do processo", lambda d: d.get("resumo", {}).get("regras", {}).get("processo", 0), 0.10, "falha"),
    ("cnpj_vistos.json", "empresas com CNPJ vistas nas fontes oficiais", lambda d: d.get("raizes", 0), 0.10, "alerta"),
]
for arq, nome, f, lim, nivel in METRICAS:
    a, b = atual(arq), anterior(arq)
    if a is None: alerta(f"Volume · {nome}", f"{arq} ausente"); continue
    va = f(a)
    if b is None: ok(f"Volume · {nome}", f"{va} (sem versão anterior para comparar)"); continue
    vb = f(b)
    if vb and va < vb * (1 - lim):
        (falha if nivel == "falha" else alerta)(f"Volume · {nome}", f"caiu de {vb} para {va} (limite de queda {int(lim*100)}%)")
    else:
        ok(f"Volume · {nome}", f"{vb} → {va}")

# 2b. leitura completa dos atos do Diário Oficial: itens do texto x itens lidos, ato por ato
dou = atual("dou_registros_cgaa.json") or {}
NOME_ATO = {"concessao": "registros concedidos", "pedido": "pedidos de registro", "pos_registro": "pós-registro"}
zerados, faltam, lidos, no_texto = [], [], 0, 0
for a in dou.get("atos", []):
    if a.get("tipo") not in ("concessao", "pedido"): continue
    t, l = a.get("itensTexto") or 0, a.get("itensLidos") or 0
    lidos += min(l, t); no_texto += t
    rot = f"ato {a['ato']} de {a['publicacao']} ({NOME_ATO[a['tipo']]}): {l} de {t} itens"
    if not l: zerados.append(rot)
    elif l < t: faltam.append(rot)
if zerados: falha("Leitura dos atos do Diário Oficial", "ato lido com zero itens · " + "; ".join(zerados))
elif faltam: alerta("Leitura dos atos do Diário Oficial", "; ".join(faltam))
else: ok("Leitura dos atos do Diário Oficial", f"{lidos} de {no_texto} itens de registros e pedidos lidos")

# 3. formato das datas
erros = []
for c in dou.get("concedidos", []):
    if not DATA.match(c.get("publicacao", "")): erros.append(f"concedido {c.get('registro')}: publicação '{c.get('publicacao')}'")
for p in dou.get("pedidos", []):
    if not DATA.match(p.get("publicacao", "")): erros.append(f"pedido {p.get('processo')}: publicação '{p.get('publicacao')}'")
for p in (atual("mapa_registros_concedidos_bio.json") or {}).get("produtos", []):
    if p.get("aprovacao") and not DATA.match(p["aprovacao"]): erros.append(f"planilha {p.get('registro')}: aprovação '{p['aprovacao']}'")
falha("Datas no formato dd/mm/aaaa", "; ".join(erros[:10]) + (f" … e mais {len(erros)-10}" if len(erros) > 10 else "")) if erros else ok("Datas no formato dd/mm/aaaa")

# 4. integridade do de-para
dp, fila = atual("depara_registros.json"), atual("ibama_fila_processos.json")
if dp and fila:
    probs = []
    if len(dp.get("itens", [])) != len(fila.get("pendentes", [])):
        probs.append(f"{len(dp['itens'])} itens no de-para para {len(fila['pendentes'])} pedidos na fila")
    if dp.get("lidoIbama") != fila.get("lidoEm"):
        probs.append(f"de-para feito sobre a leitura do Ibama de {dp.get('lidoIbama')}, fila de {fila.get('lidoEm')}")
    regs, etapas = {}, {}
    for x in dp.get("itens", []):
        if x[7]: regs.setdefault(x[7].lstrip("0"), []).append(x[0])
    for x in dp.get("registrados", []):
        if not x[6] or not x[7]: probs.append(f"{x[0]} contado como registrado sem número ou fonte do registro")
        else: regs.setdefault(x[6].lstrip("0"), []).append(x[3] or x[4])
    dup = {r: k for r, k in regs.items() if len(k) > 1}
    if dup: probs.append("mesmo registro ligado a mais de um pedido: " + "; ".join(f"{r} ({', '.join(k)})" for r, k in list(dup.items())[:5]))
    # um pedido não pode estar em duas linhas: cada processo, do Ibama ou do MAPA, aparece uma vez
    for r in fila.get("pendentes", []):
        for p in {r[6], r[8]} - {""}: etapas.setdefault(p, []).append(f"{r[1]} ({r[0]})")
    for r in fila.get("registrados", []):
        for p in {r[3], r[5]} - {""}: etapas.setdefault(p, []).append(f"{r[0]} (registrado)")
    for r in fila.get("encerrados", []): etapas.setdefault(r[3], []).append(f"{r[0]} (encerrado)")
    rep = {p: v for p, v in etapas.items() if len(v) > 1}
    if rep: probs.append("processo em mais de uma linha da fila: " + "; ".join(f"{p}: {', '.join(v)}" for p, v in list(rep.items())[:5]))
    falha("Integridade do de-para", " · ".join(probs)) if probs else ok("Integridade do de-para",
        f"{len(dp['itens'])} pedidos e {len(dp.get('registrados', []))} já registrados na consolidação, sem registro nem processo repetido")
else:
    falha("Integridade do de-para", "depara_registros.json ou ibama_fila_processos.json ausente")

# 4b. leitura do painel do Ibama aplicada e conferida
pi = atual("ibama_painel.json")
if pi and fila:
    probs = []
    for nome, f in pi.get("filas", {}).items():
        c = {}
        for r in f.get("linhas", []): c[r[3]] = c.get(r[3], 0) + 1
        if f.get("contagensGrafico") and c != f["contagensGrafico"]:
            probs.append(f"{nome}: linhas {c} diferentes do gráfico do painel {f['contagensGrafico']}")
        if len(f.get("linhas", [])) != f.get("total"): probs.append(f"{nome}: total {f.get('total')} e {len(f.get('linhas', []))} linhas")
    if fila.get("lidoEm") != pi.get("lidoEm"):
        probs.append(f"fila consolidada de {fila.get('lidoEm')} e leitura do painel de {pi.get('lidoEm')} (montar_fila_ibama.py não aplicado)")
    falha("Leitura do painel do Ibama", " · ".join(probs)) if probs else ok("Leitura do painel do Ibama", f"lida em {pi.get('lidoEm')}")

# 5. partes da plataforma
base = atual("painel/registros_base.json")
if base:
    probs = []
    for tipo, n in (base.get("partes") or {}).items():
        for i in range(1, n + 1):
            arq = f"painel/registros_{tipo}_{i}.json"
            p = atual(arq)
            if p is None: probs.append(f"{arq} ausente"); continue
            if p.get("geradoEm") != base.get("geradoEm"): probs.append(f"{arq} com geradoEm diferente")
            if os.path.getsize(D + arq) > 250_000: probs.append(f"{arq} com mais de 250 KB")
    if os.path.getsize(D + "painel/registros_base.json") > 250_000: probs.append("registros_base.json com mais de 250 KB")
    # a leitura do Ibama e o de-para vão no mesmo arquivo e têm de ser da mesma data
    bf, bd = base.get("fila") or {}, base.get("depara") or {}
    if not bf.get("pendentes"): probs.append("registros_base.json sem a fila consolidada")
    elif bf.get("lidoEm") != bd.get("lidoIbama"): probs.append(f"fila lida em {bf.get('lidoEm')} e de-para feito sobre a leitura de {bd.get('lidoIbama')}")
    falha("Partes da aba Registros", " · ".join(probs)) if probs else ok("Partes da aba Registros", f"geradoEm {base.get('geradoEm')}")
else:
    falha("Partes da aba Registros", "registros_base.json ausente")

# 6. duplicidade de registros concedidos (aviso)
vistos, dups = {}, []
for c in dou.get("concedidos", []):
    k = (c.get("registro"), c.get("marca"))
    if k in vistos and vistos[k] != c.get("ato"): dups.append(f"{k[1]} reg. {k[0]} nos atos {vistos[k]} e {c.get('ato')}")
    vistos[k] = c.get("ato")
alerta("Registros repetidos no Diário Oficial", "; ".join(dups[:5])) if dups else ok("Registros repetidos no Diário Oficial")

status = "falha" if any(r["status"] == "falha" for r in res) else "alerta" if any(r["status"] == "alerta" for r in res) else "ok"
json.dump({"geradoEm": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3))).strftime("%d/%m/%Y %Hh%M"),
           "status": status, "verificacoes": res}, open(D + "validacao.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for r in res: print(f"[{r['status']}] {r['verificacao']}: {r['detalhe']}")
print("STATUS", status)
sys.exit(1 if status == "falha" else 0)
