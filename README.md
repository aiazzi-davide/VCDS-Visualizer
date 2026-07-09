# VCDS-Visualizer

Tool interattivo per visualizzare log CSV VCDS (es. `PULL1.CSV`, `PULL2.CSV`) con:

- timestamp globale basato sul **primo TEMPO** di ogni riga
- rilevamento automatico di **più registrazioni** nello stesso file
- grafico generico con selezione libera sensori e **scala Y dinamica multi-asse**
- mini grafico RPM + **slider inizio/fine pull** per filtrare la porzione di registrazione
- preset: pressione turbo desiderata/reale, temperature, knock (se presenti), prestazioni base
- calcolo **CV/Nm da MAF**:
  - `CV = Massa d'aria / 0.8`
  - `Nm = (CV * 7022) / RPM`
  - grafico con picchi massimi annotati (`valore @ rpm`)
  - export CSV dei calcoli e salvataggio grafico HTML

## Avvio

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

Apri l'URL mostrato da Streamlit e scegli:

1. file CSV di esempio dal repository
2. oppure upload di un tuo file VCDS

Poi seleziona la registrazione da analizzare quando il file contiene più pull.