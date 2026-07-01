import os
import time
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from dotenv import load_dotenv

try:
    from streamlit_autorefresh import st_autorefresh
except ImportError:
    st_autorefresh = None

load_dotenv()


def classificar_status(linha):
    """Classifica o estado geral da colmeia com base em temperatura e umidade."""
    if linha["temperatura_interna"] > 36.5 or linha["umidade_interna"] > 85:
        return "Emergência"
    if linha["temperatura_interna"] < 32 or linha["umidade_interna"] < 45:
        return "Risco"
    if linha["temperatura_interna"] > 35.5 or linha["umidade_interna"] > 75:
        return "Atento"
    return "Normal"


def gerar_dados_ficticios():
    """Gera um dataset sintético de 30 dias com leituras horárias e eventos de alerta."""
    hoje = pd.Timestamp.now().floor("h")
    inicio = hoje - pd.Timedelta(days=30)
    horas = pd.date_range(start=inicio, end=hoje, freq="h")

    rng = np.random.default_rng(42)
    df = pd.DataFrame({"data_hora": horas})

    indice = np.arange(len(df))
    df["temperatura_interna"] = (
        35.0
        + 0.8 * np.sin(2 * np.pi * indice / 24)
        + 0.25 * np.sin(2 * np.pi * indice / 168)
        + rng.normal(0, 0.2, len(df))
    )
    df["umidade_interna"] = (
        65.0
        - 4.5 * np.sin(2 * np.pi * indice / 24)
        + rng.normal(0, 3.0, len(df))
    )
    df["temperatura_peltier"] = 24.0 + rng.normal(0, 0.8, len(df))

    # Inserção estratégica de eventos críticos para gerar notificações realistas
    pontos_criticos = [120, 250, 470, 620, 850]
    for ponto in pontos_criticos:
        if ponto < len(df):
            df.loc[ponto, "temperatura_interna"] = np.random.uniform(37.2, 38.8)
            df.loc[ponto, "umidade_interna"] = np.random.uniform(87.0, 90.5)

    pontos_frio = [180, 540, 780]
    for ponto in pontos_frio:
        if ponto < len(df):
            df.loc[ponto, "temperatura_interna"] = np.random.uniform(31.0, 31.8)
            df.loc[ponto, "umidade_interna"] = np.random.uniform(41.0, 44.5)

    df["temperatura_interna"] = df["temperatura_interna"].clip(30.5, 39.5)
    df["umidade_interna"] = df["umidade_interna"].clip(38.0, 92.0)
    df["peltier_ligada"] = np.where(
        (df["temperatura_interna"] > 35.5) | (df["umidade_interna"] > 80), 1, 0
    ).astype(int)
    df["status_colmeia"] = df.apply(classificar_status, axis=1)

    return df


def atualizar_leitura_tempo_real(df):
    """Simula uma leitura em tempo real com pequenas variações dinâmicas baseada no tempo."""
    if "historico_tempo_real" not in st.session_state:
        st.session_state.historico_tempo_real = []
    if "evento_peltier_enviado" not in st.session_state:
        st.session_state.evento_peltier_enviado = False

    base = df.iloc[-1].copy()
    instante = time.time()

    temperatura = np.clip(
        base["temperatura_interna"]
        + np.sin(instante / 7) * 0.18
        + np.cos(instante / 23) * 0.06
        + np.random.uniform(-0.08, 0.08),
        30.5,
        39.5,
    )
    umidade = np.clip(
        base["umidade_interna"]
        + np.sin(instante / 11) * 1.15
        + np.cos(instante / 29) * 0.35
        + np.random.uniform(-0.7, 0.7),
        38.0,
        92.0,
    )
    temperatura_peltier = np.clip(24.0 + np.sin(instante / 13) * 0.8, 20.0, 28.0)

    peltier_ligada = int(temperatura > 35.5 or umidade > 80)
    evento_peltier = False

    if not st.session_state.evento_peltier_enviado:
        temperatura += 1.6
        umidade += 6.5
        peltier_ligada = 1
        evento_peltier = True
        st.session_state.evento_peltier_enviado = True

        mensagem = (
            "⚠️ Variação crítica detectada na colmeia BioGlow!\n"
            f"A Peltier precisa ser ligada para estabilizar a temperatura.\n"
            f"Temperatura: {temperatura:.1f}°C | Umidade: {umidade:.1f}%"
        )
        enviar_alerta_telegram(mensagem)

    leitura = {
        "data_hora": pd.Timestamp.now(),
        "temperatura_interna": float(temperatura),
        "umidade_interna": float(umidade),
        "temperatura_peltier": float(temperatura_peltier),
        "peltier_ligada": peltier_ligada,
        "status_colmeia": classificar_status(
            pd.Series({"temperatura_interna": temperatura, "umidade_interna": umidade})
        ),
    }

    st.session_state.historico_tempo_real.append(leitura)
    if len(st.session_state.historico_tempo_real) > 48:
        st.session_state.historico_tempo_real = st.session_state.historico_tempo_real[-48:]

    st.session_state.temperatura_atual = leitura["temperatura_interna"]
    st.session_state.umidade_atual = leitura["umidade_interna"]
    st.session_state.peltier_status = "Ligada" if peltier_ligada else "Desligada"
    st.session_state.status_colmeia = leitura["status_colmeia"]

    return leitura


def identificar_alertas(df):
    """Identifica alertas críticos com base nas regras de negócio."""
    df = df.copy()
    df["variacao_temperatura"] = df["temperatura_interna"].diff()

    alertas = []

    for _, linha in df.iterrows():
        data_hora = linha["data_hora"]
        if linha["temperatura_interna"] > 36.5:
            alertas.append(
                {
                    "data_hora": data_hora,
                    "tipo": "Superaquecimento",
                    "mensagem": f"Temperatura interna acima de 36.5°C ({linha['temperatura_interna']:.1f}°C)",
                }
            )
        if linha["temperatura_interna"] < 32:
            alertas.append(
                {
                    "data_hora": data_hora,
                    "tipo": "Frio excessivo",
                    "mensagem": f"Temperatura interna abaixo de 32°C ({linha['temperatura_interna']:.1f}°C)",
                }
            )
        if linha["umidade_interna"] < 45:
            alertas.append(
                {
                    "data_hora": data_hora,
                    "tipo": "Baixa umidade",
                    "mensagem": f"Umidade abaixo de 45% ({linha['umidade_interna']:.1f}%)",
                }
            )
        if linha["umidade_interna"] > 85:
            alertas.append(
                {
                    "data_hora": data_hora,
                    "tipo": "Alta umidade",
                    "mensagem": f"Umidade acima de 85% ({linha['umidade_interna']:.1f}%)",
                }
            )
        if pd.notna(linha["variacao_temperatura"]) and abs(linha["variacao_temperatura"]) > 2:
            alertas.append(
                {
                    "data_hora": data_hora,
                    "tipo": "Variação brusca",
                    "mensagem": f"Variação de temperatura maior que 2°C ({linha['variacao_temperatura']:.1f}°C)",
                }
            )

    if not alertas:
        return pd.DataFrame(columns=["data_hora", "tipo", "mensagem"])

    return pd.DataFrame(alertas)


def enviar_alerta_telegram(mensagem):
    """Envia uma mensagem para o Telegram usando bot token e chat id do arquivo .env."""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id or bot_token == "coloque_o_token_aqui" or chat_id == "coloque_o_chat_id_aqui":
        st.warning("Configure TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID no arquivo .env antes de enviar mensagens.")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": mensagem, "parse_mode": "HTML"}

    try:
        resposta = requests.post(url, data=payload, timeout=10)
        resposta.raise_for_status()
        return True
    except requests.RequestException as erro:
        st.error(f"Falha ao enviar alerta: {erro}")
        return False


def montar_dashboard():
    """Monta a dashboard completa com gráficos, tabelas e alertas."""
    st.set_page_config(page_title="Dashboard BioGlow", page_icon="🐝", layout="wide")

    st.markdown(
        """
        <style>
        .stApp {
            background: radial-gradient(circle at top left, #1f2a3a 0%, #0d1117 55%, #05070b 100%);
        }
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 1.5rem;
        }
        h1 {
            color: #7df9ff;
            font-weight: 700;
            letter-spacing: 0.7px;
            text-shadow: 0 0 10px rgba(125,249,255,0.25);
        }
        .card {
            background: rgba(16, 24, 38, 0.95);
            border-radius: 18px;
            padding: 1rem 1.2rem;
            box-shadow: 0 0 24px rgba(125,249,255,0.12);
            border: 1px solid rgba(125,249,255,0.2);
        }
        .card h4, .card p {
            color: #e6f7ff;
        }
        .card h2 {
            color: #7df9ff;
            margin-top: 0.3rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        "<h1 style='text-align: center;'>Dashboard Colmeia Inteligente BioGlow</h1>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "<p style='text-align: center; color: #9eb4c7; font-size: 16px;'>Monitoramento inteligente de temperatura, umidade e acionamento da Peltier em tempo real.</p>",
        unsafe_allow_html=True,
    )

    if "dados_colmeia" not in st.session_state:
        st.session_state.dados_colmeia = gerar_dados_ficticios()

    if st_autorefresh is not None:
        st_autorefresh(interval=2000, limit=1000, key="autorefresh")

    df = st.session_state.dados_colmeia
    leitura_live = atualizar_leitura_tempo_real(df)
    alertas_df = identificar_alertas(df)

    if "auto_alerta_enviado" not in st.session_state:
        st.session_state.auto_alerta_enviado = False

    if not st.session_state.auto_alerta_enviado and not alertas_df.empty:
        resumo = "🚨 Alertas críticos da colmeia BioGlow\n"
        for _, alerta in alertas_df.head(5).iterrows():
            resumo += f"- {alerta['tipo']}: {alerta['mensagem']}\n"
        enviar_alerta_telegram(resumo)
        st.session_state.auto_alerta_enviado = True

    temperatura_atual = float(st.session_state.temperatura_atual)
    umidade_atual = float(st.session_state.umidade_atual)
    peltier_status = st.session_state.peltier_status
    qtd_alertas = len(alertas_df)

    delta_temp = temperatura_atual - float(df.iloc[-1]["temperatura_interna"])
    delta_umidade = umidade_atual - float(df.iloc[-1]["umidade_interna"])

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"<div class='card'><h4>🌡️ Temperatura atual</h4><h2>{temperatura_atual:.1f} °C</h2><p>{delta_temp:+.1f}°C em relação à leitura anterior</p></div>", unsafe_allow_html=True)
    with col2:
        st.markdown(f"<div class='card'><h4>💧 Umidade atual</h4><h2>{umidade_atual:.1f}%</h2><p>{delta_umidade:+.1f}% em relação à leitura anterior</p></div>", unsafe_allow_html=True)
    with col3:
        st.markdown(f"<div class='card'><h4>❄️ Status da Peltier</h4><h2>{peltier_status}</h2><p>Controle ativo da colmeia</p></div>", unsafe_allow_html=True)
    with col4:
        st.markdown(f"<div class='card'><h4>🚨 Alertas</h4><h2>{qtd_alertas}</h2><p>ocorrências nos últimos 30 dias</p></div>", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.caption(f"Última atualização: {pd.Timestamp.now().strftime('%d/%m/%Y %H:%M:%S')}")
    st.success(f"Leitura ao vivo: {temperatura_atual:.1f}°C · {umidade_atual:.1f}% · Status: {peltier_status}")
    if st.session_state.evento_peltier_enviado:
        st.warning("⚠️ Variação crítica identificada: a Peltier foi acionada para estabilizar a colmeia.")

    if st.button("Enviar alertas críticos para Telegram"):
        if alertas_df.empty:
            st.info("Nenhum alerta crítico encontrado neste período.")
        else:
            mensagem = "🚨 Alertas críticos da colmeia BioGlow\n"
            for _, alerta in alertas_df.head(10).iterrows():
                mensagem += f"- {alerta['tipo']}: {alerta['mensagem']}\n"
            if enviar_alerta_telegram(mensagem):
                st.success("Mensagem enviada com sucesso para o Telegram.")

    st.subheader("� Fluxo em tempo real")
    if st.session_state.historico_tempo_real:
        live_df = pd.DataFrame(st.session_state.historico_tempo_real)
        live_df["data_hora"] = pd.to_datetime(live_df["data_hora"])
        live_df = live_df.sort_values("data_hora")
        live_chart = live_df.set_index("data_hora")[["temperatura_interna", "umidade_interna"]]
        st.line_chart(live_chart)

    st.subheader("�📈 Séries temporais")
    fig_temp = px.line(
        df,
        x="data_hora",
        y="temperatura_interna",
        title="Temperatura interna nos últimos 30 dias",
        labels={"temperatura_interna": "Temperatura (°C)", "data_hora": "Data e hora"},
    )
    fig_temp.add_hline(y=36.5, line_dash="dash", line_color="red", annotation_text="Limite alto")
    fig_temp.add_hline(y=32, line_dash="dash", line_color="blue", annotation_text="Limite baixo")
    st.plotly_chart(fig_temp, use_container_width=True)

    fig_umidade = px.line(
        df,
        x="data_hora",
        y="umidade_interna",
        title="Umidade interna nos últimos 30 dias",
        labels={"umidade_interna": "Umidade (%)", "data_hora": "Data e hora"},
    )
    fig_umidade.add_hline(y=85, line_dash="dash", line_color="red", annotation_text="Limite alto")
    fig_umidade.add_hline(y=45, line_dash="dash", line_color="blue", annotation_text="Limite baixo")
    st.plotly_chart(fig_umidade, use_container_width=True)

    fig_peltier = px.bar(
        df,
        x="data_hora",
        y="peltier_ligada",
        title="Status da Peltier ligada/desligada",
        labels={"peltier_ligada": "Peltier ligada", "data_hora": "Data e hora"},
    )
    st.plotly_chart(fig_peltier, use_container_width=True)

    st.subheader("🗂️ Tabela completa das leituras")
    st.dataframe(df, use_container_width=True)

    st.subheader("🚨 Tabela de alertas")
    if alertas_df.empty:
        st.info("Nenhum alerta registrado.")
    else:
        st.dataframe(alertas_df, use_container_width=True)


if __name__ == "__main__":
    montar_dashboard()
