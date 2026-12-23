# Provjera backtestera Nautilus Traderom (8. 12. 2026.)

Isto jednostavno pravilo (NAS100 M5 2025: svijeća 9:30–9:35 NY zatvori iznad/ispod EMA 12 → ulaz, stop na
suprotnom kraju te svijeće, izlaz na 15:55) pokrenuto je u neovisnom motoru **Nautilus Trader 1.231.0**
(`nt_run.py`, zaseban venv s Pythonom 3.13: `pip install nautilus_trader`) i našim načinom simulacije (`ours.py`).

Rezultat: **254 od 254 tradea identična** (ista cijena ulaza i izlaza na 0,01), isti zbroj (+43,17 boda).
Jedina razlika u konvenciji: Nautilus market nalog poslan na zatvaranju svijeće puni po tom zatvaranju; naš lab
standard puni po otvaranju sljedeće svijeće (stroži). 3 dana razlike: Nautilus ne otvara novi trade dok je
prethodni otvoren (skraćeni dan prije praznika bez svijeće u 15:55).

Pokretanje (podaci: M5 iz HistData NSXUSD M1, zatvaranje svijeće kao vrijeme):
    python nt_run.py nas100_m5_2025.csv nt_pos.csv
    python ours.py nas100_m5_2025.csv ours.csv
