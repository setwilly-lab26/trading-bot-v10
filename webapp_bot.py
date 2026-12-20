import streamlit as st
import ccxt
import json
import os
from datetime import datetime

st.set_page_config(page_title="Dashboard Trading v10", page_icon="🔒", layout="wide")

# Legge la password dai Secrets di Streamlit
PASSWORD_SEGRETA = st.secrets.get("PASSWORD", "set2026")
FILE_MEMORIA = "stato_bot.json"
VALUTE = ['BTC/USDT', 'XRP/USDT', 'XLM/USD', 'DOGE/USDT', 'SOL/USDT', 'PAXG/USD', 'SUI/USD', 'AVAX/USDT', 'LTC/USDT']

def crea_stato_iniziale():
    monete = {
        v: {'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0, 'in_caccia': False, 'estremo': None, 'conferme': 0}
        for v in VALUTE
    }
    return {
        'attivo': True,
        'saldo_iniziale': 180.0,
        'saldo_dollari': 180.0,
        'op_chiuse': 0,
        'profitti_moneta': {v.split('/')[0]: 0.0 for v in VALUTE},
        'diario': [],
        'monete': monete
    }

def carica_stato():
    if os.path.exists(FILE_MEMORIA):
        try:
            with open(FILE_MEMORIA, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return crea_stato_iniziale()

@st.cache_resource
def get_exchange():
    return ccxt.kraken({'enableRateLimit': True})

# =========================================================
# SCHERMATA DI ACCESSO
# =========================================================
if 'autenticato' not in st.session_state:
    st.session_state.autenticato = False

if not st.session_state.autenticato:
    st.title("🔒 Accesso Riservato — Sala Controllo")
    pwd_inserita = st.text_input("Inserisci la password per vedere i dati:", type="password")
    if st.button("Entra", type="primary"):
        if pwd_inserita == PASSWORD_SEGRETA:
            st.session_state.autenticato = True
            st.rerun()
        else:
            st.error("❌ Password errata.")
    st.stop()

# =========================================================
# DASHBOARD VISIVA (SOLO LETTURA SICURA + PREZZI LIVE)
# =========================================================
stato = carica_stato()
exchange = get_exchange()

st.title("📈 Sala Controllo Trading Bot v10")
ultimo_agg = stato.get('ultimo_aggiornamento', 'In attesa del primo ciclo GitHub')
st.caption(f"Memoria Permanente GitHub (JSON) | Ultimo battito motore (UTC): **{ultimo_agg}**")

if st.button("🔄 Aggiorna Dati", type="primary"):
    st.rerun()

st.info("🟢 Stato Motore: **ATTIVO su GitHub Actions**" if stato.get('attivo', True) else "🟡 Stato Motore: **IN PAUSA**")

valore_monete = 0.0
dati_tabella = []

for symbol in VALUTE:
    dati = stato['monete'].get(symbol, {'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0, 'in_caccia': False, 'conferme': 0})
    nome = symbol.split('/')[0]
    try:
        ticker = exchange.fetch_ticker(symbol)
        prezzo = float(ticker['last'])
    except Exception:
        prezzo = float(dati['riferimento']) if dati['riferimento'] else 0.0

    rif = float(dati['riferimento']) if dati['riferimento'] is not None else 0.0
    var = ((prezzo - rif) / rif) * 100 if rif > 0 else 0.0

    if dati['livello'] > 0:
        valore_monete += dati['qta'] * prezzo

    # Etichetta intelligente che distingue attesa, caccia e posizione aperta
    in_caccia = dati.get('in_caccia', False)
    conferme = dati.get('conferme', 0)
    estremo = dati.get('estremo')

    if dati['livello'] == 0:
        if in_caccia:
            min_str = f" | Min: {estremo:.4f}$" if estremo else ""
            stato_etichetta = f"🎯 CACCIA BUY ({conferme}/2){min_str}"
        else:
            stato_etichetta = "⚪ IN ATTESA (-0.6%)"
    else:
        if in_caccia:
            max_str = f" | Max: {estremo:.4f}$" if estremo else ""
            stato_etichetta = f"🎯 CACCIA SELL [{dati['livello']}/3] ({conferme}/2){max_str}"
        else:
            stato_etichetta = f"🟢 POS {dati['livello']}/3 ({dati['spesa']:.0f}$)"

    dati_tabella.append({
        "Moneta": nome,
        "Prezzo Live ($)": f"{prezzo:.4f}",
        "Rif / P.Medio ($)": f"{rif:.4f}",
        "Var (%)": f"{var:+.2f}%",
        "Stato": stato_etichetta
    })

patrimonio = stato['saldo_dollari'] + valore_monete
bilancio = patrimonio - stato['saldo_iniziale']
top_moneta = max(stato['profitti_moneta'], key=stato['profitti_moneta'].get)
top_val = stato['profitti_moneta'][top_moneta]

m1, m2, m3, m4 = st.columns(4)
m1.metric("💵 Cassa Liquida", f"{stato['saldo_dollari']:.2f} $")
m2.metric("🪙 Valore Monete", f"{valore_monete:.2f} $")
m3.metric("🏆 Patrimonio Totale", f"{patrimonio:.2f} $", delta=f"{bilancio:+.2f} $")
m4.metric("📊 Op. Chiuse", f"{stato['op_chiuse']}", delta=f"Top: {top_moneta} ({top_val:+.2f}$)" if stato['op_chiuse'] > 0 else "In attesa")

st.subheader("📊 Stato Mercato in Tempo Reale")
st.dataframe(dati_tabella, use_container_width=True, hide_index=True)

col_log1, col_log2 = st.columns([3, 1])
with col_log1:
    st.subheader("📝 Diario Operazioni")
with col_log2:
    if stato['diario']:
        st.download_button(
            label="📥 Scarica Diario (.txt)",
            data="\n".join(stato['diario']),
            file_name=f"diario_cloud_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
            mime="text/plain",
            use_container_width=True
        )

if stato['diario']:
    for riga in stato['diario']:
        st.text(riga)
else:
    st.info("Nessuna operazione ancora registrata. Il motore su GitHub sta monitorando i prezzi.")
