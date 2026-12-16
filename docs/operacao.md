# Runbook

Esta página é para quando algo dá errado. Quase tudo se resolve no servidor **atlas** (Ubuntu) com três comandos:

```bash
sudo systemctl status proautomax-agente     # está rodando?
sudo journalctl -u proautomax-agente -n 200 # últimas linhas do agente
sudo systemctl restart proautomax-agente    # reiniciar
```

Para entrar no atlas: `ssh brapirati@192.168.1.19` (rede interna da empresa).

Têm acesso ao atlas: Isac, Carol, Kim e Diego.

## Sintoma → causa → o que fazer

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Execução fica **"Na fila"** e nada roda há vários minutos | Agente parado ou travado | `systemctl status proautomax-agente`. Se não estiver `active (running)`, `restart`. Veja o motivo em `journalctl`. |
| Execução fica **"Na fila"**, mas outra está **"Rodando"** há muito tempo | Execução anterior travada (ex.: agente reiniciado no meio, a linha ficou "running") | Dashboard → **■ Parar** (apaga a execução travada). Se o agente estiver no meio dela, ele interrompe o robô em até 3 s. |
| Agendamento **não disparou** | Agente estava parado no horário (tolerância: 10 min, `AGENDADOR_TOLERANCIA_MIN`), agendamento inativo, dia da semana desmarcado ou, na recorrência por dias, não era dia | Confira o agendamento no painel. Procure `⏰ agendamento disparou` em `~/proautomax/agente/agent.log`. Se perdeu o horário, rode manualmente no Dashboard. |
| Repetição "pulou" uma vez | A anterior ainda estava na fila (proposital, para não acumular) | Nada. A próxima vez roda. |
| Log diz `Login da conta X falhou` | Promax fora do ar, senha da conta trocada/expirada ou conta bloqueada | Teste o login da conta no navegador. Se a senha mudou, atualize `PROMAX_HTTP_SENHA_<conta>` em `~/proautomax/.env` e reinicie o agente. |
| `Rotinas não executadas (nenhuma conta conseguiu logar?)` + aviso crítico no Teams | Nenhuma conta conseguiu entrar no Promax | Mesmo do item acima, para todas as contas. Verifique se o Promax está no ar. |
| `Sessão do Promax derrubada (outro login com o mesmo usuário?)` | Alguém entrou no Promax com a mesma conta do robô. **O Promax aceita uma sessão por usuário** | Não use as contas do robô para trabalhar no Promax. O robô tenta de novo sozinho (até 3 tentativas). |
| Rotina em **"Ignoradas"** com `sem relatório` | O Promax respondeu "sem dados" ou bloqueou o relatório | Normal em dias sem movimento. Se for sempre, a tela da rotina pode ter mudado no Promax: veja [Manutenção](manutencao.md#quando-o-promax-responde-sem-dados). |
| Rotina com erro `rclone copyto falhou` | Autorização do rclone com a Microsoft expirou, sem internet, ou pasta sem permissão no SharePoint | No atlas, como `brapirati`: `rclone lsd databeer:` testa o acesso. Se pedir login: `rclone config reconnect databeer:`. Hoje a autorização é da conta Microsoft do Isac; depois que ele sair, use a conta de serviço ou o aplicativo do Entra ID que substituir essa autorização (veja [Quem procurar](#quem-procurar)). |
| `Destino inválido neste servidor` | Destino com caminho do Windows (`C:\...`) ou `${DATABEER_BASE}` sem valor no `.env` | Corrija o destino da rotina no painel ou `DATABEER_BASE` em `~/proautomax/.env`. |
| Aviso `envio para a API '...' falhou` | API de destino fora do ar, token errado (401), URL errada (404) ou destino sem `API_<NOME>_URL` no `.env` | O arquivo foi salvo normalmente. Corrija o `.env` e reinicie o agente; a próxima execução envia de novo. |
| Sem avisos no Teams | `TEAMS_WEBHOOK_URL` vazio ou webhook removido do canal | Log mostra `TEAMS_WEBHOOK_URL não configurado`. Crie um novo webhook no canal e atualize o `.env`. Repetições só avisam com erro (proposital). |
| Painel não carrega dados / logs não atualizam ao vivo | Supabase fora, ou Realtime desligado nas tabelas `runs` e `run_logs` | Veja se o Supabase (self-hosted) está no ar. No Studio do Supabase, Database → Replication, confirme Realtime em `runs` e `run_logs`. |
| Agente reinicia sem parar, `SUPABASE_URL e SUPABASE_SERVICE_KEY são obrigatórios` | `.env` do agente apagado ou chave trocada | Restaure `~/proautomax/agente/.env`. A chave service_role fica na configuração do Supabase self-hosted (Studio → Settings → API). |
| Agente loga `erro no loop principal` em sequência | Supabase inacessível (Supabase fora do ar, chave trocada) | O Supabase roda no próprio atlas: veja se ele está no ar e se o `SUPABASE_URL` do `agente/.env` responde. |
| Assistente fica em "aguardando o robô" | O agente só atende o assistente **entre** execuções (uma manhã inteira leva dezenas de minutos) | Espere a execução atual terminar. Se não houver execução, reinicie o agente. Limite por pedido: 15 min (`ASSISTENTE_TIMEOUT`). |
| Painel fora do ar depois de uma mudança | Deploy quebrado na Cloudflare | Veja as versões no painel da Cloudflare (Workers → `proauto_dash`) e volte para a anterior. Ou publique de novo a versão anterior do código. |
| Disco do atlas cheio | Logs locais acumulando (`~/proautomax/logs/http_*.log`, um arquivo por execução; com repetições a cada 15 min são ~100 por dia) | Apague logs antigos: `find ~/proautomax/logs -name 'http_*.log' -mtime +30 -delete`. **Não há limpeza automática**: nem desses logs, nem do `agente/agent.log`, que só cresce. Vale criar um cron com esse `find`. |
| Banco do Supabase grande demais (disco do servidor do Supabase) | `run_logs` cresce com cada execução | Veja o tamanho em [Arquitetura](arquitetura.md#banco-supabase). Apague logs antigos de repetições com sucesso (SQL no fim desta página). |

## Como ver os logs

| O quê | Onde |
|---|---|
| Log de cada execução | Painel → **Logs** (ou Execuções → clique → Ver logs). Fica na tabela `run_logs` do Supabase. |
| Log do agente (fila, agendador, assistente) | `~/proautomax/agente/agent.log` e `sudo journalctl -u proautomax-agente` |
| Log completo do robô de cada execução | `~/proautomax/logs/http_AAAA-MM-DD_HH-MM-SS.log` |
| Avisos | Canal do Teams configurado no webhook |

Linhas úteis para procurar no `agent.log`:

- `▶ iniciando run` / `✔ run ... finalizada: success` — começo e fim de cada execução.
- `⏰ agendamento disparou` — o agendador criou uma execução.
- `🛑 ... removida no painel` — alguém clicou em Parar.

## Reiniciar e publicar

- **Reiniciar o agente**: `sudo systemctl restart proautomax-agente`. Uma execução em andamento é perdida (a linha fica "Rodando"; use **■ Parar** no painel e rode de novo).
- **Publicar código novo do robô**: ver [Manutenção → Deploy](manutencao.md#deploy).
- **Painel**: deploy manual na Cloudflare, ver [Manutenção → Painel](manutencao.md#painel).

## Tarefas agendadas

| Tarefa | O que faz | Quando | Como saber se rodou |
|---|---|---|---|
| Agendador interno do agente | Lê a tabela `schedules` a cada 20 s e cria execuções na fila no horário | Conforme os agendamentos do painel | Painel → Execuções (origem "Agendado" ou "Repetição"); `agent.log` (`⏰`) |
| Execuções agendadas | Rotinas do Promax e da Cora | Em dezembro de 2026: 04:15, 05:00, 05:30, 06:00, 08:00, 08:15, 08:30, 08:50, 10:00 e 11:00. A lista certa é sempre a do painel (Agendar). | Teams + Execuções |
| Repetições | Rotinas específicas a cada N minutos (ex.: 03.11.29 a cada 15 min das 04:00 às 10:00) | Conforme Agendamentos | Execuções (linhas agrupadas "🔁") |

Não há cron do sistema para o robô: tudo passa pelo agendador do agente. Se o agente estiver parado, **nenhum** agendamento roda.

## Quando uma dependência cai

| Dependência | Efeito |
|---|---|
| **Promax** | Logins falham, rotinas dão erro, aviso crítico no Teams. Nada é gravado no Promax (o robô só lê). |
| **Supabase** | Nada novo entra na fila, agendamentos não disparam, painel sem dados. O agente fica tentando e volta sozinho quando o Supabase voltar. |
| **SharePoint / rclone** | O arquivo fica salvo em `~/databeer_local` no atlas, mas a rotina conta como erro e não chega ao DataBeer. A próxima execução envia de novo. |
| **Teams** | Só os avisos se perdem. O robô segue normal. |
| **API de destino (ex.: Sentinela)** | Só um aviso no log. O arquivo é salvo normalmente. |
| **atlas** | Tudo para: execuções, agendamentos, assistente. |
| **Cloudflare** | Só o painel sai do ar. O robô e os agendamentos continuam. |

## SQL úteis (Supabase → SQL Editor)

Tamanho das tabelas:

```sql
select relname as tabela, pg_size_pretty(pg_total_relation_size(relid)) as tamanho, n_live_tup as linhas
from pg_stat_user_tables where relname in ('runs', 'run_logs')
order by pg_total_relation_size(relid) desc;
```

Apagar repetições com sucesso de mais de 30 dias (os logs delas vão junto: `run_logs.run_id` é `on delete cascade`):

```sql
delete from runs where origem = 'repeticao' and status = 'success' and created_at < now() - interval '30 days';
```

Execuções presas em "running":

```sql
select id, periodo, origem, started_at from runs where status = 'running';
```

## Quem procurar

| Assunto | Quem |
|---|---|
| Responsável pelo ProAutoMax | Isac Homonik (TI). **Não há contato reserva.** |
| Suporte do Promax (login, telas que mudaram) | Também é o Isac quem abre chamado com o suporte do Promax. |
| Conta Cloudflare do painel | Diego (TI). |
| Acesso ao atlas | Isac, Carol, Kim e Diego. |
| Depois da saída do Isac | Sem substituto definido. A responsabilidade deve ficar com a Victoria (gerente). |

!!! danger "Antes da saída do Isac"
    - Confirmar com a Victoria quem assume o ProAutoMax e o contato com o suporte do Promax.
    - Trocar a autorização do rclone (`databeer:`), que hoje usa a conta Microsoft do Isac, por uma conta de serviço ou por um aplicativo registrado no Entra ID. Se a conta dele for desativada antes disso, **todas as rotinas passam a dar erro de rclone** e nada chega ao DataBeer.
    - Passar para quem assumir o login de administrador do Supabase e o conteúdo dos `.env` (Carol, Kim e Diego já têm acesso ao atlas).
