import ccxt
import json
import os
from datetime import datetime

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

def salva_stato(stato):
    with open(FILE_MEMORIA, "w", encoding="utf-8") as f:
        json.dump(stato, f, indent=2)

def aggiungi_log(stato, msg):
    ora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    stato['diario'].insert(0, f"[{ora}] {msg}")
    stato['diario'] = stato['diario'][:100]

def esegui_ciclo():
    stato = carica_stato()
    if not stato.get('attivo', True):
        print("Bot in pausa.")
        return

    exchange = ccxt.kraken({'enableRateLimit': True})

    for symbol in VALUTE:
        dati = stato['monete'][symbol]
        nome = symbol.split('/')[0]
        try:
            ticker = exchange.fetch_ticker(symbol)
            prezzo = float(ticker['last'])
        except Exception as e:
            print(f"Errore prezzo {symbol}: {e}")
            continue

        if dati['riferimento'] is None and prezzo > 0:
            dati['riferimento'] = prezzo

        rif = float(dati['riferimento']) if dati['riferimento'] is not None else 0.0
        var = ((prezzo - rif) / rif) * 100 if rif > 0 else 0.0

        if prezzo > 0 and rif > 0:
            # FASE 1: FUORI DAL MERCATO
            if dati['livello'] == 0:
                if not dati['in_caccia']:
                    if var >= AGGIORNA_RIF:
                        dati['riferimento'] = prezzo
                        aggiungi_log(stato, f"⬆️ {nome}: Riferimento aggiornato al rialzo a {prezzo:.4f}$")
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
                        aggiungi_log(stato, f"📉 1° ACQUISTO {nome}: Spesi {IMPORTO_STEP:.2f}$ a {prezzo:.4f}$ | Cassa: {stato['saldo_dollari']:.2f}$")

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
                    aggiungi_log(stato, f"🛡️ {dati['livello']}° ACQUISTO {nome}: Mediato a {prezzo:.4f}$ (Nuovo P.Medio: {nuovo_pm:.4f}$)")
                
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
                        aggiungi_log(stato, f"📈 VENDITA {nome} [{liv_chiuso}/3]: Incassati {incasso:.2f}$ (Profitto: {prof:+.2f}$) | CASSA: {stato['saldo_dollari']:.2f}$")

    stato['ultimo_aggiornamento'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    salva_stato(stato)
    print(f"Ciclo completato alle {stato['ultimo_aggiornamento']}")

if __name__ == "__main__":
    esegui_ciclo()
