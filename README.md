# Dashboard Colmeia Inteligente BioGlow

Esta aplicação em Python cria dados fictícios de uma colmeia inteligente e exibe uma dashboard interativa com Streamlit e Plotly.

## Funcionalidades

- Geração de 30 dias de leituras horárias
- Gráficos de temperatura, umidade e status da Peltier
- Tabelas com todas as leituras e alertas
- Envio de alertas para o Telegram quando há condições críticas

## Instalação

```bash
pip install -r requirements.txt
```

## Execução

```bash
streamlit run app.py
```

## Configuração do Telegram

1. Crie um bot no BotFather.
2. Copie o token do bot.
3. Inicie uma conversa com o bot no Telegram.
4. Pegue o chat_id usando o método apropriado.
5. Copie o arquivo .env.example para .env e preencha:

```env
TELEGRAM_BOT_TOKEN=seu_token_aqui
TELEGRAM_CHAT_ID=seu_chat_id_aqui
```

Depois disso, a aplicação poderá enviar alertas críticos para o Telegram.
