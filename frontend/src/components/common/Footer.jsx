import React from "react";
import { Link } from "react-router-dom";
import { Terminal, Shield, Activity, Lock, FileText } from "lucide-react";
import { CONTACT_EMAIL } from "@/utils/legal";

const Footer = () => {
  const isSecureContext =
    typeof window !== "undefined" && window.location.protocol === "https:";
  const wsProtocolLabel = isSecureContext ? "WSS://" : "WS://";
  const transportLabel = isSecureContext ? "TLS" : "PLAIN";

  return (
    <footer className="w-full bg-[#f6f5f0] dark:bg-[#06080a] border-t border-slate-300 dark:border-slate-800 text-slate-600 dark:text-slate-500 font-mono py-6 md:py-8 mt-auto z-10 relative transition-colors duration-200">
      <div className="max-w-[1600px] mx-auto px-4 md:px-8 lg:px-12">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 mb-8 border-b border-slate-300/80 dark:border-slate-800/50 pb-8">
          {/* Kolumna 1: Informacje systemowe */}
          <div className="flex flex-col gap-3 text-xs">
            <div className="flex items-center gap-2 text-amber-700 dark:text-amber-500 mb-2">
              <Terminal size={16} />
              <span className="font-bold tracking-widest uppercase">
                O Systemie
              </span>
            </div>
            <p className="leading-relaxed text-slate-600 dark:text-slate-400">
              Geopactum to przeglądarkowa gra strategiczna oparta na
              architekturze komunikacji obustronnej (WebSocket). Zapewnia płynną
              rozgrywkę wieloosobową w czasie rzeczywistym.
            </p>
            <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-500/80 mt-2 font-bold tracking-wider">
              <Activity size={14} className="animate-pulse" />
              <span>[SERWERY GŁÓWNE: ONLINE]</span>
            </div>
          </div>

          {/* Kolumna 2: Kwestie techniczne / Prywatność */}
          <div className="flex flex-col gap-3 text-xs">
            <div className="flex items-center gap-2 text-amber-700 dark:text-amber-500 mb-2">
              <Lock size={16} />
              <span className="font-bold tracking-widest uppercase">
                Prywatność i Sesje
              </span>
            </div>
            <p className="leading-relaxed text-slate-600 dark:text-slate-400">
              System nie wymaga rejestracji, zakładania kont ani podawania
              danych osobowych. Wykorzystujemy pamięć przeglądarki (Local
              Storage, Session Storage, IndexedDB) wyłącznie technicznie: do
              utrzymania i wznawiania sesji gry (token JWT) oraz zapisu
              preferencji interfejsu.
            </p>
            <div className="flex flex-col items-start gap-2 mt-1">
              <span className="text-slate-500 dark:text-slate-500 font-bold tracking-wider">
                {">"} COOKIES REKLAMOWE: BRAK
              </span>
              <Link
                to="/privacy"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-amber-700 dark:text-amber-500 hover:text-amber-600 dark:hover:text-amber-400 transition-colors underline decoration-slate-400 dark:decoration-slate-700 underline-offset-4 font-bold tracking-wider"
              >
                <FileText size={12} />
                <span>[POLITYKA PRYWATNOŚCI]</span>
              </Link>
            </div>
          </div>

          {/* Kolumna 3: Kontakt */}
          <div className="flex flex-col gap-3 text-xs md:items-end">
            <div className="flex items-center gap-2 text-amber-700 dark:text-amber-500 mb-2">
              <Shield size={16} />
              <span className="font-bold tracking-widest uppercase">
                Dowództwo
              </span>
            </div>
            <p className="md:text-right text-slate-600 dark:text-slate-400 leading-relaxed">
              Znalazłeś lukę w oprogramowaniu?
              <br />
              Chcesz zaraportować usterkę na serwerze lub zapytać o prywatność?
              <br />
              Skontaktuj się z administratorem systemu.
            </p>
            <a
              href={`mailto:${CONTACT_EMAIL}`}
              className="text-amber-700 dark:text-amber-500 hover:text-amber-600 dark:hover:text-amber-400 transition-colors underline decoration-slate-400 dark:decoration-slate-700 underline-offset-4 mt-2"
            >
              [{CONTACT_EMAIL}]
            </a>
          </div>
        </div>

        {/* Dolny pasek */}
        <div className="flex flex-col md:flex-row justify-between items-center gap-4 text-[10px] tracking-widest text-slate-500 dark:text-slate-600">
          <div className="flex flex-wrap items-center justify-center sm:justify-start gap-x-2 gap-y-1">
            <span>&copy; {new Date().getFullYear()} GEOPACTUM DEV.</span>
            <span className="hidden sm:inline">|</span>
            <span
              className="text-slate-400 dark:text-slate-500"
              title="Creative Commons Zero (CC0) - Public Domain"
            >
              MUZYKA:{" "}
              <a
                href="https://opengameart.org/content/corrupted-minds"
                target="_blank"
                rel="noopener noreferrer"
                title="Otwórz źródło utworu na OpenGameArt.org"
                className="text-amber-700/80 dark:text-amber-500/80 hover:text-amber-600 dark:hover:text-amber-400 font-bold underline decoration-slate-400 dark:decoration-slate-700 underline-offset-2 transition-colors"
              >
                Vitalezzz - Corrupted Minds
              </a>{" "}
              [CC0]
            </span>
            <span className="hidden sm:inline">|</span>
            <span
              className="text-slate-400 dark:text-slate-500"
              title="Creative Commons Zero (CC0) - Public Domain"
            >
              SFX:{" "}
              <a
                href="https://www.kenney.nl"
                target="_blank"
                rel="noopener noreferrer"
                title="Odwiedź stronę Kenney.nl"
                className="text-amber-700/80 dark:text-amber-500/80 hover:text-amber-600 dark:hover:text-amber-400 font-bold underline decoration-slate-400 dark:decoration-slate-700 underline-offset-2 transition-colors"
              >
                Kenney Vleugels (Kenney.nl)
              </a>{" "}
              [CC0]
            </span>
          </div>

          <div className="flex flex-wrap justify-center gap-6">
            <span className="hover:text-amber-700 dark:hover:text-amber-500/50 transition-colors cursor-default">
              V_1.0.0_BETA
            </span>
            <span className="hover:text-amber-700 dark:hover:text-amber-500/50 transition-colors cursor-default">
              PROTOKÓŁ: {wsProtocolLabel}
            </span>
            <span className="hover:text-amber-700 dark:hover:text-amber-500/50 transition-colors cursor-default">
              SZYFROWANIE: {transportLabel}
            </span>
          </div>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
