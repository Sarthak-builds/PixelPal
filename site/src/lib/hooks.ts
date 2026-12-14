import { useCallback, useEffect, useState } from "react";

export type Theme = "system" | "light" | "dark";
const ORDER: Theme[] = ["system", "light", "dark"];

function readTheme(): Theme {
  try { const t = localStorage.getItem("pp-theme"); if (t === "light" || t === "dark") return t; } catch { /* default */ }
  return "system";
}

// Same storage key as the app, so one choice covers both.
export function useTheme() {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", theme);
    try { localStorage.setItem("pp-theme", theme); } catch { /* this tab only */ }
  }, [theme]);
  const cycle = useCallback(() => setTheme((t) => ORDER[(ORDER.indexOf(t) + 1) % ORDER.length]), []);
  return { theme, setTheme, cycle };
}

export function useSidebar() {
  const [collapsed, setCollapsed] = useState(() => document.documentElement.getAttribute("data-sidebar") === "collapsed");
  useEffect(() => {
    const root = document.documentElement;
    if (collapsed) root.setAttribute("data-sidebar", "collapsed"); else root.removeAttribute("data-sidebar");
    try { localStorage.setItem("pp-sidebar", collapsed ? "collapsed" : "open"); } catch { /* this tab only */ }
  }, [collapsed]);
  return { collapsed, toggle: () => setCollapsed((c) => !c) };
}

export const ROUTES = ["home", "how-it-works", "data", "privacy", "about"] as const;
export type Route = (typeof ROUTES)[number];

function parse(): Route {
  const h = location.hash.replace(/^#\/?/, "") as Route;
  return (ROUTES as readonly string[]).includes(h) ? h : "home";
}

// Hash routes work on any static host with no server rules.
export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(parse);
  useEffect(() => {
    const on = () => { setRoute(parse()); window.scrollTo({ top: 0 }); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

// One-time reveal when an element scrolls into view.
export function useReveal<T extends HTMLElement>() {
  const [node, setNode] = useState<T | null>(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!node || shown) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setShown(true); io.disconnect(); } }, { threshold: 0.15 });
    io.observe(node);
    return () => io.disconnect();
  }, [node, shown]);
  return { ref: setNode, shown };
}
