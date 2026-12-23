import ccxt
import json
import os
from datetime import datetime

FILE_MEMORIA = "stato_bot.json"
VALUTE = ['BTC/EUR', 'XRP/EUR', 'XLM/EUR', 'DOGE/EUR', 'SOL/EUR', 'PAXG/EUR', 'SUI/EUR', 'AVAX/EUR', 'LTC/EUR']

IMPORTO_STEP = 6.0      # 6 € a livello base
MAX_LIVELLI = 3         # Massimo 3 livelli
SOGLIA_MEDIATA = -2.20  # Media al -2.20% dal prezzo medio
COMM = 0.0025           # 0.25% commissione reale Kraken Maker
SOGLIA_ATT = 1.00       # Entra in caccia dopo -1.00%
GUADAGNO_MIN = 0.80     # Vende solo con almeno +0.80% lordo
MICRO_PASSO = 0.20      # +0.20% per ogni conferma
CONFERME_REQ = 2        # 2 conferme consecutive
AGGIORNA_RIF = 1.00     # Aggiorna riferimento al rialzo dopo +1.00%

def crea_stato_iniziale():
    monete = {
        v: {
            'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0,
            'in_caccia': False, 'estremo': None, 'ultimo_check': None, 'conferme': 0
        }
        for v in VALUTE
    }
    return {
        'attivo': True,
        'valuta': 'EUR',
        'saldo_iniziale': 180.0,
        'saldo_euro': 180.0,
        'cassetto_tasse': 0.0,      # 33% dei profitti
        'cassetto_recupero': 0.0,   # 17% dei profitti (per recuperare i 180€)
        'cassetto_reinvestito': 0.0,# 50% dei profitti (aggiunto a saldo_euro)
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
                    # Assicura che i 3 cassetti esistano anche su file già avviati
                    dati.setdefault('cassetto_tasse', 0.0)
                    dati.setdefault('cassetto_recupero', 0.0)
                    dati.setdefault('cassetto_reinvestito', 0.0)
                    return dati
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
                        aggiungi_log(stato, f"⬆️ {nome}: Riferimento aggiornato al rialzo a {prezzo:.4f}€")
                    elif var <= -SOGLIA_ATT:
                        dati['in_caccia'] = True
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                else:
                    if prezzo < dati['estremo']:
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                    else:
                        rimbalzo = ((prezzo - dati['estremo']) / dati['estremo']) * 100
                        ult = dati.get('ultimo_check') or dati['estremo']
                        if rimbalzo >= MICRO_PASSO and prezzo > ult:
                            dati['conferme'] += 1
                            dati['ultimo_check'] = prezzo
                    
                    if dati['conferme'] >= CONFERME_REQ and stato['saldo_euro'] >= IMPORTO_STEP:
                        qta_acq = (IMPORTO_STEP * (1 - COMM)) / prezzo
                        stato['saldo_euro'] -= IMPORTO_STEP
                        dati['qta'] = qta_acq
                        dati['spesa'] = IMPORTO_STEP
                        dati['riferimento'] = prezzo
                        dati['livello'] = 1
                        dati['in_caccia'] = False
                        aggiungi_log(stato, f"📉 1° ACQUISTO {nome}: Spesi {IMPORTO_STEP:.2f}€ a {prezzo:.4f}€ | Cassa: {stato['saldo_euro']:.2f}€")

            # FASE 2: DENTRO IL MERCATO
            else:
                if dati['livello'] < MAX_LIVELLI and var <= SOGLIA_MEDIATA and stato['saldo_euro'] >= IMPORTO_STEP:
                    qta_extra = (IMPORTO_STEP * (1 - COMM)) / prezzo
                    tot_qta = dati['qta'] + qta_extra
                    nuovo_pm = ((rif * dati['qta']) + (prezzo * qta_extra)) / tot_qta
                    stato['saldo_euro'] -= IMPORTO_STEP
                    dati['qta'] = tot_qta
                    dati['spesa'] += IMPORTO_STEP
                    dati['riferimento'] = nuovo_pm
                    dati['livello'] += 1
                    dati['in_caccia'] = False
                    aggiungi_log(stato, f"🛡️ {dati['livello']}° ACQUISTO {nome}: Mediato a {prezzo:.4f}€ (Nuovo P.Medio: {nuovo_pm:.4f}€)")
                
                elif not dati['in_caccia']:
                    if var >= SOGLIA_ATT:
                        dati['in_caccia'] = True
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                else:
                    if prezzo > dati['estremo']:
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                    else:
                        ritraccio = ((prezzo - dati['estremo']) / dati['estremo']) * 100
                        ult = dati.get('ultimo_check') or dati['estremo']
                        if ritraccio <= -MICRO_PASSO and prezzo < ult:
                            dati['conferme'] += 1
                            dati['ultimo_check'] = prezzo
                    
                    if dati['conferme'] >= CONFERME_REQ and var >= GUADAGNO_MIN:
                        incasso = (dati['qta'] * prezzo) * (1 - COMM)
                        prof = incasso - dati['spesa']
                        
                        # Ripartizione nei 3 cassetti se c'è profitto positivo
                        if prof > 0:
                            quota_tasse = round(prof * 0.33, 4)
                            quota_recupero = round(prof * 0.17, 4)
                            quota_reinvesti = prof - quota_tasse - quota_recupero
                            stato['cassetto_tasse'] += quota_tasse
                            stato['cassetto_recupero'] += quota_recupero
                            stato['cassetto_reinvestito'] += quota_reinvesti
                            # Restituisce il capitale speso + la sola quota reinvestita (50%) in cassa operativa
                            stato['saldo_euro'] += dati['spesa'] + quota_reinvesti
                        else:
                            stato['saldo_euro'] += incasso

                        stato['op_chiuse'] += 1
                        stato['profitti_moneta'][nome] += prof
                        
                        liv_chiuso = dati['livello']
                        dati['qta'] = 0.0
                        dati['spesa'] = 0.0
                        dati['riferimento'] = prezzo
                        dati['livello'] = 0
                        dati['in_caccia'] = False
                        aggiungi_log(
                            stato,
                            f"📈 VENDITA {nome} [{liv_chiuso}/3]: Profitto {prof:+.3f}€ "
                            f"(Tasse: {prof*0.33:.3f}€ | Rec: {prof*0.17:.3f}€ | Reinv: {prof*0.50:.3f}€)"
                        )

    stato['ultimo_aggiornamento'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    salva_stato(stato)
    print(f"Ciclo EUR completato alle {stato['ultimo_aggiornamento']}")

if __name__ == "__main__":
    esegui_ciclo()
