export type Theme = "light" | "dark";
export type ThemePreference = Theme | "system";

const KEY = "onefeed.theme";
const QUERY = "(prefers-color-scheme: dark)";
const listeners = new Set<() => void>();
let preference: ThemePreference = readPreference();
let initialized = false;

function readPreference(): ThemePreference {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    /* 隐私模式不可读时跟随系统。 */
  }
  return "system";
}

export function currentTheme(): Theme {
  return document.documentElement.classList.contains("dark") ? "dark" : "light";
}

export function currentThemePreference(): ThemePreference {
  return preference;
}

export function resolveTheme(next: ThemePreference): Theme {
  if (next !== "system") return next;
  return window.matchMedia(QUERY).matches ? "dark" : "light";
}

function renderTheme(next: Theme) {
  document.documentElement.classList.toggle("dark", next === "dark");
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", next === "dark" ? "#14120f" : "#fdfbf7");
  listeners.forEach((listener) => listener());
}

/** 明确的用户偏好与当前已生效颜色分开，跟随系统时不把系统变化写成手动偏好。 */
export function applyTheme(next: ThemePreference): void {
  preference = next;
  try {
    localStorage.setItem(KEY, next);
  } catch {
    /* 隐私模式写不了也不影响当前会话。 */
  }
  renderTheme(resolveTheme(next));
}

export function subscribeTheme(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/** 入口初始化一次；只有选择“跟随系统”才响应操作系统外观自动变化。 */
export function initTheme(): void {
  if (initialized) return;
  initialized = true;
  renderTheme(resolveTheme(preference));
  const media = window.matchMedia(QUERY);
  const onSystem = () => {
    if (preference === "system") renderTheme(resolveTheme(preference));
  };
  if (media.addEventListener) media.addEventListener("change", onSystem);
  else media.addListener(onSystem);
  window.addEventListener("storage", (event) => {
    if (event.key !== KEY && event.key !== null) return;
    preference = readPreference();
    renderTheme(resolveTheme(preference));
  });
}

/** 用户选过就用用户的，没选过跟系统走。 */
export function initialTheme(): Theme {
  return resolveTheme(readPreference());
}

/** 换肤时整页做一次 View Transition：能上就上，不能上（或用户关了动效）就退回直接换。 */
let themeTransition = 0;
export function runThemeTransition(apply: () => void): void {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const doc = document as Document & {
    startViewTransition?: (callback: () => void) => { finished: Promise<void> };
  };
  if (reduce || typeof doc.startViewTransition !== "function") {
    apply();
    return;
  }
  const root = document.documentElement;
  const epoch = ++themeTransition;
  // 快照期间关掉逐元素的颜色过渡：否则新快照抓到的是过渡起点色，扫过来的还是旧配色
  root.classList.add("theme-vt");
  const vt = doc.startViewTransition(apply);
  const cleanup = () => {
    if (epoch === themeTransition) root.classList.remove("theme-vt");
  };
  void vt.finished.then(cleanup, cleanup);
}
