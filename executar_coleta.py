"""Roda uma coleta com novas tentativas e registra quando a fonte não responde.

uso: python -u executar_coleta.py <coleta> [--tentativas 3] [--espera 240] [--limite 1500] -- "comando 1" ["comando 2" ...]

Site público fora do ar é rotina (gov.br, painéis do MAPA, Receita). Quando acontece, o dado anterior continua valendo e a próxima execução
tenta de novo. Por isso a execução não termina com erro: a falha fica em dados/situacao_coletas/<coleta>.json, com o motivo, e dali vai para o
log da plataforma (registrar_execucoes.py). Quem avisa por e-mail é a Vigia das coletas (vigiar_coletas.py), e só quando o atraso passa do
prazo normal da fonte.

Os comandos rodam em ordem; se um falha, a tentativa recomeça do primeiro. --limite é o tempo total em segundos, com as esperas: serve para a
execução terminar sozinha antes do tempo máximo do workflow. Escreve leu=sim ou leu=nao para os passos seguintes.
"""
import argparse, json, os, pathlib, re, signal, subprocess, sys, time
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
PASTA = pathlib.Path("dados/situacao_coletas")


def ler(coleta):
    f = PASTA / f"{coleta}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


CAUSAS = [(r"tempo máximo", "a leitura passou do tempo máximo"),
          (r"HTTP Error (\d{3})|\b([45]\d\d) (?:Server|Client) Error", "o site respondeu com erro {}"),
          (r"timed?[ _]?out", "o site não respondeu a tempo"),
          (r"unreachable|refused|reset|aborted|closed|ERR_|RemoteDisconnected|Name or service|name resolution|ConnectionError|SSL|EOF occurred", "sem conexão com o site")]


def motivo(erro):
    """(explicação para o log da plataforma, linha técnica do erro), a partir do que o programa escreveu ao terminar mal."""
    linhas = [l.strip() for l in erro.splitlines() if l.strip()]
    uteis = [l for l in linhas if not l.startswith(("File ", "Traceback", "^", "~", "- navigating", "Call log"))]
    com_erro = [l for l in uteis if re.search(r"Error|ERR_|indispon|não respondeu|recusad|incomplet|tempo máximo", l)]
    linha = (com_erro or uteis or ["terminou com erro, sem mensagem"])[-1][:300]
    site = re.search(r"https?://([^/\s\"')]+)", linha) or re.search(r"host='([^']+)'", linha)
    for rx, texto in CAUSAS:
        if m := re.search(rx, linha, re.I):
            return texto.format(next((g for g in m.groups() if g), "")) + (f" ({site.group(1)})" if site else ""), linha
    return re.sub(r"^[\w.]+(?:Error|Exception|Exit): ", "", linha), linha


def registrar(coleta, ok, texto="", linha=""):
    a, t = ler(coleta), datetime.now(BRT)
    quando, seguidas = t.strftime("%d/%m/%Y %Hh%M"), a.get("falhasSeguidas", 0)
    if ok and not seguidas: return a          # nada mudou: não grava
    if ok: novo = {"coleta": coleta, "falhasSeguidas": 0, "ultimaFalha": a["ultimaFalha"], "motivo": a["motivo"], "voltouEm": quando}
    else:
        novo = {"coleta": coleta, "falhasSeguidas": seguidas + 1, "desde": a["desde"] if seguidas else quando,
                "desdeIso": a["desdeIso"] if seguidas else t.isoformat(timespec="seconds"), "ultimaFalha": quando, "motivo": texto, "erro": linha,
                "execucao": os.environ.get("GITHUB_RUN_ID", "")}
    PASTA.mkdir(parents=True, exist_ok=True)
    (PASTA / f"{coleta}.json").write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return novo


def saida(leu):
    print("leitura feita" if leu else "sem leitura nesta execução", flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write(f"leu={'sim' if leu else 'nao'}\n")


def rodar(comando, segundos):
    """(terminou bem?, texto de erro). Passou do tempo: encerra o comando e tudo o que ele abriu."""
    p = subprocess.Popen(comando, shell=True, stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
    try:
        erro = p.communicate(timeout=segundos)[1]
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        erro = (p.communicate()[1] or "") + "\nleitura interrompida: passou do tempo máximo da execução"
    sys.stderr.write(erro); sys.stderr.flush()
    return p.returncode == 0, erro


def main(argv):
    corte = argv.index("--")
    p = argparse.ArgumentParser()
    p.add_argument("coleta"); p.add_argument("--tentativas", type=int, default=3)
    p.add_argument("--espera", type=float, default=240); p.add_argument("--limite", type=float, default=1500)
    a, comandos = p.parse_args(argv[:corte]), argv[corte + 1:]
    fim, erro = time.time() + a.limite, ""
    for i in range(a.tentativas):
        if i:
            if time.time() + a.espera + 30 > fim: print("sem tempo para outra tentativa nesta execução", flush=True); break
            print(f"nova tentativa em {a.espera:.0f} s", flush=True); time.sleep(a.espera)
        for c in comandos:
            ok, erro = rodar(c, max(1, fim - time.time()))
            if not ok: break
        else:
            registrar(a.coleta, True); return saida(True)
        print(f"tentativa {i + 1} de {a.tentativas}: {motivo(erro)[0]}", flush=True)
    s = registrar(a.coleta, False, *motivo(erro))
    vezes = "1 execução" if s["falhasSeguidas"] == 1 else f"{s['falhasSeguidas']} execuções seguidas"
    print(f"::warning title=Fonte sem resposta::{a.coleta}: {s['motivo']} ({vezes} sem leitura, desde {s['desde']}). O dado anterior continua valendo; a próxima execução tenta de novo.")
    saida(False)


if __name__ == "__main__":
    main(sys.argv[1:])
