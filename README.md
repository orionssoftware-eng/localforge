# LocalForge — IDE Web Cross-Platform

> Ambiente di sviluppo web completo per Python, Kotlin, JavaScript/TypeScript,
> con supporto IA locale (Ollama, Magnitude) e plugin system.

## 🖥️ Windows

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

## 🍎 macOS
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

## 🐧 Linux (Ubuntu, Debian, Fedora, ecc.)
### Primi passi
1. Assicurati di avere Python 3.12+ (`python3 --version`).
2. Assicurati di avere Docker (opzionale).
3. Apri `installer.sh` → setup venv + Node + deps.
4. Apri `start.sh` → avvio sviluppo.
5. Apri `start.prod.sh` → avvio produzione.

### Docker (opzionale)
```bash
docker compose up --build -d
```

### Requisiti
- Linux (Ubuntu 22.04+, Debian 12+, Fedora 39+)
- RAM: 4 GB (8 GB consigliati)
- Disk: ~2 GB liberi

## 🐳 Docker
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

## 📦 Artefatti portabili
Dopo `installer.sh` sono presenti:
- `.venv/` — Python virtual environment completo
- `frontend/build/` — build production di React
- `node/` — Node.js + npm (se installato via nvm)

Per backup, copia l'intera cartella `LocalForge/`.

---

## 🧪 Test cross-platform
```bash
# Windows
docker compose run backend python -m pytest -q

# macOS / Linux
docker compose run backend python -m pytest -q
```

## 🐛 Debug
```bash
# Backend
docker compose logs -f backend

# Frontend
docker compose logs -f frontend
```

---

## 📜 Licenza
MIT License