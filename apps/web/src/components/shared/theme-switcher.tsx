"use client";

import { useEffect, useRef } from "react";
import { Monitor, Moon, Sun } from "lucide-react";

type ThemeMode = "light" | "dark" | "system";
type ThemeTimer = { current: number | undefined };

const options = [
  { value: "light", label: "Light", Icon: Sun },
  { value: "dark", label: "Dark", Icon: Moon },
  { value: "system", label: "System", Icon: Monitor },
] as const;

function getSystemTheme() {
  return window.matchMedia("(prefers-color-scheme: light)").matches
    ? "light"
    : "dark";
}

function applyTheme(mode: ThemeMode, timerRef: ThemeTimer) {
  const root = document.documentElement;
  const nextTheme = mode === "system" ? getSystemTheme() : mode;

  root.setAttribute("data-theme-mode", mode);
  root.setAttribute("data-theme", nextTheme);

  try {
    window.localStorage.setItem("baka-theme-mode", mode);
  } catch (error) {
    void error;
  }

  document
    .querySelectorAll<HTMLButtonElement>(".theme-switcher__option")
    .forEach((button) => {
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.themeChoice === mode),
      );
    });

  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    window.clearTimeout(timerRef.current);
    root.classList.add("theme-transition");
    timerRef.current = window.setTimeout(
      () => root.classList.remove("theme-transition"),
      420,
    );
  }
}

export function ThemeSwitcher() {
  const timerRef = useRef<number | undefined>(undefined);

  useEffect(() => {
    const root = document.documentElement;
    const buttons = document.querySelectorAll<HTMLButtonElement>(
      ".theme-switcher__option",
    );
    const media = window.matchMedia("(prefers-color-scheme: light)");

    const syncPressed = () => {
      const current = root.dataset.themeMode ?? "dark";
      buttons.forEach((button) => {
        button.setAttribute(
          "aria-pressed",
          String(button.dataset.themeChoice === current),
        );
      });
    };

    const syncSystemTheme = () => {
      if (root.dataset.themeMode !== "system") return;
      root.setAttribute("data-theme", media.matches ? "light" : "dark");
    };

    syncPressed();
    media.addEventListener("change", syncSystemTheme);

    return () => {
      media.removeEventListener("change", syncSystemTheme);
    };
  }, []);

  function chooseTheme(mode: ThemeMode) {
    applyTheme(mode, timerRef);
  }

  return (
    <div className="theme-switcher" role="group" aria-label="Color theme">
      {options.map(({ value, label, Icon }) => (
        <button
          key={value}
          type="button"
          className="theme-switcher__option"
          data-theme-choice={value}
          aria-pressed="false"
          aria-label={`Use ${label.toLowerCase()} theme`}
          onClick={() => chooseTheme(value)}
        >
          <Icon aria-hidden="true" />
          <span>{label}</span>
        </button>
      ))}
    </div>
  );
}

export function ThemeToggle() {
  const timerRef = useRef<number | undefined>(undefined);

  useEffect(() => {
    const root = document.documentElement;
    const media = window.matchMedia("(prefers-color-scheme: light)");
    const syncSystemTheme = () => {
      if (root.dataset.themeMode !== "system") return;
      root.setAttribute("data-theme", media.matches ? "light" : "dark");
    };

    syncSystemTheme();
    media.addEventListener("change", syncSystemTheme);

    return () => {
      media.removeEventListener("change", syncSystemTheme);
    };
  }, []);

  function toggleTheme() {
    const currentTheme =
      document.documentElement.dataset.theme === "light" ? "light" : "dark";
    applyTheme(currentTheme === "light" ? "dark" : "light", timerRef);
  }

  return (
    <button
      className="dashboard-theme-toggle"
      type="button"
      aria-label="Toggle light and dark theme"
      title="Toggle theme"
      onClick={toggleTheme}
    >
      <Sun className="dashboard-theme-toggle__sun" aria-hidden="true" />
      <Moon className="dashboard-theme-toggle__moon" aria-hidden="true" />
    </button>
  );
}
