import streamlit as st
import ccxt
import json
import os
import time
from datetime import datetime

st.set_page_config(page_title="Dashboard Trading v10", page_icon="🔒", layout="wide")

PASSWORD_SEGRETA = "set2026"  # <-- Cambia con la tua password segreta!
FILE_MEMORIA = "stato_bot.json"

VALUTE = ['BTC/USDT', 'XRP/USDT', 'XLM/USD', 'DOGE/USDT', 'SOL/USDT', 'PAXG/USD', 'SUI/USD', 'AVAX/USDT', 'LTC/USDT']
IMPORTO_STEP = 6.0
MAX_LIVELLI = 3
SOGLIA_MEDIATA = -2.00
COMM = 0.001
SOGLIA_ATT = 0.60
GUADAGNO_MIN = 0.35
MICRO_PASSO = 0.15
CONFERME_REQ = 2
AGGIORNA_RIF = 1.00

# --- FUNZIONI DI MEMORIA PERMANENTE (JSON) ---
def crea_stato_iniziale():
    monete = {}
    for v in VALUTE:
        monete[v] = {
            'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0,
            'in_caccia': False, 'estremo': None, 'conferme': 0
        }
    return {
        'attivo': True,  # Parte già attivo di default!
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

def salva_stato(stato):
    with open(FILE_MEMORIA, "w", encoding="utf-8") as f:
        json.dump(stato, f, indent=2)

# Carichiamo la memoria dal file JSON all'apertura
stato = carica_stato()

@st.cache_resource
def get_exchange():
    return ccxt.kraken({'enableRateLimit': True})

exchange = get_exchange()

def aggiungi_log(msg):
    ora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    stato['diario'].insert(0, f"[{ora}] {msg}")
    stato['diario'] = stato['diario'][:100] # Tiene gli ultimi 100 eventi

# =========================================================
# MOTORE DI TRADING (GIRA AD OGNI CONTROLLO ANCHE IN BACKGROUND)
# =========================================================
valore_monete = 0.0
dati_tabella = []

for symbol in VALUTE:
    dati = stato['monete'][symbol]
    nome = symbol.split('/')[0]
    try:
        ticker = exchange.fetch_ticker(symbol)
        prezzo = float(ticker['last'])
    except Exception:
        prezzo = float(dati['riferimento']) if dati['riferimento'] else 0.0

    if dati['riferimento'] is None and prezzo > 0:
        dati['riferimento'] = prezzo

    rif = float(dati['riferimento']) if dati['riferimento'] is not None else 0.0
    var = ((prezzo - rif) / rif) * 100 if rif > 0 else 0.0

    if dati['livello'] > 0:
        valore_monete += dati['qta'] * prezzo

    if stato['attivo'] and prezzo > 0 and rif > 0:
        # FASE 1: FUORI DAL MERCATO
        if dati['livello'] == 0:
            if not dati['in_caccia']:
                if var >= AGGIORNA_RIF:
                    dati['riferimento'] = prezzo
                    aggiungi_log(f"⬆️ {nome}: Riferimento aggiornato al rialzo a {prezzo:.4f}$")
                elif var <= -SOGLIA_ATT:
                    dati['in_caccia'] = True
                    dati['estremo'] = prezzo
                    dati['conferme'] = 0
            else:
                if prezzo < dati['estremo']:
                    dati['estremo'] = prezzo
                    dati['conferme'] = 0
                else:
                    rimbalzo = ((prezzo - dati['estremo']) / dati['estremo']) * 100
                    if rimbalzo >= MICRO_PASSO:
                        dati['conferme'] = int(rimbalzo // MICRO_PASSO)
                
                if dati['conferme'] >= CONFERME_REQ and stato['saldo_dollari'] >= IMPORTO_STEP:
                    qta_acq = (IMPORTO_STEP * (1 - COMM)) / prezzo
                    stato['saldo_dollari'] -= IMPORTO_STEP
                    dati['qta'] = qta_acq
                    dati['spesa'] = IMPORTO_STEP
                    dati['riferimento'] = prezzo
                    dati['livello'] = 1
                    dati['in_caccia'] = False
                    aggiungi_log(f"📉 1° ACQUISTO {nome}: Spesi {IMPORTO_STEP:.2f}$ a {prezzo:.4f}$ | Cassa: {stato['saldo_dollari']:.2f}$")

        # FASE 2: DENTRO IL MERCATO
        else:
            if dati['livello'] < MAX_LIVELLI and var <= SOGLIA_MEDIATA and stato['saldo_dollari'] >= IMPORTO_STEP:
                qta_extra = (IMPORTO_STEP * (1 - COMM)) / prezzo
                tot_qta = dati['qta'] + qta_extra
                nuovo_pm = ((rif * dati['qta']) + (prezzo * qta_extra)) / tot_qta
                stato['saldo_dollari'] -= IMPORTO_STEP
                dati['qta'] = tot_qta
                dati['spesa'] += IMPORTO_STEP
                dati['riferimento'] = nuovo_pm
                dati['livello'] += 1
                dati['in_caccia'] = False
                aggiungi_log(f"🛡️ {dati['livello']}° ACQUISTO {nome}: Mediato a {prezzo:.4f}$ (Nuovo P.Medio: {nuovo_pm:.4f}$)")
            
            elif not dati['in_caccia']:
                if var >= SOGLIA_ATT:
                    dati['in_caccia'] = True
                    dati['estremo'] = prezzo
                    dati['conferme'] = 0
            else:
                if prezzo > dati['estremo']:
                    dati['estremo'] = prezzo
                    dati['conferme'] = 0
                else:
                    ritraccio = ((prezzo - dati['estremo']) / dati['estremo']) * 100
                    if ritraccio <= -MICRO_PASSO:
                        dati['conferme'] = int(abs(ritraccio) // MICRO_PASSO)
                
                if dati['conferme'] >= CONFERME_REQ and var >= GUADAGNO_MIN:
                    incasso = (dati['qta'] * prezzo) * (1 - COMM)
                    prof = incasso - dati['spesa']
                    stato['saldo_dollari'] += incasso
                    stato['op_chiuse'] += 1
                    stato['profitti_moneta'][nome] += prof
                    
                    liv_chiuso = dati['livello']
                    dati['qta'] = 0.0
                    dati['spesa'] = 0.0
                    dati['riferimento'] = prezzo
                    dati['livello'] = 0
                    dati['in_caccia'] = False
                    aggiungi_log(f"📈 VENDITA {nome} [{liv_chiuso}/3]: Incassati {incasso:.2f}$ (Profitto: {prof:+.2f}$) | CASSA: {stato['saldo_dollari']:.2f}$")

    stato_etichetta = "⚪ IN ATTESA (-0.6%)" if dati['livello'] == 0 else f"🟢 POS {dati['livello']}/3 ({dati['spesa']:.0f}$)"
    dati_tabella.append({
        "Moneta": nome,
        "Prezzo ($)": f"{prezzo:.4f}",
        "Rif / P.Medio ($)": f"{rif:.4f}",
        "Var (%)": f"{var:+.2f}%",
        "Stato": stato_etichetta
    })

# Salviamo subito tutto su file JSON dopo ogni controllo!
salva_stato(stato)

# =========================================================
# SCHERMATA DI SICUREZZA (DOPO IL MOTORE, COSÌ IL CRON-JOB LO FA GIRARE!)
# =========================================================
if 'autenticato' not in st.session_state:
    st.session_state.autenticato = False

if not st.session_state.autenticato:
    st.title("🔒 Accesso Riservato — Sala Controllo")
    st.caption(f"Motore attivo in background | Ultimo battito: {datetime.now().strftime('%H:%M:%S')}")
    pwd_inserita = st.text_input("Inserisci la password per vedere i dati:", type="password")
    if st.button("Entra", type="primary"):
        if pwd_inserita == PASSWORD_SEGRETA:
            st.session_state.autenticato = True
            st.rerun()
        else:
            st.error("❌ Password errata.")
    st.stop()

# =========================================================
# DASHBOARD VISIVA (VISIBILE SOLO A TE DOPO LA PASSWORD)
# =========================================================
st.title("📈 Sala Controllo Trading Bot v10")
st.caption("Memoria Permanente Attiva (JSON) | Kraken Live")

col_btn1, col_btn2, col_btn3 = st.columns(3)
with col_btn1:
    if st.button("▶️ ATTIVA MOTORE", width="stretch", type="primary"):
        stato['attivo'] = True
        salva_stato(stato)
        st.rerun()
with col_btn2:
    if st.button("⏸️ METTI IN PAUSA", width="stretch"):
        stato['attivo'] = False
        salva_stato(stato)
        st.rerun()
with col_btn3:
    if st.button("🔄 AZZERA TUTTO (180$)", width="stretch"):
        stato = crea_stato_iniziale()
        salva_stato(stato)
        st.rerun()

st.info("🟢 Stato Motore: **ATTIVO**" if stato['attivo'] else "🟡 Stato Motore: **IN PAUSA**")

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
st.dataframe(dati_tabella, width="stretch", hide_index=True)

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
            width="stretch"
        )

if stato['diario']:
    for riga in stato['diario']:
        st.text(riga)
else:
    st.info("Nessuna operazione ancora registrata. Il motore sta monitorando i prezzi.")

if stato['attivo']:
    time.sleep(5)
    st.rerun()
