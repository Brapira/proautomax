# Manutenção

## Rodar localmente, do zero

!!! warning "Antes de testar contra o Promax"
    - O Promax aceita **uma sessão por usuário**: logar com uma conta que o robô está usando derruba o robô (e vice-versa). Teste com uma conta que **não** esteja na manhã em andamento, e fora dos horários das execuções.
    - Testes **nunca** devem gravar na pasta DataBeer de produção. Use `python -m promax_http.testar`, que grava em `promax_http/saida/`.

1. Python 3.11 ou mais novo e git.
2. Clone `Brapira/proautomax` e mude para o branch `dev/http` (é o que roda em produção).
3. Crie o ambiente e instale as dependências:
    ```bash
    python -m venv .venv
    # Windows: .venv\Scripts\activate   |   Linux: source .venv/bin/activate
    pip install -r requirements-linux.txt
    ```
4. Crie o `.env` na raiz com as variáveis da tabela abaixo (peça os valores a quem administra o atlas).
5. Teste uma rotina sem gravar no destino real:
    ```bash
    python -m promax_http.testar 030312
    ```
6. Para ver uma tela do Promax crua: `python -m promax_http.inspecionar 030111` (salva em `promax_http/inspecao/`).

Para rodar o agente localmente, crie `agente/.env` e rode `python agente/agent.py`. **Cuidado:** ele vai pegar execuções reais da fila do Supabase de produção. Só faça isso com o agente do atlas parado.

## Variáveis de ambiente

### Robô (`~/proautomax/.env`)

| Variável | Para que serve |
|---|---|
| `PROMAX_HTTP_CONTAS` | Contas do Promax usadas em paralelo, separadas por vírgula. Cada uma vira um trabalhador. |
| `PROMAX_HTTP_SENHA_<conta>` | Senha de cada conta da lista acima. |
| `PROMAX_UNIDADE` | Unidade escolhida no login do Promax. |
| `PROMAX_USER` / `PROMAX_PASSWORD` | Conta única, usada se `PROMAX_HTTP_CONTAS` estiver vazio. |
| `DATABEER_BASE` | Pasta raiz onde os arquivos são salvos (no atlas, `~/databeer_local`). Substitui `${DATABEER_BASE}` nos destinos. |
| `RCLONE_REMOTE` | Remote do rclone para onde cada arquivo é copiado (no atlas, `databeer:`). Vazio = não envia. |
| `TEAMS_WEBHOOK_URL` | Webhook do canal do Teams. |
| `HTTP_RETENTATIVAS` | Quantas vezes uma rotina com falha volta para a fila (padrão 2). |
| `LOG_DIR_HTTP` | Pasta dos logs do `main_http.py` (padrão `logs`). |
| `API_<DESTINO>_URL` / `API_<DESTINO>_TOKEN` | Endereço e token de cada destino de "Enviar também por API". |
| `API_TIMEOUT` | Tempo limite do envio por API, em segundos (padrão 60). |
| `SENTINELA_URL`, `SENTINELA_TOKEN` | Fila do Sentinela para o robô da portaria. |
| `PROMAX_SENTINELA_USER`, `PROMAX_SENTINELA_SENHA` | Conta exclusiva do Promax para o robô da portaria. |
| `PROMAX_GRAVAR` | `0` (padrão) = robô da portaria só simula. |
| `ROBO_AVISO_PORTA`, `ROBO_INTERVALO` | Porta local de aviso e intervalo de consulta do robô da portaria. |

### Agente (`~/proautomax/agente/.env`)

| Variável | Para que serve |
|---|---|
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | Acesso ao Supabase com a chave **service_role** (ignora RLS; guarde com cuidado). Obrigatórias. |
| `PROJECT_DIR` | Pasta do projeto (onde está o `main_http.py`). |
| `PYTHON_BIN` | Python do venv do projeto (no atlas, dentro de `~/proautomax/venv`). |
| `SCRIPT_MANHA`, `JSON_MANHA` | Script e JSON do período Promax (padrão `main_http.py` e `rotinas.json`). |
| `AGENT_PERIODOS` | Períodos que este agente atende (no atlas: `manha,cora`). |
| `ENABLE_SCHEDULER` | Liga o agendador interno (`true` no atlas). |
| `AGENDADOR_TOLERANCIA_MIN` | Quantos minutos depois do horário um agendamento ainda dispara (padrão 10). |
| `SYNC_ROTINAS_JSON` | Regerar o `rotinas.json` a partir do painel antes de cada execução (padrão `true`). |
| `POLL_SECONDS` | Intervalo de consulta da fila (padrão 5). |
| `ASSISTENTE_TIMEOUT` | Limite de cada pedido do assistente, em segundos (padrão 900). |
| `CORA_DIR`, `CORA_NODE`, `CORA_SCRIPT` | Onde está a corautomax e como rodá-la. |
| `AGENT_LOG_FILE` | Arquivo de log do agente (padrão `agente/agent.log`). |

## Deploy

### Robô e agente (atlas)

Não há CI/CD: o deploy é manual.

```bash
cd ~/proautomax
git pull                                   # branch dev/http
source venv/bin/activate && pip install -r requirements-linux.txt   # só se mudaram dependências
sudo systemctl restart proautomax-agente
```

- Reinicie **fora** do horário das execuções: uma execução em andamento é interrompida.
- Mudanças só em rotinas criadas pelo assistente, no painel ou em agendamentos **não** precisam de deploy.
- Mudança no `.env` precisa só do `restart`.

O serviço roda o agente que está em `~/proautomax/agente`. Para ver o arquivo da unidade systemd (onde está e o que tem): `systemctl cat proautomax-agente`.

### Painel

O deploy do painel é **manual** na Cloudflare (Workers, projeto `proauto_dash`, na conta do Diego). Fazer push no `main` do `Brapira/proautodash` só guarda o código: não publica. Se a mudança tiver migração (`supabase/migrations/*.sql`), **rode o SQL no Supabase antes** de publicar, senão o painel novo quebra.

Passo a passo, na pasta do `proautodash`, com login na Cloudflare (`npx wrangler login`):

```bash
npm run build && npx wrangler deploy
```

### Versões

Cada entrega ganha uma tag e uma GitHub Release: `v4.x` no `proautomax`, `v1.x` no `proautodash`.

## Alterações comuns

### Criar uma rotina de relatório simples

Use o **Assistente** no painel (ver [Como usar](uso.md)). Não precisa de código nem deploy.

### Criar uma rotina em código

Para telas que o assistente não cobre (passo intermediário, download pelo Gerenciador de Arquivos, telas AJAX):

1. Em `promax_http/rotinas.py`, adicione no dicionário `ROTINAS`:
    ```python
    "020229": RotinaHTTP("020229", lambda p: {"opcaoRel": "1"}),
    ```
    `"valor"` = campo, select ou radio · `True`/`False` = marca/desmarca checkbox · `None` = não envia o campo. Outros parâmetros: `opcao` (botão), `via_quadro` (telas de cadastro), `passos` (envios intermediários), `especial` (função com fluxo próprio), `pesada`.
2. Teste: `python -m promax_http.testar 020229` e compare com o arquivo de produção.
3. Cadastre a rotina no painel (Rotinas → Promax) com o **mesmo código** e o destino.
4. Commit no `dev/http`, deploy no atlas.

### Quando o Promax responde "sem dados"

Algum campo que o JavaScript da tela ajusta ficou diferente. Não adivinhe (cada tentativa gera relatório no Promax de produção):

1. Capture o que o navegador envia (Fiddler ou DevTools). As capturas antigas ficam em `promax_http/capturas/`.
2. Compare: `python -m promax_http.testar --captura <codigo>`.
3. Passe as diferenças para os campos da rotina.

### Trocar senha de uma conta do robô

Atualize `PROMAX_HTTP_SENHA_<conta>` em `~/proautomax/.env` e reinicie o agente.

### Adicionar um destino de API

Coloque `API_<NOME>_URL` e `API_<NOME>_TOKEN` no `.env` do atlas, reinicie o agente e, no painel, marque "Enviar também por API" na rotina com `<nome>`.

## Dependências que exigem atenção

| Item | Atenção |
|---|---|
| Telas do Promax | Se o fornecedor mudar uma tela (nome de campo, botão), a rotina passa a dar "sem dados" ou erro. É o motivo mais comum de manutenção. |
| `rclone` (autorização Microsoft) | O token OAuth do remote `databeer:` pode expirar ou ser revogado (troca de senha, política da Microsoft, conta desativada). Hoje está na conta do Isac: **troque por uma conta de serviço ou por um aplicativo do Entra ID antes da saída dele**. Reautorize com `rclone config reconnect databeer:`. |
| Supabase (self-hosted) | Roda no próprio atlas, sem custo nem limite de plano. Há backup diário às 02:30. A TI cuida sozinha de atualização e disco: o banco divide o disco com os arquivos e logs do robô. |
| Webhook do Teams | Já está no formato novo (Workflows). Se o fluxo for apagado ou o dono dele sair da empresa, os avisos param: crie outro e troque `TEAMS_WEBHOOK_URL`. |
| `supabase` (Python) | Usado com `>=2.4.0`, sem versão fixa. Uma versão nova com mudança de API pode quebrar o agente após um `pip install`. |
| Certificado intermediário | `promax_http/certs/sectigo_ov_r40.pem`, válido até 2040. Se o Promax trocar de certificadora, o login falha com erro de SSL; baixe o intermediário novo e coloque na pasta. |
| `rotinas.json` | Gerado pelo agente a partir do painel. **Não faça commit** dele. |
| Arquivos `*_Full.txt` e `*.saz` | Capturas completas de tráfego do Fiddler, com dados de clientes e de sessão. Ficam fora do git (`.gitignore`); não compartilhe. Já `promax_http/capturas/*.json` (só os campos do formulário de cada rotina) estão no git. |
| Versão Selenium (removida) | Saiu do repositório em dezembro de 2026. Se precisar consultar: `git checkout legado-selenium`. |
