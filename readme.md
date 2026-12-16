# ProAutoMax

Robô que baixa os relatórios do Promax **via HTTP** (sem navegador) e salva no SharePoint (DataBeer).
Roda no servidor atlas (Ubuntu), comandado pelo painel web (proautodash) através do Supabase.

- `main_http.py` → roda as rotinas ativas do `rotinas.json`
- `promax_http/` → cliente HTTP do Promax, rotinas e assistente
- `agente/agent.py` → serviço que pega as execuções do painel e roda o robô
- `function/` → configuração das rotinas, envio por API e avisos no Teams
- `sentinela/` → robô da portaria (ligado, mas ainda sem uso)

Documentação completa: pasta `docs/` (comece por `docs/index.md`).

O robô antigo (Selenium + Edge modo IE) foi removido. Ele ficou guardado na tag `legado-selenium`.
