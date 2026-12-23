# API Agrofit · BioCAZ

Coletas automáticas de dados públicos para a aba Registros da plataforma de Inteligência de Mercado BioCAZ: produtos biológicos em vigor, registros concedidos, pedidos de registro, estabelecimentos e dados de território.

## Visão geral

| Coleta | Fonte pública | Frequência | Gera |
|---|---|---|---|
| Agrofit | Dados abertos do MAPA (produtos formulados) | Diária, 06h17 | `dados/agrofit_bio.json`, `dados/agrofit_bio_produtos.json`, `dados/agrofit_movimentos.csv` |
| Diário Oficial | DOU seção 1, pelo INLABS (Imprensa Nacional) | Dias úteis, 06h47 | `dados/dou_atos_cgaa_bruto.json`, `dados/dou_registros_cgaa.json` |
| MAPA · documentos da CGAA | Páginas "Informações técnicas" e "Filas de registro" do MAPA | Dias úteis, 07h03 (só processa arquivo novo ou alterado) | `dados/mapa_documentos.json`, `dados/mapa_registros_concedidos_bio.json`, `dados/mapa_filas_cgaa.json`, `dados/mapa_distribuicao.json` |
| Cruzamento e conferência | Arquivos acima | Dias úteis, 07h29, e logo após Agrofit, Diário Oficial e MAPA | `dados/chaves_produtos.json`, `dados/conferencia.json`, `dados/painel_registros.json` |
| SIPEAGRO estabelecimentos | Dados abertos do MAPA | Segunda, 06h37 | `dados/sipeagro_bio.json` |
| SIPEAGRO produtos | Painel público SIPEAGRO - Fertilizantes (inoculantes e biofertilizantes) | Segunda, 06h57 | `dados/sipeagro_produtos_bio.json` |
| Anvisa | Dados abertos de avaliação toxicológica | Mensal, dia 6, 07h13 | `dados/anvisa_toxicologia_bio.json` |
| Embrapa | Catálogo público de inoculantes (ATER+ Digital), conferido com o SIPEAGRO | Mensal, dia 7, 07h17 | `dados/embrapa_inoculantes.json` |
| Território e importação | Comex Stat, IBGE (PAM), Banco Central (SICOR), SIPEAGRO | Dias 8 e 22, 07h53 | `dados/comex_fertilizantes.json`, `dados/territorio.json`, `dados/territorio_municipios.csv` |

Todos os horários são de Brasília. A rotina da plataforma lê os arquivos às 07h44. O GitHub pode atrasar tarefas agendadas em horários de pico, às vezes por horas; por isso Agrofit, Diário Oficial e MAPA têm uma segunda tentativa no início da tarde, e o cruzamento roda logo depois de cada coleta principal. A data, a hora e o resultado da última execução de cada coleta ficam em `dados/execucoes.json` (`registrar_execucoes.py`). Cada tarefa pode ser disparada à mão em Actions › nome da tarefa › Run workflow. As coletas tentam de novo quando a fonte não responde.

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
  - `concedidos`: registros concedidos (titular, CNPJ, marca, nº de registro, processo MAPA, agente biológico, indicação, ato e data de publicação);
  - `pedidos`: resumo dos pedidos de registro publicados pelo art. 14 do Decreto 4.074/2002 (requerente, marca, ingrediente ativo, classe de uso, data de protocolo, processo MAPA, ato e data de publicação);
  - `posRegistro`: alterações em produtos já registrados (nova marca, nova cultura ou alvo, fábrica, titularidade, cancelamento e outras), com tipo, produto, registro, processo, ato e data;
  - `atos`: lista dos atos por tipo (concessão, pedido, pós-registro, outro);
  - cada item traz `biologico: true/false`.

Segredos necessários: `INLABS_EMAIL` e `INLABS_SENHA`.

**Primeira leitura (24/08 a 21/12/2026):** 45 biológicos registrados (atos publicados em 17/09, 28/10 e 11/12) e 62 pedidos de registro de biológicos.

**Lacuna conhecida.** A coleta começou com os 4 meses disponíveis no INLABS (a partir de 24/08/2026). A planilha oficial de registros concedidos do MAPA vai até 13/08/2026, então os dias de 14 a 21/08/2026 ainda precisam ser conferidos por outra fonte.

**Critério de biológico.** Registro concedido: nome científico do agente biológico preenchido, ou classe biológica com agente conhecido. Pedido: classe de uso microbiológica, macrobiológica, bioquímica, semioquímica ou extrato, ou ingrediente ativo com agente conhecido.

## SIPEAGRO (semanal)
`coleta_sipeagro.py` lê os estabelecimentos da área de fertilizantes, inoculantes e corretivos nos dados abertos do MAPA e grava `dados/sipeagro_bio.json`: fábricas e importadores de inoculante e biofertilizante por UF e empresa, e revendas (comerciantes) por UF e município.

## Território e importação (dias 8 e 22)
- `coleta_comex.py` → `dados/comex_fertilizantes.json`: importação de adubos e fertilizantes (capítulo 31 da NCM) pela API do Comex Stat, total do ano, comparação com o ano anterior, estados de destino e série mensal.
- `coleta_territorio.py` → `dados/territorio.json` e `dados/territorio_municipios.csv`: para os municípios de MT, GO, MG, BA, TO, MA e PI, área plantada das culturas-alvo (IBGE, PAM), crédito de custeio agrícola da safra corrente e do mesmo período do ano anterior (Banco Central, SICOR), revendas com registro ativo (SIPEAGRO) e mercado potencial estimado de biológicos.
- A API do Banco Central só aceita até 5.000 linhas por consulta e não pagina; a coleta divide as consultas por estado, mês e produto. Meses fechados ficam em `dados/cache_sicor/` para não serem consultados de novo. Uma coleta completa leva cerca de uma hora.
- Para coletar só a importação, rode a tarefa manualmente marcando "Coletar só a importação de fertilizantes".

## MAPA · documentos da CGAA (dias úteis)
`coleta_mapa.py` lê as páginas públicas "Informações técnicas" e "Filas de registro de agrotóxicos" do MAPA, acha os arquivos pelo nome e pelo texto do link e guarda o hash de cada um em `dados/mapa_documentos.json`. Só baixa e processa de novo quando um arquivo aparece ou muda.

- `dados/mapa_registros_concedidos_bio.json`: produtos biológicos (Tipo Bio e Bio/Org) da planilha oficial de registros concedidos, com registro, processo, protocolo, aprovação, dias de tramitação e contagem por ano.
- `dados/mapa_filas_cgaa.json`: filas conjuntas CGAA de Bioinsumos, Orgânicos e pós-registro (bioinsumos, orgânicos e inclusão de alvo), com posição, empresa, processo, marca, ingrediente e status, e o resumo por status.
- `dados/mapa_distribuicao.json`: processos liberados para análise nas listas de distribuição (Ato 62/2025), por lista e seção.

## SIPEAGRO produtos, Anvisa e Embrapa
- `coleta_sipeagro_produtos.py` (segunda): produtos registrados das categorias inoculante e biofertilizante no painel público SIPEAGRO - Fertilizantes, aberto num navegador comum, sem login.
- `coleta_anvisa.py` (mensal): filas de avaliação toxicológica de produtos biológicos e orgânicos nos dados abertos da Anvisa.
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

**Fila do Ibama no cruzamento.** A lista de pedidos do Ibama só existe no painel público Bioinsumos (Power BI), sem arquivo aberto nem API, e o GitHub não lê esse painel. A leitura é feita uma vez por semana no navegador (páginas Fila Biológicos e Fila Fitorg, tabela completa, contagens conferidas com o gráfico da página) e gravada com `ferramentas/painel_ibama_de_texto.py` em `dados/ibama_painel.json`, com cópia em `dados/ibama_painel/AAAA-MM-DD.json`. No cruzamento, `montar_fila_ibama.py` aplica essa leitura a `dados/ibama_fila_processos.json`, sempre pelo número do processo no Ibama: pedido aberto atualiza situação e posição; concluído vai para "Ibama concluído, aguardando registro no MAPA"; indeferido ou cancelado sai para "encerrado"; pedido novo entra conforme a situação; pedido que sumiu do painel fica como estava e é listado para conferência. Nomes parecidos com pedidos das listas do MAPA não são unidos (ficam em `mudancas.possiveisPares`). O resultado vai para a plataforma nas partes `dados/painel/registros_fila_N.json`, e a plataforma usa essa fila quando ela é mais nova que a sua. Os inoculantes têm chave própria (registro SIPEAGRO) e são conferidos com a Embrapa.

## De-para dos pedidos de registro (aba Registros)
`depara_registros.py` roda no workflow de cruzamento, antes de `montar_painel_registros.py`, e liga cada pedido da fila consolidada Ibama × MAPA às bases que mudam todo dia. Saída: `dados/depara_registros.json`, levado à plataforma nas partes `dados/painel/registros_depara_N.json`.

| Regra | Quando liga | Uso |
|---|---|---|
| processo | número do processo no MAPA idêntico | agente, situação na fila, registro |
| nome | nome do produto normalizado idêntico (sem o sufixo com o nome da empresa) e empresa compatível, com um único candidato | agente; registro só se publicado depois da leitura do Ibama |
| manual | vínculo conferido à mão em `dados/depara_manual.json`, com motivo e data | igual a processo |

Não liga: nomes com dois ou mais candidatos, alvos já ligados por processo a outro pedido (lista `ambiguos`) e registros por nome com data anterior à leitura do Ibama (lista `divergencias`, para conferência). Nada é estimado: cada agente e cada registro mostrados na plataforma trazem a fonte e a regra.

**Ajuste automático na plataforma.** Quando o Diário Oficial ou a planilha do MAPA trazem o registro de um pedido que ainda está "em andamento" na última leitura do Ibama, o pedido sai do funil, entra como registrado (com data, número e fonte) e os totais das etapas são recalculados. Isso acontece a cada execução: coleta do Diário Oficial (dias úteis) → cruzamento às 07h29 → cópia das partes para a base da plataforma às 07h44.

**Alvos dos registros.** `alvos_registros.py` lê a indicação de uso de cada registro de biológico publicado no Diário Oficial e acha os nomes científicos por uma tabela de-para (com grafias variantes, nome comum de referência e classe do alvo). Nome científico fora da tabela entra como está, na classe "Outros", até ser incluído.

**Empresas por raiz de CNPJ.** `coleta_cnpj.py --vistos` (todo dia, no cruzamento) junta os pares nome × CNPJ publicados nos atos da CGAA no Diário Oficial e no SIPEAGRO (`dados/cnpj_vistos.json`). O workflow "Cadastro CNPJ (Receita Federal)" confere todo dia, às 05h11, se a Receita publicou um mês completo que ainda não está no repositório; sem novidade, termina em segundos. Havendo, lê os 20 arquivos em partes (até 4 por vez, com retomada do download); se alguma parte falhar, nada é gravado e a rodada do dia seguinte aproveita as partes já lidas. Ele baixa os arquivos abertos do CNPJ (Empresas e Estabelecimentos, pasta do mês mais recente do compartilhamento público da Receita) e guarda só as raízes vistas, com razão social, nomes fantasia, UF e situação cadastral (`dados/cnpj_receita.json`). No de-para, quando os dois nomes de empresa se resolvem no cadastro, a regra do nome exige a mesma raiz de CNPJ; um nome curto como "PLACE" só se resolve se as suas palavras estiverem nos nomes de uma única empresa do cadastro.

**Testes de qualidade.** `validar_dados.py` roda no cruzamento, depois de montar o recorte da plataforma, e grava `dados/validacao.json` (ok, alerta ou falha). Confere: arquivos JSON válidos; queda brusca em relação à versão anterior (registros e pedidos do Diário Oficial, planilha do MAPA, filas da CGAA, Agrofit, SIPEAGRO, vínculos do de-para por processo, empresas com CNPJ); datas em dd/mm/aaaa; integridade do de-para (um item por pedido da fila, mesma leitura do Ibama, nenhum registro ligado a dois pedidos); leitura do painel do Ibama (linhas somam as contagens do gráfico e já foram aplicadas à fila); partes da plataforma com o mesmo `geradoEm` e menos de 250 KB. Em falha, a plataforma continua com a última versão boa, o workflow termina com erro e o GitHub avisa por e-mail; a rotina da plataforma lê `validacao.json` antes de copiar e registra o motivo no log.

**Intervalo sem fonte.** `dados/dou_registros_lacuna.json` guarda a conferência manual de 25/07 a 23/08/2026 (Ato CGAA nº 49), quando a planilha do MAPA já tinha terminado e a leitura do Diário Oficial ainda não tinha começado.

## Como os dados se cruzam
Chaves usadas para ligar um mesmo produto entre as bases, da mais forte para a mais fraca:
1. Número de processo: Ibama `02001.*`, MAPA `21016.*` ou `21000.*`.
2. Número de registro: liga Diário Oficial, planilha do MAPA e Agrofit depois da concessão.
3. Raiz do CNPJ (8 dígitos): identifica a empresa mesmo com grafias diferentes.
4. Nome do produto + empresa + agente: só como reforço.

Exemplo: o BV0524 WP (Vittia, CNPJ 45365558) estava na fila do MAPA com o processo 21016.000258/2026-54; o ato da CGAA publicado em 11/12/2026 traz o mesmo processo e o registro nº 49226.

## Estrutura
- Raiz: scripts das coletas em produção (`coleta_*.py`, `extrair_atos_cgaa.py`).
- `dados/`: arquivos gerados, lidos pela plataforma.
- `ferramentas/`: scripts de exploração e teste.
- `teste/`: amostras para teste local.
- `.github/workflows/`: tarefas agendadas.
