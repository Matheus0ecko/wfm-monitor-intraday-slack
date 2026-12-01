# WFM: monitor intraday com alertas no Slack (replay de dados reais)

Compara a cada intervalo de 30 min o **previsto × realizado** de uma operação real (call center bancário, 1999). Recalcula com Erlang C quantos agentes o volume real exigia, confronta com os agentes que estavam operando e **alerta no Slack** os piores intervalos, junto com o impacto do dia em horas-agente.

Os dados vêm do [wfm-databricks-pipeline](https://github.com/Matheus0ecko/wfm-databricks-pipeline), em `data/demanda_intervalo.csv`. A fonte é o Technion SEE Lab, *Anonymous Bank*.

## Replay: domingo, 12/12/1999

Por padrão, o script escolhe o dia útil recente com maior desvio. Neste dia chegaram **2.067 ligações, contra 1.518 previstas (+36%)**:

```
🚨 WFM intraday — 27 intervalo(s) fora da curva; os 5 piores:
10:00 volume +24% (prev 81 / real 101) | SL 4% | faltam 10 agentes
10:30 volume +44% (prev 75 / real 108) | SL 6% | faltam 12 agentes
13:00 volume +28% (prev 58 / real 75) | SL 1% | faltam 6 agentes
13:30 volume +49% (prev 60 / real 89) | SL 3% | faltam 11 agentes
14:30 volume +42% (prev 62 / real 88) | SL 6% | faltam 6 agentes
+22 intervalo(s) com alerta menor
Acumulado do dia: 52.5 h-agente faltando, 2.5 h ociosas (R$ 80)
```

Com `--ate 11:00`, o replay simula o monitor rodando às 11h. Às 10h ele já teria apontado que faltavam 10 agentes, a tempo de acionar hora extra ou remanejar pausas.

## Regra de alerta

Um intervalo gera alerta quando o `|desvio de volume| > 15%` **e** acontece uma destas situações:
- o SLA real fica abaixo de 80%;
- sobram mais de 2 agentes.

A mensagem lista só os **5 piores intervalos**, para não virar ruído no canal.

## Rodar

```bash
pip install -r requirements.txt
python main.py                                  # dry-run: imprime a mensagem
python main.py --dia 1999-12-12 --ate 11:00     # replay até 11h
SLACK_WEBHOOK_URL=https://hooks.slack.com/... python main.py   # envia ao Slack
python -m unittest -v
```

O envio usa um [Incoming Webhook](https://api.slack.com/messaging/webhooks) do Slack, só com `urllib`. A URL fica em variável de ambiente e nunca no código.

## Próximos passos

- Agendar a cada 30 min como task do job no Databricks, lendo a tabela gold.
- Usar o fator de disponibilidade calibrado no [wfm-simulacao-filas](https://github.com/Matheus0ecko/wfm-simulacao-filas), para que "faltam N agentes" reflita os agentes efetivos.
