import { useCallback, useEffect, useRef, useState } from "react";
import { messageOf, request } from "./api";
import { useWorkspace } from "./workspace-state";

interface Page {
  items: unknown[];
  page: number;
  pages: number;
}

// Going back to a view shows what was already loaded, at the same scroll position.
const visited = new Map<string, Page>();

/** A list that loads its next page when the sentinel comes near. The address must contain a question mark. */
export function usePaged<List extends Page>(address: string) {
  const { revision } = useWorkspace();
  const [data, setData] = useState(() => visited.get(address) as List | undefined ?? null);
  const [error, setError] = useState("");
  const loading = useRef(false);
  const sentinel = useRef<HTMLParagraphElement>(null);
  const pages = useRef(data?.page ?? 1);

  useEffect(() => {
    let active = true;
    loading.current = true;
    const wanted = Array.from({ length: pages.current }, (_, index) => request<List>(`${address}&page=${index + 1}`));
    Promise.all(wanted).then((results) => {
      if (!active) return;
      const next = { ...results.at(-1)!, items: results.flatMap(({ items }) => items) };
      visited.set(address, next);
      if (visited.size > 20) visited.delete([...visited.keys()][0]);
      setData(next);
      setError("");
    }).catch((failure) => {
      if (!active) return;
      // The list may be gone, for example when everything in it was moved to the trash.
      visited.delete(address);
      setData(null);
      setError(failure.message);
    }).finally(() => { if (active) loading.current = false; });
    return () => { active = false; };
  }, [address, revision]);

  const more = useCallback(async () => {
    if (loading.current || !data || data.page >= data.pages) return;
    loading.current = true;
    try {
      const next = await request<List>(`${address}&page=${data.page + 1}`);
      const merged = { ...next, items: [...data.items, ...next.items] };
      pages.current = next.page;
      visited.set(address, merged);
      setData(merged);
    } catch (failure) { setError(messageOf(failure)); }
    loading.current = false;
  }, [data, address]);
  useEffect(() => {
    if (!sentinel.current) return;
    const observer = new IntersectionObserver(([entry]) => { if (entry.isIntersecting) more(); }, { rootMargin: "900px" });
    observer.observe(sentinel.current);
    return () => observer.disconnect();
  }, [more]);

  return { data, error, sentinel };
}
