# Garmin-connector voor Claude (Google Cloud Run)

Hiermee lees je je Garmin Connect-data uit via Claude, ook in de Claude-app op je telefoon.

## Hoe het werkt

```
Horloge → Garmin Connect-app → Garmin-cloud
                                    ↑  alleen als jij iets vraagt
Claude-app → connector op Cloud Run ┘
```

- **Alleen ophalen als jij het vraagt.** De connector slaapt. Hij wordt alleen wakker als Claude een vraag van jou moet beantwoorden. Dan haalt hij de data live op bij Garmin Connect en gaat weer slapen. Er draait niets op de achtergrond.
- **Geen data opgeslagen.** Je Garmin-gegevens gaan direct door naar Claude. Het enige dat bewaard wordt, is je Garmin-**inlogtoken**. Dat staat versleuteld in Google Secret Manager. Je wachtwoord wordt nergens bewaard.
- **Alleen lezen.** De connector biedt alleen tools die lezen, op dit moment 90. Tools die iets kunnen toevoegen, wijzigen, verwijderen of downloaden zijn niet beschikbaar.
- **Geheim adres.** De connector werkt alleen via een adres met een lange willekeurige code erin. Op elk ander adres geeft hij "Not Found".
- **Dezelfde data als in de app.** Wat Claude ziet, is wat in Garmin Connect staat. Heb je je horloge net gebruikt? Laat de Garmin Connect-app dan eerst synchroniseren.

De connector is gebouwd op [Taxuspt/garmin_mcp](https://github.com/Taxuspt/garmin_mcp). Die code staat vast op een geteste versie (commit `a2ca5fc`).

---

## Installeren (ongeveer 20 minuten, eenmalig)

Alles gebeurt in de browser, in **Google Cloud Shell**. Je hoeft niets op je computer te installeren.

### 1. Google Cloud-project aanmaken
1. Ga naar <https://console.cloud.google.com> en log in met je Google-account.
2. Maak een nieuw project aan, bijvoorbeeld `garmin-connector`.
3. Koppel een betaalaccount: menu **Facturering**. Dit is verplicht, ook als je binnen het gratis tegoed blijft.
4. Zet een **budgetmelding**: Facturering → Budgetten en meldingen → Budget maken. Kies bijvoorbeeld € 1, dan krijg je meteen een mail als er toch kosten zijn.

### 2. Cloud Shell openen en de code ophalen
Klik rechtsboven in de console op het terminal-icoon (**Cloud Shell activeren**). Voer daarna uit:

```bash
git clone -b claude/fervent-mendel-jonuf3 https://github.com/mz19870328/chatgpt-clone.git
```
```bash
cd chatgpt-clone/garmin-connector
```
```bash
gcloud config set project JOUW-PROJECT-ID
```

Is de repository privé? Dan vraagt Git om inloggegevens. Gebruik dan een GitHub-token, of upload de map `garmin-connector` via het menu van Cloud Shell (⋮ → Uploaden).

### 3. Eenmalig inloggen bij Garmin
```bash
./scripts/upload-token.sh
```
Je vult je Garmin-e-mail en wachtwoord in, en de MFA-code als je die gebruikt. Het script zet het token in Secret Manager en verwijdert de lokale kopie meteen.

### 4. De connector online zetten
```bash
./scripts/deploy.sh
```
Dit duurt een paar minuten. Aan het eind staat je connector-adres, bijvoorbeeld:
```
https://garmin-connector-xxxxx.europe-west4.run.app/3f9c…lange-code…/mcp
```
**Deel dit adres met niemand.**

### 5. Koppelen aan Claude
1. Ga in een browser naar <https://claude.ai> → **Instellingen → Connectors → Custom connector toevoegen**.
2. Naam: `Garmin`. URL: het adres uit stap 4. Laat de OAuth-velden leeg.
3. Open de Claude-app op je telefoon. De connector zou daar ook moeten verschijnen. Zet hem aan in een gesprek via het tools-menu.

Probeer bijvoorbeeld:
- *"Hoe heb ik de afgelopen week geslapen?"*
- *"Hoe staat mijn Body Battery en trainingsgereedheid vandaag?"*
- *"Vergelijk mijn laatste drie trainingen op hartslag en tempo."*

---

## Onderhoud

| Situatie | Wat te doen |
|---|---|
| Claude meldt dat inloggen bij Garmin mislukt (tokens verlopen na ongeveer 6 maanden, of je hebt je wachtwoord gewijzigd) | Voer `./scripts/upload-token.sh` opnieuw uit in Cloud Shell. Opnieuw deployen is niet nodig. |
| Andere tools willen | `GARMIN_TOOL_PROFILE=health,training,activities,workouts ./scripts/deploy.sh`. Ook dan krijg je alleen leestools. Mogelijke profielen: `minimal`, `health`, `activities`, `workouts`, `training`, `nutrition`, `all`. |
| Adres uitgelekt | `gcloud secrets versions add garmin-connector-path --data-file=<(openssl rand -hex 24 \| tr -d '\n')` en daarna `./scripts/deploy.sh`. Zet het nieuwe adres in Claude. |
| Helemaal stoppen | `gcloud run services delete garmin-connector --region europe-west4` en `gcloud secrets delete garmin-tokens` |
| Logboek bekijken | Cloud Console → Cloud Run → garmin-connector → **Logs** |

## Kosten
De instellingen houden de kosten zo laag mogelijk:
- de connector slaapt als je niets vraagt (`min-instances 0`)
- er draait nooit meer dan één exemplaar (`max-instances 1`)
- je betaalt alleen voor de tijd dat hij een verzoek verwerkt

Bij normaal gebruik blijf je ruim binnen het gratis tegoed van Cloud Run (2 miljoen verzoeken en 180.000 vCPU-seconden per maand). Daarnaast zijn er kleine kosten mogelijk voor de opslag van het image (Artifact Registry) en Secret Manager, waarschijnlijk hooguit centen per maand. De budgetmelding uit stap 1 waarschuwt je als het toch meer wordt.

## Goed om te weten
- **De eerste vraag duurt langer.** Na een tijd zonder gebruik duurt de eerste vraag 5–15 seconden extra, omdat de connector dan opstart en inlogt.
- **Garmin kan blokkeren.** Garmin blokkeert soms verzoeken vanaf cloudservers. Lukt het inloggen in stap 3 niet vanuit Cloud Shell, of geeft de connector steeds 403- of 429-fouten? Kijk dan in de logs en probeer het later opnieuw.
- **Ververste tokens worden bewaard.** Garmin ververst het token af en toe. De connector zet het nieuwe token automatisch terug in Secret Manager en verwijdert de oude versie.
- **Waarschuwing in de logs.** In de logs staat bij het opstarten de waarschuwing `GARMIN_MCP_HOST=0.0.0.0 ... GARMIN_MCP_HTTP_TOKEN is not set`. Die komt van de onderliggende server en kun je negeren: de beveiliging zit in het geheime adres.

## Voor ontwikkelaars
```bash
uv venv -p 3.12 && uv pip install -e '.[test]'
```
```bash
.venv/bin/pytest -q
```
Lokaal starten met tokens uit `~/.garminconnect`:
```bash
CONNECTOR_SECRET_PATH=$(openssl rand -hex 24) PORT=8080 .venv/bin/garmin-connector
```

Code-overzicht (`src/garmin_connector/`):
- `run.py`: startpunt. Laadt het token, zet de server op alleen lezen en HTTP zonder sessies, en start de upstream-server.
- `gate.py`: laat alleen `/<geheim>/mcp` door. Alles behalve `/healthz` krijgt 404.
- `token_store.py`: leest het token uit Secret Manager en schrijft ververste tokens terug.
- `writeback.py`: schrijft het token terug net voordat het antwoord eindigt. Cloud Run geeft daarna geen rekentijd meer.
- `tools.py`: de lijst met toegestane tools: profiel ∩ alleen-lezen.
