# Geopactum — Real-Time Simultaneous-Turn Strategy Game

Przeglądarkowa gra strategiczna czasu rzeczywistego (w turach symultanicznych) z ekonomią, dyplomacją, szpiegostwem, drzewkiem rozwoju i botami opartymi na algorytmie **A* GOAP**.  
👉 **[Zagraj na żywo: geopactum.pl](https://geopactum.pl)** *(repozytorium pokazowe — zakres modułów oraz informacje o prawach autorskich znajdują się na dole strony)*

## Dlaczego to zbudowałem / Jaki problem to rozwiązuje

Klasyczne gry grand-strategy wymagają instalacji klienta i wielogodzinnych sesji, a proste gry przeglądarkowe często spłycają rozgrywkę do klikania w tabelki. Zbudowałem **Geopactum**, aby połączyć głębię strategiczną (zarządzanie regionami, pakty dyplomatyczne, sabotaż, technologia i mgła wojny) z natychmiastowym wejściem do szybkich, 20-sekundowych rund bezpośrednio w przeglądarce.

Z perspektywy inżynierskiej projekt powstał jako poligon do przetestowania deterministycznej pętli gry na WebSocketach, komunikacji opartej o Redis Streams oraz wdrożenia produkcyjnego z pełnym monitoringiem i utwardzonymi kontenerami.

## Architektura i stack technologiczny

```text
[ Przeglądarka (React 18 + Konva + Zustand + IndexedDB) ]
          │                                 │
          ▼ (Static assets)                 ▼ (HTTP / WebSocket + JWT HS256)
[ Cloudflare Pages + Worker ]     [ Nginx Reverse Proxy (TLS, Rate Limiting) ]
                                            │
                                            ▼
                                  [ Backend (FastAPI + Python 3.12) ]
                                    ├── GameLoopManager & RoundProcessor (private repo)
                                    ├── A* GOAP AI (Planner in showcase; executors private)
                                    └── PubSubBroker (Redis Pub/Sub + Streams)
                                          │                     │
                                          ▼                     ▼
                                    [ Redis 7.2 ]        [ MongoDB 7.0 ]
```

- **Frontend:** React 18, Vite, Tailwind CSS, Zustand (zarządzanie stanem), `react-konva` + `d3` + `react-zoom-pan-pinch` (interaktywna mapa wektorowa), Chart.js (wykresy podsumowania), Dexie / IndexedDB (lokalna historia rund), hostowany statycznie na Cloudflare Pages z niestandardowym edge workerem (`frontend/worker.js`).
- **Backend & AI:** Python 3.12, FastAPI, Uvicorn (`uvloop`), Pydantic, WebSockets, silnik rozstrzygania tur (*private repo*), **A* GOAP** (*Goal-Oriented Action Planning* — czysty planer w `backend/app/services/game/ai/goap/planner.py`).
- **Bazy danych i komunikacja:** Redis 7.2 (stan gry w trakcie rozgrywki, Pub/Sub + Streams do dystrybucji zdarzeń), MongoDB 7.0 + `motor` (pokoje, historia rund, trwały zapis).
- **Infrastruktura i Observability:** Docker Compose (kontenery `read_only` z `cap_drop: ALL`), Nginx + Certbot (TLS), automatyczne backupy MongoDB, Prometheus, Grafana, Alertmanager (powiadomienia Discord), eksportery (Node, Redis, Nginx).

## Najciekawsze wyzwania techniczne

### 1. Projektowanie AI bota — A* GOAP i dynamiczna oś strategiczna 0–100
*Plik: [`backend/app/services/game/ai/goap/planner.py`](backend/app/services/game/ai/goap/planner.py)*
- **Problem:** Zamiast sztywnych drzew `if/else` potrzebowałem planera podejmującego decyzje w złożonej przestrzeni stanów (`WorldState`). Początkowy pomysł losowania botom sztywnych archetypów (osobny bot pod armię, ekonomię lub szpiegostwo) nie sprawdzał się — boty nie potrafiły skutecznie konkurować.
- **Rozwiązanie:** Zaprojektowałem zachowanie „od końca” (od warunków zwycięstwa `total_score`) z użyciem planera **A\* GOAP** (`AStarGOAPPlanner`) oraz jednej dynamicznej osi strategicznej **0–100** rozpiętej między **pacyfizmem (akumulacją zasobów)** a **agresją**.
- **Efekt:** Każdy bot startuje z poziomu `50 ± 10`, a wraz ze wzrostem budżetu, populacji, armii i prowincji `resource_shift` płynnie przesuwa go z fazy gromadzenia zasobów w stronę ekspansji. *(W repozytorium pokazowym dostępny jest sam silnik A\* `planner.py` i model `WorldState`.)*

### 2. Mgła wojny i uproszczenie kontraktu danych
*Plik: [`backend/app/services/game/visibility.py`](backend/app/services/game/visibility.py)*
- **Problem:** Rozgrywka opiera się na asymetrii informacji (gracz odkrywa budżety, technologię i armię rywali przez wywiad, szpiegów, sojusze lub wojnę). Pierwotny model payloadu WebSocket dzielił stan na cztery słowniki (`private_players`, `public_players`, `private_regions`, `public_regions`), co wymuszało duplikowanie wspólnych identyfikatorów (`frontend_id`, `player_id`, `user_color`) i komplikowało scalanie stanu po stronie klienta.
- **Rozwiązanie:** Uprościłem kontrakt w `format_visibility_state` do dwóch wstępnie przefiltrowanych per gracz struktur (`players` i `regions`), zachowując ścisłą kontrolę widoczności po stronie serwera.

### 3. Od prostego rdzenia do sieci sprzężeń zwrotnych rozgrywki
Na etapie projektowania zasad gra została zdefiniowana wokół klasycznej triady **Armia – Ekonomia – Szpiegostwo**, rozbudowanej o wzajemne zależności między systemami: podatki, ceny produktów, cła i handel (eksport/import) wpływają na `disposable_income`, ten napędza migrację między regionami i przyrost naturalny, populacja ogranicza rekrutację armii, a drzewko rozwoju i wywiad modyfikują te parametry w czasie rzeczywistym. *(Kod mechanik znajduje się w repozytorium prywatnym.)*

![Schemat zależności mechanik w Geopactum](docs/gameplay-relations.jpg)

### 4. Redis Pub/Sub + Streams jako niezawodny broker zdarzeń
*Plik: [`backend/app/services/pubsub.py`](backend/app/services/pubsub.py)*
- **Problem:** W komunikacji zdarzeń między pokojami i pętlami gry kluczowy był Redis jako lekki Pub/Sub o niskich opóźnieniach, ale sam Pub/Sub nie gwarantuje dostarczenia przy chwilowym rozłączeniu lub obciążeniu.
- **Rozwiązanie:** Rozbudowałem tę warstwę do `PubSubBroker`, dokładając buforowanie w **Redis Streams** (replay utraconych wiadomości), deduplikację, ponawianie z wykładniczym backoffem oraz kolejkę martwych komunikatów (DLQ).

### 5. Bezpieczeństwo sesji i ochrona przed nadużyciami
*Pliki: [`security.py`](backend/app/core/security.py), [`rate_limit.py`](backend/app/core/rate_limit.py), [`websocket.js`](frontend/src/services/websocket.js)*
- Tokeny sesyjne JWT (HS256) przekazywane są przez subprotokoły WebSocket (`jwt.<token>`) zamiast parametrów query URL, z rygorystyczną walidacją nagłówka `Origin` w trybie produkcyjnym.
- Atomowy rate-limiting oparty na skryptach Lua w Redisie (z ograniczonym pamięciowo fallbackiem in-memory i hashowaniem IP przez HMAC).

### 6. GeoJSON na Canvasie zamiast SVG i izolacja infrastruktury
- **Mapa (`frontend/src/features/game/map/Map.jsx`):** Przy większej liczbie regionów, zoomie i warstwach taktycznych zastąpiłem SVG formatem GeoJSON renderowanym na Canvasie (`react-konva` + `d3-geo`), z obsługą gestów pinch-to-zoom bezpośrednio na warstwie Konva bez zbędnych re-renderów Reacta.
- **Infrastruktura (`backend/deploy/`):** Środowisko produkcyjne jest rozdzielone na dwa niezależne stosy Docker Compose — **backend gry** (`docker-compose.yml`) oraz **observability** (`docker-compose.monitoring.yml` — Prometheus, Grafana, Alertmanager z alertami na Discorda). Kontenery działają w izolowanych sieciach (`internal` / `edge`), z systemem plików tylko do odczytu (`read_only`), odebranymi uprawnieniami (`cap_drop: ALL`) i automatycznymi backupami MongoDB.

---

## Zakres repozytorium i prawa autorskie (All Rights Reserved)

> [!NOTE]
> **Publiczne repozytorium Showcase (CV / Code Review)**
>
> - **Live Demo (produkcja):** [https://geopactum.pl](https://geopactum.pl) *(backend API: `https://api.geopactum.pl`)*
> - **Ochrona własności intelektualnej (IP):** Pełny kod źródłowy mechanik rozgrywki, wykonawców i percepcji AI GOAP, mapy GeoJSON, drzewka rozwoju oraz pełnego interfejsu gry znajduje się w prywatnym repozytorium ze względu na aktywną wersję produkcyjną i ochronę przed botami.
> - **Wybrane moduły i testy udostępnione do wglądu / code review:**
>   - **Backend:** [`pubsub.py`](backend/app/services/pubsub.py), [`security.py`](backend/app/core/security.py), [`rate_limit.py`](backend/app/core/rate_limit.py), [`visibility.py`](backend/app/services/game/visibility.py), [`goap/planner.py`](backend/app/services/game/ai/goap/planner.py), [`metrics.py`](backend/app/core/metrics.py), [`mongodb.py`](backend/app/db/mongodb.py), [`session_service.py`](backend/app/services/game/session_service.py), [`websocket.py`](backend/app/routes/websocket.py) oraz [testy jednostkowe backendu](backend/tests/)
>   - **Frontend & Edge:** [`websocket.js`](frontend/src/services/websocket.js), [`worker.js`](frontend/worker.js), [`soundManager.js`](frontend/src/utils/soundManager.js), [`Map.jsx`](frontend/src/features/game/map/Map.jsx) (próbka `react-konva` + `d3-geo`) oraz [testy jednostkowe frontendu](frontend/tests/)
>   - **Infrastruktura:** [`backend/deploy/`](backend/deploy/) (`docker-compose.yml`, `docker-compose.monitoring.yml`, Nginx TLS, skrypty backupu MongoDB, alerty Prometheusa/Alertmanagera)
>
> **Copyright © Geopactum. All Rights Reserved.** Brak licencji open-source — kod udostępniony wyłącznie do wglądu rekrutacyjnego.
````[cite: 3, 5]

Teraz możesz kliknąć ikonę kopiowania w prawym górnym rogu bloku i wkleić całość bezpośrednio do swojego `README.md`.
