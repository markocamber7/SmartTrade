# Odluke

Odluke donesene u autonomnom radu, s razlogom.

## Opće
- **Grana**: okruženje dopušta push samo na `claude/exciting-lovelace-ecv40i`; ona zamjenjuje `claude/smarttrade`.
  Jedan PR prema `main` koji se ažurira nakon svake faze (umjesto PR-a po fazi) jer su sve faze na istoj grani.
- **Sinkroni SQLAlchemy** (psycopg3) u API-ju; worker (arq, async) poziva sinkrone servise kroz `asyncio.to_thread`.
  Jednostavnije i dovoljno brzo za jednog korisnika.
- **Testovi** backenda koriste SQLite u memoriji (brzo, bez servisa); CI dodatno pokreće Alembic migracije na TimescaleDB.
- **Autentikacija**: jedan bearer token iz `API_TOKEN` (u bazi se čuva samo SHA-256 hash). Shema (`users`, `user_id`
  stranični ključevi) podržava više korisnika.
- **Docker build iza TLS proxyja**: opcionalni build secret `extra_ca` (`EXTRA_CA_FILE` u `.env`); ne ulazi u image.
- **Vrijeme**: sve se sprema u UTC; konverzija u Europe/Zagreb / America/New_York samo na rubovima (UI, sesijski filtri).
