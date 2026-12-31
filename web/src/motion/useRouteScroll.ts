import { useLayoutEffect, useRef } from "react";
import type { Location } from "react-router-dom";

/**
 * Remember the document scroll per real address (including its feed filters), not per transient
 * animation. Query-only switches keep their existing page-specific behavior. Shared detail/card
 * transitions are authoritative and never compete with this hook.
 */
export function useRouteScroll(location: Location): void {
  const saved = useRef(new Map<string, number>());
  const active = useRef(location);
  useLayoutEffect(() => {
    const previous = history.scrollRestoration;
    history.scrollRestoration = "manual";
    const remember = () => {
      // React Router changes history before committing the new view. Don't store a scroll clamp
      // from that intermediate DOM against the page we just left.
      if ((history.state?.key ?? "default") !== active.current.key) return;
      const address = active.current.pathname + active.current.search;
      saved.current.set(address, window.scrollY);
    };
    window.addEventListener("scroll", remember, { passive: true });
    window.addEventListener("pointerdown", remember, true);
    window.addEventListener("keydown", remember, true);
    return () => {
      history.scrollRestoration = previous;
      window.removeEventListener("scroll", remember);
      window.removeEventListener("pointerdown", remember, true);
      window.removeEventListener("keydown", remember, true);
    };
  }, []);
  useLayoutEffect(() => {
    const changedPage = active.current.pathname !== location.pathname;
    active.current = location;
    if (!changedPage || (location.state as { vt?: boolean } | null)?.vt) return;
    const address = location.pathname + location.search;
    const target = saved.current.get(address) ?? 0;
    // Bound the cache and wait for the lazy route / async feed. A position that's impossible
    // on a shorter new result is clamped, not retried forever.
    if (saved.current.size > 60) saved.current.delete(saved.current.keys().next().value!);
    const deadline = performance.now() + 1500;
    let frame = 0;
    let stopped = false;
    const stop = () => {
      stopped = true;
      cancelAnimationFrame(frame);
      window.removeEventListener("wheel", stop, true);
      window.removeEventListener("touchstart", stop, true);
      window.removeEventListener("pointerdown", stop, true);
      window.removeEventListener("keydown", stop, true);
    };
    const attempt = () => {
      if (stopped) return;
      const layer = document.querySelector<HTMLElement>("[data-route-motion]");
      const ready = layer?.dataset.routeMotion === location.pathname && layer.getClientRects().length > 0;
      const max = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
      if ((ready && max >= target) || performance.now() >= deadline) {
        window.scrollTo({ top: Math.min(max, target), behavior: "instant" as ScrollBehavior });
        stop();
        return;
      }
      frame = requestAnimationFrame(attempt);
    };
    if (!target) {
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
      return;
    }
    // If someone starts interacting before the content loads, relinquish the restoration.
    // New route effects (including FeedPage's own initial scroll) get the first frame.
    window.addEventListener("wheel", stop, { capture: true, passive: true });
    window.addEventListener("touchstart", stop, { capture: true, passive: true });
    window.addEventListener("pointerdown", stop, true);
    window.addEventListener("keydown", stop, true);
    frame = requestAnimationFrame(attempt);
    return stop;
  }, [location]);
}
