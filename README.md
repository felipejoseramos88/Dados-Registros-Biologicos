# API Agrofit · BioCAZ

Coletas automáticas de dados públicos para a aba Registros da plataforma de Inteligência de Mercado BioCAZ: produtos biológicos em vigor, registros concedidos, pedidos de registro, estabelecimentos e dados de território.

## Visão geral

| Coleta | Fonte pública | Frequência | Gera |
|---|---|---|---|
| Agrofit | Dados abertos do MAPA (produtos formulados) | Diária, 06h17 | `dados/agrofit_bio.json`, `dados/agrofit_bio_produtos.json`, `dados/agrofit_movimentos.csv` |
| Diário Oficial | DOU seção 1, pelo INLABS (Imprensa Nacional) | Dias úteis, 08h17 | `dados/dou_atos_cgaa_bruto.json`, `dados/dou_registros_cgaa.json` |
| SIPEAGRO | Dados abertos do MAPA (estabelecimentos) | Segunda, 06h37 | `dados/sipeagro_bio.json` |
| Território e importação | Comex Stat, IBGE (PAM), Banco Central (SICOR), SIPEAGRO | Dias 8 e 22, 07h53 | `dados/comex_fertilizantes.json`, `dados/territorio.json`, `dados/territorio_municipios.csv` |

Todos os horários são de Brasília. A rotina da plataforma lê os arquivos às 07h44. Cada tarefa também pode ser disparada à mão em Actions › nome da tarefa › Run workflow.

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

## Em teste (ramo `teste-sipeagro-produtos`)
| Coleta | Fonte | Situação |
|---|---|---|
| Produtos do SIPEAGRO (inoculantes e biofertilizantes) | Consulta pública de produtos do SIPEAGRO | `dados/sipeagro_produtos_bio.json`; rodou como teste |
| Conferência Embrapa | Lista pública de inoculantes da Embrapa | `dados/embrapa_inoculantes.json`; rodou como teste |
| Anvisa | Avaliação toxicológica de biológicos | `dados/anvisa_toxicologia_bio.json`; rodou como teste |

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
