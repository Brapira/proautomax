# Arquitetura

## Visão geral

```mermaid
flowchart LR
    U[Pessoa no painel] -->|login, cliques| D[ProAutoDash<br/>Cloudflare]
    D <-->|tabelas + Realtime| S[(Supabase<br/>runs, run_logs, routines,<br/>schedules, settings,<br/>assistente_pedidos)]
    A[Agente<br/>atlas · systemd] <-->|fila, logs, status| S
    A -->|subprocesso| M[main_http.py]
    A -->|subprocesso| C[corautomax<br/>Node, outro repo]
    A -->|subprocesso| AS[promax_http.assistente]
    M -->|HTTPS| P[Promax<br/>brapira.promaxcloud.com.br]
    AS -->|HTTPS, só leitura| P
    M -->|arquivo| L[~/databeer_local]
    L -->|rclone copyto| SP[SharePoint<br/>DataBeer]
    M -->|JSON opcional| API[APIs, ex.: Sentinela]
    M -->|webhook| T[Teams]
```

## Componentes

| Componente | Onde está | O que faz |
|---|---|---|
| **Painel (ProAutoDash)** | Repositório `Brapira/proautodash`, Cloudflare | Interface. Só lê e escreve no Supabase: não fala com o Promax nem com o atlas. |
| **Supabase** | Self-hosted (instalado pela TI) | Fila (`runs`), logs (`run_logs`), cadastro de rotinas (`routines`), agendamentos (`schedules`), configurações (`settings`), pedidos do assistente (`assistente_pedidos`). Login do painel (Supabase Auth). |
| **Agente** | `agente/agent.py`, serviço `proautomax-agente` no atlas | Laço principal: pega a execução mais antiga da fila, roda o script certo como subprocesso, manda cada linha de log para o Supabase e grava o resumo no fim. Também tem o agendador interno e atende o assistente. |
| **Robô HTTP** | `main_http.py` + `promax_http/` | Faz login no Promax, abre cada rotina, gera e baixa o relatório, salva e envia. |
| **Cliente do Promax** | `promax_http/cliente.py` | Repete os pedidos do navegador: login em duas etapas, abrir rotina (MenuID de 12 dígitos), ler o formulário com os valores padrão do HTML e do JavaScript da tela, enviar, baixar de `/pw/tmp/rels/`. |
| **Rotinas em código** | `promax_http/rotinas.py` | Para cada rotina, só o que muda na tela (campos, botão). Algumas têm fluxo próprio (03.08.05 baixa do Gerenciador de Arquivos; 01.05.07.04.02 é tela AJAX). |
| **Assistente** | `promax_http/assistente.py` | Lê uma tela qualquer do Promax, lista campos e botões, testa e devolve uma prévia. Rotinas salvas por ele rodam pela "receita" (`routines.definicao`). |
| **Envio por API** | `function/envio_api.py` | Converte o CSV em JSON e faz POST para o destino configurado no `.env`. |
| **Teams** | `function/teams_notify.py` | Avisos de início, fim e erro crítico. |
| **Robô da portaria** | `sentinela/` | Integração Sentinela → Promax (saída/entrada de caminhões). **Não é usado** na operação; quando roda, só simula (`PROMAX_GRAVAR=0`). Não confundir com a API do Sentinela, outro sistema, que recebe a 03.11.29 e essa sim está em uso. |

A versão antiga, com Selenium (Edge em modo IE + pyautogui + IA lendo a tela, numa VM Windows), foi removida do repositório. Ela ficou guardada na tag git `legado-selenium`.

Não se sabe se o robô da portaria está rodando no atlas. Para conferir: `ps aux | grep sentinela.robo` e `systemctl list-units --type=service | grep -i sentinela` (este último também mostra o serviço da API do Sentinela).

## Caminho de uma execução

1. Alguém clica em **Iniciar** no painel (ou o agendador do agente chega no horário) → nova linha em `runs` com `status = 'queued'`.
2. O agente (a cada 5 s, `POLL_SECONDS`) pega a mais antiga e a marca `running`. O `update ... where status = 'queued'` garante que só um agente a pega.
3. Para o período Promax, o agente **regera o `rotinas.json`** a partir da tabela `routines` (o painel é a fonte da verdade). Execução com lista de rotinas gera o JSON só com elas, todas ativas.
4. O agente roda `python main_http.py` e lê a saída linha a linha. Cada linha vai para `run_logs` em lotes (15 linhas ou 0,8 s).
5. O `main_http.py`:
    - abre **um trabalhador por conta** de `PROMAX_HTTP_CONTAS` (cada um com sua sessão), em paralelo, pegando rotinas de uma fila. Rotinas pesadas começam primeiro;
    - para cada rotina: baixa o relatório → (opcional) envia para a API → salva em `DATABEER_BASE/<destino>/<nome>` (grava `.tmp` e troca no fim) → `rclone copyto` para o mesmo caminho no SharePoint;
    - rotina que falha volta para o fim da fila, até 2 vezes (`HTTP_RETENTATIVAS`); "sem dados" não repete;
    - no fim, imprime o **resumo** (salvas, erros, ignoradas, tempo).
6. O agente lê o resumo do log, decide o status (`success`, `partial`, `error`) e atualiza a linha em `runs`.
7. Se a linha da execução sumir do banco (botão **Parar** no painel), o agente mata o subprocesso em até 3 s.

## Agendador

Thread dentro do agente (`loop_agendador`), a cada 20 s:

- Agendamento simples: dispara se o horário chegou há no máximo 10 min e ainda não disparou hoje. Antes de enfileirar, confere no banco se já existe execução "agendado" nessa janela (protege contra disparo duplo se o agente reiniciar).
- Sequência: enfileira vários períodos em ordem.
- Recorrência em minutos/horas (`repetir_min`, `ate`): cria execuções com `origem = 'repeticao'`, que **não avisam no Teams** (só com erro). Se a anterior ainda está na fila, pula.
- Recorrência em dias (`repetir_dias`, `a_partir_de`): só dispara nos dias que caem na conta.
- `dias_semana`: 1 = segunda … 7 = domingo (o painel grava domingo como 0; o agente converte).

## Assistente

O painel grava um pedido em `assistente_pedidos` (ler tela ou testar). O agente atende **entre** execuções, rodando `python -m promax_http.assistente` com o pedido em JSON pela entrada padrão. Assim o assistente nunca disputa a sessão do Promax com uma execução.

## De onde vêm e para onde vão os dados

| Dado | Origem | Destino |
|---|---|---|
| Relatórios | Promax (`/pw/tmp/rels/` ou Gerenciador de Arquivos na porta 8080) | SharePoint DataBeer (via `~/databeer_local` + rclone) e, opcionalmente, APIs |
| Configuração das rotinas | Tabela `routines` (painel) | `rotinas.json` no atlas, regerado a cada execução |
| Logs | Saída do robô | `run_logs` (Supabase) e `~/proautomax/logs/` |
| Resumo da execução | Últimas linhas do log | `runs` |
| Feriados extras | `settings.feriados_extras` | Variável `CORA_FERIADOS` da corautomax |

## Banco (Supabase)

| Tabela | Conteúdo |
|---|---|
| `runs` | Uma linha por execução: período, status, origem (`manual`, `agendado`, `repeticao`), quem iniciou, horários, duração, listas de salvas/erros/ignoradas. As colunas de custo de IA (`custo_*`, `*_tokens`) ficaram da versão Selenium e vêm sempre 0. |
| `run_logs` | Linhas de log (`run_id`, `ts`, `nivel`, `mensagem`). Apagar uma execução apaga os logs (`on delete cascade`). É a tabela que mais cresce. |
| `routines` | Rotinas: código, descrição, destino, nome, período, ativo, ordem, `api_destino`, `definicao` (receita do assistente). |
| `schedules` | Agendamentos, incluindo recorrência. |
| `settings` | Chave/valor (webhook do Teams no painel, feriados extras, `max_logs`). |
| `assistente_pedidos` | Pedidos do assistente e resultados. |

As mudanças de esquema ficam em `supabase/migrations/` no repositório `proautodash` e são aplicadas **à mão** no SQL Editor do Studio do Supabase.

## Decisões importantes

- **HTTP em vez de navegador.** O Selenium dependia de uma VM Windows com sessão de desktop aberta, Edge em modo IE e IA para ler a tela: lento, caro e frágil. O HTTP repete os pedidos do navegador e roda num servidor Linux comum.
- **Uma sessão por usuário no Promax.** Um login novo derruba o anterior. Por isso cada trabalhador tem sua conta, o robô da portaria tem conta própria e ninguém deve usar as contas do robô no navegador.
- **Uma execução por vez.** A fila é serial de propósito; o paralelismo fica dentro do `main_http.py`, entre contas.
- **O painel é a fonte da verdade.** O `rotinas.json` do servidor é sobrescrito a cada execução (com backup `.bak`). Não edite à mão no atlas.
- **Segredos só no `.env` do atlas.** O painel e o Supabase guardam apenas nomes (ex.: o destino de API), nunca URL com token ou senha.
- **O robô só lê o Promax.** Nenhuma rotina grava no ERP. O assistente bloqueia, no servidor, botões que gravam (Salvar, Excluir, Confirmar, Processar, Importar), relendo a tela a cada uso.
- **Certificado do Promax.** O servidor do Promax não manda o certificado intermediário; ele está em `promax_http/certs/` (público, válido até 2040) e é usado junto com os certificados do sistema (`truststore`).

!!! warning "Permissões do banco (RLS) provavelmente abertas"
    A primeira migração do `proautodash` criou as tabelas `runs`, `run_logs`, `routines`, `schedules` e `settings` com políticas que liberam leitura e escrita para a chave pública (`anon`), e nenhuma migração depois mudou isso. A chave pública vai dentro do site, então quem a pegar pode ler e alterar rotinas, agendamentos e configurações (inclusive o webhook do Teams). Pelo que a TI sabe, isso continua assim. O certo é restringir essas políticas a usuários logados (`authenticated`); o agente não é afetado, porque usa a chave `service_role`.
