"""Cadastro de empresas por raiz de CNPJ, usado pelo de-para para reconhecer a mesma empresa escrita de formas
diferentes nas bases (ex.: "PLACE" no Ibama e "Green Place Comércio e Distribuição Ltda" no Diário Oficial).

Dois modos:
  python coleta_cnpj.py --vistos   (todo dia, sem rede) — junta os pares nome × CNPJ publicados nas próprias fontes
                                   oficiais do repositório: atos da CGAA no Diário Oficial e SIPEAGRO.
                                   Saída: dados/cnpj_vistos.json
  python coleta_cnpj.py --receita  (mensal) — baixa os arquivos abertos do CNPJ da Receita Federal (Empresas e
                                   Estabelecimentos, pasta do mês mais recente do compartilhamento público) e guarda
                                   só as raízes que aparecem em cnpj_vistos.json: razão social, nomes fantasia, UF e
                                   situação cadastral da matriz. Saída: dados/cnpj_receita.json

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

def receita():
    import requests
    from xml.etree import ElementTree as ET
    base = "https://arquivos.receitafederal.gov.br/public.php/webdav/"
    auth = ("YggdBLfdninEJX9", "")   # token público do compartilhamento de dados abertos do CNPJ (não é senha)
    alvo = set(json.load(open(D + "cnpj_vistos.json", encoding="utf-8"))["empresas"].keys())
    r = requests.request("PROPFIND", base, auth=auth, headers={"Depth": "1"}, timeout=120)
    r.raise_for_status()
    pastas = sorted(set(re.findall(r"/public\.php/webdav/(\d{4}-\d{2})/", r.text)))
    if not pastas: raise SystemExit("nenhuma pasta mensal encontrada no compartilhamento da Receita")
    mes = pastas[-1]
    print("pasta", mes, "·", len(alvo), "raízes alvo")
    emp, est = {}, {}
    def ler(nome, fn):
        url = f"{base}{mes}/{nome}"
        with requests.get(url, auth=auth, stream=True, timeout=600) as g:
            if g.status_code == 404: return False
            g.raise_for_status()
            tmp = "/tmp/" + nome
            with open(tmp, "wb") as f:
                for ch in g.iter_content(1 << 20): f.write(ch)
        with zipfile.ZipFile(tmp) as z:
            for membro in z.namelist():
                with z.open(membro) as fh:
                    for lin in csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";"):
                        if lin and lin[0] in alvo: fn(lin)
        os.remove(tmp)
        return True
    for i in range(10):
        ler(f"Empresas{i}.zip", lambda l: emp.__setitem__(l[0], {"razao": l[1].strip(), "natureza": l[2]}))
        ler(f"Estabelecimentos{i}.zip", lambda l: est.setdefault(l[0], []).append(
            {"matriz": l[3] == "1", "fantasia": l[4].strip(), "situacao": l[5], "uf": l[19] if len(l) > 19 else ""}))
    SIT = {"01": "Nula", "02": "Ativa", "03": "Suspensa", "04": "Inapta", "08": "Baixada"}
    out = {}
    for r_ in sorted(alvo):
        e, ss = emp.get(r_), est.get(r_, [])
        if not e and not ss: continue
        m = next((s for s in ss if s["matriz"]), ss[0] if ss else {})
        out[r_] = {"razao": (e or {}).get("razao", ""), "fantasias": sorted({s["fantasia"] for s in ss if s["fantasia"]})[:10],
                   "situacao": SIT.get(m.get("situacao", ""), m.get("situacao", "")), "uf": m.get("uf", ""), "estabelecimentos": len(ss)}
    json.dump({"fonte": "Receita Federal · dados abertos do CNPJ (Empresas e Estabelecimentos)", "mes": mes,
               "lidoEm": datetime.datetime.now().strftime("%d/%m/%Y"), "raizes": len(out), "empresas": out},
              open(D + "cnpj_receita.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(out), "raízes encontradas no cadastro da Receita")

if __name__ == "__main__":
    if "--receita" in sys.argv: receita()
    else: vistos()
