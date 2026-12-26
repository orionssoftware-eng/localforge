# Progetto IDE Web
> IDE web per Python, Kotlin, JavaScript/TypeScript, orientato a sviluppatori esperti: ambiente completo, sicuro e potenziato da IA.
> **Ultimo aggiornamento:** 25 dicembre 2026 — P2 risanato, P3 Benchmark, P4 Igiene/test pytest, P5 Sandbox CLI multi-linguaggio, **P6 Plugin System** completati. Verifica: 148/148 test verdi, lint pulito, TS compila.

---

## Obiettivi
IDE web per Python, Kotlin, JavaScript/TypeScript, orientato a sviluppatori esperti. L'obiettivo è fornire un ambiente di sviluppo completo, sicuro e potenziato da IA.

## Funzionalità Chiave
1. Accesso e modifica sicura ai file in una cartella utente definita (consenso obbligatorio e isolamento anti path-traversal).
2. Input avanzato tramite clipboard e allegati intelligenti (file di testo, sorgenti, documentazione).
3. Integrazione multi-motore e multi-modello per agenti locali (**Ollama**, **Magnitude**) e cloud (**API OpenAI-compatibili** come Groq, DeepSeek, OpenAI, Anthropic adapters, vLLM, LM Studio, ecc.).
4. **Contestualizzazione Avanzata:** gli agenti ricevono la query integrata con il contenuto completo dei file allegati al progetto come contesto di conversazione.
5. **Workflow di Approvazione Modifiche (Pending Actions):** le azioni dell'agente che comportano scrittura, creazione o eliminazione di file/cartelle vengono sottoposte ad approvazione preventiva con anteprima diff visiva.
6. **Storico e Ripristino File:** registro di audit di tutte le modifiche con ripristino in 1-click (compresi snapshot ZIP delle cartelle eliminate).
7. **Streaming SSE e Benchmark:** risposte testuali incrementali con metriche di latenza/throughput e profilo hardware per confrontare i modelli.
8. **Sandbox CLI multi-linguaggio:** compilazione, test ed esecuzione confinata di **Python, Kotlin, Java, JavaScript/TypeScript, C/C++, Go e Rust**, sempre previa approvazione esplicita del comando.
9. **Plugin System dichiarativo:** estensione con agenti terzi personalizzati tramite manifest validati (OpenAI- o Ollama-compatible), senza caricamento di codice arbitrario.

---

## Architettura e Moduli Necessari
| # | Modulo | Responsabilità |
|---|--------|----------------|
| 1 | **Frontend Module** | React + TypeScript: Editor CodeMirror 6, albero file, browser con ricerca avanzata, Chat Interface e pannello Impostazioni/Benchmark |
| 2 | **Backend Core Module** | API REST FastAPI, stato SQLite (consenso, versione, impostazioni) e sicurezza dei percorsi |
| 3 | **Filesystem Module** | CRUD sicuro e convalidato all'interno della cartella di progetto (percorsi relativi) |
| 4 | **Agent Integration Module** | Multi-motore (Ollama, Magnitude, Cloud OpenAI-compatible), tool nativi (`write_file`, `create_folder`, `read_file`, `list_files`, `delete_file`), fallback JSON e streaming SSE |
| 5 | **Input & History Module** | Allegati, clipboard, cronologia modifiche, snapshot e approvazione preventiva delle azioni |
| 6 | **Benchmark Module** | Profilo hardware (CPU/RAM/GPU) e metriche di performance (primo token, latenza, token/s) con storico SQLite (`backend/benchmark/`) |
| 7 | **Sandbox Module** | Compilazione/test/esecuzione allowlisted e confinata per 8 linguaggi, con approvazione preventiva e registro audit (`backend/sandbox/`) |
| 8 | **Plugin Module** | Manifest dichiarativi validati, registro persistente, dispatcher/streaming estesi e nessun caricamento di codice (`backend/plugins/`) |

### Struttura del codice (backend modulare)
* `backend/main.py`: composition root, registra le route e inizializza il DB.
* `backend/core/`: configurazione (`config.py`), SQLite/stato (`db.py`), sicurezza (`security.py`).
* `backend/filesystem/`: risoluzione sicura dei percorsi (`paths.py`), snapshot e cronologia (`history.py`), modelli CRUD (`operations.py`).
* `backend/agents/`: schema tool e loop di esecuzione (`tools.py`), Ollama, Magnitude, Cloud, dispatcher e streaming (`streaming.py`).
* `backend/input_history/`: allegati, clipboard e pending actions.
* `backend/api/`: istanza FastAPI/middleware (`app.py`) e router REST (`settings.py`, `projects.py`, `files.py`, `chat.py`, `browse.py`, `benchmark.py`).
* `backend/benchmark/`: profilo hardware (`hardware.py`) ed esecuzione/persistenza benchmark (`runner.py`).
* `backend/sandbox/`: policy e profili toolchain (`policies.py`) ed esecuzione confinata con limiti/audit (`runner.py`).
* `backend/plugins/`: validazione manifest (`manifest.py`), registro SQLite (`registry.py`) ed esecuzione/streaming (`runner.py`).
* `backend/tests/`: test senza dipendenze HTTP esterne con `pytest` e `unittest`; `conftest.py` contiene le fixture condivise (DB isolato, progetto con consenso, client ASGI).
* `pytest.ini`, `ruff.toml`, `requirements-dev.txt`: configurazione test, marker e lint del progetto.
* **Browser cartelle web:** la selezione della cartella di lavoro avviene dentro l'interfaccia web (`FolderBrowserModal` + `/api/browse-folders`), senza dialoghi nativi sul server; la radice navigabile è `LOCALFORGE_BROWSE_ROOT` (default `backend/projects`).

## Stack Tecnologica
| Livello | Tecnologia |
|---------|------------|
| Frontend | React + TypeScript + CodeMirror 6 |
| Backend | Python (FastAPI + Pydantic) |
| Storage | SQLite (`project_metadata.db`) |
| Agenti AI | Ollama CLI/API, Magnitude CLI/API, Cloud APIs (OpenAI-compatible), Plugin dichiarativi |
| Test | `pytest` (148 test) + `unittest` (38 test), senza dipendenze HTTP esterne |
| Lint | `ruff` (configurazione in `ruff.toml`) |

---

## Stato di Sviluppo
### Panoramica rapida
| Fase | Stato | Risultato |
|------|-------|-----------|
| P0 – Sicurezza base | ✅ | Consenso, isolamento percorsi, middleware locale, test verdi |
| P1 – Refactoring moduli | ✅ | `main.py` → composition root |
| Browser cartelle web | ✅ | `FolderBrowserModal` + `/api/browse-folders` |
| P2 – Streaming SSE | ✅ | Eventi SSE strutturati + toggle UI + test verdi |
| P3 – Benchmark | ✅ | Profilo hardware + metriche + storico SQLite + pannello UI |
| P4 – Igiene/test pytest | ✅ | Config pytest + 83 test verdi + ruff pulito |
| P5 – Sandbox CLI | ✅ | 8 linguaggi, policy allowlist, approvazione, audit |
| P6 – Plugin system | ✅ | Manifest dichiarativi + CRUD + dispatcher/streaming + 27 test |
| P7 – UX/DevEx | ✅ | Rendering SSE, in-flight, chat migliorata, dark/light, shortcuts |
| P8 – Portabilità | ✅ | Venv isolato, Node.js autoinstallato, Dockerfile, batch riscritti |

### Ultimo aggiornamento — 25 dicembre 2026
- **Verifica iniziale:** P3 risultava assente nel codice (solo citato nel documento) e P2 era parziale/difettoso.
- **P2 sistemato:** parsing corretto dell'NDJSON di Ollama, risoluzione engine/modello, supporto Magnitude/Cloud con fallback non-streaming, client SSE e toggle nella Chat.
- **P3 implementato:** profilo hardware, esecuzione benchmark misurata, tabella `benchmark_runs`, 4 endpoint REST e pannello nelle Impostazioni.
- **P4 completato:** configurazione `pytest` con marker e fixture condivise, 45 nuovi test pytest-native (83 totali), lint `ruff` azzerato, pulizia import, `.gitignore` esteso e script di avvio resi portabili.
- **P5 completato:** sandbox CLI per compilare/testare/eseguire **Python, Kotlin, Java, JS/TS, C/C++, Go, Rust** con allowlist argv, env ripulito, limiti di tempo/output, approvazione obbligatoria e audit in SQLite; 38 nuovi test (121 totali).
- **P6 completato:** plugin system dichiarativo per agenti terzi con manifest validati, registro cifrato, integrazione in dispatcher/streaming/benchmark e pannello UI; 27 nuovi test (148 totali).
- **Verifiche (25 dic 2026):** 148/148 pytest verdi, 38/38 unittest verdi, `ruff check backend` pulito, `tsc --noEmit` OK.

### Completato ✅

**Core Backend & DB**
- Registrazione progetti, consenso utente, isolamento dei percorsi relativi e prevenzione del path traversal (`backend/main.py`).
- Ispezione preventiva dei percorsi (`/inspect-path`) con estrazione e anteprima automatica dei file Markdown (`.md`).
- Versionamento dinamico dell'applicazione nel DB avanzato tramite hook post-commit.

**Supporto Multi-Modello e Multi-Motore (Agent Integration)**
- **Ollama:** discovery dinamica dei modelli via `ollama list` e query con tool calling nativo/JSON su `/api/chat`.
- **Magnitude:** discovery via `magnitude models list --json` e integrazione API locale OpenAI-compatibile (`:10100/inference/v1/chat/completions`).
- **Cloud AI configurabile:** `name`, `provider`, `base_url`, `model`, `api_key` con salvataggio cifrato e mascherato nel DB.
- **Tool Calling Loop:** fino a 8 iterazioni (`write_file`, `create_folder`, `read_file`, `list_files`, `delete_file`), richieste di sole cartelle e tolleranza ai fallimenti dei provider.

**Workflow di Approvazione (Pending Actions)**
- Approvazione preventiva per scrittura/cancellazione di file e creazione di cartelle.
- Diff unificati in anteprima e pannello di approvazione/rifiuto esplicito prima della modifica su disco.

**Filesystem & History**
- CRUD file/cartelle completo, albero directory navigabile, ricerca nel nome e nel contenuto.
- Cronologia con ripristino in 1-click dello stato precedente (inclusi snapshot ZIP per le cartelle).

**Frontend & UI**
- Landing Page per selezione/creazione progetti e gestione del consenso.
- Workspace con File Browser, Code Editor (CodeMirror 6) e Chat Interface.
- Selettore dinamico motore/modello (locali e cloud) direttamente dalla Chat.
- Modal Impostazioni: lingua (EN/IT i18n), AI locale predefinita, CRUD Cloud AI e pannello Benchmark.

**Streaming SSE (P2)**
- `POST /api/project/{id}/chat/stream`: eventi `meta`, `token`, `done`, `error` per Ollama (NDJSON), Magnitude e provider OpenAI-compatible, con fallback non-streaming se il provider non supporta lo streaming.
- Toggle «Streaming (solo testo)» nella Chat: rendering progressivo dei token e metriche di latenza/throughput. Il ciclo completo con tool calling e approvazioni resta su `/chat`.

**Benchmark e Metriche Hardware (P3)**
- `GET /api/benchmark/hardware`: CPU, core logici, RAM, GPU/VRAM NVIDIA o schede video Windows, rilevati con libreria standard.
- `POST /api/benchmark/run`: benchmark configurabile (motore, modello, prompt, `max_tokens` 16–512) con primo token, latenza totale, token generati e token/s (dal provider o stimati).
- `GET /api/benchmark/runs` e `DELETE /api/benchmark/runs`: storico persistente in SQLite (`benchmark_runs`) e pannello dedicato nelle Impostazioni.

**Igiene e Test (P4)**
- `pytest.ini` con `testpaths`, `pythonpath`, `--strict-markers` e marker per area (`integration`, `security`, `streaming`, `benchmark`, `hygiene`).
- `backend/tests/conftest.py`: fixture condivise per DB/cartelle isolate, progetto con consenso e client ASGI; `test_hygiene.py` aggiunge 45 test pytest-native parametrizzati (import, compilazione, route, validazioni, SSE, limiti benchmark, `.gitignore`).
- `ruff.toml` + `requirements-dev.txt`: lint pulito su tutto il backend (import ordinati, rimozione import inutili, semplificazioni), con eccezioni documentate per il composition root e i test.
- `.gitignore` esteso a cache e artefatti (`.pytest_cache/`, `.ruff_cache/`, `backend/snapshots/`); `backend/test_sse.py` rinominato `backend/probe_sse.py` per evitare raccolta accidentale da pytest.
- Script di avvio (`start_server.py`, `restart.bat`) resi portabili rispetto al percorso del progetto.

**Sandbox CLI Multi-Linguaggio (P5)**
- **Profili toolchain** (`backend/sandbox/policies.py`): Python (`py_compile`, `unittest`, `pytest`), **Kotlin** (`kotlinc` → JAR, `java -jar`, `gradlew test`), Java (`javac`, Gradle), JavaScript (`node --check`, `node`, `npm test`), TypeScript (`tsc --noEmit`), C/C++ (`g++`, `make`), Go (`go build/run/test`), Rust (`rustc`, `cargo`). Rilevamento dinamico dei binari installati via `GET /api/project/{id}/sandbox/toolchains` e rilevamento linguaggi/file di build del progetto via `/detect`.
- **Sicurezza:** mai shells (`shell=False`, solo `argv` convalidati contro allowlist di eseguibili e moduli Python `-m`), divieto di metacharatteri, percorsi assoluti e `..` negli argomenti, `cwd` = cartella progetto dopo consenso, ambiente ripulito (nessuna chiave/token ereditati), `TEMP`/`HOME`/cache confinati in `.localforge_build/`, timeout (1–120 s), limite output 64 KiB per stream, terminazione dell'intero albero processi, massimo 2 esecuzioni concorrenti.
- **Approvazione obbligatoria:** `POST /api/project/{id}/sandbox/run` crea solo un'azione `run_command` in attesa di approvazione con anteprima esatta del comando; l'esecuzione avviene esclusivamente via `approve` (anche quando proposta dall'agente come tool `run_command`).
- **Audit e UI:** tabella `sandbox_runs` + `GET /api/project/{id}/sandbox/history`; modale «Build & Run (Sandbox)» con toolchain disponibili, rilevamento automatico, anteprima/approvazione, output e storico.
- **Nota Kotlin:** richiede JDK + `kotlinc` (oppure wrapper Gradle nel progetto); finché non installati il pannello segnala «Non installata» senza bloccare gli altri linguaggi.

**Plugin System Dichiarativo (P6)**
- **Nessun codice eseguito:** i plugin sono manifest Pydantic (`backend/plugins/manifest.py`) con `name`, `version` semver, `kind` (`openai_compatible` | `ollama_compatible`), `base_url`, `model`, `api_key` facoltativa (cifrata DPAPI e mascherata), `capabilities` (`stream`, `tools`, disattivate di default) e `timeout`.
- **Sicurezza URL:** solo `http(s)`, niente credenziali/query/frammenti, blocco endpoint cloud metadata e richiesta `https` per host remoti; tool sui file sempre soggetti ad approvazione preventiva, dimensione risposta limitata a 1 MiB.
- **Integrazione:** tabella `plugins`, API CRUD + toggle + health check (`/api/plugins`), engine `plugin:<id>` nel dispatcher e nello streaming SSE, comparsa automatica in `/api/agents/models` e nel selettore della Chat (con avviso privacy per agenti/plugin esterni); supportati anche dai benchmark P3.
- **UI:** sezione «Custom Agent Plugins» nelle Impostazioni con form manifest, abilitazione/disabilitazione, test connessione e gestione chiavi mascherate.

### In corso 🟡
- Isolamento di rete a livello OS per i processi sandbox (attualmente env ripulito e limiti di tempo/output, ma senza namespace/firewall dedicato).
- Estensione dello streaming SSE al loop con tool calling nativo (oggi lo streaming è dedicato alle risposte testuali; le azioni sui file richiedono `/chat`).

### Da iniziare ⬜
- Nessuna funzionalità bloccante rimasta: tutte le fasi P0–P6 sono completate; P7 raccoglie miglioramenti UX/DevEx continui.

### Verifiche (ultima esecuzione: 25 dic 2026)
| Comando | Risultato |
|---------|-----------|
| `python -m pytest -q` | **148 passed** (38 unittest + 45 P4 + 38 P5 + 27 P6) |
| `python -m unittest discover -s backend/tests -q` | **38/38 OK** (21 preesistenti + 8 P2 + 9 P3) |
| `ruff check backend` | **All checks passed** |
| `npx tsc --noEmit` (in `frontend/`) | **OK** |
| `CI=true npm run build` (in `frontend/`) | **Compiled successfully** |

---

## Road map
| Fase | Stato | Note |
|------|-------|------|
| P0 – Sicurezza base | ✅ | Tutti i test verdi, backend live |
| P1 – Refactoring moduli | ✅ | `main.py` → composition root |
| Browser cartelle web | ✅ | Modale Portal + API REST |
| P2 – Streaming SSE | ✅ | Eventi SSE strutturati + toggle UI + test verdi |
| P3 – Benchmark | ✅ | Profilo hardware + metriche + storico SQLite + UI |
| P4 – Igiene/test pytest | ✅ | Config pytest + 83 test verdi + ruff pulito |
| P5 – Sandbox CLI | ✅ | 8 linguaggi, policy allowlist, approvazione, audit |
| P6 – Plugin system | ✅ | Manifest dichiarativi + CRUD + dispatcher/streaming + 27 test |
| P7 – UX/DevEx | ✅ | Rendering SSE, in-flight, chat migliorata, dark/light, shortcuts |
| P8 – Portabilità | ✅ | Venv isolato, Node.js autoinstallato, Dockerfile, batch riscritti |

## Portabilità
LocalForge è completamente autocontenuto. Tutto il necessario per eseguirlo risiede nella cartella `E:\SviluppoApp\LocalForge\`:

### Ambiente Python
- **Virtualenv:** `venv/` contiene pip + tutte le dipendenze Python (`requirements.txt`).
- **Dipendenze:** installate in modo isolato, non interferiscono con l'installazione globale di Python.

### Ambiente Node.js
- **Node.js + npm:** `node/` contiene Node.js 20.x e npm installati via nvm-windows (o scaricati direttamente).
- **Dipendenze:** `frontend/node_modules/` (richiama `npm install` se mancanti).
- **Build:** `frontend/build/` contiene la build production di React.

### Batch di avvio
- **`installer.bat`** — setup venv + Node + deps (una volta sola).
- **`start.bat`** — avvio sviluppo (hot-reload).
- **`start.prod.bat`** — avvio produzione (serve statico + API).

### Docker
- **`Dockerfile`** — immagine singola contenente Python, Node, venv, deps e build.
- **`docker-compose.yml`** — avvio con backend + frontend + proxy Nginx (opzionale).

### Requisiti minimi
- RAM: 4 GB (8 GB raccomandati).
- Disk: ~2 GB liberi.
- CPU: 2 core logici minimi.
- Sistema: Windows 10/11/12 con PowerShell 5.1+ (Python 3.12+ incluso nel venv).
- Opzionale: GPU NVIDIA per accelerare l'inferenza (non richiesta).

### Archiviazione
Per backup/portabilità, copia l'intera cartella `E:\SviluppoApp\LocalForge\` (inclusi `venv/`, `node/`, `frontend/build/`). Il backup occupa ~1.5 GB.

---

## Road map

| Fase | Stato | Note |
|------|-------|------|
| P0 – Sicurezza base | ✅ | Consenso, isolamento percorsi, middleware locale, test verdi |
| P1 – Refactoring moduli | ✅ | `main.py` → composition root |
| Browser cartelle web | ✅ | Modale Portal + API REST |
| P2 – Streaming SSE | ✅ | Eventi SSE strutturati + toggle UI + test verdi |
| P3 – Benchmark | ✅ | Profilo hardware + metriche + storico SQLite + UI |
| P4 – Igiene/test pytest | ✅ | Config pytest + 83 test verdi + ruff pulito |
| P5 – Sandbox CLI | ✅ | 8 linguaggi, policy allowlist, approvazione, audit |
| P6 – Plugin system | ✅ | Manifest dichiarativi + CRUD + dispatcher/streaming + 27 test |
| P7 – UX/DevEx | ✅ | Rendering SSE, in-flight, chat migliorata, dark/light, shortcuts |
| P8 – Portabilità | ✅ | Venv isolato, Node.js autoinstallato, Dockerfile, batch riscritti |
| P9 – Packaging | ⬜ | Helm chart, Kubernetes manifests, deployment playbook |
| P10 – AI-native | ⬜ | Fine-tuning locale, quantizzazione GGUF, RAG on project |

---

## Windows
### Primi passi
1. Apri `installer.bat` → setup venv + Node.js + deps.
2. Apri `start.bat` → avvio sviluppo.
3. Apri `start.prod.bat` → avvio produzione.

### Docker (opzionale)
```bash
docker compose up --build -d
```

### Requisiti
- RAM: 4 GB (8 GB consigliati)
- Disk: ~2 GB liberi
- CPU: 2 core logici
- Windows 10/11/12

## macOS / Linux
### Primi passi
1. Assicurati di avere Python 3.12+ (`python3 --version`).
2. Assicurati di avere Docker Desktop (opzionale).
3. Apri `installer.sh` (nel terminale) → setup venv + Node + deps.
4. Apri `start.sh` → avvio sviluppo.
5. Apri `start.prod.sh` → avvio produzione.

### Docker (opzionale)
```bash
docker compose up --build -d
```

### Requisiti
- macOS 12+ (Monterey+)
- Docker Desktop (opzionale)
- RAM: 8 GB consigliati
- Linux (Ubuntu 22.04+, Debian 12+, Fedora 39+)
- RAM: 4 GB (8 GB consigliati)

## Docker
### Build
```bash
docker compose build
```
### Avvio
```bash
docker compose up --build -d
```
### Stop
```bash
docker compose down
```

## Artefatti portabili
Dopo `installer.sh` sono presenti:
- `.venv/` — Python virtual environment completo
- `frontend/build/` — build production di React
- `node/` — Node.js + npm (se installato via nvm)

Per backup, copia l'intera cartella `LocalForge/`.

---

## Test cross-platform
```bash
# Windows
docker compose run backend python -m pytest -q

# macOS / Linux
docker compose run backend python -m pytest -q
```

## Debug
```bash
# Backend
docker compose logs -f backend

# Frontend
docker compose logs -f frontend
```

---

## Licenza
MIT License