# ProAutoMax

O ProAutoMax é o robô que **baixa relatórios do Promax** (o ERP da Brapira, em `brapira.promaxcloud.com.br`) todos os dias e salva os arquivos na pasta **DataBeer** do SharePoint, onde o Power BI e as planilhas da empresa os leem. Ele roda sozinho, nos horários cadastrados, e é controlado por um painel web (o **ProAutoDash**), onde dá para ligar e desligar rotinas, agendar, disparar na hora e acompanhar os logs.

Hoje o robô fala com o Promax **por HTTP**, repetindo os mesmos pedidos que o navegador faz. Não abre navegador nem usa IA.

## Quem usa

| Quem | Para quê |
|---|---|
| TI | Mantém o robô, cria e ajusta rotinas, acompanha as execuções no painel. |
| Todas as áreas da empresa | Usam os arquivos salvos no DataBeer (Power BI, planilhas). Nem todas sabem que os arquivos vêm de uma automação, então um relatório desatualizado costuma chegar à TI como "o Power BI está errado". |
| Sentinela (sistema da portaria) | Recebe por API a equipe dos mapas do dia (rotina 03.11.29). |

Só a TI tem login no painel.

!!! danger "Responsável único"
    Hoje o ProAutoMax tem **um responsável só**, Isac Homonik, sem contato reserva. Ele também é quem fala com o suporte do Promax e é dono da autorização do rclone com a Microsoft. Não há substituto definido: depois da saída dele, a responsabilidade deve ficar com a Victoria (gerente). Antes disso, é preciso trocar a autorização do rclone por uma conta de serviço (veja [Runbook](operacao.md#quem-procurar)).

## Onde roda

| Parte | Onde |
|---|---|
| Robô + agente | Servidor **atlas** (Ubuntu), pasta `~/proautomax`, usuário `brapirati`, serviço systemd `proautomax-agente`. Branch em produção: `dev/http`. |
| Painel (ProAutoDash) | `https://proautomax.brapira-api.com`, hospedado na Cloudflare Workers (projeto `proauto_dash`). Código no repositório `Brapira/proautodash`. |
| Banco, login e tempo real | Supabase **self-hosted** no próprio atlas (sem custo). Backup diário às 02:30. |
| Arquivos gerados | SharePoint "DataBeer - Documentos", enviados com `rclone` a partir de `~/databeer_local` no atlas. |

## Stack

- Python 3 (robô `main_http.py`, cliente HTTP do Promax em `promax_http/`, agente em `agente/agent.py`)
- Supabase (Postgres + Auth + Realtime) como fila e configuração
- systemd no Ubuntu (atlas)
- rclone para enviar os arquivos ao SharePoint
- Microsoft Teams (webhook) para avisos
- Painel: React (TanStack Start + Vite), tema Windows 95 (`react95`), hospedado na Cloudflare (repositório separado)
- O mesmo agente também roda a **corautomax** (período "Cora"), um projeto Node/Playwright em outro repositório que baixa dados do **Cora**, sistema da Ambev
- A versão antiga com Selenium (Edge modo IE + IA, numa VM Windows) foi removida do repositório. Ela ficou guardada na tag git `legado-selenium`

## Contas e serviços externos

As credenciais ficam **só** nos arquivos `.env` do servidor atlas: `~/proautomax/.env` (robô) e `~/proautomax/agente/.env` (agente). Nunca no código, nem no Supabase, nem no painel.

| Serviço | Para quê | Conta | Onde ficam as credenciais |
|---|---|---|---|
| Promax (`brapira.promaxcloud.com.br`) | Origem dos relatórios | Contas de robô listadas em `PROMAX_HTTP_CONTAS` (uma sessão por conta) | `~/proautomax/.env`: `PROMAX_HTTP_SENHA_<conta>`, `PROMAX_UNIDADE` |
| Gerenciador de Arquivos do Promax (porta 8080) | Download de arquivos que o Promax gera no servidor (ex.: 03.08.05) | Usa a mesma sessão do Promax | — |
| Supabase | Fila de execuções, rotinas, agendamentos, logs, login do painel | Instância self-hosted. Só entra quem tem a conta de administrador (usuário e senha únicos). | `~/proautomax/agente/.env`: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` |
| SharePoint / OneDrive (DataBeer) | Destino dos arquivos | Conta Microsoft do Isac (provavelmente). **Precisa ser trocada** por outra conta ou por um aplicativo no Entra ID antes de ele sair. | Configuração do rclone do usuário `brapirati` no atlas (`~/.config/rclone/rclone.conf`) |
| Microsoft Teams | Avisos de início, fim e erro | Webhook de um canal (já no formato novo, via Workflows) | `~/proautomax/.env`: `TEAMS_WEBHOOK_URL` |
| Sentinela (API local no atlas) | Recebe a 03.11.29 por API | Token de integração do Sentinela | `~/proautomax/.env`: `API_<DESTINO>_URL` / `API_<DESTINO>_TOKEN` |
| GitHub | Código (`Brapira/proautomax`, `Brapira/proautodash`) | Organização Brapira | Credencial git de quem publica |
| Cloudflare | Hospedagem do painel | Conta Cloudflare do Diego | Login da Cloudflare |

## Páginas

- [Como usar](uso.md): o dia a dia no painel.
- [Runbook](operacao.md): o que fazer quando algo dá errado.
- [Arquitetura](arquitetura.md): como as peças conversam.
- [Manutenção](manutencao.md): como rodar, alterar e publicar.
