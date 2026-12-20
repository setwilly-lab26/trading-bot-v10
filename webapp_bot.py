import streamlit as st
import ccxt
import time
from datetime import datetime

st.set_page_config(page_title="Dashboard Trading v10", page_icon="🔒", layout="wide")

# --- 1. SCHERMATA DI SICUREZZA CON PASSWORD ---
PASSWORD_SEGRETA = "sergio2026"  # <-- Metti qui la tua password segreta!

if 'autenticato' not in st.session_state:
    st.session_state.autenticato = False

if not st.session_state.autenticato:
    st.title("🔒 Accesso Riservato — Sala Controllo")
    pwd_inserita = st.text_input("Inserisci la password per entrare:", type="password")
    if st.button("Entra", type="primary"):
        if pwd_inserita == PASSWORD_SEGRETA:
            st.session_state.autenticato = True
            st.rerun()
        else:
            st.error("❌ Password errata. Accesso negato.")
    st.stop()

# =========================================================
# DA QUI IN POI INIZIA LA TUA WEB APP v10 (SERVER CLOUD USA/UE)
# =========================================================

# Usiamo Kraken perché funziona senza blocchi geografici anche sui server Cloud USA!
@st.cache_resource
def get_exchange():
    return ccxt.kraken({'enableRateLimit': True})

exchange = get_exchange()

VALUTE = ['BTC/USDT', 'XRP/USDT', 'XLM/USD', 'DOGE/USDT', 'SOL/USDT', 'PAXG/USD', 'SUI/USD', 'AVAX/USDT']
IMPORTO_STEP = 6.0          # 6$ per ciascuno dei 3 livelli (Max 18$ a moneta)
MAX_LIVELLI = 3             # 3 livelli di acquisto (1/3, 2/3, 3/3)
SOGLIA_MEDIATA = -2.00      # Scatta il livello successivo se scende a -2.0% dal prezzo medio
COMM = 0.001
SOGLIA_ATT = 0.60
GUADAGNO_MIN = 0.35
MICRO_PASSO = 0.15
CONFERME_REQ = 2
AGGIORNA_RIF = 1.00

if 'avviato' not in st.session_state:
    st.session_state.avviato = False
    st.session_state.saldo_iniziale = 180.0
    st.session_state.saldo_dollari = 180.0
    st.session_state.op_chiuse = 0
    st.session_state.profitti_moneta = {v.split('/')[0]: 0.0 for v in VALUTE}
    st.session_state.diario = []
    st.session_state.monete = {}
    for v in VALUTE:
        st.session_state.monete[v] = {
            'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0,
            'in_caccia': False, 'estremo': None, 'conferme': 0
        }

def aggiungi_log(msg):
    ora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st.session_state.diario.insert(0, f"[{ora}] {msg}")

# --- INTESTAZIONE E PULSANTI ---
st.title("📈 Sala Controllo Trading Bot v10")
st.caption("Cloud Privato | 8 Criptovalute | 3 Livelli di Sicurezza (6$ x 3) | Prezzi Reali (Kraken)")

col_btn1, col_btn2 = st.columns(2)
with col_btn1:
    if st.button("▶️ AVVIA BOT", width="stretch", type="primary"):
        st.session_state.avviato = True
with col_btn2:
    if st.button("⏸️ METTI IN PAUSA", width="stretch"):
        st.session_state.avviato = False

st.divider()

valore_monete = 0.0
dati_tabella = []

for symbol, dati in st.session_state.monete.items():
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

    if st.session_state.avviato and prezzo > 0 and rif > 0:
        # FASE 1: FUORI DAL MERCATO -> CERCHIAMO 1° ACQUISTO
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
                
                if dati['conferme'] >= CONFERME_REQ and st.session_state.saldo_dollari >= IMPORTO_STEP:
                    qta_acq = (IMPORTO_STEP * (1 - COMM)) / prezzo
                    st.session_state.saldo_dollari -= IMPORTO_STEP
                    dati['qta'] = qta_acq
                    dati['spesa'] = IMPORTO_STEP
                    dati['riferimento'] = prezzo
                    dati['livello'] = 1
                    dati['in_caccia'] = False
                    aggiungi_log(f"📉 1° ACQUISTO {nome}: Spesi {IMPORTO_STEP:.2f}$ a {prezzo:.4f}$ | Cassa: {st.session_state.saldo_dollari:.2f}$")

        # FASE 2: DENTRO IL MERCATO -> LIVELLI 2/3, 3/3 O VENDITA
        else:
            if dati['livello'] < MAX_LIVELLI and var <= SOGLIA_MEDIATA and st.session_state.saldo_dollari >= IMPORTO_STEP:
                qta_extra = (IMPORTO_STEP * (1 - COMM)) / prezzo
                tot_qta = dati['qta'] + qta_extra
                nuovo_pm = ((rif * dati['qta']) + (prezzo * qta_extra)) / tot_qta
                st.session_state.saldo_dollari -= IMPORTO_STEP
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
                    st.session_state.saldo_dollari += incasso
                    st.session_state.op_chiuse += 1
                    st.session_state.profitti_moneta[nome] += prof
                    
                    liv_chiuso = dati['livello']
                    dati['qta'] = 0.0
                    dati['spesa'] = 0.0
                    dati['riferimento'] = prezzo
                    dati['livello'] = 0
                    dati['in_caccia'] = False
                    aggiungi_log(f"📈 VENDITA {nome} [{liv_chiuso}/3]: Incassati {incasso:.2f}$ (Profitto: {prof:+.2f}$) | CASSA: {st.session_state.saldo_dollari:.2f}$")

    if dati['livello'] == 0:
        stato_etichetta = "⚪ IN ATTESA (-0.6%)"
    else:
        stato_etichetta = f"🟢 POS {dati['livello']}/3 ({dati['spesa']:.0f}$)"

    dati_tabella.append({
        "Moneta": nome,
        "Prezzo ($)": f"{prezzo:.4f}",
        "Rif / P.Medio ($)": f"{rif:.4f}",
        "Var (%)": f"{var:+.2f}%",
        "Stato": stato_etichetta
    })

# --- RIQUADRI DEI NUMERI PRINCIPALI ---
patrimonio = st.session_state.saldo_dollari + valore_monete
bilancio = patrimonio - st.session_state.saldo_iniziale
top_moneta = max(st.session_state.profitti_moneta, key=st.session_state.profitti_moneta.get)
top_val = st.session_state.profitti_moneta[top_moneta]

m1, m2, m3, m4 = st.columns(4)
m1.metric("💵 Cassa Liquida", f"{st.session_state.saldo_dollari:.2f} $")
m2.metric("🪙 Valore Monete", f"{valore_monete:.2f} $")
m3.metric("🏆 Patrimonio Totale", f"{patrimonio:.2f} $", delta=f"{bilancio:+.2f} $")
m4.metric("📊 Op. Chiuse", f"{st.session_state.op_chiuse}", delta=f"Top: {top_moneta} ({top_val:+.2f}$)" if st.session_state.op_chiuse > 0 else "In attesa")

st.subheader("📊 Stato Mercato in Tempo Reale (8 Valute)")
st.dataframe(dati_tabella, width="stretch", hide_index=True)

# --- DIARIO OPERAZIONI + PULSANTE SCARICA DIARIO ---
col_log1, col_log2 = st.columns([3, 1])
with col_log1:
    st.subheader("📝 Diario Operazioni")
with col_log2:
    if st.session_state.diario:
        testo_scaricabile = "\n".join(st.session_state.diario)
        st.download_button(
            label="📥 Scarica Diario (.txt)",
            data=testo_scaricabile,
            file_name=f"diario_cloud_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
            mime="text/plain",
            width="stretch"
        )

if st.session_state.diario:
    for riga in st.session_state.diario:
        st.text(riga)
else:
    st.info("Nessuna operazione ancora registrata. Premi ▶️ AVVIA BOT per iniziare!")

if st.session_state.avviato:
    time.sleep(3)
    st.rerun()
