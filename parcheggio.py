# parcheggio.py  -  PARCHEGGIO PONTI
# Conta le auto con un Raspberry Pi e due sensori a ultrasuoni HC-SR04 puntati verso il terreno.
# Due thread: uno gestisce il sensore dell'ENTRATA, l'altro quello dell'USCITA.
#   - se il sensore dell'entrata misura meno di 10 cm, sta entrando un'auto: +1
#   - se il sensore dell'uscita misura meno di 10 cm, sta uscendo un'auto: -1
# Il contatore e' condiviso dai due thread, quindi e' protetto da un Lock (regione critica).
# Una finestra mostra i posti liberi e occupati e la scritta LIBERO / COMPLETO.
#
# Come si usa:   python3 parcheggio.py

import time                                 # serve per le pause e per misurare il tempo
import threading                            # serve per i thread e per il Lock
import tkinter as tk                        # serve per la finestra
from gpiozero import DigitalOutputDevice    # un pin che usiamo come uscita (TRIG)
from gpiozero import DigitalInputDevice     # un pin che usiamo come ingresso (ECHO)

# ------------------------------------------------------------ IMPOSTAZIONI (si modificano qui)
POSTI_TOTALI = 10           # quanti posti ha il parcheggio
NUMERO_INIZIALE_AUTO = 0    # auto presenti quando parte il programma

PIN_TRIG_ENTRATA = 23       # numeri GPIO (BCM) dei pin collegati ai sensori
PIN_ECHO_ENTRATA = 24
PIN_TRIG_USCITA = 17
PIN_ECHO_USCITA = 27

SOGLIA_AUTO = 10.0          # sotto i 10 cm sta passando un'auto (il terreno e' a 13-14 cm)
SOGLIA_TERRENO = 12.0       # sopra i 12 cm il terreno e' libero: l'auto se n'e' andata
MISURE_DI_FILA = 2          # quante misure di fila sotto i 10 cm servono (2 = 0,2 secondi): una misura sola
                            # e disturbata non conta. Con 1 conta subito alla prima misura sotto i 10 cm
DISTANZA_MIN = 2.0          # una misura sotto i 2 cm e' sbagliata: il sensore non misura cosi' vicino (cm)
DISTANZA_MAX = 40.0         # una misura sopra i 40 cm e' sbagliata (cm)
TIMEOUT = 0.03              # secondi massimi di attesa dell'eco, poi la misura e' persa
PAUSA = 0.1                 # pausa tra una misura e la successiva (10 misure al secondo)
VELOCITA_SUONO = 34300      # velocita' del suono in cm al secondo


# ------------------------------------------------------------ IL SENSORE
class Sensore:
    def __init__(self, pin_trig, pin_echo):
        self.trig = DigitalOutputDevice(pin_trig)   # TRIG: il Raspberry lo accende per far partire la misura
        self.echo = DigitalInputDevice(pin_echo)    # ECHO: il sensore lo accende finche' il suono torna indietro
        self.distanza = None                    # ultima distanza misurata (None = misura sbagliata)
        self.sotto = 0                          # quante misure di fila sotto i 10 cm
        self.pronto = False                     # True = posso contare la prossima auto (parto da False:
                                                # aspetto di vedere il terreno libero, cosi' un'auto gia' li' non conta)

    def misura(self):
        # 1) mando l'impulso: accendo TRIG per un attimo
        self.trig.on()
        time.sleep(0.00001)
        self.trig.off()
        limite = time.time() + TIMEOUT          # dopo questo istante smetto di aspettare
        # 2) aspetto che ECHO si accenda: il suono e' partito
        while self.echo.value == 0:
            if time.time() > limite:
                return None                     # nessuna risposta
        inizio = time.time()
        # 3) aspetto che ECHO si spenga: il suono e' tornato indietro
        while self.echo.value == 1:
            if time.time() > limite:
                return None                     # risposta troppo lunga
        fine = time.time()
        # 4) distanza = tempo x velocita' del suono, diviso 2 (il suono va e poi torna)
        distanza = (fine - inizio) * VELOCITA_SUONO / 2
        if distanza < DISTANZA_MIN or distanza > DISTANZA_MAX:
            return None                         # valore impossibile (misura disturbata): lo scarto
        return distanza

    def sta_passando(self):
        # True solo nel momento in cui arriva un'auto (cosi' la stessa auto non si conta piu' volte)
        d = self.distanza
        if d is None:
            return False                        # misura sbagliata: la salto
        if d < SOGLIA_AUTO:
            self.sotto = self.sotto + 1         # un'altra misura di fila sotto i 10 cm
        else:
            self.sotto = 0                      # non e' sotto i 10 cm: ricomincio a contare
        if d >= SOGLIA_TERRENO:
            self.pronto = True                  # vedo il terreno: sono pronto per la prossima auto
        if self.sotto >= MISURE_DI_FILA and self.pronto:
            self.pronto = False                 # ho contato l'auto: ora aspetto che se ne vada
            return True
        return False


# ------------------------------------------------------------ IL CONTATORE (condiviso dai due thread)
lock = threading.Lock()                         # la "chiave" del contatore: la puo' avere un thread alla volta
auto_presenti = NUMERO_INIZIALE_AUTO


def registra_entrata():
    global auto_presenti                        # "global" = modifico la variabile di sopra
    with lock:                                  # REGIONE CRITICA: qui dentro entra un thread alla volta
        auto_presenti = auto_presenti + 1


def registra_uscita():
    global auto_presenti
    with lock:                                  # REGIONE CRITICA
        if auto_presenti > 0:                   # le auto presenti non vanno mai sotto zero
            auto_presenti = auto_presenti - 1


def leggi_auto():
    with lock:                                  # anche per leggere prendo la chiave
        return auto_presenti


# ------------------------------------------------------------ I DUE THREAD
entrata = Sensore(PIN_TRIG_ENTRATA, PIN_ECHO_ENTRATA)
uscita = Sensore(PIN_TRIG_USCITA, PIN_ECHO_USCITA)


def lavora(sensore, registra, ritardo):
    # questa funzione gira in un thread: tiene d'occhio UN sensore per sempre
    time.sleep(ritardo)                         # il thread dell'uscita parte con mezzo periodo di ritardo...
    while True:
        sensore.distanza = sensore.misura()     # misuro
        if sensore.sta_passando():              # sta passando un'auto?
            registra()                          # si': aggiorno il contatore (regione critica)
        time.sleep(PAUSA)                       # ...cosi' le misure dei due sensori si alternano e non si disturbano


thread_entrata = threading.Thread(target=lavora, args=(entrata, registra_entrata, 0), daemon=True)
thread_uscita = threading.Thread(target=lavora, args=(uscita, registra_uscita, PAUSA / 2), daemon=True)
# daemon=True: quando chiudi la finestra, i thread si fermano con il programma


# ------------------------------------------------------------ LA FINESTRA
def testo_distanza(sensore):
    if sensore.distanza is None:
        return "--"
    return "%.1f" % sensore.distanza


radice = tk.Tk()                                # la finestra
radice.title("Parcheggio Ponti")
radice.configure(bg="white")

# il cartello: un quadrato blu con una "P" bianca
cartello = tk.Canvas(radice, width=150, height=150, bg="white", highlightthickness=0)
cartello.create_rectangle(5, 5, 145, 145, fill="#0057b8", outline="")
cartello.create_text(75, 78, text="P", fill="white", font=("Arial", 100, "bold"))
cartello.pack(padx=60, pady=(25, 5))

tk.Label(radice, text="PARCHEGGIO PONTI", font=("Arial", 22, "bold"), bg="white").pack()
l_liberi = tk.Label(radice, font=("Arial", 18), bg="white")
l_liberi.pack(pady=(15, 0))
l_occupati = tk.Label(radice, font=("Arial", 18), bg="white")
l_occupati.pack()
l_stato = tk.Label(radice, font=("Arial", 40, "bold"), bg="white")
l_stato.pack(pady=15)
l_sensori = tk.Label(radice, font=("Arial", 10), bg="white", fg="gray")
l_sensori.pack(pady=(0, 10))


def aggiorna():
    occupati = leggi_auto()                     # leggo il contatore
    liberi = POSTI_TOTALI - occupati
    if liberi < 0:
        liberi = 0
    l_liberi.config(text="Posti liberi: " + str(liberi))
    l_occupati.config(text="Posti occupati: " + str(occupati))
    if liberi > 0:
        l_stato.config(text="LIBERO", fg="green")       # c'e' posto: scritta verde
    else:
        l_stato.config(text="COMPLETO", fg="red")       # niente posto: scritta rossa
    l_sensori.config(text="sensori:  entrata " + testo_distanza(entrata) + " cm   uscita " + testo_distanza(uscita) + " cm")
    radice.after(200, aggiorna)                 # tra 200 millisecondi lo rifaccio


# ------------------------------------------------------------ AVVIO
thread_entrata.start()                          # faccio partire i due thread
thread_uscita.start()
aggiorna()
try:
    radice.mainloop()                           # la finestra resta aperta finche' non la chiudi
except KeyboardInterrupt:
    pass                                        # CTRL+C nel terminale: esco senza errori
