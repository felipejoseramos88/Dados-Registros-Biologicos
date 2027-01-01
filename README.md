# API Agrofit · BioCAZ

Coletas automáticas de dados públicos para a aba Registros da plataforma de Inteligência de Mercado BioCAZ: produtos biológicos em vigor, registros concedidos, pedidos de registro, estabelecimentos e dados de território.

## Visão geral

| Coleta | Fonte pública | Frequência | Gera |
|---|---|---|---|
| Agrofit | Dados abertos do MAPA (produtos formulados) | Diária, 06h17 | `dados/agrofit_bio.json`, `dados/agrofit_bio_produtos.json`, `dados/agrofit_movimentos.csv` |
| Diário Oficial | DOU seção 1, pelo INLABS (Imprensa Nacional): atos da CGAA/MAPA e resoluções de toxicologia da Anvisa | Dias úteis, 06h47 | `dados/dou_atos_cgaa_bruto.json`, `dados/dou_registros_cgaa.json`, `dados/dou_anvisa_bruto.json`, `dados/dou_anvisa_toxicologia.json` |
| MAPA · documentos da CGAA | Páginas "Informações técnicas" e "Filas de registro" do MAPA | Dias úteis, 07h03 (só processa arquivo novo ou alterado) | `dados/mapa_documentos.json`, `dados/mapa_registros_concedidos_bio.json`, `dados/mapa_filas_cgaa.json`, `dados/mapa_distribuicao.json` |
| Cruzamento e conferência | Arquivos acima | Dias úteis, 07h29, e logo após Agrofit, Diário Oficial e MAPA | `dados/chaves_produtos.json`, `dados/conferencia.json`, `dados/painel_registros.json` |
| SIPEAGRO estabelecimentos | Dados abertos do MAPA | Segunda, 06h37 | `dados/sipeagro_bio.json` |
| SIPEAGRO produtos | Painel público SIPEAGRO - Fertilizantes (inoculantes e biofertilizantes) | Dias úteis, 06h57 e 13h27 | `dados/sipeagro_produtos_bio.json` |
| Anvisa | Dados abertos de avaliação toxicológica e Consulta à Situação de Documentos (empresa de cada petição) | Dias úteis, 07h13 | `dados/anvisa_toxicologia_bio.json`, `dados/anvisa_empresas.json` |
| Embrapa | Catálogo público de inoculantes (ATER+ Digital), conferido com o SIPEAGRO | Mensal, dia 7, 07h17 | `dados/embrapa_inoculantes.json` |
| Território e importação | Comex Stat, IBGE (PAM), Banco Central (SICOR), SIPEAGRO | Dias 8 e 22, 07h53 | `dados/comex_fertilizantes.json`, `dados/territorio.json`, `dados/territorio_municipios.csv` |

Todos os horários são de Brasília. A rotina da plataforma lê os arquivos às 07h44. O GitHub pode atrasar tarefas agendadas em horários de pico, às vezes por horas; por isso Agrofit, Diário Oficial e MAPA têm uma segunda tentativa no início da tarde, e o cruzamento roda logo depois de cada coleta principal. A data, a hora e o resultado da última execução de cada coleta ficam em `dados/execucoes.json` (`registrar_execucoes.py`). Cada tarefa pode ser disparada à mão em Actions › nome da tarefa › Run workflow.

## Quando uma fonte não responde
Site público fora do ar é rotina. Uma falha passageira não gera e-mail e não muda o dado que já estava valendo:

1. `executar_coleta.py` roda cada coleta com até três tentativas, com intervalo entre elas.
2. Se a fonte continuar sem responder, nada do que foi lido pela metade é gravado. O motivo, a data e a quantidade de execuções seguidas sem leitura ficam em `dados/situacao_coletas/<coleta>.json`, e a execução termina sem erro.
3. `registrar_execucoes.py` leva isso para o log da plataforma: a coleta aparece como "fonte sem resposta", com a data da última leitura boa. Se o próprio GitHub estiver instável, o log fica com o último registro conhecido e o cruzamento segue.
4. A próxima execução do dia tenta de novo. As coletas semanais e mensais que ficaram sem leitura são disparadas outra vez pela Vigia das coletas, todo dia útil, até dar certo.

**Vigia das coletas** (`vigiar_coletas.py`, dias úteis, 16h37). É a única execução deste repositório que gera e-mail. Ela compara a data de leitura que cada arquivo de dados traz com o prazo normal da fonte (5 dias para Ibama, MAPA, Agrofit, Anvisa e cruzamento; 7 para Diário Oficial e SIPEAGRO produtos; 14 para SIPEAGRO estabelecimentos; 24 para importação e território; 40 para Embrapa; 60 para o cadastro CNPJ) e vê se os testes de qualidade reprovaram o último cruzamento. Passou do prazo, a execução termina com erro de propósito, com o nome da fonte e o motivo. Cada problema gera um e-mail quando aparece e outro a cada sete dias enquanto continuar aberto.

Por isso as tarefas têm `continue-on-error`: no GitHub elas constam como concluídas mesmo quando uma etapa falha. O resultado de verdade está em `dados/execucoes.json` e no log da plataforma.

## Regras do repositório
- Só fontes públicas e legais. Nenhum dado de terceiros obtido por acesso privado.
- Identificação honesta nas requisições: `BioCAZ-inteligencia-de-mercado/1.0 (dados abertos)`.
- Nenhuma tentativa de contornar bloqueio, CAPTCHA ou limite de acesso dos sites.
- Credenciais só nos Segredos do repositório (Settings › Secrets and variables › Actions). Nunca no código.
- Novidades são testadas primeiro no ramo `teste-sipeagro-produtos` e só depois vão para `main`.

## Agrofit (diário)
Arquivo oficial de produtos formulados do Agrofit, nos dados abertos do MAPA (licença CC-BY):
https://dados.agricultura.gov.br/dataset/sistema-de-agrotoxicos-fitossanitarios-agrofit

O script `coleta_agrofit.py` lê só esse arquivo público e não acessa o site de consulta do Agrofit.

- `dados/agrofit_bio.json`: resumo (total de produtos formulados, biológicos, grupos de agente, classes, agentes, titulares, culturas, data do arquivo e da leitura).
- `dados/agrofit_bio_produtos.json`: lista dos produtos biológicos (registro, marca, ingrediente ativo, titular, grupo, nº de culturas e pragas).
- `dados/agrofit_movimentos.csv`: a cada coleta, os produtos que entraram ou saíram do cadastro em relação ao dia anterior.

Teste local:

    python coleta_agrofit.py --arquivo teste/amostra.csv --saida /tmp/agrofit_bio.json

**Critério de biológico.** Se o arquivo tiver uma coluna que marque o produto como biológico, ela é usada. Se não tiver, o produto entra quando o ingrediente ativo traz um agente biológico conhecido (fungos, bactérias, vírus, macrobiológicos, semioquímicos, extratos) ou a classe indica microbiológico, biológico ou feromônio. O resumo informa qual critério foi usado.

**Limitação conhecida.** Os dados abertos do Agrofit estão atrasados em relação aos registros publicados: dos 45 biológicos registrados entre 17/09 e 11/12/2026, só 4 constavam no arquivo de 20/12/2026. O Agrofit segue como fonte dos produtos em vigor; os registros novos vêm do Diário Oficial.

## Diário Oficial (dias úteis)
`coleta_dou.py` entra no INLABS com a conta da BioCAZ, baixa a seção 1 do DOU em XML de cada dia útil ainda não lido e guarda os atos da Coordenação-Geral de Agrotóxicos e Afins (CGAA/DSV/SDA/MAPA). `extrair_atos_cgaa.py` separa o conteúdo dos atos.

- `dados/dou_atos_cgaa_bruto.json`: texto completo de cada ato da CGAA, com data de publicação, e a lista dos dias já lidos. A coleta é incremental e acumula o histórico, porque o INLABS só mantém os últimos 4 meses.
- `dados/dou_registros_cgaa.json`:
  - `concedidos`: registros concedidos (titular, CNPJ, marca, nº de registro, processo MAPA, data de protocolo quando o ato informa, agente biológico, indicação, ato e data de publicação);
  - `pedidos`: resumo dos pedidos de registro publicados pelo art. 14 do Decreto 4.074/2002 (requerente, marca, ingrediente ativo, classe de uso, data de protocolo, processo MAPA, ato e data de publicação);
  - `posRegistro`: alterações em produtos já registrados (nova marca, nova cultura ou alvo, fábrica, titularidade, cancelamento e outras), com tipo, produto, registro, processo, ato e data;
  - `pleitos`: o que muda em pedidos ainda sem registro, publicado nos atos de pós-registro: cancelamento, troca de marca e transferência de titularidade, pelo número do processo do pedido. Retificação substitui o item original; item tornado sem efeito por ato posterior fica marcado em `semEfeito` e não vale;
  - `semEfeito`: registros e pedidos que um ato posterior desfez, item a item ou com o ato inteiro (`atosDesfeitos`). Saem de `concedidos` e de `pedidos`. Quando o ato desfeito é o inteiro, vale a edição do Diário Oficial citada no texto: em 30/12/2026, o Ato nº 86 desfez a publicação de 23/12 do Ato nº 82, e a de 22/12 continuou valendo;
  - `atos`: lista dos atos por tipo (concessão, pedido, pós-registro, outro), com `itensTexto` (itens contados no texto por uma marca que não depende da numeração) e `itensLidos`;
  - cada item traz `biologico: true/false` e `criterio`, o motivo da marcação.

A numeração dos itens varia de um ato para outro ("1-a)", "01 - a)", "45--a.", "68.-a.") e o leitor aceita todas as formas já vistas. Ato publicado de novo em outra edição conta uma vez.

**Resoluções da Anvisa.** Na mesma leitura (edições normais e extras da seção 1), `coleta_dou.py` guarda as resoluções da Gerência-Geral de Toxicologia e `extrair_resolucoes_anvisa.py` tira delas, para os produtos biológicos, a marca, a empresa com CNPJ, o número do processo, o expediente e o resultado (aprovado, reprovado ou desistência), no registro e no pós-registro. É a única fonte pública em que a Anvisa mostra o nome do produto ao lado do processo. O INLABS tinha as resoluções de 02/09/2026 em diante. Todo processo e toda petição de biológico do anexo têm de virar um item; o que sobrar aparece em `controle` e gera alerta. O número do processo sai com ou sem pontuação, e às vezes a marca, o processo e a petição saem no mesmo parágrafo: o leitor aceita as três formas.

Segredos necessários: `INLABS_EMAIL` e `INLABS_SENHA`.

**Leitura de 24/08 a 24/12/2026:** 63 produtos formulados biológicos registrados (atos publicados em 17/09, 28/10, 11/12 e 23/12) e 66 pedidos de registro de biológicos.

**Início da coleta.** A coleta começou com os 4 meses disponíveis no INLABS (a partir de 24/08/2026). O intervalo entre o fim da planilha do MAPA e esse dia foi conferido à mão (ver "Intervalo sem fonte").

**Critério de biológico** (campo `criterio`), na ordem:
1. `agente`: o ato informa o agente biológico em "Nome científico", "Nome comum" ou "Ingrediente ativo" (lista de agentes em `identidade.py`, a mesma do de-para);
2. `classe`: a classe de uso do pedido é microbiológica, macrobiológica, bioquímica, semioquímica ou extrato;
3. `ingrediente`: todos os ingredientes já constam como "Bio" na planilha de registros concedidos do MAPA. É onde entram feromônios, reguladores de crescimento e outros produtos de baixo impacto, que a planilha conta como biológicos;
4. `fila MAPA`: o processo está ou esteve na fila de bioinsumos ou de orgânicos da CGAA, ou nas listas de distribuição de biológicos e baixo impacto;
5. `fila Ibama`: o produto está na fila de bioinsumos do Ibama, com a mesma empresa e o mesmo ano de processo.

Assim, o ano segue o mesmo critério dos anteriores, que vêm da planilha do MAPA. Produto técnico fica fora da contagem por ano.

**A classificação final é a do MAPA.** O Diário Oficial não traz o tipo do produto. Quando a planilha de registros alcança o registro, vale o tipo que ela informa: `naoBiologicos`, em `dados/mapa_registros_concedidos_bio.json`, lista os formulados que o MAPA classifica como PF, PFN ou PF/PTE, e eles saem da conta e da lista de biológicos (continuam como registrados na fila de pedidos). Na planilha de 31/12/2026 foram quatro: NEMATON, VACRES, SUGARMAX e BTP 171-21A EW.

## SIPEAGRO (semanal)
`coleta_sipeagro.py` lê os estabelecimentos da área de fertilizantes, inoculantes e corretivos nos dados abertos do MAPA e grava `dados/sipeagro_bio.json`: fábricas e importadores de inoculante e biofertilizante por UF e empresa, e revendas (comerciantes) por UF e município.

## Território e importação (dias 8 e 22)
- `coleta_comex.py` → `dados/comex_fertilizantes.json`: importação de adubos e fertilizantes (capítulo 31 da NCM) pela API do Comex Stat, total do ano, comparação com o ano anterior, estados de destino e série mensal.
- `coleta_territorio.py` → `dados/territorio.json` e `dados/territorio_municipios.csv`: para os municípios de MT, GO, MG, BA, TO, MA e PI, área plantada das culturas-alvo (IBGE, PAM), crédito de custeio agrícola da safra corrente e do mesmo período do ano anterior (Banco Central, SICOR), revendas com registro ativo (SIPEAGRO) e mercado potencial estimado de biológicos.
- A API do Banco Central só aceita até 5.000 linhas por consulta e não pagina; a coleta divide as consultas por estado, mês e produto. Meses fechados ficam em `dados/cache_sicor/` para não serem consultados de novo. Uma coleta completa leva cerca de uma hora.
- Para coletar só a importação, rode a tarefa manualmente marcando "Coletar só a importação de fertilizantes".

## Ibama · andamento de processos (dias úteis)
`coleta_ibama.py` acha na página "Consulta de processos" do Ibama o link da planilha "Consulta ao andamento de processos", mantida pela coordenação que analisa os pedidos (CConp), baixa o arquivo e grava `dados/ibama_planilha.json`: um pedido por linha das abas de registro (Biológicos e Fitorg) e de pós-registro, com processo, protocolo, produto, requerente, ingrediente, situação, posição na fila e data da última atualização. Roda às 06h41, 10h41 e 15h11 (Brasília).

- O texto é o da planilha; nada é completado. `arquivoDe` é a data do arquivo e `ultimaMudanca`, a da última mudança de situação escrita pelo próprio Ibama.
- Se o arquivo não vier, vier em outro formato, sem uma das abas ou com queda brusca de linhas, nada é gravado e o motivo vai para o log (ver "Quando uma fonte não responde").
- Até 28/12/2026 a fila vinha do painel Bioinsumos (Power BI), lido no navegador. Esse painel estava desatualizado: o pedido mais novo dele era de 24/07/2026. As leituras antigas ficam em `dados/ibama_painel.json` e `dados/ibama_painel/`, só como histórico.

## MAPA · documentos da CGAA (dias úteis)
`coleta_mapa.py` lê as páginas públicas "Informações técnicas" e "Filas de registro de agrotóxicos" do MAPA, acha os arquivos pelo nome e pelo texto do link e guarda o hash de cada um em `dados/mapa_documentos.json`. Só baixa e processa de novo quando um arquivo aparece ou muda.

- `dados/mapa_registros_concedidos_bio.json`: produtos biológicos (Tipo Bio e Bio/Org) da planilha oficial de registros concedidos, com registro, processo, protocolo, aprovação, dias de tramitação e contagem por ano.
- `dados/mapa_registros_resumo.json` (`resumo_mapa.py`): quadro "Planilha oficial do MAPA" da plataforma, contado na planilha inteira: totais por ano, meses, grupos, espécies, empresas, tempos e últimos registros. Antes de 28/12/2026 esse quadro vinha de uma leitura parcial, com cerca de 85% das linhas. A divisão entre produtos formulados e técnicos segue a coluna Tipo, como na aba Resumo da planilha (PT, PTN, PTE e pré-mistura são técnicos). `totaisDoMapa` guarda os totais por ano que o próprio MAPA escreve nessa aba, e o teste de qualidade compara com a leitura linha a linha.
- Data da planilha: a que o MAPA escreve na página, ao lado do link (em número ou por extenso); sem ela, a do nome do arquivo; sem as duas, a da última gravação do próprio arquivo.
- `dados/mapa_filas_cgaa.json`: filas conjuntas CGAA de Bioinsumos, Orgânicos e pós-registro (bioinsumos, orgânicos e inclusão de alvo), com posição, empresa, processo, marca, ingrediente e status, e o resumo por status.
- `dados/mapa_distribuicao.json`: processos liberados para análise nas listas de distribuição (Ato 62/2025), por lista e seção.

## SIPEAGRO produtos, Anvisa e Embrapa
- `coleta_sipeagro_produtos.py` (dias úteis): produtos registrados das categorias inoculante e biofertilizante no painel público SIPEAGRO - Fertilizantes, aberto num navegador comum, sem login.
- `coleta_anvisa.py` (dias úteis; a lista de petições em andamento muda todo dia, o tamanho da fila sai por mês): filas de avaliação toxicológica de produtos biológicos e orgânicos nos dados abertos da Anvisa. Traz processo, assunto e situação, sem empresa nem produto.
- `coleta_anvisa_empresas.py` (na mesma execução): varre por partes a base aberta "Consulta à Situação de Documentos" (cerca de 6 GB, 17 milhões de linhas, sem guardar o arquivo) e traz a empresa e o CNPJ de cada petição da fila, pelo mesmo processo e expediente, e todas as petições de registro de produto biológico, inclusive as concluídas (`registro`), e as petições de toxicologia da BioCAZ. Só varre quando há petição nova, quando alguma sai da fila ou a cada 7 dias, e nunca duas vezes o mesmo arquivo. A Anvisa não informa o nome do produto: a ligação com os pedidos está em "Situação na Anvisa".
- `coleta_embrapa.py` (mensal): catálogo público de inoculantes da Embrapa, conferido com os produtos do SIPEAGRO.

## Cruzamento das bases e conferência
`cruzar_bases.py` liga o mesmo produto entre Diário Oficial, planilha de registros, filas CGAA, listas de distribuição e Agrofit.

- `dados/chaves_produtos.json`: um item por produto, com todos os números de processo, o registro, empresas, CNPJ, marcas, agente, as etapas em cada fonte, a situação atual e o nível da ligação.
- `dados/conferencia.json`:
  - registrado e ainda na fila do MAPA (fila publicada desatualizada);
  - registrado e fora do Agrofit;
  - empresas diferentes para o mesmo processo (a planilha de registros fica fora desta checagem, porque às vezes traz a consultoria de registro);
  - pedido publicado no Diário Oficial que ainda não aparece em nenhuma fila;
  - ligações feitas por nome (nível B) e marcas iguais com empresas diferentes (nível C, não ligadas);
  - atualidade de cada fonte, com alerta quando passa do limite (Diário Oficial 5 dias, Agrofit 3, filas 45, planilha de registros 90, distribuição 180);
  - produtos da BioCAZ.
- `dados/painel_registros.json`: recorte que a aba Registros da plataforma usa (registros e pedidos do Diário Oficial, planilha de 2026, filas, conferência e índice de busca), montado por `montar_painel_registros.py`.

**Níveis de ligação.** A: processo MAPA ou registro iguais. B: mesma empresa e mesma marca, sem processo em comum, marcada como provável. C: mesma marca com empresas diferentes, não liga e vai para a conferência. Situação atual: registro > Agrofit > fila > distribuição > pedido.

**Fila consolidada Ibama × MAPA.** `montar_fila_ibama.py` roda em todo cruzamento e mantém `dados/ibama_fila_processos.json` com um pedido por linha, a partir das fontes do dia. Produto novo em qualquer uma delas entra sozinho:
- **Ibama** (planilha), pelo número do processo: pedido aberto atualiza situação e posição; concluído vai para "Ibama concluído, aguardando registro no MAPA"; indeferido ou cancelado vai para `encerrados`, com a data da decisão; pedido novo entra conforme a situação. Pedido aberto que sai da planilha segue como pedido do MAPA, se tiver processo lá, ou vai para `encerrados` como "Saiu da planilha do Ibama";
- **MAPA** (filas conjuntas), pelo número do processo: fila, posição e situação vêm sempre do arquivo atual, e pedido novo entra na etapa "só no MAPA";
- a linha do Ibama e a do MAPA viram uma quando produto e empresa são os mesmos, com um único candidato de cada lado, no mesmo ano de protocolo ou, entre pedidos em andamento, no ano anterior ou seguinte (`unioes`, com a regra usada). Nomes só parecidos não são unidos (`mudancas.possiveisPares`).

`mudancas` traz o que entrou, mudou, concluiu ou foi encerrado no dia. A fila vai para a plataforma dentro de `dados/painel/registros_base.json`, junto com o de-para feito sobre ela: a leitura do Ibama e o de-para chegam sempre juntos. Os inoculantes têm chave própria (registro SIPEAGRO) e são conferidos com a Embrapa.

**Visão por produto da BioCAZ e outros blocos.** `blocos_registros.py` monta, a cada execução, os blocos que antes eram preenchidos à mão: os produtos da BioCAZ em processo de registro (pedidos e alterações), com a situação em cada órgão, e os já registrados; o resumo da planilha do Ibama; a situação no MAPA por etapa e as divergências entre as bases; as filas de pós-registro do MAPA. Inoculantes, biofertilizantes e a fila da Anvisa saem de `blocos_sipeagro_anvisa.py`: o resumo vai em `registros_base.json` (`blocos`) e as linhas, nas partes `registros_ino_N.json` (com o dicionário dos valores repetidos na primeira) e `registros_anv_N.json`. O SIPEAGRO publica o microrganismo no meio da lista de componentes; a separação usa tabelas explícitas, e componente novo fora delas não é adivinhado: gera alerta no teste de qualidade.

Um produto da BioCAZ aparece quando entra na planilha do Ibama, nas filas do MAPA ou no Diário Oficial, e passa para o portfólio quando o registro é publicado. O teste de qualidade reprova a montagem se algum pedido aberto da empresa ficar de fora.

## De-para dos pedidos de registro (aba Registros)
`depara_registros.py` roda no workflow de cruzamento, depois de `montar_fila_ibama.py` e antes de `montar_painel_registros.py`, e liga cada pedido da fila consolidada Ibama × MAPA às bases que mudam todo dia. Saída: `dados/depara_registros.json`, levado à plataforma nas partes `dados/painel/registros_depara_N.json`.

| Regra | Quando liga | Uso |
|---|---|---|
| processo | número do processo no MAPA idêntico | agente, situação na fila, registro |
| nome | mesmo produto (marca a marca, sem acento, espaço, pontuação e sem o sufixo com o nome da empresa), mesma empresa e mesmo ano de protocolo, com um único candidato | igual a processo |
| manual | vínculo conferido à mão em `dados/depara_manual.json`, com motivo e data | igual a processo |
| pós-registro | o Ibama repete o número do processo do pedido na aba de pós-registro, com a marca de hoje, e essa marca tem um único número de registro, do ano do protocolo em diante: na planilha do MAPA, no Diário Oficial ou no Agrofit, com a mesma empresa, ou em ato de pós-registro do MAPA | registro |

O agente vem das bases do MAPA; quando nenhuma delas o informa, vale o ingrediente da planilha do Ibama, pelo número do processo.

Não liga: nomes com dois ou mais candidatos e alvos já ligados por processo a outro pedido (lista `ambiguos`); mesmo produto e mesma empresa com outro ano de protocolo ou outro processo no MAPA (lista `divergencias`, para conferência). A data da leitura do Ibama não entra em nenhuma regra. Nada é estimado: cada agente e cada registro mostrados na plataforma trazem a fonte e a regra.

**Registrados.** Um pedido conta como registrado só com número e fonte do registro: Diário Oficial (ato e data) ou planilha do MAPA. Isso vale também para os pedidos que a consolidação de 09/12/2026 já contava como registrados (`registrados`), conferidos um a um todo dia. Quando a marca que está no registro é outra, ela também vai no item (`registroMarca` e `marcaNaFonte`). Quando a prova é menos direta, a regra fica escrita no item: `nome e ano` (a fonte traz outro nome de empresa), `nome e empresa` (outro ano de protocolo), `Agrofit` (produto em vigor, sem processo na planilha) ou `pós-registro` (o produto foi registrado com outra marca, ou só aparece em ato de pós-registro; sem a data quando a fonte não a traz). Estar na aba de pós-registro do Ibama não basta para contar como registrado, porque pedido em análise também recebe alteração.

**Cancelados.** Pedido cancelado no Diário Oficial ("cancelamos o pleito de registro") sai de andamento e conta como encerrado, mesmo que ainda esteja aberto no Ibama.

**Vínculos manuais.** `dados/depara_manual.json` tem os vínculos conferidos à mão (`vinculos`), as ligações retiradas (`desvinculos`), cada uma com motivo e data.

**Ajuste automático na plataforma.** Quando o Diário Oficial ou a planilha do MAPA trazem o registro de um pedido que ainda está "em andamento" na última leitura do Ibama, o pedido sai do funil, entra como registrado (com data, número, fonte e regra) e os totais das etapas são recalculados. Isso acontece a cada execução do cruzamento, que roda depois de cada coleta (Diário Oficial, Ibama, MAPA, Agrofit e CNPJ).

**Situação na Anvisa.** `ligar_anvisa.py` roda depois do de-para e procura, para cada pedido em andamento, a petição de avaliação toxicológica na Anvisa (`dados/depara_anvisa.json`). Como a base aberta da Anvisa traz a empresa e não o produto, a situação só aparece quando não há dúvida:

| Regra | Quando liga | O que mostra |
|---|---|---|
| nome | a Anvisa publicou no Diário Oficial o resultado com a marca do pedido e o número do processo, para a mesma empresa | resultado, data, processo e número da resolução |
| par | mesma empresa (raiz de CNPJ), mesma categoria (orgânico ou não) e tipo de produto compatível; entrada na Anvisa a até 7 dias do protocolo no Ibama ou no MAPA (sem solução, até 30 dias); uma só petição possível para o pedido e um só pedido possível para a petição | situação, posição, processo e data de entrada |
| grupo | mais de uma petição possível, todas na mesma situação e em número suficiente para os pedidos | só a situação |

A regra do nome vem primeiro. Petição que já tem nome publicado, no registro ou em alteração posterior, não é ligada por data a outro produto. Nos demais casos o pedido fica como "não identificado", com o motivo: empresa sem petição, pedido sem data de protocolo pública, petições de outra categoria, nenhuma petição por perto, mais de uma petição com situações diferentes, petição da data negada com outra aberta depois, ou petição da data publicada com um nome parecido, mas não igual (para conferir). Entram na conta também os pedidos registrados e encerrados, para que a petição deles não seja atribuída a outro produto. Data de protocolo que não combina com o ano do processo é descartada. A posição na fila é calculada pela ordem de entrada: a Anvisa não numera a fila.

A regra das datas é conferida a cada execução: nos produtos já registrados, a petição ligada tem de estar aprovada antes do registro (em 30/12/2026, 585 de 587); e, nos processos em que a Anvisa publicou o nome do produto no Diário Oficial, a ligação feita só pelas datas tem de dar o mesmo produto (23 de 23).

**Ranking e prazos com o Diário Oficial.** `resumo_registros.py` soma, a cada cruzamento, a planilha do MAPA e os registros do Diário Oficial que ainda não estão nela: espécies e empresas com mais registros nos dois últimos anos, registros por grupo e por mês, e a mediana de dias entre o protocolo no MAPA e o registro, por ano, com a quantidade de registros de cada fonte. Produto com mistura conta em cada espécie. A empresa é a que obteve o registro. Ato que não traz a data de protocolo fica fora da mediana e é contado à parte.

**Alvos dos registros.** `alvos_registros.py` lê a indicação de uso de cada registro de biológico publicado no Diário Oficial, esteja ou não na planilha do MAPA (só o Diário Oficial traz os alvos), e acha os nomes científicos por uma tabela de-para (com grafias variantes, nome comum de referência e classe do alvo). Nome científico fora da tabela entra como está, na classe "Outros", até ser incluído.

**Empresas por raiz de CNPJ.** `coleta_cnpj.py --vistos` (todo dia, no cruzamento) junta os pares nome × CNPJ publicados nos atos da CGAA no Diário Oficial e no SIPEAGRO (`dados/cnpj_vistos.json`). O workflow "Cadastro CNPJ (Receita Federal)" confere todo dia, às 05h11, se a Receita publicou um mês completo que ainda não está no repositório; sem novidade, termina em segundos. Havendo, lê os 20 arquivos em partes (até 4 por vez, com retomada do download); se alguma parte falhar, nada é gravado e a rodada do dia seguinte aproveita as partes já lidas. Ele baixa os arquivos abertos do CNPJ (Empresas e Estabelecimentos, pasta do mês mais recente do compartilhamento público da Receita) e guarda só as raízes vistas, com razão social, nomes fantasia, UF e situação cadastral (`dados/cnpj_receita.json`). No de-para, quando os dois nomes de empresa se resolvem no cadastro, a regra do nome exige a mesma raiz de CNPJ; um nome curto como "PLACE" só se resolve se as suas palavras estiverem nos nomes de uma única empresa do cadastro.

**Virada de ano e tamanho do recorte.** O ano dos quadros vem dos dados: a lista de registros concedidos traz os do ano atual e os do anterior (campos `ano2026`, `ano2027`… em `planilha`), e a plataforma troca de ano sozinha no primeiro registro publicado. Quando o arquivo base passa de 228 KB, `montar_painel_registros.py` move as linhas da fila para as partes `registros_fila_N.json`, formato que a plataforma e o app já leem.

**Testes de qualidade.** `validar_dados.py` roda no cruzamento, depois de montar o recorte da plataforma, e grava `dados/validacao.json` (ok, alerta ou falha). Confere: arquivos JSON válidos; todos os registros do ano atual e do anterior na lista da plataforma; queda brusca em relação à versão anterior (registros e pedidos do Diário Oficial, planilha do MAPA, filas da CGAA, Agrofit, SIPEAGRO, vínculos do de-para por processo, empresas com CNPJ); leitura completa dos atos do Diário Oficial (itens do texto contra itens lidos; ato lido com zero itens reprova, item faltando gera alerta); datas em dd/mm/aaaa; integridade do de-para (um item por pedido da fila, mesma leitura do Ibama, nenhum registro ligado a dois pedidos, nenhum processo em duas linhas, nenhum registrado sem número e fonte); planilha do Ibama (todo processo dela está em uma linha da fila, e só em uma, e a leitura tem até 4 dias); visão por produto da BioCAZ (nenhum pedido aberto da empresa fora dela, nenhum sem número de processo); inoculantes e Anvisa (todo produto e toda petição da fonte na plataforma); resoluções da Anvisa (todo processo do anexo lido, e leitura em dia com a dos atos do MAPA); situação na Anvisa (a regra acerta pelo menos 97% dos já registrados, nenhum nome diferente do publicado pela Anvisa, nenhuma petição em dois pedidos, lista e cards da BioCAZ iguais); ranking e mediana refeitos direto das fontes; partes da plataforma com o mesmo `geradoEm`, menos de 250 KB e a fila da mesma leitura do de-para. Em falha, os arquivos da plataforma, o de-para e a fila voltam juntos à última versão boa, a plataforma continua com ela e a Vigia das coletas avisa por e-mail; a rotina da plataforma lê `validacao.json` antes de copiar e registra o motivo no log.

**Testes de leitura.** A pasta `testes/` guarda um exemplo real de cada formato de ato do MAPA e de resolução da Anvisa, e linhas reais das bases para as regras do de-para, com o resultado esperado escrito a partir da leitura do texto. Os testes rodam no início das coletas do Diário Oficial e do cruzamento: se uma mudança no código deixar de ler algum formato, a execução para antes de gravar qualquer dado. Para rodar no computador: `python -m unittest discover -s testes -p "test_*.py"`. Formato novo que aparecer no Diário Oficial entra como mais um exemplo.

**Intervalo sem fonte.** `dados/dou_registros_lacuna.json` guarda a conferência manual de 25/07 a 23/08/2026 (Ato CGAA nº 49), quando a planilha do MAPA já tinha terminado e a leitura do Diário Oficial ainda não tinha começado. A planilha de 31/12/2026 cobre esse intervalo, e a nota deixou de ir para a plataforma.

## Como os dados se cruzam
Chaves usadas para ligar um mesmo produto entre as bases, da mais forte para a mais fraca:
1. Número de processo: Ibama `02001.*`, MAPA `21016.*` ou `21000.*`.
2. Número de registro: liga Diário Oficial, planilha do MAPA e Agrofit depois da concessão.
3. Raiz do CNPJ (8 dígitos): identifica a empresa mesmo com grafias diferentes.
4. Nome do produto + empresa + agente: só como reforço.

Exemplo: o BV0524 WP (Vittia, CNPJ 45365558) estava na fila do MAPA com o processo 21016.000258/2026-54; o ato da CGAA publicado em 11/12/2026 traz o mesmo processo e o registro nº 49226.

## Estrutura
- Raiz: scripts das coletas em produção (`coleta_*.py`, `extrair_atos_cgaa.py`, `extrair_resolucoes_anvisa.py`), do cruzamento e `identidade.py`, com as regras usadas em mais de uma etapa (agentes biológicos, nome de produto, empresa e ano do processo). `executar_coleta.py`, `gravar.sh`, `registrar_execucoes.py` e `vigiar_coletas.py` cuidam das tentativas, da gravação, do log e dos avisos.
- `dados/`: arquivos gerados, lidos pela plataforma.
- `ferramentas/`: scripts de exploração e teste.
- `teste/`: amostras para teste local.
- `testes/`: testes automáticos e os exemplos reais que eles usam.
- `.github/workflows/`: tarefas agendadas.
