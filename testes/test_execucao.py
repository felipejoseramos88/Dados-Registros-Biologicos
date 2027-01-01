"""Novas tentativas, registro da fonte que não respondeu, log da plataforma e vigia: o que decide se o GitHub manda e-mail ou não."""
import json, os, pathlib, subprocess, sys, tempfile, unittest
from datetime import date

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import executar_coleta, registrar_execucoes, vigiar_coletas


class NovasTentativas(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory(); self.dir = pathlib.Path(self.pasta.name); (self.dir / "dados").mkdir()

    def tearDown(self):
        self.pasta.cleanup()

    def roda(self, *args, execucao="1"):
        """Executa como no GitHub e devolve (código de saída, leu, situação gravada, tela)."""
        saida = self.dir / "saida.txt"; saida.write_text("")
        r = subprocess.run([sys.executable, str(RAIZ / "executar_coleta.py"), "fonte", *args], cwd=self.dir, capture_output=True, text=True,
                           env={**os.environ, "GITHUB_OUTPUT": str(saida), "GITHUB_RUN_ID": execucao})
        f = self.dir / "dados/situacao_coletas/fonte.json"
        return r.returncode, saida.read_text().strip(), json.loads(f.read_text(encoding="utf-8")) if f.exists() else None, r.stdout

    def test_leitura_normal_nao_grava_nada(self):
        self.assertEqual(self.roda("--", "true")[:3], (0, "leu=sim", None))

    def test_segunda_tentativa_resolve(self):
        cod, leu, sit, tela = self.roda("--espera", "0", "--", "test -f ja || { touch ja; echo 'OSError: fonte indisponível' >&2; exit 1; }")
        self.assertEqual((cod, leu, sit), (0, "leu=sim", None)); self.assertIn("tentativa 1 de 3", tela)

    def test_fonte_fora_do_ar_termina_sem_erro_e_conta_as_seguidas(self):
        erro = "echo 'OSError: fonte indisponível: https://www.gov.br/x (<urlopen error [Errno 101] Network is unreachable>)' >&2; exit 1"
        cod, leu, s1, tela = self.roda("--espera", "0", "--", erro, execucao="10")
        self.assertEqual((cod, leu), (0, "leu=nao")); self.assertEqual(s1["motivo"], "sem conexão com o site (www.gov.br)"); self.assertIn("::warning", tela)
        s2 = self.roda("--tentativas", "1", "--", erro, execucao="11")[2]
        self.assertEqual((s2["falhasSeguidas"], s2["desde"], s2["execucao"]), (2, s1["desde"], "11"))
        s3 = self.roda("--", "true", execucao="12")[2]
        self.assertEqual(s3["falhasSeguidas"], 0); self.assertIn("voltouEm", s3)

    def test_segundo_comando_falho_recomeca_do_primeiro(self):
        cod, leu, _, _ = self.roda("--espera", "0", "--", "echo a >> passos", "test $(wc -l < passos) -ge 2")
        self.assertEqual((cod, leu, (self.dir / "passos").read_text()), (0, "leu=sim", "a\na\n"))

    def test_leitura_presa_e_encerrada(self):
        cod, leu, sit, _ = self.roda("--limite", "1", "--", "sleep 30")
        self.assertEqual((cod, leu, sit["motivo"]), (0, "leu=nao", "a leitura passou do tempo máximo"))

    def test_motivos(self):
        m = lambda t: executar_coleta.motivo(t)[0]
        self.assertEqual(m("Traceback (most recent call last):\n  File \"x.py\", line 1\nplaywright._impl._errors.Error: Page.goto: net::ERR_CONNECTION_TIMED_OUT at https://mapa-indicadores.agricultura.gov.br/publico/x\nCall log:\n  - navigating to \"https://mapa-indicadores.agricultura.gov.br/publico/x\""),
                         "o site não respondeu a tempo (mapa-indicadores.agricultura.gov.br)")
        self.assertEqual(m("urllib.error.HTTPError: HTTP Error 503: Service Unavailable"), "o site respondeu com erro 503")
        self.assertEqual(m("leitura recusada: aba Fitorg: colunas não encontradas: processo"), "leitura recusada: aba Fitorg: colunas não encontradas: processo")
        self.assertEqual(m("ValueError: aba Fitorg: cabeçalho não encontrado"), "aba Fitorg: cabeçalho não encontrado")
        self.assertEqual(m(""), "terminou com erro, sem mensagem")


class LogDaPlataforma(unittest.TestCase):
    def run_(self, i, conclusao="success", dia="31", hora="12"):
        return {"id": i, "conclusion": conclusao, "status": "completed", "event": "schedule", "html_url": f"u{i}", "created_at": f"2026-12-{dia}T{hora}:00:00Z",
                "run_started_at": f"2026-12-{dia}T{hora}:00:00Z", "updated_at": f"2026-12-{dia}T{hora}:09:00Z", "head_branch": "main"}

    def test_fonte_sem_resposta_nao_aparece_como_concluida(self):
        runs = [self.run_(3, dia="31"), self.run_(2, dia="30"), self.run_(1, dia="29")]
        sit = [{"falhasSeguidas": 2, "desdeIso": "2026-12-30T09:08:30-03:00", "execucao": "3", "motivo": "o site não respondeu a tempo"}]
        e = registrar_execucoes.resumir("X", ["todo dia"], runs, sit)
        self.assertEqual((e["ultima"]["resultado"], e["ultimaComSucesso"]["url"], e["falhasSeguidas"], e["motivo"]), ("fonte sem resposta", "u1", 2, "o site não respondeu a tempo"))

    def test_execucao_que_terminou_por_ultimo(self):
        """Duas execuções juntas: a primeira a começar insiste 15 minutos, não consegue e termina depois da que leu."""
        falhou, leu = {**self.run_(1), "updated_at": "2026-12-31T12:15:05Z"}, {**self.run_(2), "updated_at": "2026-12-31T12:01:00Z"}
        sit = [{"falhasSeguidas": 1, "desdeIso": "2026-12-31T09:15:00-03:00", "execucao": "1", "motivo": "o site não respondeu a tempo"}]
        e = registrar_execucoes.resumir("X", [], [leu, falhou], sit)
        self.assertEqual((e["ultima"]["resultado"], e["ultimaComSucesso"]["url"], e["falhasSeguidas"]), ("fonte sem resposta", "u2", 1))

    def test_sem_falha_aberta(self):
        e = registrar_execucoes.resumir("X", [], [self.run_(2), self.run_(1, "failure", "30")], [{"falhasSeguidas": 0, "execucao": ""}])
        self.assertEqual((e["ultima"]["resultado"], e["ultimaComSucesso"]["url"], e["falhasSeguidas"]), ("concluída", "u2", 0)); self.assertNotIn("motivo", e)

    def test_etapa_com_erro_dentro_de_execucao_concluida(self):
        e = registrar_execucoes.resumir("X", [], [self.run_(2), self.run_(1, dia="30")], [], lambda r: True)
        self.assertEqual((e["ultima"]["resultado"], e["ultimaComSucesso"]["url"], e["falhasSeguidas"]), ("falhou", "u1", 1))

    def test_cruzamento_registra_a_si_mesmo_como_concluido(self):
        os.environ["GITHUB_RUN_ID"] = "9"
        try: e = registrar_execucoes.resumir("X", [], [{**self.run_(9, None), "status": "in_progress"}], [])
        finally: del os.environ["GITHUB_RUN_ID"]
        self.assertEqual(e["ultima"]["resultado"], "concluída")

    def test_coletas_de_cada_workflow(self):
        w = registrar_execucoes.agendadas(str(RAIZ / ".github/workflows"))
        fontes = {c for x in w.values() for c in x["coletas"]}
        self.assertNotIn("Vigia das coletas", w)
        self.assertLessEqual({f[4] for f in vigiar_coletas.FONTES} - {"cruzamento"}, fontes)
        for nome, x in w.items(): self.assertTrue(x["coletas"] or x["arquivo"] == "cruzamento.yml", nome)


class Vigia(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory(); self.dir = pathlib.Path(self.pasta.name); self.hoje = date(2027, 1, 8)
        for _, arq, campo, _, _ in vigiar_coletas.FONTES: self.grava(arq, {campo: ["2027-01-07"] if campo == "diasLidos" else "08/01/2027 07h00"})
        self.grava("validacao.json", {"status": "ok", "verificacoes": []})

    def tearDown(self):
        self.pasta.cleanup()

    def grava(self, arq, v):
        f = self.dir / arq; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(v), encoding="utf-8")

    def test_tudo_em_dia(self):
        self.assertEqual(vigiar_coletas.conferir(self.dir, self.hoje)[1:], ({}, []))

    def test_falha_dentro_do_prazo_nao_avisa_mas_repete_a_semanal(self):
        self.grava("sipeagro_bio.json", {"lidoEm": "28/12/2026 17h16"})
        self.grava("situacao_coletas/sipeagro.json", {"falhasSeguidas": 1, "desde": "04/01/2027 06h50", "motivo": "o site não respondeu a tempo"})
        _, problemas, repetir = vigiar_coletas.conferir(self.dir, self.hoje)
        self.assertEqual((problemas, repetir), ({}, ["sipeagro.yml"]))

    def test_fora_do_prazo_avisa_com_o_motivo(self):
        self.grava("ibama_planilha.json", {"lidoEm": "30/12/2026"})
        self.grava("situacao_coletas/ibama.json", {"falhasSeguidas": 20, "desde": "31/12/2026 07h10", "motivo": "sem conexão com o site (www.ibama.gov.br)"})
        problemas = vigiar_coletas.conferir(self.dir, self.hoje)[1]
        self.assertEqual(list(problemas), ["Ibama, planilha de processos"]); self.assertIn("há 9 dias", problemas["Ibama, planilha de processos"]); self.assertIn("sem conexão", problemas["Ibama, planilha de processos"])

    def test_testes_de_qualidade(self):
        self.grava("validacao.json", {"status": "falha", "geradoEm": "08/01/2027 07h40", "verificacoes": [{"verificacao": "Volume", "status": "falha", "detalhe": "caiu"}]})
        self.assertEqual(list(vigiar_coletas.conferir(self.dir, self.hoje)[1]), ["Testes de qualidade"])

    def test_um_email_por_problema_e_lembrete_semanal(self):
        d = lambda n: date(2027, 1, n)
        avisar, ab = vigiar_coletas.decidir({"A": "…"}, {}, d(8)); self.assertEqual(avisar, ["A"])
        avisar, ab = vigiar_coletas.decidir({"A": "…"}, ab, d(11)); self.assertEqual(avisar, [])
        avisar, ab = vigiar_coletas.decidir({"A": "…", "B": "…"}, ab, d(12)); self.assertEqual(avisar, ["B"])
        avisar, ab = vigiar_coletas.decidir({"A": "…", "B": "…"}, ab, d(15)); self.assertEqual((avisar, ab["A"]["desde"]), (["A"], "2027-01-08"))
        avisar, ab = vigiar_coletas.decidir({}, ab, d(18)); self.assertEqual((avisar, ab), ([], {}))
        self.assertEqual(vigiar_coletas.decidir({"A": "…"}, ab, d(19))[0], ["A"])


if __name__ == "__main__":
    unittest.main()
