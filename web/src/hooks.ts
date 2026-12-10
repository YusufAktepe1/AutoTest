import { useEffect, useRef, useState } from "react";

/** "#/runs/123" -> "/runs/123". Bağımlılıksız basit hash yönlendirme. */
export function useHashRoute(): string {
  const read = () => window.location.hash.replace(/^#/, "") || "/";
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export const navigate = (path: string) => {
  window.location.hash = path;
};

/** `fn`'i hemen ve `active` true olduğu sürece her `intervalMs`'de bir çalıştırır. */
export function usePolling(fn: () => Promise<unknown> | void, intervalMs: number, active: boolean, deps: unknown[] = []) {
  const saved = useRef(fn);
  saved.current = fn;

  useEffect(() => {
    void saved.current();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => void saved.current(), intervalMs);
    return () => window.clearInterval(id);
  }, [active, intervalMs]);
}
