"""Coleta diária: baixa o DOU seção 1 em XML pelo INLABS (Imprensa Nacional), dia a dia, e guarda dois conjuntos de atos:
- atos de registro do Departamento de Sanidade Vegetal e Insumos Agrícolas / CGAA (MAPA) -> dados/dou_atos_cgaa_bruto.json;
- resoluções da Gerência-Geral de Toxicologia da Anvisa -> dados/dou_anvisa_bruto.json (marca, processo e resultado de cada produto).
A extração dos produtos é feita depois, sem internet, por extrair_atos_cgaa.py e extrair_resolucoes_anvisa.py.

Cada conjunto tem a própria lista de dias lidos: um dia que já foi lido para o MAPA pode ser baixado de novo só para a Anvisa.
O INLABS guarda poucos meses: dia antigo sem arquivo é anotado e não é tentado outra vez.
Login lido dos segredos INLABS_EMAIL e INLABS_SENHA; nada de credencial é impresso."""
import io, os, re, sys, json, time, zipfile, html
from datetime import date, timedelta

ARQ, ARQ_ANVISA = "dados/dou_atos_cgaa_bruto.json", "dados/dou_anvisa_bruto.json"
INICIO_ANVISA = "2026-08-24"   # primeiro dia da base do Diário Oficial neste repositório
DIAS_TENTANDO = 10             # dia mais velho que isto e sem arquivo no INLABS não volta mais

BIO = re.compile(r"Bacillus|Trichoderma|Beauveria|Metarhizium|Cordyceps|Isaria|Purpureocillium|Pochonia|"
                 r"Bradyrhizobium|Azospirillum|Pseudomonas|Paecilomyces|v[íi]rus|baculov|Chromobacterium|"
                 r"Streptomyces|Clonostachys|Saccharopolyspora|ferom[oô]nio|extrato|microbiol[oó]g|biol[oó]g", re.I)


def abrir(caminho, vazio):
    return json.load(open(caminho, encoding="utf-8")) if os.path.exists(caminho) else vazio


def artigos(conteudo):
    """Cada matéria do arquivo do dia: nome do XML, atributos, categoria, título e corpo (HTML)."""
    z = zipfile.ZipFile(io.BytesIO(conteudo))
    for n in z.namelist():
        if not n.lower().endswith(".xml"): continue
        x = z.read(n).decode("utf-8", "replace")
        x = re.sub(r"<!\[CDATA\[(.*?)\]\]>", lambda mm: mm.group(1), x, flags=re.S)
        m = re.search(r"<article\b([^>]*)>", x)
        if not m: yield n, None, "", "", ""; continue
        at = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        ident = re.search(r"<Identifica>(.*?)</Identifica>", x, re.S)
        ident = html.unescape(re.sub(r"<[^>]+>", "", ident.group(1))).strip() if ident else ""
        tx = re.search(r"<Texto>(.*?)</Texto>", x, re.S)
        yield n, at, html.unescape(at.get("artCategory", "")), ident, html.unescape(tx.group(1)) if tx else ""


def ato_cgaa(n, at, cat, ident, raw):
    """Ato de registro do MAPA, com as linhas de tabela ou o texto corrido."""
    if not (re.search(r"Sanidade Vegetal|Agrot[oó]xicos", cat, re.I) and ident.upper().startswith("ATO")): return None
    linhas = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", raw, re.S):
        cels = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if any(cels): linhas.append(cels)
    plano = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)).strip()
    return {"data": at.get("pubDate"), "identifica": ident, "categoria": cat, "arquivo": n, "atributos": sorted(at.keys()), "linhasTabela": len(linhas),
            "linhas": linhas, "linhasBio": [l for l in linhas if BIO.search(" ".join(l))][:15], "texto": plano if not linhas else plano[:3000]}


def ato_anvisa(n, at, cat, ident, raw):
    """Resolução da área de toxicologia da Anvisa, parágrafo a parágrafo (a resolução traz um campo por parágrafo)."""
    if not re.search(r"Ger[êe]ncia-Geral de Toxicologia", cat, re.I): return None
    partes = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip() for p in re.split(r"</p>|</td>|</th>|<br\s*/?>", raw)]
    return {"data": at.get("pubDate"), "identifica": ident, "categoria": cat, "arquivo": n, "edicao": at.get("pubName", ""), "paragrafos": [p for p in partes if p]}


def main():
    import requests
    EMAIL, SENHA = os.environ.get("INLABS_EMAIL", ""), os.environ.get("INLABS_SENHA", "")
    if not EMAIL or not SENHA:
        print("Segredos INLABS_EMAIL e INLABS_SENHA não configurados no repositório."); sys.exit(1)
    anterior = abrir(ARQ, {"periodo": [], "atos": [], "diasLidos": []})
    anvisa = abrir(ARQ_ANVISA, {"periodo": [], "diasLidos": [], "diasSemArquivo": [], "resolucoes": []})
    lidos, lidos_anv, sem = set(anterior.get("diasLidos", [])), set(anvisa["diasLidos"]), set(anvisa.get("diasSemArquivo", []))
    hoje = date.today()
    INICIO = date.fromisoformat(os.environ.get("INICIO") or (max(lidos) if lidos else "2026-08-14"))
    FIM = date.fromisoformat(os.environ.get("FIM", hoje.isoformat()))
    ult_anv = max(lidos_anv) if lidos_anv else ""

    s = requests.Session()
    s.headers["User-Agent"] = "BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)"
    s.post("https://inlabs.in.gov.br/logar.php", data={"email": EMAIL, "password": SENHA},
           headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=60)
    cookie = s.cookies.get("inlabs_session_cookie")
    out = {"login": bool(cookie), "periodo": [INICIO.isoformat(), FIM.isoformat()], "dias": {}, "atos": [], "catMapa": {}}
    if not cookie:
        print("RESULTADO_JSON_INICIO"); print(json.dumps(out)); print("RESULTADO_JSON_FIM"); sys.exit(1)

    novas = []
    d = min(INICIO, date.fromisoformat(INICIO_ANVISA))
    while d <= FIM:
        dia = d.isoformat()
        quer_mapa = d >= INICIO
        # o último dia lido é lido de novo: a edição pode ter sido completada depois
        quer_anv = dia >= INICIO_ANVISA and dia not in sem and (dia not in lidos_anv or dia == ult_anv)
        if d.weekday() < 5 and (quer_mapa or quer_anv):
            for edicao in ["DO1", "DO1E"]:   # DO1E é a edição extra; só interessa para a Anvisa, e nem todo dia tem
                if edicao == "DO1E" and not quer_anv: continue
                url = f"https://inlabs.in.gov.br/index.php?p={dia}&dl={dia}-{edicao}.zip"
                r = s.get(url, headers={"Cookie": "inlabs_session_cookie=" + cookie, "origem": "736372697074"}, timeout=180)
                tem = r.status_code == 200 and r.content[:2] == b"PK"
                if edicao == "DO1":
                    info = out["dias"][dia] = {"status": r.status_code, "bytes": len(r.content)}
                    if tem: info["xml"] = 0
                    elif r.status_code == 200: info["inicio"] = r.text[:200]
                if not tem:
                    if edicao == "DO1" and quer_anv and r.status_code == 200 and (hoje - d).days > DIAS_TENTANDO: sem.add(dia)
                    if edicao == "DO1": break
                    continue
                for n, at, cat, ident, raw in artigos(r.content):
                    if edicao == "DO1": info["xml"] += 1
                    if at is None: continue
                    if quer_mapa and edicao == "DO1":
                        if "Agricultura" in cat:
                            chave = cat.split("/")[-1][:80] + " :: " + at.get("artType", ""); out["catMapa"][chave] = out["catMapa"].get(chave, 0) + 1
                        a = ato_cgaa(n, at, cat, ident, raw)
                        if a: out["atos"].append(a)
                    if quer_anv:
                        a = ato_anvisa(n, at, cat, ident, raw)
                        if a: novas.append(a)
                if edicao == "DO1" and info.get("xml"):
                    if quer_mapa: lidos.add(dia)
                    if quer_anv: lidos_anv.add(dia)
                time.sleep(1)
        d += timedelta(days=1)

    out["catMapa"] = dict(sorted(out["catMapa"].items(), key=lambda kv: -kv[1])[:40])
    out["resumo"] = {"diasComArquivo": sum(1 for v in out["dias"].values() if v.get("xml")), "atos": len(out["atos"]),
                     "linhasBio": sum(len(a["linhasBio"]) for a in out["atos"]), "resolucoesAnvisa": len(novas)}
    os.makedirs("dados", exist_ok=True)
    ordem = lambda a: (a["data"][6:] + a["data"][3:5] + a["data"][:2], a["identifica"])
    vistos = {a["arquivo"] for a in out["atos"]}
    atos = sorted([a for a in anterior.get("atos", []) if a["arquivo"] not in vistos] + out["atos"], key=ordem)
    json.dump({"periodo": [min(lidos), max(lidos)] if lidos else [], "diasLidos": sorted(lidos), "atos": atos}, open(ARQ, "w"), ensure_ascii=False, indent=1)
    vistos = {a["arquivo"] for a in novas}
    res = sorted([a for a in anvisa["resolucoes"] if a["arquivo"] not in vistos] + novas, key=ordem)
    json.dump({"fonte": "Diário Oficial da União, seção 1 (INLABS): resoluções da Gerência-Geral de Toxicologia da Anvisa",
               "periodo": [min(lidos_anv), max(lidos_anv)] if lidos_anv else [], "diasLidos": sorted(lidos_anv), "diasSemArquivo": sorted(sem), "resolucoes": res},
              open(ARQ_ANVISA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("RESULTADO_JSON_INICIO"); print(json.dumps({"resumo": out["resumo"], "catMapa": out["catMapa"]}, ensure_ascii=False)); print("RESULTADO_JSON_FIM")
    print(f"Anvisa: {len(novas)} resoluções lidas agora, {len(res)} guardadas; dias lidos {len(lidos_anv)}, sem arquivo no INLABS {len(sem)}")


if __name__ == "__main__":
    main()
