import streamlit as st
import ccxt
import json
import os
from datetime import datetime

st.set_page_config(page_title="Dashboard Trading v10 EUR", page_icon="💶", layout="wide")

PASSWORD_SEGRETA = st.secrets.get("PASSWORD", "set2026")
FILE_MEMORIA = "stato_bot.json"
VALUTE = ['BTC/EUR', 'XRP/EUR', 'XLM/EUR', 'DOGE/EUR', 'SOL/EUR', 'PAXG/EUR', 'SUI/EUR', 'AVAX/EUR', 'LTC/EUR']

def crea_stato_iniziale():
    monete = {
        v: {'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0, 'in_caccia': False, 'estremo': None, 'conferme': 0}
        for v in VALUTE
    }
    return {
        'attivo': True,
        'valuta': 'EUR',
        'saldo_iniziale': 180.0,
        'saldo_euro': 180.0,
        'op_chiuse': 0,
        'profitti_moneta': {v.split('/')[0]: 0.0 for v in VALUTE},
        'diario': [],
        'monete': monete
    }

def carica_stato():
    if os.path.exists(FILE_MEMORIA):
        try:
            with open(FILE_MEMORIA, "r", encoding="utf-8") as f:
                dati = json.load(f)
                if dati.get('valuta') == 'EUR':
                    return dati
        except Exception:
            pass
    return crea_stato_iniziale()

@st.cache_resource
def get_exchange():
    return ccxt.kraken({'enableRateLimit': True})

if 'autenticato' not in st.session_state:
    st.session_state.autenticato = False

if not st.session_state.autenticato:
    st.title("🔒 Accesso Riservato — Sala Controllo EUR")
    pwd_inserita = st.text_input("Inserisci la password per vedere i dati:", type="password")
    if st.button("Entra", type="primary"):
        if pwd_inserita == PASSWORD_SEGRETA:
            st.session_state.autenticato = True
            st.rerun()
        else:
            st.error("❌ Password errata.")
    st.stop()

stato = carica_stato()
exchange = get_exchange()

st.title("💶 Sala Controllo Trading Bot v10 (EUR)")
ultimo_agg = stato.get('ultimo_aggiornamento', 'In attesa del primo ciclo EUR su GitHub')
st.caption(f"Memoria Permanente GitHub (JSON) | Ultimo battito motore (UTC): **{ultimo_agg}**")

if st.button("🔄 Aggiorna Dati", type="primary"):
    st.rerun()

st.info("🟢 Stato Motore: **ATTIVO su GitHub Actions (Mercati EUR)**" if stato.get('attivo', True) else "🟡 Stato Motore: **IN PAUSA**")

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

    in_caccia = dati.get('in_caccia', False)
    conferme = dati.get('conferme', 0)
    estremo = dati.get('estremo')

    if dati['livello'] == 0:
        if in_caccia:
            min_str = f" | Min: {estremo:.4f}€" if estremo else ""
            stato_etichetta = f"🎯 CACCIA BUY ({conferme}/2){min_str}"
        else:
            stato_etichetta = "⚪ IN ATTESA (-1.0%)"
    else:
        if in_caccia:
            max_str = f" | Max: {estremo:.4f}€" if estremo else ""
            stato_etichetta = f"🎯 CACCIA SELL [{dati['livello']}/3] ({conferme}/2){max_str}"
        else:
            stato_etichetta = f"🟢 POS {dati['livello']}/3 ({dati['spesa']:.0f}€)"

    dati_tabella.append({
        "Moneta": nome,
        "Prezzo Live (€)": f"{prezzo:.4f}",
        "Rif / P.Medio (€)": f"{rif:.4f}",
        "Var (%)": f"{var:+.2f}%",
        "Stato": stato_etichetta
    })

patrimonio = stato['saldo_euro'] + valore_monete
bilancio = patrimonio - stato['saldo_iniziale']
top_moneta = max(stato['profitti_moneta'], key=stato['profitti_moneta'].get)
top_val = stato['profitti_moneta'][top_moneta]

m1, m2, m3, m4 = st.columns(4)
m1.metric("💶 Cassa Liquida", f"{stato['saldo_euro']:.2f} €")
m2.metric("🪙 Valore Monete", f"{valore_monete:.2f} €")
m3.metric("🏆 Patrimonio Totale", f"{patrimonio:.2f} €", delta=f"{bilancio:+.2f} €")
m4.metric("📊 Op. Chiuse", f"{stato['op_chiuse']}", delta=f"Top: {top_moneta} ({top_val:+.2f}€)" if stato['op_chiuse'] > 0 else "In attesa")
st.subheader("🗄️ Ripartizione Profitti (Regola 33% / 17% / 50%)")
c1, c2, c3 = st.columns(3)
c1.metric("🏛️ Cassetto Tasse (33%)", f"{stato.get('cassetto_tasse', 0.0):.2f} €")
c2.metric("🏠 Recupero Capitale (17%)", f"{stato.get('cassetto_recupero', 0.0):.2f} €", delta=f"Mancano {max(0.0, 180.0 - stato.get('cassetto_recupero', 0.0)):.2f} €")
c3.metric("🚀 Reinvestito in Cassa (50%)", f"{stato.get('cassetto_reinvestito', 0.0):.2f} €")
st.subheader("📊 Stato Mercato in Tempo Reale (EUR)")
st.dataframe(dati_tabella, use_container_width=True, hide_index=True)

col_log1, col_log2 = st.columns([3, 1])
with col_log1:
    st.subheader("📝 Diario Operazioni")
with col_log2:
    if stato['diario']:
        st.download_button(
            label="📥 Scarica Diario (.txt)",
            data="\n".join(stato['diario']),
            file_name=f"diario_eur_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
            mime="text/plain",
            use_container_width=True
        )

if stato['diario']:
    for riga in stato['diario']:
        st.text(riga)
else:
    st.info("Nessuna operazione ancora registrata in Euro. Il motore su GitHub sta monitorando i prezzi.")
