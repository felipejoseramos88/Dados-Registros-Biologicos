"""Alvos (pragas, doenças e nematoides) dos registros de biológicos publicados no Diário Oficial.

A leitura usa só o texto da indicação de uso de cada ato. O nome científico é procurado no texto por uma
tabela de-para (gênero + espécie, sem acento e sem diferença de maiúsculas, com as grafias variantes que já
apareceram nos atos). Cada espécie da tabela tem o nome comum de referência e a classe do alvo. Um nome
científico que aparece no ato e não está na tabela entra como está, na classe "Outros", até ser incluído aqui.
"""
import re, unicodedata

def _n(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower())

# nome científico : (variantes de grafia, nome comum de referência, classe)
DEPARA = {
    "Pratylenchus brachyurus": ([], "nematoide-das-lesões", "Nematoides"),
    "Pratylenchus zeae": ([], "nematoide-das-lesões do milho", "Nematoides"),
    "Meloidogyne javanica": ([], "nematoide-das-galhas", "Nematoides"),
    "Meloidogyne incognita": (["meloidogyne inc"], "nematoide-das-galhas", "Nematoides"),
    "Heterodera glycines": ([], "nematoide-de-cisto da soja", "Nematoides"),
    "Sclerotinia sclerotiorum": ([], "mofo-branco", "Doenças"),
    "Phaeosphaeria maydis": ([], "mancha-branca do milho", "Doenças"),
    "Corynespora cassiicola": (["corynespora cassicola"], "mancha-alvo", "Doenças"),
    "Septoria glycines": ([], "mancha-parda da soja", "Doenças"),
    "Colletotrichum lindemuthianum": ([], "antracnose do feijoeiro", "Doenças"),
    "Colletotrichum truncatum": ([], "antracnose da soja", "Doenças"),
    "Colletotrichum gloeosporioides": ([], "antracnose", "Doenças"),
    "Colletotrichum falcatum": ([], "podridão-vermelha da cana", "Doenças"),
    "Phakopsora pachyrhizi": ([], "ferrugem-asiática da soja", "Doenças"),
    "Cercospora kikuchii": ([], "crestamento foliar de cercospora", "Doenças"),
    "Cercospora zeae-maydis": (["cercospora zeae maydis", "cercospora zeae"], "cercosporiose do milho", "Doenças"),
    "Cercospora longipes": ([], "mancha-parda da cana", "Doenças"),
    "Puccinia sorghi": ([], "ferrugem-comum do milho", "Doenças"),
    "Puccinia polysora": ([], "ferrugem-polissora do milho", "Doenças"),
    "Physopella zeae": ([], "ferrugem-tropical do milho", "Doenças"),
    "Puccinia kuehnii": ([], "ferrugem-alaranjada da cana", "Doenças"),
    "Puccinia melanocephala": ([], "ferrugem-marrom da cana", "Doenças"),
    "Hemileia vastatrix": ([], "ferrugem do cafeeiro", "Doenças"),
    "Ramularia areola": ([], "mancha-de-ramulária", "Doenças"),
    "Alternaria solani": ([], "pinta-preta", "Doenças"),
    "Rhizoctonia solani": ([], "rizoctoniose", "Doenças"),
    "Fusarium solani": ([], "podridão-vermelha da raiz", "Doenças"),
    "Fusarium oxysporum": ([], "murcha de fusário", "Doenças"),
    "Macrophomina phaseolina": (["macrophomina faseolina"], "podridão-cinzenta do caule", "Doenças"),
    "Pythium spp.": (["pythium spp", "pythium sp"], "tombamento de Pythium", "Doenças"),
    "Phytophthora sojae": ([], "podridão-radicular de fitóftora", "Doenças"),
    "Spodoptera frugiperda": ([], "lagarta-do-cartucho", "Insetos e ácaros"),
    "Deois flavopicta": ([], "cigarrinha-das-pastagens", "Insetos e ácaros"),
    "Zulia entreriana": ([], "cigarrinha-das-pastagens", "Insetos e ácaros"),
    "Mahanarva fimbriolata": ([], "cigarrinha-das-raízes da cana", "Insetos e ácaros"),
    "Dalbulus maidis": ([], "cigarrinha-do-milho", "Insetos e ácaros"),
    "Bemisia tabaci": ([], "mosca-branca", "Insetos e ácaros"),
    "Euschistus heros": ([], "percevejo-marrom", "Insetos e ácaros"),
    "Dichelops melacanthus": ([], "percevejo-barriga-verde", "Insetos e ácaros"),
    "Sphenophorus levis": ([], "bicudo-da-cana", "Insetos e ácaros"),
    "Cosmopolites sordidus": ([], "moleque-da-bananeira", "Insetos e ácaros"),
    "Hypothenemus hampei": ([], "broca-do-café", "Insetos e ácaros"),
    "Anticarsia gemmatalis": ([], "lagarta-da-soja", "Insetos e ácaros"),
    "Chrysodeixis includens": ([], "lagarta-falsa-medideira", "Insetos e ácaros"),
    "Alabama argillacea": (["alabama argil"], "curuquerê-do-algodoeiro", "Insetos e ácaros"),
    "Plutella xylostella": ([], "traça-das-crucíferas", "Insetos e ácaros"),
    "Tuta absoluta": ([], "traça-do-tomateiro", "Insetos e ácaros"),
    "Diatraea saccharalis": ([], "broca-da-cana", "Insetos e ácaros"),
    "Thyrinteina arnobia": ([], "lagarta-parda-do-eucalipto", "Insetos e ácaros"),
    "Anthonomus grandis": ([], "bicudo-do-algodoeiro", "Insetos e ácaros"),
    "Diaphorina citri": ([], "psilídeo-dos-citros", "Insetos e ácaros"),
    "Aphis gossypii": ([], "pulgão-do-algodoeiro", "Insetos e ácaros"),
    "Helicoverpa armigera": ([], "lagarta-helicoverpa", "Insetos e ácaros"),
    "Tetranychus urticae": ([], "ácaro-rajado", "Insetos e ácaros"),
    "Brevipalpus phoenicis": ([], "ácaro-da-leprose", "Insetos e ácaros"),
}
_PADROES = [(k, [_n(k).replace(" spp.", "")] + [_n(v) for v in vs]) for k, (vs, _, _) in DEPARA.items()]
_GEN = {k.split()[0].lower() for k in DEPARA}

def alvos_do_texto(txt):
    t = _n(txt)
    achados = [k for k, pads in _PADROES if any(re.search(r"\b" + re.escape(p), t) for p in pads)]
    # nomes científicos fora da tabela: Gênero espécie com inicial maiúscula no texto original
    for m in re.finditer(r"\b([A-Z][a-z]{3,})\s+([a-z]{4,})\b", txt or ""):
        g = m.group(1).lower()
        if g in _GEN or g in ("indicado", "todas", "qualquer", "para", "classe"): continue
        nome = f"{m.group(1)} {m.group(2)}"
        if nome not in achados and not re.match(r"(Em|No|Na|Os|As|De|Do|Da)$", m.group(1)):
            achados.append(nome)
    return achados

def resumo(concedidos):
    porAlvo, classes, todas = {}, {}, 0
    for c in concedidos:
        txt = c.get("indicacao") or ""
        if re.search(r"(qualquer|todas as) cultura", txt, re.I): todas += 1
        for a in alvos_do_texto(txt):
            info = DEPARA.get(a)
            comum, classe = (info[1], info[2]) if info else ("", "Outros")
            e = porAlvo.setdefault(a, {"comum": comum, "classe": classe, "registros": []})
            e["registros"].append([c["registro"], c["marca"], c["titular"], c["publicacao"]])
    for a, e in porAlvo.items():
        classes[e["classe"]] = classes.get(e["classe"], 0) + len(e["registros"])
    lista = sorted(([a, e["comum"], e["classe"], len(e["registros"]), e["registros"]] for a, e in porAlvo.items()),
                   key=lambda r: (-r[3], r[0]))
    return {"registros": len(concedidos), "todasCulturas": todas,
            "classes": sorted(classes.items(), key=lambda kv: -kv[1]), "alvos": lista,
            "nota": "Alvos lidos da indicação de uso de cada registro publicado no Diário Oficial; nome comum e classe por tabela de-para de referência (alvos_registros.py)."}
