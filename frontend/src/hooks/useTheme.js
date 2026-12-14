import { useState, useEffect } from "react";

const THEME_KEY = "strategic_game_theme";

export const getStoredTheme = () => {
  if (typeof window === "undefined") return "dark";
  const stored = localStorage.getItem(THEME_KEY) || localStorage.getItem("theme");
  return stored === "light" ? "light" : "dark";
};

export const applyTheme = (theme) => {
  if (typeof window === "undefined") return;
  const root = document.documentElement;
  if (theme === "light") {
    root.classList.remove("dark");
    root.classList.add("light");
    root.setAttribute("data-theme", "light");
  } else {
    root.classList.remove("light");
    root.classList.add("dark");
    root.setAttribute("data-theme", "dark");
  }
  localStorage.setItem(THEME_KEY, theme);
  localStorage.setItem("theme", theme);
  window.dispatchEvent(new CustomEvent("app-theme-changed", { detail: theme }));
};

export const useTheme = () => {
  const [theme, setThemeState] = useState(getStoredTheme);

  useEffect(() => {
    applyTheme(theme);

    const handleThemeChange = (e) => {
      setThemeState(e.detail);
    };

    const handleStorage = (e) => {
      if (e.key === THEME_KEY || e.key === "theme") {
        const newTheme = e.newValue === "light" ? "light" : "dark";
        setThemeState(newTheme);
        applyTheme(newTheme);
      }
    };

    window.addEventListener("app-theme-changed", handleThemeChange);
    window.addEventListener("storage", handleStorage);
    return () => {
      window.removeEventListener("app-theme-changed", handleThemeChange);
      window.removeEventListener("storage", handleStorage);
    };
  }, [theme]);

  const setTheme = (newTheme) => {
    setThemeState(newTheme);
    applyTheme(newTheme);
  };

  const toggleTheme = () => {
    const nextTheme = theme === "dark" ? "light" : "dark";
    setTheme(nextTheme);
  };

  return { theme, setTheme, toggleTheme, isDark: theme === "dark" };
};
