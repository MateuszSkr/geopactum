import React, { useState, useEffect } from "react";
import { Bot, Cpu, Clock, CheckCircle2, ShieldAlert } from "lucide-react";

/**
 * Komponent odliczania do dodania kolejnego bota w lobby operacyjnym.
 * Działa analogicznie do Timer.jsx w grze - bazuje na uniksowym znaczniku startTime
 * otrzymywanym z backendu, co gwarantuje synchronizację nawet po odświeżeniu strony.
 */
const BotCountdownTimer = ({
  startTime,
  interval = 15,
  disabled = false,
  status = "waiting",
  playersCount = 0,
  maxPlayers = 5,
  lastBotAdded = null,
}) => {
  const [timeRemaining, setTimeRemaining] = useState(0);

  useEffect(() => {
    if (!startTime || disabled) {
      setTimeRemaining(0);
      return;
    }

    const updateTimer = () => {
      const currentTime = Math.floor(Date.now() / 1000);
      const elapsed = currentTime - startTime;
      const remaining = Math.max(0, interval - elapsed);
      setTimeRemaining(remaining);
    };

    updateTimer();
    const timer = setInterval(updateTimer, 250);

    return () => clearInterval(timer);
  }, [startTime, interval, disabled]);

  const isFull = playersCount >= maxPlayers;
  const isGameStarting = status === "game_starting";

  // Procent postępu interwału (wypełnia się od 0% do 100% w miarę zbliżania się do dodania bota)
  const elapsed = interval - timeRemaining;
  const progressPercentage = Math.min(100, Math.max(0, (elapsed / interval) * 100));

  const seconds = Math.floor(timeRemaining % 60);

  // Dynamiczne kolory w zależności od pozostałego czasu
  const getTimeColor = () => {
    if (timeRemaining <= 3) return "text-rose-600 dark:text-rose-400";
    if (timeRemaining <= 7) return "text-amber-600 dark:text-amber-400";
    return "text-cyan-700 dark:text-cyan-400";
  };

  const getBorderGlow = () => {
    if (isGameStarting) return "border-emerald-500/40 shadow-[0_0_15px_rgba(16,185,129,0.15)]";
    if (isFull) return "border-slate-300 dark:border-slate-700";
    if (timeRemaining <= 3) return "border-rose-500/40 shadow-[0_0_15px_rgba(244,63,94,0.15)]";
    return "border-slate-300 dark:border-slate-800 hover:border-slate-400 dark:hover:border-slate-700";
  };

  return (
    <div
      className={`border bg-slate-50/90 dark:bg-[#080c14] p-4 transition-all duration-300 relative overflow-hidden shadow-sm dark:shadow-none ${getBorderGlow()}`}
    >
      {/* Tło siatki mikrotaktycznej */}
      <div
        className="absolute inset-0 pointer-events-none opacity-[0.03] dark:opacity-[0.05]"
        style={{
          backgroundImage: `
            linear-gradient(to right, #0284c7 1px, transparent 1px),
            linear-gradient(to bottom, #0284c7 1px, transparent 1px)
          `,
          backgroundSize: "16px 16px",
        }}
      />

      {/* Górny pasek informacyjny */}
      <div className="flex items-center justify-between gap-2 mb-3 relative z-10">
        <div className="flex items-center gap-2">
          <div className="relative flex items-center justify-center">
            <Bot
              size={18}
              className={`${
                isFull
                  ? "text-slate-400 dark:text-slate-500"
                  : isGameStarting
                  ? "text-emerald-600 dark:text-emerald-400 animate-pulse"
                  : timeRemaining <= 3
                  ? "text-rose-600 dark:text-rose-400 animate-bounce"
                  : "text-cyan-700 dark:text-cyan-400"
              }`}
            />
            {!isFull && !isGameStarting && (
              <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-cyan-600 dark:bg-cyan-400 animate-ping opacity-75" />
            )}
          </div>
          <span className="text-xs font-bold uppercase tracking-widest text-slate-900 dark:text-slate-200">
            Wsparcie Autonomiczne (AI)
          </span>
        </div>

        <div className="text-[10px] tracking-widest uppercase font-mono px-2 py-0.5 rounded bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-400 flex items-center gap-1.5 font-bold">
          <Cpu size={12} className="text-amber-600 dark:text-amber-500" />
          <span>CYKL: {interval}S</span>
        </div>
      </div>

      {/* Zawartość główna - stany */}
      {isFull ? (
        <div className="flex items-center gap-3 py-2 text-emerald-600 dark:text-emerald-400 text-xs tracking-wider font-mono font-bold">
          <CheckCircle2 size={16} className="shrink-0" />
          <span>POKÓJ OSIĄGNĄŁ MAKSYMALNĄ LICZBĘ DOWÓDCÓW ({maxPlayers}/{maxPlayers}). REKRUTACJA ZAKOŃCZONA.</span>
        </div>
      ) : isGameStarting ? (
        <div className="flex items-center gap-3 py-2 text-emerald-600 dark:text-emerald-400 text-xs tracking-wider font-mono animate-pulse font-bold">
          <ShieldAlert size={16} className="shrink-0" />
          <span>ODLICZANIE DO STARTU MISJI. WSTRZYMANO DODAWANIE KOLEJNYCH JEDNOSTEK.</span>
        </div>
      ) : (
        <>
          <div className="flex items-baseline justify-between gap-4 mb-2 relative z-10">
            <div className="text-xs tracking-wider text-slate-600 dark:text-slate-400 font-bold">
              {timeRemaining === 0 ? (
                <span className="text-amber-600 dark:text-amber-400 font-bold animate-pulse">
                  INICJALIZACJA JEDNOSTKI AI...
                </span>
              ) : (
                <span>KOLEJNY BOT DOŁĄCZY ZA:</span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <Clock size={16} className={getTimeColor()} />
              <div className={`font-mono text-2xl font-black tracking-widest ${getTimeColor()}`}>
                00:{String(seconds).padStart(2, "0")}
              </div>
            </div>
          </div>

          {/* Pasek postępu odliczania bota */}
          <div className="w-full bg-slate-200 dark:bg-[#05070b] border border-slate-300 dark:border-slate-800/80 h-2 relative overflow-hidden rounded-xs">
            <div
              className={`h-full transition-all duration-100 ease-linear relative ${
                timeRemaining <= 3
                  ? "bg-gradient-to-r from-amber-500 to-rose-500"
                  : "bg-gradient-to-r from-cyan-600 to-amber-500"
              }`}
              style={{ width: `${progressPercentage}%` }}
            >
              {/* Świetlny wskaźnik czołowy */}
              <div className="absolute top-0 right-0 bottom-0 w-2 bg-white/70 shadow-[0_0_8px_rgba(255,255,255,0.8)]" />
            </div>
          </div>

          {/* Stopka informacyjna */}
          <div className="mt-2.5 flex items-center justify-between text-[10px] tracking-wider text-slate-500 dark:text-slate-500 font-mono">
            <span>AUTOMATYCZNE UZUPEŁNIANIE SKŁADU</span>
            {lastBotAdded && (
              <span className="text-amber-600 dark:text-amber-500/80 flex items-center gap-1 font-bold">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400 inline-block" />
                DODANO JEDNOSTKĘ AI
              </span>
            )}
          </div>
        </>
      )}
    </div>
  );
};

export default BotCountdownTimer;
