// frontend/src/utils/soundManager.js

/**
 * ============================================================================
 * ASSETS ATTRIBUTION & LICENSE NOTICE:
 * 
 * 1. Background Music (Muzyka w tle):
 *    Title: Corrupted Minds
 *    Artist: Vitalezzz
 *    Source / License: Creative Commons Zero (CC0) - Public Domain Dedication
 *    Notice: Credit and sincere gratitude to Vitalezzz for the atmospheric
 *            composition "Vitalezzz - Corrupted Minds".
 * 
 * 2. UI SFX / Sound Effects Only (Efekty dźwiękowe interfejsu - nie dotyczy muzyki):
 *    Created/distributed by: Kenney (www.kenney.nl)
 *    Author: Kenney Vleugels
 *    Creation date: 11-02-2020
 *    Source / License: Creative Commons Zero (CC0 1.0 Universal)
 *    URL: http://creativecommons.org/publicdomain/zero/1.0/
 *    Scope: Strictly UI SFX sound effects only (kliki, hover, notyfikacje; NIE dotyczy muzyki)
 *    Files:
 *      - /audio/sfx/click1.ogg       (UI SFX Button Click)
 *      - /audio/sfx/hover.ogg        (UI SFX Button / Region Hover)
 *      - /audio/sfx/notification.ogg (UI SFX Diplomacy Offer / System Notification)
 * ============================================================================
 */

class SoundManager {
  constructor() {
    this.audioElement = null;
    this.musicTrack = "/audio/music/corrupted_minds.mp3";
    this.musicVolume = this.getStoredVolume("musicVolume", 50); // 0-100
    this.sfxVolume = this.getStoredVolume("sfxVolume", 80); // 0-100
    this.isInitialized = false;
    this.listeners = new Set();

    // Ścieżki do efektów dźwiękowych SFX Kenney (CC0 - wyłącznie SFX)
    this.sfxTracks = {
      click: "/audio/sfx/click1.ogg",
      hover: "/audio/sfx/hover.ogg",
      notification: "/audio/sfx/notification.ogg",
    };

    // Web Audio API dla natychmiastowego odtwarzania SFX z pamięci RAM (0 zapytań sieciowych)
    // oraz regulacji głośności muzyki przez GainNode (wymagane m.in. na iOS Safari, gdzie HTMLAudioElement.volume jest read-only)
    this.audioContext = null;
    this.audioBuffers = {};
    this.fallbackAudioPool = {};
    this.musicSourceNode = null;
    this.musicGainNode = null;

    // Kontrola częstotliwości hover oraz notification (debounce)
    this.lastHoverTime = 0;
    this.lastHoverTarget = null;
    this.lastNotificationTime = 0;

    if (typeof window !== "undefined") {
      this.initAudioContext();
      this.preloadSfx();
      this.initUserInteractionListener();
      this.initGlobalUIListeners();
    }
  }

  initAudioContext() {
    if (typeof window === "undefined") return;
    try {
      if (typeof navigator !== "undefined" && navigator.audioSession) {
        try {
          navigator.audioSession.type = "playback";
        } catch {}
      }
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx && !this.audioContext) {
        this.audioContext = new AudioCtx();
      }
    } catch (e) {
      console.warn("Web Audio API nie jest wspierane w tej przeglądarce:", e);
    }
  }

  /**
   * Przelicza głośność 0-100 na krzywą percepcyjną (kwadratową) 0.0-1.0,
   * dzięki czemu suwak płynnie zwiększa głośność już od niskich procentów.
   */
  volumeToGain(volume) {
    const clamped = Math.max(0, Math.min(100, Number(volume) || 0));
    if (clamped <= 0) return 0;
    const normalized = clamped / 100;
    return normalized * normalized;
  }

  resumeAudioContext() {
    if (typeof window === "undefined") return Promise.resolve();
    if (!this.audioContext) {
      this.initAudioContext();
    }
    if (this.audioContext && this.audioContext.state === "suspended") {
      return this.audioContext.resume().catch(() => {});
    }
    return Promise.resolve();
  }

  setupMusicGainGraph() {
    if (!this.audioElement) return;
    if (!this.audioContext) {
      this.initAudioContext();
    }
    if (!this.audioContext || this.musicSourceNode) return;

    try {
      this.musicSourceNode = this.audioContext.createMediaElementSource(this.audioElement);
      this.musicGainNode = this.audioContext.createGain();
      this.musicGainNode.gain.setValueAtTime(
        this.volumeToGain(this.musicVolume),
        this.audioContext.currentTime
      );
      this.musicSourceNode.connect(this.musicGainNode);
      this.musicGainNode.connect(this.audioContext.destination);
      // Utrzymujemy volume=1 na elemencie <audio>, bo na iOS jest read-only (1.0),
      // a rzeczywista regulacja odbywa się jednolicie w GainNode.
      this.audioElement.volume = 1;
    } catch (e) {
      this.musicSourceNode = null;
      this.musicGainNode = null;
      this.audioElement.volume = this.volumeToGain(this.musicVolume);
      console.warn("Nie udało się podpiąć muzyki do Web Audio GainNode:", e);
    }
  }

  applyMusicVolume(volume) {
    const gain = this.volumeToGain(volume);
    if (this.musicGainNode && this.audioContext) {
      if (this.audioElement) {
        this.audioElement.volume = 1;
      }
      const now = this.audioContext.currentTime;
      this.musicGainNode.gain.cancelScheduledValues(now);
      if (gain <= 0) {
        this.musicGainNode.gain.setValueAtTime(0, now);
      } else if (this.audioContext.state === "running") {
        this.musicGainNode.gain.setTargetAtTime(gain, now, 0.015);
      } else {
        this.musicGainNode.gain.setValueAtTime(gain, now);
      }
    } else if (this.audioElement) {
      this.audioElement.volume = gain;
    }
  }

  async preloadSfx() {
    if (!this.audioContext) {
      this.initAudioContext();
    }

    try {
      await Promise.all(
        Object.entries(this.sfxTracks).map(async ([key, src]) => {
          try {
            const response = await fetch(src);
            const arrayBuffer = await response.arrayBuffer();
            if (this.audioContext) {
              const audioBuffer = await new Promise((resolve, reject) => {
                const promise = this.audioContext.decodeAudioData(
                  arrayBuffer,
                  (decoded) => resolve(decoded),
                  (err) => reject(err)
                );
                if (promise && typeof promise.then === "function") {
                  promise.then(resolve).catch(reject);
                }
              });
              this.audioBuffers[key] = audioBuffer;
            }
          } catch (err) {
            console.warn(`Nie udało się wstępnie zbuforować SFX [${key}]:`, err);
          }
        })
      );
    } catch (e) {
      console.warn("Błąd podczas prefetchingu SFX:", e);
    }
  }

  getStoredVolume(key, fallback) {
    if (typeof window === "undefined") return fallback;
    try {
      const stored = localStorage.getItem(key);
      if (stored !== null) {
        const parsed = parseInt(stored, 10);
        if (!isNaN(parsed) && parsed >= 0 && parsed <= 100) {
          return parsed;
        }
      }
    } catch (e) {
      console.warn("Błąd odczytu głośności z localStorage:", e);
    }
    return fallback;
  }

  initUserInteractionListener() {
    const events = ["click", "keydown", "touchend", "pointerup"];
    const startAudioOnInteraction = async () => {
      await this.resumeAudioContext();
      this.ensureMusicPlaying();

      const ctxReady = !this.audioContext || this.audioContext.state === "running";
      const musicReady = !this.audioElement || this.musicVolume === 0 || !this.audioElement.paused;
      if (ctxReady && musicReady) {
        events.forEach((evt) => window.removeEventListener(evt, startAudioOnInteraction));
      }
    };

    events.forEach((evt) => window.addEventListener(evt, startAudioOnInteraction, { passive: true }));
  }

  initGlobalUIListeners() {
    const interactiveSelector =
      'button, a, [role="button"], input[type="button"], input[type="submit"], .interactive-sound, .cursor-pointer';

    // Globalna obsługa najechania na przyciski/elementy interaktywne
    document.addEventListener(
      "mouseover",
      (event) => {
        const now = Date.now();
        if (now - this.lastHoverTime < 45) return; // Wczesne wyjście przed kosztownym closest()

        const target = event.target?.closest?.(interactiveSelector);
        if (!target || target.disabled || target.getAttribute?.("aria-disabled") === "true") {
          return;
        }

        // Zapobiegamy powtarzaniu hover przy poruszaniu się po potomkach tego samego przycisku
        if (target === this.lastHoverTarget) return;

        this.lastHoverTarget = target;
        this.lastHoverTime = now;
        this.playHover();
      },
      { passive: true }
    );

    document.addEventListener(
      "mouseout",
      (event) => {
        if (this.lastHoverTarget && !this.lastHoverTarget.contains(event.relatedTarget)) {
          this.lastHoverTarget = null;
        }
      },
      { passive: true }
    );

    // Globalna obsługa kliknięcia w elementy interaktywne
    document.addEventListener(
      "click",
      (event) => {
        const target = event.target?.closest?.(interactiveSelector);
        if (!target || target.disabled || target.getAttribute?.("aria-disabled") === "true") {
          return;
        }
        this.playClick();
      },
      { passive: true }
    );
  }

  ensureMusicPlaying() {
    if (typeof window === "undefined") return;

    this.resumeAudioContext();

    if (!this.audioElement) {
      this.audioElement = new Audio(this.musicTrack);
      this.audioElement.loop = true;
      this.audioElement.preload = "auto";
      this.setupMusicGainGraph();
    } else if (!this.musicSourceNode) {
      this.setupMusicGainGraph();
    }

    this.applyMusicVolume(this.musicVolume);

    if (this.musicVolume > 0 && this.audioElement.paused) {
      this.audioElement.play().catch(() => {
        // Autoplay may be restricted until user interacts with the page
      });
    }
  }

  setMusicVolume(volume) {
    const clamped = Math.max(0, Math.min(100, Math.round(volume)));
    this.musicVolume = clamped;
    try {
      localStorage.setItem("musicVolume", clamped.toString());
    } catch (e) {}

    this.resumeAudioContext();

    if (!this.audioElement) {
      this.ensureMusicPlaying();
    } else {
      if (!this.musicSourceNode) {
        this.setupMusicGainGraph();
      }
      this.applyMusicVolume(clamped);
      if (clamped > 0 && this.audioElement.paused) {
        this.audioElement.play().catch(() => {});
      } else if (clamped === 0 && !this.audioElement.paused) {
        this.audioElement.pause();
      }
    }

    this.notifySubscribers();
  }

  setSfxVolume(volume) {
    const clamped = Math.max(0, Math.min(100, Math.round(volume)));
    this.sfxVolume = clamped;
    try {
      localStorage.setItem("sfxVolume", clamped.toString());
    } catch (e) {}
    this.notifySubscribers();
  }

  getMusicVolume() {
    return this.musicVolume;
  }

  getSfxVolume() {
    return this.sfxVolume;
  }

  toggleMusicMute() {
    if (this.musicVolume > 0) {
      this.prevMusicVolume = this.musicVolume;
      this.setMusicVolume(0);
    } else {
      this.setMusicVolume(this.prevMusicVolume || 50);
    }
  }

  /**
   * Odtwarzanie efektu dźwiękowego SFX
   * @param {'click' | 'hover' | 'notification'} type - typ dźwięku
   * @param {Object} options - opcje dodatkowe (volumeMultiplier, pitchVariation)
   */
  playSfx(type, { pitchVariation = 0, volumeMultiplier = 1 } = {}) {
    if (this.sfxVolume <= 0 || typeof window === "undefined") return;

    // 1. Priorytet: Web Audio API (odtwarzanie z pamięci RAM - 0 zapytań sieciowych i brak opóźnień)
    const buffer = this.audioBuffers[type];
    if (this.audioContext && buffer) {
      try {
        if (this.audioContext.state === "suspended") {
          this.audioContext.resume().catch(() => {});
        }

        const source = this.audioContext.createBufferSource();
        source.buffer = buffer;

        if (pitchVariation > 0) {
          const delta = (Math.random() * 2 - 1) * pitchVariation;
          source.playbackRate.setValueAtTime(
            Math.max(0.7, Math.min(1.4, 1 + delta)),
            this.audioContext.currentTime
          );
        }

        const gainNode = this.audioContext.createGain();
        const computedVolume = this.volumeToGain(this.sfxVolume) * volumeMultiplier;
        gainNode.gain.setValueAtTime(
          Math.max(0, Math.min(1, computedVolume)),
          this.audioContext.currentTime
        );

        source.connect(gainNode);
        gainNode.connect(this.audioContext.destination);

        source.start(0);
        return;
      } catch (err) {
        console.warn(`Błąd odtwarzania buforowanego SFX [${type}]:`, err);
      }
    }

    // 2. Fallback gdy bufor jeszcze się nie zdekodował lub Web Audio API jest niedostępne
    const trackSrc = this.sfxTracks[type];
    if (!trackSrc) return;

    try {
      let sound = this.fallbackAudioPool[type];
      if (!sound) {
        sound = new Audio(trackSrc);
        this.fallbackAudioPool[type] = sound;
      } else {
        sound.currentTime = 0;
      }
      const computedVolume = this.volumeToGain(this.sfxVolume) * volumeMultiplier;
      sound.volume = Math.max(0, Math.min(1, computedVolume));

      if (pitchVariation > 0) {
        // Delikatne zróżnicowanie wysokości tonu (np. +/- 3-4%)
        const delta = (Math.random() * 2 - 1) * pitchVariation;
        sound.playbackRate = Math.max(0.7, Math.min(1.4, 1 + delta));
      }

      sound.play().catch(() => {
        // Ciche ignorowanie ewentualnych blokad odtwarzania
      });
    } catch (err) {
      console.warn(`Błąd odtwarzania SFX [${type}]:`, err);
    }
  }

  playClick() {
    this.playSfx("click", { pitchVariation: 0.03, volumeMultiplier: 0.85 });
  }

  playHover() {
    this.playSfx("hover", { pitchVariation: 0.04, volumeMultiplier: 0.6 });
  }

  playNotification() {
    const now = Date.now();
    if (now - this.lastNotificationTime < 1000) return; // cooldown 1 sekundy dla powiadomień
    this.lastNotificationTime = now;
    this.playSfx("notification", { pitchVariation: 0, volumeMultiplier: 1.0 });
  }

  subscribe(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  notifySubscribers() {
    for (const listener of this.listeners) {
      try {
        listener({
          musicVolume: this.musicVolume,
          sfxVolume: this.sfxVolume,
        });
      } catch (e) {}
    }
  }
}

export const soundManager = new SoundManager();
