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
    ("ibama_planilha.json", "pedidos de registro na planilha do Ibama", lambda d: sum(f["total"] for f in d.get("filas", {}).values()), 0.10, "falha"),
    ("agrofit_bio.json", "biológicos no Agrofit", lambda d: d.get("biologicos") or 0, 0.10, "falha"),
    ("sipeagro_produtos_bio.json", "produtos no SIPEAGRO", lambda d: len(d.get("produtos", [])), 0.10, "alerta"),
    ("depara_registros.json", "vínculos do de-para pelo número do processo", lambda d: d.get("resumo", {}).get("regras", {}).get("processo", 0), 0.10, "falha"),
    ("cnpj_vistos.json", "empresas com CNPJ vistas nas fontes oficiais", lambda d: d.get("raizes", 0), 0.10, "alerta"),
    ("anvisa_empresas.json", "petições de registro de biológicos na Anvisa", lambda d: len((d.get("registro") or {}).get("linhas", [])), 0.05, "alerta"),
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
    if a.get("tipo") not in NOME_ATO: continue
    t, l = a.get("itensTexto") or 0, a.get("itensLidos") or 0
    if a["tipo"] == "pos_registro":   # alteração não lida é aviso: não muda registro nem pedido por si
        if l < t or not t: faltam.append(f"ato {a['ato']} de {a['publicacao']} ({NOME_ATO[a['tipo']]}): {l} de {t} itens")
        continue
    lidos += min(l, t); no_texto += t
    rot = f"ato {a['ato']} de {a['publicacao']} ({NOME_ATO[a['tipo']]}): {l} de {t} itens"
    if not l: zerados.append(rot)
    elif l < t: faltam.append(rot)
# ato que outro tornou sem efeito e que deveria estar entre os lidos
inicio = (dou.get("periodo") or [""])[0]
for x in dou.get("atosDesfeitos", []):
    if not x["achado"] and "-".join(x["assinatura"].split("/")[::-1]) >= inicio: faltam.append(f"o ato {x['peloAto']} de {x['em']} torna sem efeito o ato {x['ato']} de {x['assinatura']}, que não foi encontrado")
if zerados: falha("Leitura dos atos do Diário Oficial", "ato lido com zero itens · " + "; ".join(zerados))
elif faltam: alerta("Leitura dos atos do Diário Oficial", "; ".join(faltam))
else: ok("Leitura dos atos do Diário Oficial", f"{lidos} de {no_texto} itens de registros e pedidos lidos; {(dou.get('resumo') or {}).get('semEfeito', 0)} tornados sem efeito por ato posterior e fora da conta")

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
        if x[5] and not (x[7] and x[8] and x[9]): probs.append(f"{x[0]} contado como registrado sem número, fonte ou regra do registro")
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

# 4b. planilha do Ibama aplicada: cada processo dela está em uma linha da fila, e só em uma
pi = atual("ibama_planilha.json")
if pi and fila:
    probs, col = [], {c: i for i, c in enumerate(pi["colunas"])}
    onde = [r[6] for r in fila.get("pendentes", []) if r[6]] + [r[3] for r in fila.get("registrados", []) if r[3]] + [r[3] for r in fila.get("encerrados", [])]
    lidos = [l[col["processo"]] for f in pi["filas"].values() for l in f["linhas"]]
    falta, rep = [p for p in lidos if p not in onde], [p for p in set(onde) if onde.count(p) > 1]
    if falta: probs.append(f"{len(falta)} processos da planilha fora da fila: {', '.join(falta[:5])}")
    if rep: probs.append(f"processos em mais de uma linha: {', '.join(rep[:5])}")
    if fila.get("lidoEm") != pi.get("lidoEm"): probs.append(f"fila de {fila.get('lidoEm')} e planilha lida em {pi.get('lidoEm')} (montar_fila_ibama.py não aplicado)")
    falha("Planilha do Ibama na fila", " · ".join(probs)) if probs else ok("Planilha do Ibama na fila", f"{len(lidos)} pedidos, arquivo de {pi.get('arquivoDe')}, lida em {pi.get('lidoEm')}")
    dias = (datetime.date.today() - datetime.date(*map(int, reversed(pi["lidoEm"].split("/"))))).days
    if dias > 4: alerta("Planilha do Ibama em dia", f"última leitura há {dias} dias, em {pi['lidoEm']}")
    else: ok("Planilha do Ibama em dia", f"lida em {pi['lidoEm']}")
elif fila: falha("Planilha do Ibama na fila", "ibama_planilha.json ausente")

# 4c. visão por produto da BioCAZ: todo pedido da empresa que está aberto numa fonte tem de aparecer nela, pelo número do processo
base = atual("painel/registros_base.json")
if pi and base and fila:
    eh, fim = re.compile(r"\bbio\s?caz\b", re.I), {"Concluído", "Indeferido", "Cancelado"}
    # pedidos já decididos: registro ou cancelamento publicado, pelo processo do MAPA ou pelo pedido do Ibama ligado a ele
    feitos = {c["processo"] for c in dou.get("concedidos", [])} | {p["processo"] for p in (atual("mapa_registros_concedidos_bio.json") or {}).get("produtos", [])} \
        | {p["processo"] for p in dou.get("pleitos", []) if p.get("tipo") == "Cancelamento"} | {x[0] for x in (dp or {}).get("itens", []) if x[5] or x[16]} \
        | {x for r in (dp or {}).get("registrados", []) for x in (r[3], r[4])} | {x for r in fila.get("encerrados", []) for x in (r[3], r[6])}
    esperados = {l[4]: f"{l[1]}, planilha do Ibama" for f in [*pi["filas"].values(), pi["posRegistro"]] for l in f["linhas"] if (eh.search(l[2]) or eh.search(l[1])) and l[3] not in fim}
    esperados |= {x["processo"]: f"{x['marca']}, filas do MAPA" for x in (atual("mapa_filas_cgaa.json") or {}).get("itens", []) if eh.search(x["empresa"]) and x["status"] != "Cancelado pela empresa"}
    esperados |= {p["processo"]: f"{p['marca']}, Diário Oficial" for p in dou.get("pedidos", []) if p.get("biologico") and eh.search(p["requerente"])}
    bz = (base.get("fila") or {}).get("biocaz") or {}
    tem, nomes = {x[5] for x in bz.get("processos", [])}, sorted({x[0] for x in bz.get("processos", [])})
    falta, vazios = [f"{v} ({p})" for p, v in esperados.items() if p and p not in tem | feitos], [x[0] for x in bz.get("processos", []) if not x[5]]
    if falta or vazios: falha("Produtos BioCAZ na visão por produto", "; ".join(([f"faltam {', '.join(falta)}"] if falta else []) + ([f"sem número de processo: {', '.join(vazios)}"] if vazios else [])))
    else: ok("Produtos BioCAZ na visão por produto", ", ".join(nomes) or "nenhum pedido em andamento")

# 4c2. registros do ano atual e do anterior (a partir de 2026): todos os da planilha do MAPA e do Diário Oficial na lista da plataforma
if base:
    num, plan = (lambda v: re.sub(r"\D", "", str(v)).lstrip("0")), base.get("planilha") or {}
    nao_bio = (atual("mapa_registros_concedidos_bio.json") or {}).get("naoBiologicos") or {}   # a planilha do MAPA classifica como PF ou PFN
    anos = {str(a) for a in range(max(2026, int(base["geradoEm"][6:10]) - 1), int(base["geradoEm"][6:10]) + 1)}
    lista = {num(x[1]) for k, L in plan.items() if re.fullmatch(r"ano\d{4}", k) for x in L} | {num(x[2]) for x in (base.get("dou") or {}).get("concedidos", [])}
    esperados = {num(p["registro"]): p["marca"] for p in (atual("mapa_registros_concedidos_bio.json") or {}).get("produtos", []) if p["aprovacao"][-4:] in anos} \
        | {num(c["registro"]): c["marca"] for c in dou.get("concedidos", []) + (atual("dou_registros_lacuna.json") or {}).get("concedidos", [])
           if c["biologico"] and not c.get("tecnico") and c["publicacao"][-4:] in anos and num(c["registro"]) not in nao_bio}
    falta = [f"{m} ({r})" for r, m in esperados.items() if r not in lista]
    demais = sorted({f"{c['marca']} ({nao_bio[num(c['registro'])]})" for c in dou.get("concedidos", []) if c["biologico"] and not c.get("tecnico") and num(c["registro"]) in nao_bio})
    sobra = sorted(lista & set(nao_bio))
    if falta or sobra: falha("Registros do ano na lista", "; ".join(([f"{len(falta)} fora da plataforma: {', '.join(falta[:6])}"] if falta else []) + ([f"na lista de biológicos, mas de outro tipo na planilha do MAPA: {', '.join(sobra[:6])}"] if sobra else [])))
    else: ok("Registros do ano na lista", f"{len(esperados)} registros de {' e '.join(sorted(anos))}" + (f"; fora da conta de biológicos pelo tipo na planilha do MAPA: {', '.join(demais)}" if demais else ""))

# 4d. inoculantes, biofertilizantes e Anvisa: nada fica de fora entre a fonte e a plataforma
sip, anv = atual("sipeagro_produtos_bio.json"), atual("anvisa_toxicologia_bio.json")
if base and sip and anv:
    bl, probs = base.get("blocos") or {}, []
    def itens(tipo): return [x for i in range(1, (base.get("partes") or {}).get(tipo, 0) + 1) for x in (atual(f"painel/registros_{tipo}_{i}.json") or {}).get("itens", [])]
    li, la = itens("ino"), itens("anv")
    if {x[5] for x in li} != {p["registro"] for p in sip["produtos"]}: probs.append(f"SIPEAGRO com {len(sip['produtos'])} produtos e plataforma com {len(li)}")
    if len(la) != len(anv["peticoes"]): probs.append(f"Anvisa com {len(anv['peticoes'])} petições e plataforma com {len(la)}")
    if probs: falha("Inoculantes e Anvisa", " · ".join(probs))
    else: ok("Inoculantes e Anvisa", f"{len(li)} produtos do SIPEAGRO lidos em {sip['lidoEm']} e {len(la)} petições da Anvisa até {bl['anvisa']['ultimoMes']}")
    # empresa de cada petição da Anvisa e petições da BioCAZ na visão por produto
    emp = atual("anvisa_empresas.json")
    if emp:
        sem = [p["processo"] for p in anv["peticoes"] if f"{p['processo']}|{p['expediente']}" not in emp["peticoes"]]
        soltas = (((base.get("fila") or {}).get("biocaz") or {}).get("anvisa") or {}).get("semProduto") or []
        avisos = ([f"{len(sem)} petições sem empresa: {', '.join(sem[:4])}"] if sem else []) + ([f"petições da BioCAZ sem produto identificado: {', '.join(soltas)}"] if soltas else [])
        if avisos: alerta("Empresas das petições da Anvisa", " · ".join(avisos))
        else: ok("Empresas das petições da Anvisa", f"{len(anv['peticoes'])} petições com empresa, arquivo de {emp['arquivoDe']}")
    rm, reg_mapa = bl.get("mapa"), atual("mapa_registros_concedidos_bio.json")
    if rm and reg_mapa:
        pares = {str(a): v for a, v in rm["bioAno"]}
        dif = [a for a, v in pares.items() if v != reg_mapa["porAno"].get(a)]
        tot = {str(a): v for a, v in rm["totalAno"]}
        # os totais por ano que o MAPA escreve na aba Resumo da própria planilha têm de ser os da leitura linha a linha
        oficial, lidos_ano = (atual("mapa_registros_resumo.json") or {}).get("totaisDoMapa") or {}, {"total": tot, "bio": reg_mapa["porAno"]}
        fora = [f"{k} de {a}: {v} no MAPA e {lidos_ano[k][a]} lidos" for k in lidos_ano for a, v in oficial.get(k, {}).items() if a in lidos_ano[k] and lidos_ano[k][a] != v]
        if rm["arquivo"] != reg_mapa["arquivo"] or dif or any(pares[a] > tot.get(a, 0) for a in pares): falha("Resumo da planilha do MAPA", f"não bate com a lista de registros ({', '.join(dif) or rm['arquivo']})")
        elif fora: alerta("Resumo da planilha do MAPA", f"{rm['arquivo']}: totais diferentes dos da aba Resumo: {'; '.join(fora[:5])}")
        else: ok("Resumo da planilha do MAPA", f"{rm['arquivo']}, {sum(pares.values())} biológicos de {sum(tot.values())} registros desde {rm['bioAno'][0][0]}" + (", iguais aos totais que o MAPA publica na planilha" if oficial else ""))
    novos = bl["inoculantes"].get("aClassificar") or []
    if novos: alerta("Componentes do SIPEAGRO sem classificação", f"{len(novos)} fora das tabelas de blocos_sipeagro_anvisa.py: {', '.join(novos[:6])}")
elif base: falha("Inoculantes e Anvisa", "sipeagro_produtos_bio.json ou anvisa_toxicologia_bio.json ausente")

# 4e. situação na Anvisa dos pedidos em andamento: a regra tem de acertar nos produtos já registrados e nos nomes publicados pela Anvisa,
# e a tela tem de mostrar o mesmo na lista e nos cards da BioCAZ
da = atual("depara_anvisa.json")
if base and da and dp:
    probs, r, c = [], da["resumo"], {x: i for i, x in enumerate(da["colunas"])}
    pv = r["prova"]
    pct = {k: 100 * pv[k]["coerentes"] / pv[k]["registrados"] if pv[k]["registrados"] else 100 for k in ("par", "grupo")}
    for k, v in pct.items():
        if v < 97: probs.append(f"só {v:.1f}% das ligações da regra {k} combinam com a data do registro ({pv[k]['coerentes']} de {pv[k]['registrados']})")
    if pv["nomeOficial"]["errados"]: probs.append("produto diferente do publicado pela Anvisa: " + "; ".join(f"{p}, {m} e não {x}" for p, m, x in pv["nomeOficial"]["errados"]))
    # pelo nome publicado, o mesmo pedido pode aparecer nas duas listas (Ibama e só MAPA); pelas datas, a petição é de um pedido só
    linhas_par = [x[c["processo"]] for x in da["pedidos"] if x[c["processo"]] and not x[c["regra"]].startswith("nome")]
    if len(linhas_par) != len(set(linhas_par)): probs.append("uma petição ligada a mais de um pedido")
    vivos = {x[0] for x in dp["itens"] if not x[5] and not x[16]}
    na_tela = {x[0]: x[22:] for i in range(1, base["partes"]["depara"] + 1) for x in (atual(f"painel/registros_depara_{i}.json") or {}).get("itens", []) if len(x) > 22}
    if vivos != set(na_tela): probs.append(f"{len(vivos)} pedidos em andamento e {len(na_tela)} com a coluna da Anvisa")
    if da["filaDe"] != (anv or {}).get("lidoEm"): probs.append(f"ligação feita com a fila de {da['filaDe']}, e a fila atual é de {(anv or {}).get('lidoEm')}")
    bz_lista = {x[c["processo"]] for x in da["pedidos"] if re.search(r"\bbio\s?caz\b", x[c["empresa"]], re.I) and x[c["etapa"]] != "encerrado" and x[c["processo"]]}
    bz_cards = {x[5] for x in ((base.get("fila") or {}).get("biocaz") or {}).get("processos", []) if x[2].startswith("Anvisa") and x[5]}
    if bz_lista - bz_cards: probs.append(f"petição da BioCAZ na lista e fora dos cards: {', '.join(sorted(bz_lista - bz_cards))}")
    if probs: falha("Situação na Anvisa dos pedidos", " · ".join(probs))
    else: ok("Situação na Anvisa dos pedidos", f"{r['ligados']} de {r['emAndamento']} pedidos com situação, {r.get('nome', 0)} deles pelo nome publicado no Diário Oficial; a regra das datas acerta "
             f"{pv['par']['coerentes'] + pv['grupo']['coerentes']} de {pv['par']['registrados'] + pv['grupo']['registrados']} já registrados e {pv['nomeOficial']['ligados']} de {pv['nomeOficial']['ligados']} nomes publicados pela Anvisa")
elif base: alerta("Situação na Anvisa dos pedidos", "depara_anvisa.json ausente; a coluna da Anvisa sai sem dado")

# 4e-2. resoluções da Anvisa: todo processo do anexo tem de virar um item, e a leitura tem de estar em dia com a dos atos do MAPA
ra = atual("dou_anvisa_toxicologia.json")
if ra:
    dias = [d for d in (atual("dou_atos_cgaa_bruto.json") or {}).get("diasLidos", []) if d > (ra.get("lidoAte") or "")]
    if ra["controle"]: alerta("Resoluções da Anvisa no Diário Oficial", "a conferir: " + "; ".join(f"{x[1]} de {x[0]} ({x[2]}), {x[3]} processos no anexo e {x[4]} lidos" + (f", {x[6]} petições de biológico sem processo" if x[6] else "") for x in ra["controle"][:5]))
    elif dias: alerta("Resoluções da Anvisa no Diário Oficial", f"lidas até {ra.get('lidoAte')}; faltam {len(dias)} dias já lidos para o MAPA")
    else: ok("Resoluções da Anvisa no Diário Oficial", f"{ra['resolucoes']} resoluções lidas até {ra['lidoAte']}, com {ra['resumo']['itens']} resultados de produtos biológicos")

# 4f. soma da planilha do MAPA com o Diário Oficial (ranking, grupos, meses e mediana), refeita aqui direto das fontes
soma = (((base or {}).get("blocos") or {}).get("mapa") or {}).get("comDiario")
if base and soma:
    import statistics
    num, prods, probs = (lambda v: re.sub(r"\D", "", str(v)).lstrip("0")), (atual("mapa_registros_concedidos_bio.json") or {}).get("produtos", []), []
    ja = {num(p["registro"]) for p in prods}
    fora_bio = (atual("mapa_registros_concedidos_bio.json") or {}).get("naoBiologicos") or {}
    novos = {num(x["registro"]): x for x in dou.get("concedidos", []) + (atual("dou_registros_lacuna.json") or {}).get("concedidos", []) if x["biologico"] and not x.get("tecnico") and num(x["registro"]) not in ja | set(fora_bio)}
    ano = str(soma["ano"])
    esp = [sum(p["aprovacao"].endswith("/" + ano) for p in prods), sum(x["publicacao"].endswith("/" + ano) for x in novos.values())]
    if soma["porAno"][ano] != esp: probs.append(f"{ano}: {soma['porAno'][ano]} no quadro e {esp} nas fontes")
    if sum(g[3] for g in soma["grupos"]) != sum(esp): probs.append(f"grupos de {ano} somam {sum(g[3] for g in soma['grupos'])}, e são {sum(esp)} registros")
    if sum(soma["meses"][ano]) != sum(esp): probs.append(f"meses de {ano} somam {sum(soma['meses'][ano])}, e são {sum(esp)} registros")
    dia = lambda s: datetime.date(int(s[6:]), int(s[3:5]), int(s[:2]))
    dias = [int(p["dias"]) for p in prods if p["aprovacao"].endswith("/" + ano) and str(p["dias"]).isdigit()] \
        + [(dia(x["publicacao"]) - dia(x["protocolo"])).days for x in novos.values() if x["publicacao"].endswith("/" + ano) and x.get("protocolo")]
    t = (base.get("fila") or {}).get("tramitacao") or {}
    if (t.get("mediana"), t.get("n")) != (round(statistics.median(dias)), len(dias)): probs.append(f"mediana de {t.get('mediana')} dias ({t.get('n')}) no quadro e de {round(statistics.median(dias))} ({len(dias)}) nas fontes")
    if probs: falha("Planilha do MAPA com o Diário Oficial", " · ".join(probs))
    else: ok("Planilha do MAPA com o Diário Oficial", f"{ano}: {esp[0]} da planilha e {esp[1]} do Diário Oficial; mediana de {t['mediana']} dias em {t['n']} registros")

# 5. partes da plataforma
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
    if not bf.get("pendentes") and not (base.get("partes") or {}).get("fila"): probs.append("registros_base.json sem a fila consolidada")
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
