import type { ReactNode } from "react";
import { GLOSSARY } from "../lib/glossary";

/** A term from the glossary. Shown as plain text on screens; the explanations live in Pomoć. */
export function Term({ k, children }: { k: string; children?: ReactNode }) {
  return <>{children ?? GLOSSARY[k]?.term}</>;
}
