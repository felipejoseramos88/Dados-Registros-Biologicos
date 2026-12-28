"""Registros de biológicos concedidos nos últimos anos, somando a planilha do MAPA e o Diário Oficial.

A planilha do MAPA vai até o último arquivo publicado (a de 13/08/2026 termina em 24/07/2026); os registros seguintes estão nos atos
do Diário Oficial, lidos todo dia útil. Este módulo junta as duas fontes, sem repetir registro (a planilha prevalece quando o número já
está nela), e calcula a cada cruzamento:

- espécies e empresas com mais registros nos dois últimos anos, registros por grupo de agente e por mês;
- mediana de dias entre o protocolo no MAPA e o registro, por ano, com a quantidade de registros de cada fonte.

Regras:
  espécie  · produto com mistura conta uma vez em cada espécie citada; grafia errada na fonte é unificada pela tabela GRAFIAS;
  grupo    · cada produto conta em um grupo só (o primeiro da tabela GRUPOS que casar), para a soma bater com o total do ano;
  empresa  · é a que consta no registro concedido. Nomes da mesma empresa são unidos pela raiz do CNPJ. O titular atual no Agrofit só
             completa o nome que a planilha corta ("BC" -> "BC Ecocare Biotecnologia Ltda"): registro transferido depois da concessão
             continua contado para quem o obteve;
  prazo    · na planilha, do protocolo à aprovação (campo "tempo total" do MAPA); no Diário Oficial, da data de protocolo escrita no ato
             à publicação. Ato que não traz a data fica fora da mediana e entra na contagem "semData". Nada é estimado.

Usado por montar_painel_registros.py.
"""
import collections, datetime, re, statistics
from identidade import _ascii, n, ordem, toks
from resumo_mapa import APELIDO, GRUPOS, _especies, _grupo, limpa

num = lambda r: re.sub(r"\D", "", str(r or "")).lstrip("0")
FORMA = re.compile(r"\s*(?:[-–]\s*)?\b(ltda|s\s?[./]\s?a|s\.a\.|sa|eireli|epp|me)\b.*$", re.I)
# o que vem depois do nome próprio na razão social
RAZAO = re.compile(r"\s+(?:[-–]\s+)?(?:ind[úu]stria|com[ée]rcio|comercial|consultoria|solu[çc][õo]es|agr[íi]cola|insumos|produtos|importa|exporta|tecnologias?|assessoria|servi[çc]os|proteção)\b.*$", re.I)


def _data(s):
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    try: return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    except ValueError: return None


def _sem_municipio(t):
    """'Superbac Biotechnology Solutions S.A - Mandaguari-PR' -> sem a cidade e sem o CNPJ que às vezes vem junto."""
    return re.sub(r"\s*[-–]\s*(?:CNPJ.*|[^-–]*[-/]\s*[A-Z]{2}.*)$", "", limpa(t)).strip(" .,")


def _sem_forma(t):
    return FORMA.sub("", re.sub(r"\(\w+\)\s*$", "", limpa(t))).strip(" .,-–")


def _curto(razao):
    """Nome curto para o gráfico, a partir da razão social: 'Lemma Agronegócios Importação e Exportação Ltda' -> 'Lemma Agronegócios'."""
    s = _sem_forma(_sem_municipio(razao))
    c = RAZAO.sub("", s).strip(" .,-–")
    return c if len(c) >= 3 else s


def _empresas(regs, E):
    """[(nome na fonte, titular atual no Agrofit, CNPJ)] -> contagem por empresa, com o nome curto."""
    conta, nomes = collections.Counter(), {}
    for nome, titular, raiz in regs:
        nome, titular = limpa(nome), _sem_municipio(titular)
        # o titular do Agrofit só vale quando é a mesma empresa escrita por inteiro
        tn, tt = [x for x in toks(_sem_forma(nome)) if x not in ("e", "de", "do", "da")], toks(titular)
        completo = titular if titular and tn and all(x in tt for x in tn) else nome
        k = raiz or E.resolver(completo) or E.resolver(nome) or "nome:" + n(_sem_forma(completo))
        conta[k] += 1
        nomes.setdefault(k, collections.Counter())[APELIDO.get(_sem_forma(nome)) or (_sem_forma(nome) if len(n(nome)) > 3 and len(toks(nome)) <= 3 else _curto(completo))] += 1
    # uma empresa sem CNPJ no cadastro, escrita de dois jeitos ("Agribiol" e "Agribiol-Biológicos"), é a mesma quando um nome começa pelo outro
    for k in sorted((k for k in conta if k.startswith("nome:")), key=len):
        for o in [o for o in conta if o != k and o.startswith(k) and len(k) >= 11 and o.startswith("nome:")]:
            conta[k] += conta.pop(o); nomes[k] += nomes.pop(o)
    escolhe = lambda c: sorted(c.items(), key=lambda x: (-x[1], x[0].isupper(), len(x[0])))[0][0]
    return [[escolhe(nomes[k]), v] for k, v in conta.most_common()]


def _quartis(L):
    L = sorted(L)
    if len(L) < 4: return None, None
    q = statistics.quantiles(L, n=4, method="inclusive")
    return round(q[0]), round(q[2])


def registros(planilha, diario, agrofit, E, ate):
    """planilha: produtos de mapa_registros_concedidos_bio.json; diario: concessões do Diário Oficial que ainda não estão na planilha;
    E: cadastro de empresas (identidade.Empresas); ate: última edição lida do Diário Oficial."""
    A = {c: i for i, c in enumerate(agrofit["colunas"])}
    titular = {num(p[A["registro"]]): p[A["titular"]] or "" for p in agrofit["produtos"]}
    R = [{"data": p["aprovacao"], "ing": p["ingrediente"], "emp": p["empresa"], "tit": titular.get(num(p["registro"]), ""), "raiz": None, "fonte": 0,
          "dias": int(p["dias"]) if str(p["dias"]).isdigit() else None} for p in planilha]
    for c in diario:
        a, b = _data(c.get("protocolo")), _data(c["publicacao"])
        R.append({"data": c["publicacao"], "ing": c["agente"] or c.get("comum") or "", "emp": c["titular"], "tit": "", "raiz": c.get("cnpj8") or None, "fonte": 1,
                  "dias": (b - a).days if a and b and b >= a else None})
    R = [r for r in R if ordem(r["data"])]
    ano = max(int(r["data"][-4:]) for r in R)
    de = lambda a: [r for r in R if r["data"].endswith(f"/{a}")]
    dois = de(ano - 1) + de(ano)
    grupos = {g: [0, 0, 0] for g, _, _ in GRUPOS} | {"Outros": [0, 0, 0]}
    for i, a in enumerate((ano - 2, ano - 1, ano)):
        for r in de(a): grupos[_grupo(r["ing"])[0]][i] += 1
    mes = lambda a: [sum(r["data"][3:5] == f"{i:02d}" for r in de(a)) for i in range(1, 13)]
    ult = max(int(r["data"][3:5]) for r in de(ano))
    prazo = {}
    for a in sorted({int(r["data"][-4:]) for r in R if int(r["data"][-4:]) >= 2014}):
        L = de(a); com = [r["dias"] for r in L if r["dias"] is not None]
        if not com: continue
        p25, p75 = _quartis(com)
        prazo[str(a)] = {"mediana": round(statistics.median(com)), "n": len(com), "p25": p25, "p75": p75,
                         "planilha": sum(r["fonte"] == 0 and r["dias"] is not None for r in L), "diario": sum(r["fonte"] == 1 and r["dias"] is not None for r in L),
                         "semData": sum(r["dias"] is None for r in L)}
    desde = [r for a in range(2022, ano + 1) for r in de(a)]
    cita = lambda rx: sum(bool(re.search(rx, _ascii(r["ing"]).lower())) for r in desde)
    return {
        "ano": ano, "ate": ate, "porAno": {str(a): [sum(r["fonte"] == 0 for r in de(a)), sum(r["fonte"] == 1 for r in de(a))] for a in range(ano - 2, ano + 1)},
        "especies": [list(x) for x in collections.Counter(e for r in dois for e in _especies(r["ing"])).most_common(9)],
        "empresas": _empresas([(r["emp"], r["tit"], r["raiz"]) for r in dois], E)[:11],
        "grupos": [[g, *v] for g, v in grupos.items()],
        "meses": {str(ano - 1): mes(ano - 1), str(ano): mes(ano)[:ult]},
        "beauveria": cita(r"beauveria"), "metarhizium": cita(r"metarhiz|methariz"),
        "prazo": prazo,
    }
