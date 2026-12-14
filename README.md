# Geopactum — Public Architecture & Engineering Showcase

> [!IMPORTANT]
> **Publiczne repozytorium Showcase (CV / Code Review) — All Rights Reserved**
>
> - **Live Demo (produkcja):** [https://geopactum.pl](https://geopactum.pl) *(backend API: `https://api.geopactum.pl`)*
> - **Ochrona własności intelektualnej (IP):** Pełny kod źródłowy mechanik rozgrywki, wykonawców i percepcji AI GOAP, mapy GeoJSON, drzewka rozwoju oraz pełnego interfejsu gry znajduje się w prywatnym repozytorium.
> - **Zakres tego repozytorium:** Dokumentacja architektury, produkcyjna konfiguracja DevOps i Observability (**Docker Compose**, **Nginx TLS**, **Prometheus / Grafana / Alertmanager**) oraz wybrane samodzielne moduły inżynierskie i testy jednostkowe do wglądu / code review:
>   - Backend: [`pubsub.py`](backend/app/services/pubsub.py), [`security.py`](backend/app/core/security.py), [`rate_limit.py`](backend/app/core/rate_limit.py), [`visibility.py`](backend/app/services/game/visibility.py), [`goap/planner.py`](backend/app/services/game/ai/goap/planner.py), [`metrics.py`](backend/app/core/metrics.py), [`mongodb.py`](backend/app/db/mongodb.py), [`session_service.py`](backend/app/services/game/session_service.py), [`websocket.py`](backend/app/routes/websocket.py) oraz [testy jednostkowe backendu](backend/tests/)
>   - Frontend & Edge: [`websocket.js`](frontend/src/services/websocket.js), [`worker.js`](frontend/worker.js), [`soundManager.js`](frontend/src/utils/soundManager.js), [`Map.jsx`](frontend/src/features/game/map/Map.jsx) (próbka `react-konva` + `d3-geo`) oraz [testy jednostkowe frontendu](frontend/tests/)
>   - Infrastruktura: [`backend/deploy/`](backend/deploy/) (`docker-compose.yml`, `docker-compose.monitoring.yml`, Nginx TLS, skrypty backupu MongoDB, alerty Prometheusa/Alertmanagera)
>
> **Copyright © Geopactum. All Rights Reserved.** Brak licencji open-source — kod udostępniony wyłącznie do wglądu rekrutacyjnego.

---

Przeglądarkowa gra strategiczna czasu rzeczywistego (w turach symultanicznych) z ekonomią, dyplomacją, szpiegostwem, drzewkiem rozwoju i botami opartymi na algorytmie A* GOAP.

---

## Dlaczego to zbudowałem / Jaki problem to rozwiązuje

Klasyczne gry grand-strategy wymagają instalacji klienta i wielogodzinnych sesji, a proste gry przeglądarkowe często spłycają rozgrywkę do klikania w tabelki. Zbudowałem **Geopactum**, aby połączyć głębię strategiczną (zarządzanie regionami, pakty dyplomatyczne, sabotaż, technologia i mgła wojny) z natychmiastowym wejściem do szybkich, 20-sekundowych rund bezpośrednio w przeglądarce. Z perspektywy inżynierskiej projekt powstał jako poligon do przetestowania deterministycznej pętli gry na WebSocketach z pełnym monitoringiem.

---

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

---

## Najciekawsze wyzwania techniczne

- **Projektowanie AI bota — A* GOAP i dynamiczna oś strategiczna 0–100 (`backend/app/services/game/ai/goap/planner.py`):** Implementacja wykonawcza bota powstała z pomocą AI, natomiast sama koncepcja i kierunek algorytmiczny wymagały kilku iteracji projektowych. Zamiast sztywnych drzew `if/else`, wybór padł na planer **A\* GOAP** (`AStarGOAPPlanner`) przeszukujący przestrzeń stanów (`WorldState`). Początkowy pomysł losowania botom sztywnych ról (osobny bot pod armię, ekonomię lub szpiegostwo) nie sprawdzał się w praktyce — boty nie potrafiły skutecznie konkurować. Dopiero zaprojektowanie zachowania „od końca”, wychodząc od warunków zwycięstwa (`total_score`), doprowadziło do modelu jednej osi strategicznej **0–100** rozpiętej między dwoma biegunami: **pacyfizmem (akumulacją zasobów)** a **agresją**. Każdy bot startuje z bazowego poziomu `50` z losowym odchyleniem początkowym `±10`, dzięki czemu partie nie są powtarzalne, a wraz ze wzrostem budżetu, populacji, armii i liczby prowincji `resource_shift` płynnie przesuwa bota z fazy zbierania zasobów w stronę ekspansji i agresji. *(W publicznym showcase dostępny jest sam silnik A\* `planner.py` i model `WorldState`.)*
- **Mgła wojny i uproszczenie kontraktu danych (`backend/app/services/game/visibility.py`):** Jednym z głównych założeń rozgrywki jest asymetria informacji — gracz nie widzi od razu budżetów, technologii, armii ani gospodarki rywali i musi te dane zdobywać poprzez rozwój wywiadu oraz przypisywanie szpiegów (lub sojusze i otwartą wojnę). Trudnością było zaprojektowanie bezpiecznej filtracji i czytelnej struktury payloadu WebSocket. Pierwotny model zakładał rozbicie stanu na cztery osobne słowniki (`private_players`, `public_players`, `private_regions`, `public_regions`), co jednak wymuszało duplikowanie wspólnych pól identyfikacyjnych (takich jak `frontend_id`, `player_id` czy `user_color`) i komplikowało scalanie stanu po stronie klienta. Ostatecznie model uproszczono w `format_visibility_state` do dwóch już odfiltrowanych per gracz struktur (`players` i `regions`), zachowując ścisłą kontrolę widoczności po stronie serwera.
- **Od prostego rdzenia do sieci zależności rozgrywki:** Na etapie wymyślania zasad cała gra została zdefiniowana wokół klasycznej triady **Armia – Ekonomia – Szpiegostwo**. Choć rdzeń brzmi prosto, od początku był projektowany z myślą o rozbudowie sprzężeń zwrotnych między systemami: podatki, ceny produktów, cła i handel (eksport/import) wpływają na `disposable_income`, ten napędza migrację między regionami i przyrost naturalny, populacja wraz z limitem ogranicza rekrutację armii, a drzewko rozwoju oraz operacje wywiadowcze modyfikują wszystkie te parametry w czasie rzeczywistym. *(Kod mechanik znajduje się w repozytorium prywatnym.)*
  <details>
  <summary>Zobacz schemat zależności mechanik rozgrywki</summary>

  ![Schemat zależności mechanik w Geopactum](docs/gameplay-relations.jpg)

  </details>
- **Pragmatyczny dobór stacku i Redis jako lekki Pub/Sub + Streams (`backend/app/services/pubsub.py`):** System powstawał iteracyjnie — wiele elementów stacku dobierałem w trakcie rozwoju na podstawie bieżących potrzeb i testów, a nie od razu jako sztywny projekt zza biurka. W warstwie komunikacji zdarzeń między pokojami i pętlami gry kluczowy okazał się Redis jako lekki mechanizm Pub/Sub o niskich opóźnieniach. Z czasem sam Pub/Sub przestał wystarczać przy bardziej wymagających scenariuszach, więc rozbudowałem tę warstwę do `PubSubBroker`, dokładając buforowanie w Redis Streams (replay utraconych wiadomości), deduplikację, ponawianie z wykładniczym backoffem oraz kolejkę martwych komunikatów (DLQ).
- **Bezpieczeństwo sesji i ochrona przed nadużyciami (`security.py`, `rate_limit.py`, `websocket.js`):** Tokeny sesyjne JWT (HS256) przekazywane są przez bezpieczne subprotokoły WebSocket (`jwt.<token>`) zamiast parametrów query URL, z rygorystyczną walidacją `Origin` w trybie produkcyjnym oraz atomowym rate-limitingiem opartym na skryptach Lua w Redis (z bezpiecznym, ograniczonym pamięciowo fallbackiem in-memory i hashowaniem IP przez HMAC).
- **GeoJSON zamiast SVG pod interaktywną mapę (`frontend/src/features/game/map/Map.jsx`):** W poprzednim projekcie oparłem się na mapach SVG, ale tutaj — przy większej liczbie regionów, zoomie i warstwach taktycznych — zdecydowałem się na format GeoJSON renderowany na Canvasie (`react-konva` + `d3-geo`), z obsługą gestów pinch-to-zoom bezpośrednio na warstwie Konva bez zbędnych re-renderów Reacta.
- **Podział środowiska produkcyjnego na 2 niezależne stosy (`backend/deploy/`):** Od początku projektu zakładałem rozdzielenie kontenerów na izolowane sekcje: **główny backend gry** (`docker-compose.yml`) oraz **monitoring backendu i infrastruktury** (`docker-compose.monitoring.yml`), tak aby obserwacja nie kolidowała z działaniem samej gry (frontend serwowany jest osobno przez Cloudflare Pages). Całość działa w odizolowanych sieciach Dockera (`internal` / `edge`), z systemem plików tylko do odczytu, odebranymi uprawnieniami linuksowymi (`cap_drop: ALL`), rejestrem metryk (`app/core/metrics.py`) i automatycznymi backupami.

---

*All Rights Reserved — Geopactum Showcase Repository.*
