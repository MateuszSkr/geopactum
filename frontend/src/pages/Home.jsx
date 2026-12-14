import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Terminal, ChevronRight, Crosshair, Activity, Cpu, ShieldAlert, RotateCcw, BookOpen } from "lucide-react";
import Footer from "@/components/common/Footer";
import AudioVolumeControl from "@/components/common/AudioVolumeControl";
import { checkGameSession } from "../services/api";
import { useTheme } from "../hooks/useTheme";

const LiveClock = () => {
  const [time, setTime] = useState(() => new Date().toISOString());

  useEffect(() => {
    const interval = setInterval(() => {
      setTime(new Date().toISOString());
    }, 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="hidden lg:block text-xs text-slate-500 text-right tracking-widest pl-2 border-l border-slate-300 dark:border-slate-800">
      [SECURE_CONNECTION]<br />
      {time.split("T")[1]?.slice(0, 8)}
    </div>
  );
};

const Home = () => {
  const navigate = useNavigate();
  const [activeSession, setActiveSession] = useState(null);
  const { theme, toggleTheme } = useTheme();

  useEffect(() => {
    const verifySession = async () => {
      const roomId = localStorage.getItem("roomId") || localStorage.getItem("room_id");
      const playerId = localStorage.getItem("playerId") || localStorage.getItem("player_id");

      if (roomId && playerId) {
        try {
          const res = await checkGameSession(roomId, playerId);
          if (
            res &&
            res.valid &&
            res.phase !== "finished" &&
            res.phase !== "game_over" &&
            res.phase !== "waiting"
          ) {
            setActiveSession({ roomId, playerId, ...res });
          } else {
            setActiveSession(null);
            // Jeśli gra się zakończyła, pokój jest w lobby lub sesja jest nieprawidłowa, czyścimy zapisany pokój
            if (
              !res ||
              !res.valid ||
              res.phase === "waiting" ||
              res.reason === "in_lobby" ||
              res.reason === "game_finished" ||
              res.phase === "finished" ||
              res.phase === "game_over"
            ) {
              localStorage.removeItem("roomId");
              localStorage.removeItem("room_id");
              localStorage.removeItem("playerId");
              localStorage.removeItem("player_id");
              localStorage.removeItem("sessionToken");
            }
          }
        } catch (err) {
          console.warn("Session check error:", err);
          setActiveSession(null);
        }
      }
    };

    verifySession();
  }, []);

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
          backgroundSize: '40px 40px'
        }}
      />

      {/* Vignette */}
      <div className="absolute inset-0 pointer-events-none bg-[radial-gradient(circle_at_center,transparent_0%,var(--vignette-color,#06080a)_100%)] z-0" />

      {/* Main Container */}
      <main className="flex-1 flex flex-col z-10 w-full max-w-[1600px] mx-auto p-4 md:p-8 lg:p-12 relative">

        {/* Header / Top Bar */}
        <header className="flex flex-wrap justify-between items-center border-b border-slate-300 dark:border-slate-800 pb-4 mb-8 md:mb-16 gap-4">
          <div className="flex items-center gap-3 text-amber-700 dark:text-amber-500">
            <Terminal size={24} />
            <span className="text-sm font-bold tracking-widest uppercase">Global_Command_OS // v1.0.4</span>
          </div>

          <div className="flex items-center gap-3 md:gap-4 flex-wrap justify-end">
            {/* Suwak regulacji głośności BGM */}
            <AudioVolumeControl />

            {/* Switch Motywu (Theme Switcher) */}
            <div className="flex items-center gap-2.5 bg-white/80 dark:bg-[#0a0d14] border border-slate-300 dark:border-slate-800 px-3 py-1.5 rounded shadow-sm">
              <span className="text-[10px] text-slate-500 tracking-wider hidden sm:inline">[TRYB]:</span>
              <span className={`text-[10px] uppercase font-bold tracking-wider transition-colors duration-200 ${theme === "light" ? "text-amber-700 dark:text-amber-500" : "text-slate-400 dark:text-slate-600"}`}>
                JASNY
              </span>
              <button
                id="theme-switch-home"
                onClick={toggleTheme}
                title={theme === "dark" ? "Przełącz na tryb jasny" : "Przełącz na tryb ciemny"}
                className="relative inline-flex h-5 w-10 items-center rounded-full transition-all duration-300 focus:outline-none border border-slate-400 dark:border-slate-700 bg-slate-200 dark:bg-slate-800/50"
                style={{
                  backgroundColor: theme === "dark" ? "rgba(30, 41, 59, 0.6)" : "#f59e0b",
                }}
              >
                <span
                  className="inline-block h-3.5 w-3.5 transform rounded-full transition-transform duration-300 shadow-md"
                  style={{
                    transform: theme === "dark" ? "translateX(21px)" : "translateX(3px)",
                    backgroundColor: theme === "dark" ? "#94a3b8" : "#06080a",
                  }}
                />
              </button>
              <span className={`text-[10px] uppercase font-bold tracking-wider transition-colors duration-200 ${theme === "dark" ? "text-amber-500" : "text-slate-400"}`}>
                CIEMNY
              </span>
            </div>

            <LiveClock />
          </div>
        </header>

        {/* Hero Section Split */}
        <div className="flex flex-col lg:flex-row gap-8 lg:gap-16 items-stretch w-full mb-16">

          {/* Left Column: Briefing */}
          <div className="flex-1 flex flex-col justify-center">
            <div className="border-l-2 border-amber-600 dark:border-amber-500 pl-6 md:pl-10">
              <h1 className="text-5xl md:text-7xl lg:text-8xl font-black text-slate-900 dark:text-slate-100 uppercase tracking-tighter leading-[0.9] mb-8">
                Geo<br />
                <span className="text-amber-600 dark:text-amber-500">pactum</span>
              </h1>

              <div className="space-y-4 text-sm md:text-base text-slate-600 dark:text-slate-400 mb-12 max-w-xl">
                <p className="flex gap-4">
                  <span className="text-amber-600 dark:text-amber-500 font-bold">{'>'}</span>
                  <span>Zainicjowano protokół bitewny. Oczekiwanie na autoryzację dowódcy.</span>
                </p>
                <p className="flex gap-4">
                  <span className="text-amber-600 dark:text-amber-500 font-bold">{'>'}</span>
                  <span>Twoim celem jest totalna dominacja geopolityczna. Kontroluj gospodarkę, rekrutuj siły zbrojne i infiltruj rządy przeciwników za pomocą agencji wywiadowczych.</span>
                </p>
                {activeSession ? (
                  <p className="flex gap-4 text-emerald-700 dark:text-emerald-400 font-bold">
                    <span className="text-emerald-600 dark:text-emerald-500 font-bold">{'>'}</span>
                    <span className="tracking-wide">Wykryto trwającą rozgrywkę (Pokój: {activeSession.roomId?.slice(0, 8)}..., {activeSession.phase === "region_selection" ? "Faza: Wybór prowincji" : `Runda: ${activeSession.round || 1}`}). Gotowość do wznowienia.</span>
                  </p>
                ) : (
                  <p className="flex gap-4">
                    <span className="text-amber-600 dark:text-amber-500 font-bold">{'>'}</span>
                    <span className="animate-pulse">Wpisz komendę, aby dołączyć do serwera...</span>
                  </p>
                )}
              </div>

              <div className="flex flex-wrap gap-4 items-center">
                {activeSession && (
                  <button
                    id="return-to-game-btn"
                    onClick={() => navigate('/game')}
                    className="relative group bg-emerald-600 dark:bg-emerald-500 text-white dark:text-black px-8 py-4 font-bold uppercase tracking-widest flex items-center gap-4 hover:bg-emerald-500 dark:hover:bg-emerald-400 transition-colors w-fit shadow-[0_0_20px_rgba(16,185,129,0.35)] animate-pulse"
                  >
                    <RotateCcw size={18} className="relative z-10" />
                    <span className="relative z-10">Powrót do gry</span>
                    <ChevronRight className="relative z-10 group-hover:translate-x-2 transition-transform" />

                    {/* Cyberpunk button decors */}
                    <div className="absolute top-0 right-0 w-4 h-4 border-t-2 border-r-2 border-slate-900 dark:border-black" />
                    <div className="absolute bottom-0 left-0 w-4 h-4 border-b-2 border-l-2 border-slate-900 dark:border-black" />
                    <div className="absolute -bottom-1 -right-1 w-2 h-2 bg-emerald-800 dark:bg-emerald-600" />
                  </button>
                )}

                <button
                  onClick={() => navigate('/lobby')}
                  className="relative group bg-amber-500 text-black px-8 py-4 font-bold uppercase tracking-widest flex items-center gap-4 hover:bg-amber-400 transition-colors w-fit shadow-md shadow-amber-500/20"
                >
                  <span className="relative z-10">Wejdź do Lobby</span>
                  <ChevronRight className="relative z-10 group-hover:translate-x-2 transition-transform" />

                  {/* Cyberpunk button decors */}
                  <div className="absolute top-0 right-0 w-4 h-4 border-t-2 border-r-2 border-black" />
                  <div className="absolute bottom-0 left-0 w-4 h-4 border-b-2 border-l-2 border-black" />
                  <div className="absolute -bottom-1 -right-1 w-2 h-2 bg-amber-600" />
                </button>

                <button
                  id="how-to-play-btn"
                  onClick={() => navigate('/how-to-play')}
                  className="relative group bg-white/90 dark:bg-[#0a0d14] border-2 border-amber-600/80 dark:border-amber-500/80 text-amber-700 dark:text-amber-400 hover:bg-amber-500 hover:text-black dark:hover:bg-amber-500 dark:hover:text-black px-8 py-4 font-bold uppercase tracking-widest flex items-center gap-3 transition-all w-fit shadow-md shadow-amber-500/10"
                >
                  <BookOpen size={18} className="relative z-10" />
                  <span className="relative z-10">Jak Grać</span>
                  <ChevronRight className="relative z-10 group-hover:translate-x-2 transition-transform" />

                  {/* Cyberpunk button decors */}
                  <div className="absolute top-0 right-0 w-4 h-4 border-t-2 border-r-2 border-amber-600 dark:border-amber-500" />
                  <div className="absolute bottom-0 left-0 w-4 h-4 border-b-2 border-l-2 border-amber-600 dark:border-amber-500" />
                  <div className="absolute -bottom-1 -right-1 w-2 h-2 bg-amber-600" />
                </button>
              </div>
            </div>
          </div>

          {/* Right Column: Radar/Map Data Visual */}
          <div className="hidden md:flex flex-1 relative min-h-[400px] border border-slate-300 dark:border-slate-800 bg-white/80 dark:bg-[#0a0d14] items-center justify-center overflow-hidden group shadow-sm dark:shadow-none">
            {/* Corner Accents */}
            <div className="absolute top-0 left-0 w-8 h-8 border-t border-l border-amber-600/60 dark:border-amber-500/50" />
            <div className="absolute top-0 right-0 w-8 h-8 border-t border-r border-amber-600/60 dark:border-amber-500/50" />
            <div className="absolute bottom-0 left-0 w-8 h-8 border-b border-l border-amber-600/60 dark:border-amber-500/50" />
            <div className="absolute bottom-0 right-0 w-8 h-8 border-b border-r border-amber-600/60 dark:border-amber-500/50" />

            {/* Dynamic Targeting Rings */}
            <div className="absolute w-[80%] h-[80%] border border-slate-300 dark:border-slate-700/50 rounded-full animate-[spin_60s_linear_infinite]" />
            <div className="absolute w-[60%] h-[60%] border border-slate-300 dark:border-slate-700/50 rounded-full border-dashed animate-[spin_40s_linear_infinite_reverse]" />
            <div className="absolute w-[40%] h-[40%] border-2 border-amber-700/20 dark:border-amber-900/30 rounded-full" />

            {/* Crosshairs */}
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="w-full h-[1px] bg-amber-600/20 dark:bg-amber-500/10" />
              <div className="absolute h-full w-[1px] bg-amber-600/20 dark:bg-amber-500/10" />
              <Crosshair size={40} className="absolute text-amber-600/40 dark:text-amber-500/30" strokeWidth={1} />
            </div>

            {/* Radar Scanner Line */}
            <div className="absolute top-1/2 left-1/2 w-[40%] h-[2px] bg-amber-600/70 dark:bg-amber-500/50 origin-left animate-[spin_4s_linear_infinite] shadow-[0_0_15px_rgba(217,119,6,0.5)] dark:shadow-[0_0_15px_rgba(245,158,11,0.5)]" />

            {/* Readouts */}
            <div className="absolute top-4 left-4 flex flex-col gap-1 text-[10px] text-amber-700 dark:text-amber-500/60 font-bold tracking-widest">
              <span>TRG: GLOBAL_MAP</span>
              <span>STS: ONLINE</span>
              <span>ACT: MONITORING</span>
            </div>

            <div className="absolute bottom-4 right-4 flex flex-col gap-1 text-[10px] text-slate-500 tracking-widest text-right">
              <span>ENGINES: NOMINAL</span>
              <span>THREAT LEVEL: ALPHA</span>
            </div>
          </div>
        </div>

        {/* Info Grid (Zasady Gry & Poradnik) */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 md:gap-4 mt-auto">
          {/* Box 1 */}
          <div 
            onClick={() => navigate('/how-to-play')}
            className="border border-slate-300 dark:border-slate-800 bg-white/80 dark:bg-[#0a0d14] p-6 hover:bg-white dark:hover:bg-[#0c101a] transition-all relative overflow-hidden group shadow-sm dark:shadow-none cursor-pointer hover:border-amber-500/50"
          >
            <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
              <Activity size={64} className="text-slate-900 dark:text-white" />
            </div>
            <h3 className="text-amber-700 dark:text-amber-500 text-sm font-bold tracking-widest uppercase mb-4 flex items-center gap-2">
              <span className="w-2 h-2 bg-amber-600 dark:bg-amber-500 rounded-full"></span>
              Gospodarka i Rozwój
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed font-sans mb-3">
              Buduj infrastrukturę państwową. Ustalaj podatki na odpowiednim poziomie, aby finansować ekspansję, nie wywołując przy tym buntu obywateli. Kupuj ulepszenia technologiczne w drzewku rozwoju.
            </p>
            <div className="text-[11px] text-amber-600 dark:text-amber-500 font-bold uppercase tracking-wider flex items-center gap-1 group-hover:translate-x-1 transition-transform">
              <span>Zobacz poradnik jak grać</span>
              <ChevronRight size={14} />
            </div>
          </div>

          {/* Box 2 */}
          <div 
            onClick={() => navigate('/how-to-play')}
            className="border border-slate-300 dark:border-slate-800 bg-white/80 dark:bg-[#0a0d14] p-6 hover:bg-white dark:hover:bg-[#0c101a] transition-all relative overflow-hidden group shadow-sm dark:shadow-none cursor-pointer hover:border-amber-500/50"
          >
            <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
              <ShieldAlert size={64} className="text-slate-900 dark:text-white" />
            </div>
            <h3 className="text-amber-700 dark:text-amber-500 text-sm font-bold tracking-widest uppercase mb-4 flex items-center gap-2">
              <span className="w-2 h-2 bg-amber-600 dark:bg-amber-500 rounded-full"></span>
              Militaria i Podboje
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed font-sans mb-3">
              Zrekrutuj potężną armię i zarządzaj jej wyposażeniem. Podbijaj terytoria sąsiadów, by zwiększać populację i wpływy. Twoje jednostki na froncie wymagają stałego zaopatrzenia.
            </p>
            <div className="text-[11px] text-amber-600 dark:text-amber-500 font-bold uppercase tracking-wider flex items-center gap-1 group-hover:translate-x-1 transition-transform">
              <span>Zobacz poradnik jak grać</span>
              <ChevronRight size={14} />
            </div>
          </div>

          {/* Box 3 */}
          <div 
            onClick={() => navigate('/how-to-play')}
            className="border border-slate-300 dark:border-slate-800 bg-white/80 dark:bg-[#0a0d14] p-6 hover:bg-white dark:hover:bg-[#0c101a] transition-all relative overflow-hidden group shadow-sm dark:shadow-none cursor-pointer hover:border-amber-500/50"
          >
            <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
              <Cpu size={64} className="text-slate-900 dark:text-white" />
            </div>
            <h3 className="text-amber-700 dark:text-amber-500 text-sm font-bold tracking-widest uppercase mb-4 flex items-center gap-2">
              <span className="w-2 h-2 bg-amber-600 dark:bg-amber-500 rounded-full"></span>
              Wywiad i Dyplomacja
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed font-sans mb-3">
              Sama siła zbrojna to nie wszystko. Wysyłaj szpiegów, sabotuj przemysł innych graczy. Twórz potajemne sojusze na arenie międzynarodowej i zdradzaj w najmniej oczekiwanym momencie.
            </p>
            <div className="text-[11px] text-amber-600 dark:text-amber-500 font-bold uppercase tracking-wider flex items-center gap-1 group-hover:translate-x-1 transition-transform">
              <span>Zobacz poradnik jak grać</span>
              <ChevronRight size={14} />
            </div>
          </div>
        </div>

      </main>

      {/* Footer is rendered here but will inherit the dark aesthetic of the page mostly depending on its own classes */}
      <Footer />
    </div>
  );
};

export default Home;
