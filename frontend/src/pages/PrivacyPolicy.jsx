import React from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Terminal,
  Shield,
  Database,
  Globe,
  Clock,
  Scale,
  Lock,
  FileEdit,
} from "lucide-react";
import Footer from "@/components/common/Footer";
import { useTheme } from "@/hooks/useTheme";
import {
  ADMIN_ENTITY,
  CONTACT_EMAIL,
  PRIVACY_LAST_UPDATED,
  PRIVACY_VERSION,
} from "@/utils/legal";

const Section = ({ icon: Icon, number, title, children }) => (
  <section className="border border-slate-300 dark:border-slate-800 bg-white/85 dark:bg-[#0a0d14] p-5 md:p-7 shadow-sm dark:shadow-none">
    <h2 className="text-amber-700 dark:text-amber-500 text-sm md:text-base font-bold tracking-widest uppercase mb-4 flex items-center gap-2.5 border-b border-slate-200 dark:border-slate-800/80 pb-3">
      <Icon size={16} className="shrink-0" />
      <span>
        {number}. {title}
      </span>
    </h2>
    <div className="space-y-3 text-xs md:text-sm text-slate-700 dark:text-slate-300 leading-relaxed font-sans">
      {children}
    </div>
  </section>
);

const PrivacyPolicy = () => {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="min-h-screen bg-[#f6f5f0] dark:bg-[#06080a] text-slate-700 dark:text-slate-400 font-mono flex flex-col relative overflow-hidden selection:bg-amber-500 selection:text-black transition-colors duration-200">
      {/* Background Grid - Tactical */}
      <div
        className="absolute inset-0 pointer-events-none opacity-[0.22] dark:opacity-[0.15]"
        style={{
          backgroundImage: `
            linear-gradient(to right, var(--grid-line, #cbd5e1) 1px, transparent 1px),
            linear-gradient(to bottom, var(--grid-line, #cbd5e1) 1px, transparent 1px)
          `,
          backgroundSize: "40px 40px",
        }}
      />

      {/* Vignette */}
      <div className="absolute inset-0 pointer-events-none bg-[radial-gradient(circle_at_center,transparent_0%,var(--vignette-color,#06080a)_100%)] z-0" />

      <main className="flex-1 flex flex-col z-10 w-full max-w-[1100px] mx-auto p-4 md:p-8 lg:p-12 relative">
        {/* Top Bar */}
        <header className="flex flex-wrap justify-between items-center border-b border-slate-300 dark:border-slate-800 pb-4 mb-8 gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate("/")}
              className="inline-flex items-center gap-2 px-3 py-1.5 text-xs font-bold uppercase tracking-wider border border-slate-300 dark:border-slate-800 bg-white/80 dark:bg-[#0a0d14] text-slate-700 dark:text-slate-300 hover:border-amber-500 hover:text-amber-600 dark:hover:text-amber-400 transition-colors"
            >
              <ArrowLeft size={14} />
              <span>Powrót</span>
            </button>
            <div className="flex items-center gap-2 text-amber-700 dark:text-amber-500">
              <Terminal size={18} />
              <span className="text-xs md:text-sm font-bold tracking-widest uppercase">
                GEOPACTUM // POLITYKA PRYWATNOŚCI
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5 bg-white/80 dark:bg-[#0a0d14] border border-slate-300 dark:border-slate-800 px-3 py-1.5 rounded shadow-sm">
            <span
              className={`text-[10px] uppercase font-bold tracking-wider ${theme === "light"
                ? "text-amber-700"
                : "text-slate-400 dark:text-slate-600"
                }`}
            >
              JASNY
            </span>
            <button
              onClick={toggleTheme}
              title={
                theme === "dark"
                  ? "Przełącz na tryb jasny"
                  : "Przełącz na tryb ciemny"
              }
              className="relative inline-flex h-5 w-10 items-center rounded-full transition-all duration-300 focus:outline-none border border-slate-400 dark:border-slate-700"
              style={{
                backgroundColor:
                  theme === "dark" ? "rgba(30, 41, 59, 0.6)" : "#f59e0b",
              }}
            >
              <span
                className="inline-block h-3.5 w-3.5 transform rounded-full transition-transform duration-300 shadow-md"
                style={{
                  transform:
                    theme === "dark" ? "translateX(21px)" : "translateX(3px)",
                  backgroundColor: theme === "dark" ? "#94a3b8" : "#06080a",
                }}
              />
            </button>
            <span
              className={`text-[10px] uppercase font-bold tracking-wider ${theme === "dark" ? "text-amber-500" : "text-slate-400"
                }`}
            >
              CIEMNY
            </span>
          </div>
        </header>

        {/* Title Block */}
        <div className="border-l-2 border-amber-600 dark:border-amber-500 pl-5 mb-8">
          <h1 className="text-2xl md:text-4xl font-black text-slate-900 dark:text-slate-100 uppercase tracking-tight mb-2">
            Polityka Prywatności
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-500 tracking-widest uppercase">
            Ostatnia aktualizacja: {PRIVACY_LAST_UPDATED} {"//"} Wersja:{" "}
            {PRIVACY_VERSION} {"//"} RODO (UE 2016/679)
          </p>
        </div>

        <div className="space-y-6">
          <Section icon={Shield} number="1" title="Administrator danych">
            <p>
              Administratorem danych osobowych przetwarzanych w związku z
              korzystaniem z przeglądarkowej gry strategicznej{" "}
              <strong>Geopactum</strong> jest <strong>{ADMIN_ENTITY}</strong>,
              dane kontaktowe: <strong>{CONTACT_EMAIL}</strong>.
            </p>
            <p>
              W sprawach dotyczących ochrony danych osobowych oraz realizacji
              praw wynikających z RODO możesz skontaktować się pod adresem
              e-mail:{" "}
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="text-amber-700 dark:text-amber-500 underline underline-offset-4 font-mono"
              >
                {CONTACT_EMAIL}
              </a>
              .
            </p>
          </Section>

          <Section
            icon={Database}
            number="2"
            title="Jakie dane zbieramy i w jakim celu"
          >
            <p>
              Geopactum działa bez rejestracji i bez zakładania konta — wejście
              na stronę i rozpoczęcie gry nie wymaga podawania imienia,
              nazwiska, hasła, adresu e-mail ani nawet własnej nazwy użytkownika (w meczu
              gracz jest oznaczany automatycznie nazwą użytkownika i kolorem). Gra nie
              zawiera czatu głosowego ani tekstowego, reklam, płatności ani
              mikrotransakcji.
            </p>
            <p>
              Przetwarzane są wyłącznie poniższe dane niezbędne do działania
              gry, utrzymania połączenia oraz bezpieczeństwa serwera:
            </p>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <strong>Adres IP i podstawowe dane połączenia sieciowego</strong>{" "}
                — przetwarzane przejściowo wyłącznie w celu nawiązania połączenia
                z grą, ochrony przed przeciążeniem i atakami (limitowanie
                zapytań) oraz określenia ogólnego kraju odwiedzin. Nie zapisujemy
                surowych adresów IP w bazie danych ani przy zwykłej rozgrywce;
                wyjątkiem są automatyczne logi ochrony przed nadużyciami (np.
                w razie zablokowania podejrzanego ruchu lub ataku).{" "}
                <em>
                  Podstawa prawna: art. 6 ust. 1 lit. f RODO (prawnie
                  uzasadniony interes administratora).
                </em>
              </li>
              <li>
                <strong>Tymczasowe dane sesji gry i przebieg meczu</strong>{" "}
                (losowy identyfikator sesji gracza, identyfikator pokoju,
                podpisany token sesji <strong>JWT</strong> potwierdzający
                uprawnienia do danej sesji, wybrane ustawienia mapy, kolor
                gracza oraz akcje na mapie w trakcie rund) — w celu prowadzenia
                rozgrywki wieloosobowej w czasie rzeczywistym, bezpiecznego
                powrotu do trwającego meczu po odświeżeniu strony oraz
                wyświetlenia podsumowania po jego zakończeniu.{" "}
                <em>
                  Podstawa prawna: art. 6 ust. 1 lit. b RODO (wykonanie usługi
                  gry).
                </em>
              </li>
              <li>
                <strong>Statystyki techniczne aktywności serwera</strong> — w
                celu utrzymania stabilności i dostępności gry rejestrujemy
                wyłącznie zagregowaną liczbę aktywnych połączeń i rozgrywek, bez
                adresów IP i bez danych osobowych graczy.
              </li>
              <li>
                <strong>Korespondencja e-mail</strong> — wyłącznie jeśli sam
                napiszesz wiadomość na adres kontaktowy (Twój adres e-mail i
                treść zgłoszenia) w celu udzielenia odpowiedzi.{" "}
                <em>
                  Podstawa prawna: art. 6 ust. 1 lit. f RODO (obsługa
                  zgłoszeń).
                </em>
              </li>
            </ul>
            <p className="pt-1">
              <strong>Pamięć przeglądarki i brak plików cookies:</strong> Gra{" "}
              <strong>nie zapisuje żadnych plików cookies</strong> (ani
              reklamowych, ani śledzących). Wykorzystuje wyłącznie pamięć
              lokalną Twojej przeglądarki w celach technicznych i użytkowych:
            </p>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <strong>Local Storage:</strong> podpisany token sesji{" "}
                <strong>JWT</strong>, identyfikator sesji i pokoju aktywnego
                meczu (do wznowienia połączenia i pobrania podsumowania) oraz
                Twoje ustawienia interfejsu (motyw jasny/ciemny, głośność muzyki
                i dźwięków).
              </li>
              <li>
                <strong>Session Storage:</strong> tymczasowe dane oczekiwania w
                poczekalni (w tym token sesji <strong>JWT</strong> dla
                poczekalni) oraz zapamiętanie zamkniętych powiadomień gry w
                ramach bieżącej karty przeglądarki (np. komunikatu po eliminacji
                przy przejściu w tryb obserwatora).
              </li>
              <li>
                <strong>IndexedDB:</strong> lokalny zapis rund bieżącej lub
                ostatniej rozgrywki w przeglądarce na potrzeby wykresów w
                podsumowaniu meczu.
              </li>
            </ul>
            <p>
              Ponieważ powyższe mechanizmy służą wyłącznie działaniu gry i
              zapamiętaniu wybranych przez Ciebie ustawień, nie wymagają zgody
              marketingowej. Nie stosujemy profilowania ani zautomatyzowanego
              podejmowania decyzji (art. 22 RODO).
            </p>
          </Section>

          <Section
            icon={Globe}
            number="3"
            title="Odbiorcy danych i przekazywanie poza EOG"
          >
            <p>
              Dane nie są sprzedawane ani przekazywane podmiotom trzecim w
              celach reklamowych. Dostęp do danych mogą mieć wyłącznie:
            </p>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <strong>OVHcloud (OVH Groupe SAS / OVH Sp. z o.o.)</strong> —
                dostawca infrastruktury serwerowej (VPS zlokalizowany na terenie
                Europejskiego Obszaru Gospodarczego), na której działa serwer gry
                (<code>api.geopactum.pl</code>) oraz bazy danych sesji.
              </li>
              <li>
                <strong>Cloudflare, Inc. (Cloudflare Pages)</strong> — dostawca
                hostingu i globalnej sieci dystrybucji treści (CDN) serwującej
                statyczną warstwę aplikacji (<code>geopactum.pl</code>).
              </li>
            </ul>
            <p>
              <strong>Podstawa prawna ewentualnego transferu danych poza EOG:</strong>{" "}
              Dane rozgrywki i sesji są przetwarzane na serwerze VPS OVHcloud w
              granicach EOG. W zakresie ruchu statycznego przez sieć CDN{" "}
              <strong>Cloudflare, Inc.</strong> (podmiot z siedzibą w USA),
              przekazywanie podstawowych danych połączenia poza EOG opiera się na
              programie <strong>EU-US Data Privacy Framework (DPF)</strong>, w
              którym Cloudflare posiada certyfikację, oraz pomocniczo na{" "}
              <strong>Standardowych Klauzulach Umownych (SCC)</strong>.
            </p>
          </Section>

          <Section
            icon={Clock}
            number="4"
            title="Okres przechowywania i usuwania danych"
          >
            <p>
              Dane są usuwane automatycznie po bardzo krótkim czasie, zgodnie z
              konfiguracją systemu:
            </p>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <strong>Ochrona przed nadmiernym ruchem:</strong> licznik
                zapytań oparty wyłącznie na nieodwracalnym skrócie adresu IP
                wygasa po <strong>60 sekundach</strong> (surowy adres IP nie jest
                tu zapisywany).
              </li>
              <li>
                <strong>Aktywna rozgrywka na serwerze:</strong> wygasa
                automatycznie po około <strong>1 godzinie</strong> (w razie
                pauzy może zostać tymczasowo przedłużona o 30 minut) i jest
                trwale czyszczona po wygaśnięciu.
              </li>
              <li>
                <strong>Poczekalnia i token sesji JWT:</strong> maksymalnie do{" "}
                <strong>24 godzin</strong> od utworzenia.
              </li>
              <li>
                <strong>Anonimowy przebieg zakończonych meczów (do podsumowania):</strong>{" "}
                usuwany automatycznie z bazy po wygaśnięciu sesji gry (maksymalnie
                po <strong>24 godzinach / 1 dniu</strong>).
              </li>
              <li>
                <strong>Logi bezpieczeństwa i ochrony przed nadużyciami:</strong>{" "}
                zapisywane wyłącznie przy blokadach ruchu lub próbach ataku
                (normalna gra oraz błędy aplikacji nie zapisują adresu IP w
                historii logów), usuwane automatycznie po{" "}
                <strong>3 dniach (72 godzinach)</strong>.
              </li>
              <li>
                <strong>Anonimowe statystyki techniczne obciążenia połączeń:</strong>{" "}
                anonimowe liczniki liczby aktywnych połączeń i rozgrywek w
                monitoringu serwera są usuwane automatycznie po <strong>6 dniach</strong>.
              </li>
              <li>
                <strong>Dane w pamięci Twojej przeglądarki:</strong> Session
                Storage znika po zamknięciu karty lub starcie gry; IndexedDB
                czyści się automatycznie przy wejściu do nowej poczekalni; Local
                Storage pozostaje do czasu wyjścia z gry lub ręcznego
                wyczyszczenia danych witryny w przeglądarce.
              </li>
              <li>
                <strong>Korespondencja e-mail:</strong> przez czas potrzebny do
                udzielenia odpowiedzi i zamknięcia sprawy.
              </li>
            </ul>
          </Section>

          <Section icon={Scale} number="5" title="Prawa gracza">
            <p>
              Na zasadach określonych w RODO przysługują Ci następujące prawa:
            </p>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <strong>Prawo dostępu do danych</strong> (art. 15 RODO),
              </li>
              <li>
                <strong>Prawo do sprostowania danych</strong> (art. 16 RODO),
              </li>
              <li>
                <strong>
                  Prawo do usunięcia danych („prawo do bycia zapomnianym”)
                </strong>{" "}
                (art. 17 RODO),
              </li>
              <li>
                <strong>Prawo do ograniczenia przetwarzania</strong> (art. 18
                RODO),
              </li>
              <li>
                <strong>Prawo do przenoszenia danych</strong> w zakresie danych
                przetwarzanych w sposób zautomatyzowany na podstawie umowy (art.
                20 RODO),
              </li>
              <li>
                <strong>Prawo do wniesienia sprzeciwu</strong> wobec
                przetwarzania opartego na prawnie uzasadnionym interesie
                administratora (art. 21 RODO).
              </li>
            </ul>
            <p>
              Przysługuje Ci także prawo wniesienia skargi do organu
              nadzorczego —{" "}
              <strong>
                Prezesa Urzędu Ochrony Danych Osobowych (UODO)
              </strong>
              , ul. Stawki 2, 00-193 Warszawa.
            </p>
            <p className="text-slate-500 dark:text-slate-400">
              Uwaga praktyczna (art. 11 RODO): ponieważ gra nie posiada kont ani
              nie gromadzi imion, nazwisk czy adresów e-mail graczy, w razie
              zgłoszenia administrator może nie być w stanie powiązać losowej
              sesji gry lub historycznego wpisu z konkretną osobą bez podania
              dodatkowych informacji pozwalających na identyfikację.
            </p>
          </Section>

          <Section icon={Lock} number="6" title="Bezpieczeństwo danych">
            <p>
              Stosujemy szyfrowanie transmisji (HTTPS/WSS), zasadę minimalizacji
              zbieranych informacji, pseudonimizację identyfikatorów sesyjnych
              oraz automatyczne usuwanie danych i logów po upływie wskazanych
              wyżej krótkich okresów retencji.
            </p>
          </Section>

          <Section
            icon={FileEdit}
            number="7"
            title="Zmiany polityki prywatności"
          >
            <p>
              Niniejsza Polityka Prywatności może być aktualizowana w przypadku
              zmian przepisów prawa lub sposobu działania aplikacji. Aktualna
              wersja jest zawsze dostępna pod adresem{" "}
              <code className="font-mono">/privacy</code> (oraz{" "}
              <code className="font-mono">/polityka-prywatnosci</code>).
            </p>
            <p>
              <strong>Aktualna wersja dokumentu:</strong> {PRIVACY_VERSION}{" "}
              <span className="mx-1.5 text-slate-400">|</span>{" "}
              <strong>Data ostatniej aktualizacji:</strong>{" "}
              {PRIVACY_LAST_UPDATED}.
            </p>
          </Section>
        </div>
      </main>

      <Footer />
    </div>
  );
};

export default PrivacyPolicy;
