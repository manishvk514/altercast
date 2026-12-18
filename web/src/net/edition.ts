// Which edition this app is: the full product, or the client MVP (the same app opened with the
// client preview code). The engine decides (GET /api/edition); a build with VITE_EDITION=preview
// starts in the client look before the engine answers. One request is shared by every caller.
import { useEffect, useState } from "react";
import { api } from "./api";

export interface EditionInfo {
  preview: boolean;
  label: string;
}

const BUILD_PREVIEW = import.meta.env.VITE_EDITION === "preview";
const DEFAULT_LABEL = "Voice Changer App";
let cached: EditionInfo = { preview: BUILD_PREVIEW, label: DEFAULT_LABEL };
let loading: Promise<EditionInfo> | null = null;

export function loadEdition(): Promise<EditionInfo> {
  loading ??= api
    .edition()
    .then((d) => (cached = { preview: d.edition === "preview" || BUILD_PREVIEW, label: d.label || DEFAULT_LABEL }))
    .catch(() => cached);
  return loading;
}

export function useEdition(): EditionInfo {
  const [e, setE] = useState<EditionInfo>(cached);
  useEffect(() => {
    let live = true;
    void loadEdition().then((d) => live && setE(d));
    return () => {
      live = false;
    };
  }, []);
  return e;
}
