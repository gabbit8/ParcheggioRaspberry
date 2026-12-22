# Parcheggio Ponti - conteggio auto (Raspberry Pi + 2 HC-SR04)

Un solo file: `parcheggio.py`. Le impostazioni sono in cima al file (numero di posti, pin, soglie).

## Come funziona
1. Ci sono due thread: uno gestisce il sensore dell'ENTRATA, l'altro quello dell'USCITA. Ognuno misura
   10 volte al secondo. Il thread dell'uscita parte con mezzo periodo (0,05 s) di ritardo, cosi' le
   misure dei due sensori si alternano e gli ultrasuoni non si disturbano.
2. Il sensore guarda il terreno (13-14 cm). Se la misura scende sotto i 10 cm sta passando un'auto:
   - thread dell'entrata: auto presenti +1
   - thread dell'uscita: auto presenti -1 (mai sotto zero)
3. Per non contare due volte la stessa auto, dopo il conteggio il sensore aspetta di rivedere il
   terreno (12 cm o piu') prima di contarne un'altra.
4. Servono 2 misure di fila sotto i 10 cm (`MISURE_DI_FILA`): una singola misura disturbata non conta.
   Con `MISURE_DI_FILA = 1` conta alla prima misura sotto i 10 cm.
5. Le misure sbagliate (nessuna risposta, meno di 2 cm, piu' di 40 cm) vengono saltate.
6. Il contatore delle auto e' condiviso dai due thread, quindi e' la REGIONE CRITICA: si modifica e si
   legge solo dentro `with lock:` (`threading.Lock`).

All'accensione ogni sensore aspetta di vedere il terreno libero: un'auto gia' ferma sotto il sensore
non viene contata. Il conteggio non viene salvato: a ogni avvio le auto presenti ripartono da
`NUMERO_INIZIALE_AUTO`. Due auto a meno di 1 secondo una dall'altra possono contare come una sola.

## La finestra
Cartello blu con la P, "PARCHEGGIO PONTI", posti liberi e posti occupati, e la scritta
**LIBERO** (verde) se c'e' almeno un posto, **COMPLETO** (rossa) se i posti sono finiti.
In fondo, in grigio, le distanze misurate dai due sensori (utile per controllare che funzionino).

## Collegamenti (numerazione BCM / pin fisico)
| Sensore | Pin | GPIO | Pin fisico |
|---|---|---|---|
| ENTRATA | VCC | 5V | 2 |
| ENTRATA | TRIG | GPIO23 | 16 |
| ENTRATA | ECHO (con partitore) | GPIO24 | 18 |
| ENTRATA | GND | GND | 6 |
| USCITA | VCC | 5V | 4 |
| USCITA | TRIG | GPIO17 | 11 |
| USCITA | ECHO (con partitore) | GPIO27 | 13 |
| USCITA | GND | GND | 14 |

## ATTENZIONE: i GPIO reggono 3,3 V, l'ECHO esce a 5 V
Su ogni ECHO serve un partitore:

    ECHO --[1 kΩ]--+--> GPIO
                   |
                [1,8 kΩ]
                   |
                  GND

Con 1 kΩ + 1,8 kΩ il GPIO riceve circa 3,2 V.

## Installazione
    sudo apt update && sudo apt install python3-gpiozero python3-tk
    sudo usermod -aG gpio $USER                                       # poi riavvia la sessione

## Uso
    python3 parcheggio.py        # apre la finestra (serve uno schermo; CTRL+C o chiudi la finestra per uscire)

## Come provare i sensori
Avvia il programma a parcheggio libero: in fondo alla finestra ogni sensore deve mostrare 13-14 cm
(se vedi `--` non risponde: controlla i collegamenti e il partitore). Passa una mano sotto il sensore
dell'entrata: la distanza scende sotto i 10 cm e i posti occupati salgono di 1. Se i sensori sono a
un'altezza diversa, cambia `SOGLIA_AUTO` e `SOGLIA_TERRENO`. Per provare COMPLETO metti `POSTI_TOTALI = 2`.

## Avvio automatico all'accensione (systemd)
La finestra ha bisogno del desktop, quindi il servizio parte dopo il login grafico:

    sudo cp parcheggio.service /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable --now parcheggio
    systemctl status parcheggio       # per vedere se e' attivo

(Se non parte, la strada piu' semplice e' mettere un file `.desktop` nella cartella `~/.config/autostart`.)
