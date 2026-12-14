import React, { useState, useEffect } from "react";
import { Volume2, VolumeX, Volume1 } from "lucide-react";
import { soundManager } from "@/utils/soundManager";

export default function AudioVolumeControl({ className = "", compact = false }) {
  const [volume, setVolume] = useState(soundManager.getMusicVolume());

  useEffect(() => {
    // Reaguj na zmiany głośności z innych miejsc (np. GameSettings)
    const unsubscribe = soundManager.subscribe(({ musicVolume }) => {
      setVolume(musicVolume);
    });
    return unsubscribe;
  }, []);

  const handleSliderChange = (e) => {
    const newVol = parseInt(e.target.value, 10);
    setVolume(newVol);
    soundManager.setMusicVolume(newVol);
  };

  const handleToggleMute = () => {
    soundManager.toggleMusicMute();
    setVolume(soundManager.getMusicVolume());
  };

  const getVolumeIcon = () => {
    if (volume === 0) return <VolumeX size={15} className="text-slate-500" />;
    if (volume < 50) return <Volume1 size={15} className="text-amber-600 dark:text-amber-500" />;
    return <Volume2 size={15} className="text-amber-600 dark:text-amber-500" />;
  };

  return (
    <div
      className={`flex items-center gap-2.5 bg-white/90 dark:bg-[#0a0d14] border border-slate-300 dark:border-slate-800 px-3 py-1.5 rounded shadow-sm font-mono text-xs ${className}`}
      title="Regulacja głośności muzyki (Vitalezzz - Corrupted Minds)"
    >
      <button
        onClick={handleToggleMute}
        className="text-slate-600 dark:text-slate-400 hover:text-amber-600 dark:hover:text-amber-500 transition-colors focus:outline-none flex items-center justify-center"
        aria-label="Wycisz lub włącz muzykę"
      >
        {getVolumeIcon()}
      </button>

      {!compact && (
        <span className="text-[10px] text-slate-500 uppercase tracking-wider hidden sm:inline">
          BGM:
        </span>
      )}

      <input
        type="range"
        min="0"
        max="100"
        value={volume}
        onChange={handleSliderChange}
        className="w-16 sm:w-20 md:w-24 h-1 bg-slate-200 dark:bg-slate-800 rounded-lg appearance-none cursor-pointer accent-amber-500 border-none outline-none"
      />

      <span className="text-[10px] font-bold text-amber-700 dark:text-amber-500 min-w-[28px] text-right">
        {volume}%
      </span>
    </div>
  );
}
