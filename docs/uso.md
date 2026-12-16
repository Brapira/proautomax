# Como usar

Tudo do dia a dia é feito no **painel (ProAutoDash)**. O painel tem a cara do Windows 95: menu em árvore à esquerda (ProAutoMax → Dashboard, Rotinas, Execuções, Logs, Agendamentos, Estatísticas, Configurações).

!!! info "Termos"
    - **Rotina**: um relatório do Promax que o robô baixa (ex.: 03.03.12 = mapas). O código é o atalho do menu do Promax sem pontos.
    - **Período**: grupo de rotinas. `Promax` (no banco, `manha`) são as rotinas do Promax; `Cora` são as da corautomax, que baixa dados do Cora (sistema da Ambev).
    - **Execução** (run): uma rodada do robô. **Repetição** é uma execução criada por agendamento com recorrência (ex.: a cada 15 min).

## Rodar agora

1. Abra **Dashboard**.
2. Clique em **▶ Iniciar (Promax)** para rodar todas as rotinas ativas do Promax, ou **▶ Iniciar (Cora)**.
3. Para rodar só algumas: **Iniciar rotinas específicas…**, marque as rotinas e confirme. Elas rodam mesmo se estiverem inativas.
4. Para rodar uma sequência (ex.: Promax e depois Cora): **▶ Iniciar sequência…**.

A execução entra na fila e o agente começa em até alguns segundos. Uma execução roda por vez; as outras esperam.

## Acompanhar

- **Dashboard → Status atual**: mostra o que está rodando. O botão **■ Parar** interrompe a execução.
- **Logs**: escolha a execução (ou "Ao vivo") e veja o log linha a linha.
- **Execuções**: histórico com status (✅ sucesso, ⚠️ parcial, ❌ erro), quantas rotinas salvaram, deram erro ou foram ignoradas. Clique numa linha para ver o detalhe e o botão **Ver logs**. As repetições com sucesso aparecem agrupadas por dia (clique para abrir).
- **Estatísticas**: números do mês (execuções, repetições, sucesso, tempo de resposta, duração da manhã, rotinas que mais falham).
- **Teams**: o robô avisa no canal quando começa e termina. Repetições só avisam se der erro.

## Ligar, desligar ou mudar uma rotina

1. **Rotinas → Promax** (ou Cora).
2. Use a caixa **Ativo** para ligar/desligar. Só as ativas rodam na execução completa.
3. **Editar** permite mudar descrição, pasta de destino, nome do arquivo e o envio por API.

Pasta de destino usa `${DATABEER_BASE}` como raiz (a pasta DataBeer). Exemplo: `${DATABEER_BASE}\03 Movimentacao Diaria\03.08.05`. O nome aceita `{DATA_ONTEM}` (vira a data de ontem, ex.: `030805_{DATA_ONTEM}.csv`).

## Criar uma rotina nova sem programar (Assistente)

Serve para relatórios do Promax que se geram com **Visualizar** ou com um botão de exportar (CSV, Excel, Planilha).

1. **Rotinas → 🧪 Assistente**.
2. Digite o código da rotina (ex.: `03.03.12`) e clique **Ler tela**. O robô abre a tela no Promax e mostra os campos.
3. Ajuste os campos. Em campos de data dá para escolher **Hoje**, **Ontem**, **Primeiro dia do mês** etc., que mudam sozinhos todo dia.
4. Escolha o **botão** (Visualizar, Csv…) e, se for Visualizar, se o arquivo sai como CSV ou "Salvar".
5. Clique **Testar** e confira a prévia (número de linhas e colunas).
6. Clique **Salvar como rotina…**, preencha código (único), descrição, destino e nome do arquivo.
7. A rotina nasce **inativa**. Ligue em Rotinas → Promax quando quiser que ela rode.

Para mudar depois: em Rotinas → Promax, clique no botão 🧪 da rotina.

!!! warning "O assistente só lê"
    Botões que gravam no Promax (Salvar, Excluir, Confirmar, Processar, Importar…) aparecem bloqueados e não podem ser usados. Isso é proposital.

## Agendar

1. **Agendamentos → + Novo agendamento**.
2. **Tipo**: Simples (um período) ou Sequência (vários, em ordem).
3. **Rotinas**: "Todas (ativas)" ou "Selecionar específicas".
4. **Horário** e **Dias** da semana.
5. **Recorrência** (opcional):
    - a cada N **minutos** ou **horas**, entre "Das" e "Até" (ex.: 04:00 às 10:00, a cada 15 min);
    - a cada N **dias**, num horário, contando a partir de uma data.
6. **Salvar**. A caixa **Ativo** na lista liga/desliga o agendamento.

## Enviar um relatório também por API

1. Em **Rotinas**, **Editar** a rotina, marque **Enviar também por API** e escreva o nome do destino (ex.: `sentinela-escala`).
2. Peça à TI para colocar no `.env` do atlas `API_<NOME>_URL` e `API_<NOME>_TOKEN` (o nome em maiúsculas, `-` vira `_`) e reiniciar o agente.

A API recebe um JSON `{rotina, gerado_em, linhas:[...]}`. Se a API falhar, o arquivo é salvo normalmente e o log mostra um aviso.

## Feriados

**Configurações → Feriados**: datas extras em que a Cora não deve rodar (somadas às do `config.json` da corautomax).

## Perguntas frequentes

**Uma rotina aparece em "Ignoradas". É erro?**
Não necessariamente. Ignorada = o Promax respondeu que não há dados (ou bloqueou o relatório). Tentar de novo daria o mesmo.

**A execução ficou "Na fila" e não começa.**
Outra execução está rodando (uma por vez). Se nada está rodando há mais de alguns minutos, veja o [Runbook](operacao.md).

**Posso rodar a mesma rotina duas vezes ao mesmo tempo?**
Não. A fila é serial. Se uma repetição ainda está na fila, a próxima vez é pulada.

**Onde está o arquivo?**
No SharePoint "DataBeer - Documentos", na pasta de destino da rotina. Leva alguns segundos depois do "salvo" no log.

**Mudei uma rotina no painel. Preciso reiniciar algo?**
Não. O agente relê as rotinas do painel a cada execução. Só mudanças no `.env` ou no código exigem reiniciar o agente.

**Por que a rotina que criei no assistente não rodou na manhã?**
Ela nasce inativa. Ligue a caixa Ativo em Rotinas → Promax.
