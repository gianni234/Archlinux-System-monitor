# ArchMonitor

ArchMonitor è un monitor di sistema per Arch Linux scritto in Python con Tkinter. Mostra in una sola finestra il carico della CPU, la memoria, il traffico di rete e i 40 processi che usano più CPU.

## Installazione su Arch Linux

Installa Python, Tk e psutil dai repository di Arch Linux.

```bash
sudo pacman -S --needed python tk python-psutil
```

Apri un terminale nella cartella del progetto e avvia l’applicazione.

```bash
python ArchMonitor.py
```

Se preferisci un ambiente virtuale, installa i pacchetti di sistema `python` e `tk`, poi esegui questi comandi nella cartella del progetto.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python ArchMonitor.py
```

## Uso

- **Processi** — La tabella in alto a destra mostra PID, nome, CPU, RAM in percentuale e in MB e stato. La selezione segue il PID finché il processo resta tra i primi 40.
- **Terminazione** — Seleziona una riga e premi `Canc` o usa **Kill Selected Process**. Anche un doppio clic apre la richiesta di conferma. Se il processo non si chiude, ArchMonitor può forzarne la terminazione.
- **Grafici** — Usa **Toggle CPU Graph** e **Toggle RAM Graph** per mostrare o nascondere la cronologia.
- **Aggiornamento** — L’intervallo iniziale è di un secondo. Puoi regolarlo da 250 millisecondi a 5 secondi.

## Sensori e GPU

La temperatura della CPU è disponibile quando Linux espone i dati dei sensori a psutil. Per le GPU, ArchMonitor cerca prima `nvidia-smi` per NVIDIA e, se non rileva schede, prova `rocm-smi` per AMD. Entrambi gli strumenti sono facoltativi e devono essere disponibili nel `PATH` per essere rilevati.
