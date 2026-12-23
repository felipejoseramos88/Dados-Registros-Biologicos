"""Cadastro de empresas por raiz de CNPJ, usado pelo de-para para reconhecer a mesma empresa escrita de formas
diferentes nas bases (ex.: "PLACE" no Ibama e "Green Place Comércio e Distribuição Ltda" no Diário Oficial).

Modos:
  python coleta_cnpj.py --vistos   (todo dia, sem rede) — junta os pares nome × CNPJ publicados nas próprias fontes
                                   oficiais do repositório: atos da CGAA no Diário Oficial e SIPEAGRO.
                                   Saída: dados/cnpj_vistos.json
  --plano | --arquivo MES NOME | --juntar MES   (workflow cnpj.yml, checagem diária) — arquivos abertos do CNPJ da
                                   Receita Federal (Empresas e Estabelecimentos, 10 de cada). Só há trabalho quando a
                                   Receita publica um mês completo que ainda não está no repositório. Guarda só as
                                   raízes que aparecem em cnpj_vistos.json: razão social, nomes fantasia, UF e situação
                                   cadastral da matriz. Saída: dados/cnpj_receita.json

Nada é inferido aqui: cada nome guardado foi publicado junto com o CNPJ numa fonte oficial ou vem do cadastro da Receita.
"""
import csv, io, json, os, re, sys, unicodedata, zipfile, datetime

D = "dados/"
CNPJ_RX = re.compile(r"CNPJ\s*(?:N[ºo°]|n[ºo°])?\s*:?\s*([0-9A-Z]{2}\.?[0-9A-Z]{3}\.?[0-9A-Z]{3}/?[0-9A-Z]{4}-?\d{2})")
ANCORA = re.compile(r"(?:Nome|Titular do registro|Requerente|requerente|Fabricante|Formulador|Manipulador|empresa|Empresa)\s*:?\s*", re.S)

def raiz(c):
    c = re.sub(r"[^0-9A-Z]", "", (c or "").upper())
    return c[:8] if len(c) >= 8 else ""

def limpa_nome(t):
    t = re.sub(r"\s+", " ", t or "")
    t = re.split(r",?\s*CNPJ", t)[0]
    if ":" in t: t = t.rsplit(":", 1)[1]
    t = t.strip(" -–,;:(")
    t = re.sub(r"^(?:e|a|o|da|do|de)\s+", "", t, flags=re.I)
    return t[:120]

def vistos():
    nomes = {}   # raiz -> {nome: [fontes]}
    def add(r, nome, fonte):
        nome = limpa_nome(nome)
        if not r or len(re.sub(r"[^A-Za-z]", "", nome)) < 3: return
        nomes.setdefault(r, {}).setdefault(nome, set()).add(fonte)
    bruto = json.load(open(D + "dou_atos_cgaa_bruto.json", encoding="utf-8"))
    for a in bruto.get("atos", []):
        t = a.get("texto") or ""
        for m in CNPJ_RX.finditer(t):
            antes = t[max(0, m.start() - 160):m.start()]
            anc = list(ANCORA.finditer(antes))
            if not anc: continue
            nome = antes[anc[-1].end():]
            nome = re.split(r"\s+[-–]\s*$|,\s*$|\(\s*$", nome)[0]
            add(raiz(m.group(1)), nome, "Diário Oficial " + (a.get("data") or ""))
    for arq in ("sipeagro_produtos_bio.json",):
        if os.path.exists(D + arq):
            for p in json.load(open(D + arq, encoding="utf-8")).get("produtos", []):
                add(raiz(p.get("cnpj")), p.get("empresa"), "SIPEAGRO")
    saida = {r: sorted(({"nome": n, "fontes": sorted(f)[:3]} for n, f in d.items()), key=lambda x: x["nome"]) for r, d in sorted(nomes.items())}
    json.dump({"geradoEm": datetime.datetime.now().strftime("%d/%m/%Y %Hh%M"), "raizes": len(saida), "empresas": saida},
              open(D + "cnpj_vistos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(saida), "raízes de CNPJ vistas nas fontes oficiais")

BASE = "https://arquivos.receitafederal.gov.br/public.php/webdav/"
AUTH = ("YggdBLfdninEJX9", "")   # token público do compartilhamento de dados abertos do CNPJ (não é senha)
ARQS = [f"{t}{i}" for t in ("Empresas", "Estabelecimentos") for i in range(10)]
SIT = {"01": "Nula", "02": "Ativa", "03": "Suspensa", "04": "Inapta", "08": "Baixada"}

def _lista(caminho=""):
    import requests, time
    for t in range(5):
        try:
            r = requests.request("PROPFIND", BASE + caminho, auth=AUTH, headers={"Depth": "1"}, timeout=120)
            r.raise_for_status()
            return r.text
        except requests.RequestException as e:
            print("tentativa", t + 1, "de listar a pasta falhou:", type(e).__name__); time.sleep(20 * (t + 1))
    raise SystemExit("compartilhamento da Receita indisponível; nova tentativa na próxima execução")

def plano():
    """Decide se há trabalho: mês mais recente com os 20 arquivos publicados e ainda não gravado no repositório."""
    pastas = sorted(set(re.findall(r"/public\.php/webdav/(\d{4}-\d{2})/", _lista())), reverse=True)
    if not pastas: raise SystemExit("nenhuma pasta mensal encontrada no compartilhamento da Receita")
    feito = ""
    if os.path.exists(D + "cnpj_receita.json"):
        feito = json.load(open(D + "cnpj_receita.json", encoding="utf-8")).get("mes", "")
    mes = ""
    for p in pastas[:3]:
        if p <= feito: break
        falta = set(ARQS) - set(re.findall(r"/((?:Empresas|Estabelecimentos)\d)\.zip", _lista(p + "/")))
        if not falta: mes = p; break
        print(f"pasta {p} ainda incompleta na Receita: faltam {len(falta)} arquivos")
    print(f"mês a processar: {mes}" if mes else f"nada a fazer: último mês gravado {feito or 'nenhum'}, pasta mais recente {pastas[0]}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"mes={mes}\narquivos={json.dumps(ARQS)}\n")

def _baixar(url, dest):
    """Download com retomada do ponto em que parou."""
    import requests, time
    tam, ini, falhas = None, time.time(), 0
    while True:
        tem = os.path.getsize(dest) if os.path.exists(dest) else 0
        if tam and tem == tam: return
        if tam and tem > tam: os.remove(dest); tem = 0
        try:
            with requests.get(url, auth=AUTH, stream=True, timeout=(30, 90), headers={"Range": f"bytes={tem}-"} if tem else {}) as g:
                g.raise_for_status()
                parcial = g.status_code == 206
                if not parcial: tem = 0
                n = int(g.headers.get("Content-Length") or 0)
                if not n: raise SystemExit("a Receita não informou o tamanho do arquivo")
                tam = tem + n
                marco = tem
                with open(dest, "ab" if parcial else "wb") as f:
                    for ch in g.iter_content(1 << 20):
                        f.write(ch); tem += len(ch); falhas = 0
                        if tem - marco >= 200 << 20:
                            marco = tem
                            print(f"  {tem >> 20} de {tam >> 20} MB em {int(time.time() - ini)} s")
        except requests.RequestException as e:
            falhas += 1
            print(f"  conexão interrompida ({type(e).__name__}); falhas seguidas: {falhas}")
            if falhas >= 12: raise SystemExit("download interrompido 12 vezes seguidas")
            time.sleep(min(120, 10 * falhas))

def arquivo(mes, nome):
    """Lê um arquivo do mês e guarda só as raízes vistas nas fontes, em partes/<nome>.json."""
    alvo = set(json.load(open(D + "cnpj_vistos.json", encoding="utf-8"))["empresas"].keys())
    tmp = f"/tmp/{nome}.zip"
    _baixar(f"{BASE}{mes}/{nome}.zip", tmp)
    linhas, total = [], 0
    with zipfile.ZipFile(tmp) as z:
        for membro in z.namelist():
            with z.open(membro) as fh:
                for l in csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";"):
                    total += 1
                    if not l or l[0] not in alvo: continue
                    linhas.append([l[0], l[1].strip(), l[2]] if nome.startswith("Empresas") else
                                  [l[0], l[3] == "1", l[4].strip(), l[5], l[19] if len(l) > 19 else ""])
    os.remove(tmp)
    if not total: raise SystemExit(f"{nome}: arquivo sem linhas")
    os.makedirs("partes", exist_ok=True)
    json.dump({"mes": mes, "arquivo": nome, "alvo": sorted(alvo), "total": total, "linhas": linhas},
              open(f"partes/{nome}.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{nome} de {mes}: {total} linhas lidas, {len(linhas)} das empresas procuradas")

def juntar(mes):
    """Une as 20 partes. Só grava com todas presentes e do mesmo mês."""
    P = []
    for n in ARQS:
        if not os.path.exists(f"partes/{n}.json"): raise SystemExit(f"parte {n} ausente; nada gravado")
        p = json.load(open(f"partes/{n}.json", encoding="utf-8"))
        if p["mes"] != mes: raise SystemExit(f"parte {n} é de {p['mes']}, esperado {mes}; nada gravado")
        P.append(p)
    emp, est = {}, {}
    for p in P:
        for l in p["linhas"]:
            if p["arquivo"].startswith("Empresas"): emp[l[0]] = {"razao": l[1], "natureza": l[2]}
            else: est.setdefault(l[0], []).append({"matriz": l[1], "fantasia": l[2], "situacao": l[3], "uf": l[4]})
    # só entram as raízes procuradas em todos os arquivos (a lista pode crescer entre uma tentativa e outra)
    alvo = set.intersection(*(set(p["alvo"]) for p in P))
    out = {}
    for r_ in sorted(alvo):
        e, ss = emp.get(r_), est.get(r_, [])
        if not e and not ss: continue
        m = next((s for s in ss if s["matriz"]), ss[0] if ss else {})
        out[r_] = {"razao": (e or {}).get("razao", ""), "fantasias": sorted({s["fantasia"] for s in ss if s["fantasia"]})[:10],
                   "situacao": SIT.get(m.get("situacao", ""), m.get("situacao", "")), "uf": m.get("uf", ""), "estabelecimentos": len(ss)}
    if not out: raise SystemExit("nenhuma empresa encontrada; nada gravado")
    json.dump({"fonte": "Receita Federal · dados abertos do CNPJ (Empresas e Estabelecimentos)", "mes": mes,
               "lidoEm": datetime.datetime.now().strftime("%d/%m/%Y"), "procuradas": len(alvo), "raizes": len(out), "empresas": out},
              open(D + "cnpj_receita.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(out), "de", len(alvo), "raízes encontradas no cadastro da Receita")

if __name__ == "__main__":
    a = sys.argv[1:]
    if "--plano" in a: plano()
    elif "--arquivo" in a: i = a.index("--arquivo"); arquivo(a[i + 1], a[i + 2])
    elif "--juntar" in a: juntar(a[a.index("--juntar") + 1])
    else: vistos()
