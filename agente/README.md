# ProAutoMax — Agente

Ponte entre o painel web (proautodash) e o robô. Roda no atlas (Ubuntu) como o serviço
systemd `proautomax-agente`, com o usuário `brapirati`.

```
Painel  ──insere run 'queued'──▶  Supabase  ◀──lê/escreve──  Agente (atlas)
   ▲                                 │                          │
   └──── logs ao vivo (Realtime) ────┘           dispara main_http.py / corautomax
```

## O que ele faz

- Pega a run `queued` mais antiga e marca como `running` (claim atômico).
- Antes de rodar, regenera o `rotinas.json` a partir da tabela `routines` (`SYNC_ROTINAS_JSON=true`).
- Dispara `main_http.py` (período Promax/`manha`) ou a corautomax (`cora`).
- Lê o stdout linha a linha e grava em `run_logs` (em lote).
- No fim, lê o resumo do log (salvas/erro/ignoradas, duração) e atualiza a linha em `runs`.
- Se a run for apagada no painel, mata o subprocesso.
- Executa **uma run por vez** (serial, de propósito).
- Agendador interno: lê a tabela `schedules` e enfileira no horário (com recorrência opcional).
- Entre uma run e outra, atende os pedidos do Assistente de rotinas do painel.

Convenção de `dias_semana`: `1=Seg, 2=Ter, 3=Qua, 4=Qui, 5=Sex, 6=Sáb, 7=Dom` (bate com o painel).

## Instalação

1. No atlas, dentro de `~/proautomax`, com o venv ativo: `pip install -r requirements-linux.txt`.
2. `cp agente/.env.example agente/.env` e preencha (URL e **service_role key** do Supabase,
   `PROJECT_DIR`, `PYTHON_BIN`, `CORA_DIR`).
3. Teste à mão: `python agente/agent.py`.
4. Em produção ele roda pelo systemd: `sudo systemctl restart proautomax-agente`.

Operação e problemas comuns: `docs/operacao.md`.
