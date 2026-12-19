# SmartTrade 24/7 — da vijesti, prilike i obavijesti rade i kad je laptop ugašen

Na laptopu aplikacija radi samo dok je Docker upaljen. Za 24/7 rad aplikacija mora živjeti na računalu koje je
**stalno upaljeno**: na besplatnom serveru u oblaku ili na starom PC-u kod kuće. Mobitel tada samo prima push obavijesti
i otvara aplikaciju preko interneta (HTTPS), a sve ostalo radi server, i kad je mobitel zaključan.

## Što radi 24/7 (radnik, `backend/app/workers/worker.py`)
| Posao | Kada (UTC) | Što |
|---|---|---|
| cijene | svakih 5 min | svijeće za praćene instrumente |
| vijesti | svakih 10 min | RSS, centralne banke, kalendar → push za važne |
| Puls tržišta | svaki sat :27 | makro + mikro + vijesti + COT → KUPI/DRŽI/PRODAJ |
| cjenovni alarmi | svakih 5 min | tvoji alarmi |
| prilike za ulaganje | 00:37 i 14:37 | dionice, ETF, indeksi, zlato, kripto (i one koje ne pratiš) → push (max 3/dan) |
| signali (engine) | svakih 5 min | zajednička strategija za signale (nikad nalozi) |
| **ocjene praćenih dionica** | sa skenerom (00:37 i 14:37) | dionice iz favorita i portfelja (npr. NVDA): kad se ocjena promijeni u KUPI / DRŽI / PRODAJ → obavijest |
| **Moje strategije** | svakih 5 min (:02 :07 …) | uključene strategije svakog korisnika → signal (push) samo vlasniku, forward test; nikad nalozi |
| kongres, trend, kripto trend, forward test | dnevno | |
| **Nadzor poslova** | svakih 15 min (:04 :19 :34 :49) | posao koji kasni ili 3× zaredom padne → push adminu (SUSTAV, najviše 1× u 6 h po poslu); ekran *Zdravlje sustava* |
| **Backup baze** | dnevno 02:19 | sve tablice osim tržišnih podataka → `lab/output/backups/*.json.gz` (Docker volumen `backups`), čuva se 30 zadnjih |
| **Fundamentalna analiza** | svakih 15 min (:08 :23 :38 :53), nedjelja 21:47 | reakcija zlata i BTC-a na svaku novu makro objavu; tjedno FRED kalendar + lab |
| **Baza znanja (lab)** | 22:13 noćni krug, svaki sat red čekanja, **06:05 jutarnji izvještaj** (07:05 po Zagrebu) | novi videi (YouTube API), backtest svih strategija na čekanju, izvještaj na mobitel |

## Obavijesti: mobitel, računalo, e-mail
Za svaku vrstu obavijesti (Signali, Ulaganja, Važne vijesti, Sustav i izvještaji) u aplikaciji biraš kanal:
**Račun → Moj račun → Obavijesti**.

- **Mobitel i računalo (push):** ključeve (VAPID) server napravi sam pri prvom pokretanju i čuva ih u Docker
  volumenu `cache`. Na svakom uređaju otvori aplikaciju (na mobitelu je prvo dodaj na početni zaslon) →
  Račun → Moj račun → Obavijesti → Push obavijesti → Uključi. Na mobitelu push radi samo preko HTTPS-a, dakle sa servera (opcija A ili B).
- **E-mail:** u `.env` upiši `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` (vidi `.env.example`; za Gmail
  `smtp.gmail.com`, port 587 i *zaporka aplikacije*, ne prava lozinka). Obavijesti stižu na e-mail s kojim se
  korisnik registrirao (signali, ulaganja i važne vijesti odmah uključeni); prekidač *Obavijesti na e-mail* ih gasi.
  Poveznica u e-mailu na serveru se sama složi iz `DOMAIN`.
- **Važne vijesti** stižu za elemente koje pratiš (favoriti i portfelj): naslov, što vijest znači i trenutna ocjena
  (npr. „NVDA · VAŽNA VIJEST … Ocjena ulaganja: KUPI“). Ocjena skenera nije dokazana strategija; odluku donosiš ti.
- Tihi sati zaustavljaju push, e-mail stiže i tada. Ograničenje broja push obavijesti po satu ostaje.

## Opcija A — besplatan server u oblaku (preporučeno): Oracle Cloud „Always Free“
Besplatno zauvijek: ARM server, do 4 jezgre i 24 GB RAM-a, što je dovoljno za cijeli SmartTrade. Oracle pri registraciji
traži karticu **samo za provjeru identiteta**. Always Free resursi se ne naplaćuju, ali ne nadograđuj račun na
„Pay As You Go“ ako ne želiš troškove.

1. Registracija na oracle.com/cloud/free → Home region: Frankfurt (ili najbliža).
2. *Compute → Instances → Create instance*:
   - Image: **Ubuntu 24.04**, Shape: **Ampere VM.Standard.A1.Flex**, 2–4 OCPU, 12–24 GB RAM (oznaka „Always Free“).
   - „Add SSH keys“ → generiraj i **spremi privatni ključ**.
3. *Networking → Virtual cloud network → Security list → Add ingress rules*: TCP **80** i **443** sa 0.0.0.0/0.
4. Besplatna domena: duckdns.org → prijava (Google/GitHub) → napravi poddomenu, npr. `markotrade` → upiši **javnu IP**
   servera (vidi se na stranici instance) → dobiješ `markotrade.duckdns.org`.
5. Spoji se na server (Windows PowerShell):
   ```
   ssh -i putanja\do\kljuca.key ubuntu@JAVNA_IP
   ```
6. Na serveru (Oracle Ubuntu po zadanom blokira portove i u samom sustavu, zato prva dva retka):
   ```
   sudo iptables -I INPUT 6 -p tcp --dport 80 -j ACCEPT && sudo iptables -I INPUT 6 -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save
   git clone https://github.com/markocamber7/SmartTrade.git && cd SmartTrade
   git checkout claude/exciting-lovelace-ecv40i     # ili main nakon spajanja PR-a
   ```
   Repo je privatan: kad git pita lozinku, upiši GitHub *Personal access token* (GitHub → Settings → Developer
   settings → Fine-grained tokens → samo ovaj repo, „Contents: Read“).
7. Prebaci svoj `.env` s laptopa (u PowerShellu na laptopu, iz mape SmartTrade):
   ```
   scp -i putanja\do\kljuca.key .env ubuntu@JAVNA_IP:~/SmartTrade/.env
   ```
8. Na serveru dopuni `.env` (`nano .env`):
   ```
   DOMAIN=markotrade.duckdns.org
   API_TOKEN=<dugačak nasumični token: openssl rand -hex 24>
   POSTGRES_PASSWORD=<nova lozinka>
   ```
   Aplikacija će sad biti na internetu, pa token mora biti jak (zadani `change-me…` skripta odbija).
9. Pokreni:
   ```
   bash scripts/server_setup.sh      # prvi put instalira Docker; odjavi se/prijavi i pokreni opet
   ```
10. Prvi ulaz (vlasnik): otvori `https://markotrade.duckdns.org` → Postavke → *Pristupni token* → upiši `API_TOKEN`
    → Spremi → *Račun → Moj račun → Profil* → postavi svoj e-mail i lozinku. Od tada se na svakom uređaju prijavljuješ e-mailom i
    lozinkom (Prijava). Ostali si sami otvore račun na stranici Prijava.
11. Mobitel: otvori adresu → *Dodaj na početni zaslon* → otvori aplikaciju s ikone → Prijava → Račun → Moj račun →
    Obavijesti → **Push obavijesti → Uključi**. Isto na računalu (Chrome/Edge). Push ključeve (VAPID) server napravi sam.
12. E-mail obavijesti (neobavezno): u `.env` upiši `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`
    (vidi `.env.example`), pa ponovno pokreni naredbu iz koraka 9 ili onu iz „Ažuriranje kasnije“.

Ako Oracle pri izradi servera javi *Out of capacity* (Always Free ARM u Frankfurtu je često popunjen):
- probaj redom *AD-1*, *AD-2*, *AD-3* i manji oblik (**1 OCPU / 6 GB** je dovoljan za SmartTrade);
- pokušaj u drugo doba dana (rano ujutro, kasno navečer) — mjesta se oslobađaju kad drugi obrišu servere;
- ili nadogradi račun na *Pay As You Go*: Always Free oblici ostaju besplatni, a takvi računi obično lakše dobiju
  mjesto. Plaćaš samo ako sam napraviš nešto što nije „Always Free“, zato odmah postavi
  *Billing → Budgets* s upozorenjem na 1 €. Ako ne želiš rizik troška, uzmi opciju C ili B.

Ažuriranje kasnije (na serveru):
```
cd ~/SmartTrade && git pull && docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
```

## Opcija C — jeftin server u EU (Hetzner, Njemačka/Finska), oko 5–7 € mjesečno
Kad Oracle nema mjesta. Hetzner Cloud: **CX23** (x86) ili **CAX11** (ARM), 2 vCPU, 4 GB RAM, 40 GB disk;
nakon poskupljenja u lipnju 2026. oko 5,5–6,5 € mjesečno s IPv4 (točnu cijenu i dostupnost vidi na hetzner.com, jeftini
oblici su ponekad rasprodani — tada uzmi sljedeći veći). Naplata po satu, server se može obrisati bilo kad.
1. hetzner.com/cloud → registracija (traže osobne podatke i karticu ili PayPal) → *Add server*: lokacija
   Falkenstein ili Nürnberg, image **Ubuntu 24.04**, tip CX23/CAX11, dodaj svoj SSH ključ
   (u PowerShellu `ssh-keygen`, pa sadržaj `~\.ssh\id_ed25519.pub`), *Public IPv4* uključen.
2. Domena kao u koraku 4 gore (duckdns → javna IP servera).
3. `ssh root@JAVNA_IP`, pa koraci 6–12 gore **bez prva dva retka s iptables** (Hetzner ih ne treba).
   `server_setup.sh` sam doda 4 GB swapa na serveru s malo RAM-a.

## Opcija B — stari PC ili laptop kod kuće, stalno upaljen
Isti koraci od 5. nadalje (Ubuntu ili Windows s Docker Desktopom). Za HTTPS bez domene i bez otvaranja portova na
routeru: **Tailscale Funnel** (besplatno) → `tailscale funnel 8080` daje trajnu adresu `https://ime-racunala.ts.net`.
Tada pokreni običan `docker compose up -d` (bez `docker-compose.server.yml`) i u Docker Desktopu uključi
„Start when you sign in“. Računalo ne smije ići na spavanje.

## Zašto ne „samo uključi na mobitelu“
Push obavijest šalje **server**. Kad je server ugašen, nema tko provjeriti vijesti i poslati obavijest. Mobitel
ne može sam pokretati Python, bazu i radnika. Zato je potreban stalno upaljen server.

## Sigurnost
- Aplikacija nikad ne šalje naloge brokeru: na serveru su samo signali i obavijesti.
- `.env` (ključevi) nikad ne ide u git. Prebacuje se samo `scp`-om.
- Otvoreni su samo portovi 22 (SSH), 80 i 443. Baza i Redis nisu dostupni izvana.

## Vraćanje backupa
Backup se vraća samo u **praznu** bazu (nikad preko postojećih podataka):

```bash
docker compose run --rm api sh -c "alembic upgrade head && python -m app.services.ops restore lab/output/backups/<datoteka>.json.gz"
```

Popis backupa i gumb „Napravi backup sada": SUSTAV → Zdravlje sustava (samo admin). Za kopiju izvan servera:
`docker compose cp worker:/app/lab/output/backups ./backups-kopija`. Backup sadrži hash tokena, ne same tokene; ne stavljaj ga u git.
