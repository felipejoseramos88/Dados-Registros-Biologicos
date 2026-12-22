"""Extrai dos atos da CGAA/MAPA (Diário Oficial, via INLABS) os registros concedidos e os pedidos
de registro publicados (art. 14 do Decreto 4.074/2002), marcando os biológicos.
Entrada: dados/dou_atos_cgaa_bruto.json  ·  Saída: dados/dou_registros_cgaa.json"""
import json, re, sys

ENT = sys.argv[1] if len(sys.argv) > 1 else "dados/dou_atos_cgaa_bruto.json"
SAI = sys.argv[2] if len(sys.argv) > 2 else "dados/dou_registros_cgaa.json"
CLASSE_BIO = re.compile(r"microbiol|macrobiol|biol[oó]gic|bioqu[ií]mic|semioqu[ií]mic|ferom[oô]n|extrato", re.I)
AGENTE = re.compile(r"Bacillus|Trichoderma|Beauveria|Metarhizium|Cordyceps|Isaria|Purpureocillium|Pochonia|Paecilomyces|"
                    r"Pseudomonas|Streptomyces|Clonostachys|Chromobacterium|Burkholderia|Saccharomyces|Paenibacillus|"
                    r"Hirsutella|Lecanicillium|Akanthomyces|baculov|v[íi]rus|Trichogramma|Cotesia|Neoseiulus|Phytoseiulus|"
                    r"Orius|Palmistichus|Tetrastichus|Ageniaspis|Amblyseius|Steinernema|Heterorhabditis|Azadirachta|"
                    r"Melaleuca|Quillaja|Reynoutria|Swinglea|Chenopodium", re.I)
NUM_ATO = re.compile(r"ATO\s+N[ºo°]\s*(\d+)", re.I)

def limpa(s):
    return re.sub(r"\s+", " ", (s or "")).strip(" .;")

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

def cnpj8(s):
    m = re.search(r"(\d{2})\.?(\d{3})\.?(\d{3})/\d{4}-?\d{2}", s or "")
    return "".join(m.groups()) if m else ""

concedidos, pedidos, atos, posreg = [], [], [], []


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
for a in json.load(open(ENT))["atos"]:
    if "Agrot" not in a["categoria"]:
        continue
    t, num = a["texto"], (NUM_ATO.search(a["identifica"]) or [None, ""])[1]
    base = {"ato": num, "publicacao": a["data"], "fonte": "DOU seção 1 · INLABS"}
    tipo = "outro"
    if re.search(r"resumo dos registros .{0,60}concedidos", t[:600], re.I):
        tipo = "concessao"
        partes = re.split(r"\s(\d{1,3})-a[\)\.]\s*", " " + t)
        for i in range(1, len(partes) - 1, 2):
            it = partes[i + 1]
            ate = r"[b-m][\)\.]\s"
            cient = campo(it, r"Nome cient[ií]fico, no caso de agente biol[oó]gico", ate)
            titular = campo(it, r"Nome do requerente ou titular|Titular do registro", ate)
            reg = re.search(r"[Rr]egistro n[ºo°]\s*([A-Z]{0,3}\d+)", it)
            proc = re.search(r"processo n[ºo°]\s*([\d.]+/\d{4}-\d{2})", it)
            bio = bool(cient and not re.match(r"n[ãa]o se aplica", cient, re.I)) or bool(CLASSE_BIO.search(it[:2500]) and AGENTE.search(it))
            concedidos.append({**base, "item": int(partes[i]), "titular": re.sub(r"\s*\(CNPJ.*", "", titular),
                "cnpj8": cnpj8(titular), "marca": campo(it, r"Marca comercial", ate),
                "registro": reg.group(1) if reg else "", "processo": proc.group(1) if proc else "",
                "tecnico": "técnico" in t[:500].lower(),
                "agente": "" if re.match(r"n[ãa]o se aplica", cient, re.I) else cient,
                "indicacao": indicacao(it, ate), "biologico": bio})
    elif "Motivo da solicita" in t[:1500]:
        tipo = "pedido"
        partes = re.split(r"\s0?(\d{1,3})\.\s*Motivo da solicita[çc][ãa]o:\s*", " " + t)
        ate = r"Requerente:|Marca comercial:|Ingrediente [Aa]tivo:|Classe de [Uu]so:|Indica[çc][ãa]o de uso|Processo n"
        for i in range(1, len(partes) - 1, 2):
            it = "Motivo: " + partes[i + 1]
            motivo = campo(it, r"Motivo", ate)
            classe = campo(it, r"Classe de [Uu]so", ate)
            ia = campo(it, r"Ingrediente [Aa]tivo", ate)
            proc = re.search(r"Processo n[ºo°]\s*:?\s*([\d.]+/\d{4}-\d{2})", it)
            pedidos.append({**base, "item": int(partes[i]), "motivo": re.sub(r"\s*\(.*", "", motivo),
                "protocolo": dd(motivo), "requerente": campo(it, r"Requerente", ate),
                "marca": re.split(r"\s+Nome (?:comum|qu[íi]mico)\s*:", campo(it, r"Marca comercial", ate))[0],
                "ingrediente": ia[:300], "classe": classe,
                "processo": proc.group(1) if proc else "",
                "biologico": bool(CLASSE_BIO.search(classe) or AGENTE.search(ia))})
    elif "pós registro" in t[:600].lower() or "pós-registro" in t[:600].lower():
        tipo = "pos_registro"
        for it in re.split(r"\s(?=\d{1,3}\s*\.\s*De acordo)", " " + t):
            m = re.match(r"\s*(\d{1,3})\s*\.\s*(.*)", it, re.S)
            reg = re.search(r"produtos? formulados?\s+[^;]+?,\s*registros? n[ºo°]\s*(\d+)", it) or re.search(r"registros? n[ºo°]\s*(\d+)", it)
            if not m or not reg:
                continue
            corpo = limpa(re.sub(r"^De acordo com.{0,200}?janeiro de 2002\s*,?\s*(?:e Ato n[ºo°] ?\d+, de .{0,40}? de \d{4}\s*,\s*)?", "", m.group(2), flags=re.S))
            corpo = corpo[:1].upper() + corpo[1:]
            prod = re.search(r"(?:no|do|ao|o) produto(?: formulado| técnico)?\s+(.+?),\s*registros? n[ºo°]", corpo)
            proc = re.search(r"processo n[ºo°]\s*([\d.]+/\d{4}-\d{2})", corpo)
            posreg.append({**base, "item": int(m.group(1)), "tipo": tipo_pos(corpo), "registro": reg.group(1),
                           "produto": limpa(prod.group(1))[:200] if prod else "", "processo": proc.group(1) if proc else "",
                           "resumo": corpo[:420]})
    atos.append({**base, "identifica": a["identifica"], "tipo": tipo})

bio_c = [c for c in concedidos if c["biologico"]]
bio_p = [p for p in pedidos if p["biologico"]]
saida = {"periodo": json.load(open(ENT))["periodo"], "atos": atos,
         "resumo": {"concedidos": len(concedidos), "concedidosBio": len(bio_c), "pedidos": len(pedidos), "pedidosBio": len(bio_p),
                    "posRegistro": len(posreg)},
         "posRegistro": posreg,
         "concedidos": concedidos, "pedidos": pedidos}
json.dump(saida, open(SAI, "w"), ensure_ascii=False, indent=1)
print(json.dumps(saida["resumo"], ensure_ascii=False))
