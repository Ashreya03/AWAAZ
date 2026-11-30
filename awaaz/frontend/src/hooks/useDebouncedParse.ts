import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Locale } from "../api";

export type Urgency = "low" | "medium" | "high";

export type ParsedReport = {
  category: string | null;
  subcategory: string | null;
  title: string | null;
  description: string;
  urgency: Urgency | null;
  safety_flag: boolean;
  affected_count: number | null;
  landmark: string | null;
  language: Locale | null;
  method: "rules" | "llm";
  matched_keywords: string[];
  confidence: number | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asString(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function asFiniteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function parseReportResponse(raw: unknown): ParsedReport {
  if (!isRecord(raw)) throw new Error("Invalid parse response.");
  const urgency = raw.urgency;
  const language = raw.language;
  return {
    category: asString(raw.category),
    subcategory: asString(raw.subcategory),
    title: asString(raw.title),
    description: asString(raw.description) ?? "",
    urgency: urgency === "low" || urgency === "medium" || urgency === "high" ? urgency : null,
    safety_flag: raw.safety_flag === true,
    affected_count: asFiniteNumber(raw.affected_count),
    landmark: asString(raw.landmark),
    language: language === "en" || language === "hi" || language === "te" ? language : null,
    method: raw.method === "llm" ? "llm" : "rules",
    matched_keywords: Array.isArray(raw.matched_keywords)
      ? raw.matched_keywords.filter((item): item is string => typeof item === "string")
      : [],
    confidence: asFiniteNumber(raw.confidence),
  };
}

export function mergeParsedFields<T extends object>(
  current: T,
  parsed: Partial<T>,
  edited: ReadonlySet<keyof T & string>,
): T {
  const merged: T = { ...current };
  for (const key of Object.keys(parsed) as (keyof T & string)[]) {
    const value = parsed[key];
    if (value === undefined || edited.has(key)) continue;
    Object.assign(merged, { [key]: value });
  }
  return merged;
}

export type ParseStatus = "idle" | "parsing" | "ready" | "error";

export function useDebouncedParse(token: string, delayMs = 700) {
  const [status, setStatus] = useState<ParseStatus>("idle");
  const [result, setResult] = useState<ParsedReport | null>(null);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const controller = useRef<AbortController | null>(null);
  const requestId = useRef(0);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
    controller.current?.abort();
  }, []);

  const cancel = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    requestId.current += 1;
    controller.current?.abort();
    setStatus("idle");
    setError("");
  }, []);

  const schedule = useCallback((text: string, language: Locale) => {
    if (timer.current) clearTimeout(timer.current);
    requestId.current += 1;
    const id = requestId.current;
    controller.current?.abort();
    if (text.trim().length < 8) {
      timer.current = null;
      setStatus("idle");
      setError("");
      return;
    }
    timer.current = setTimeout(() => {
      timer.current = null;
      const abort = new AbortController();
      controller.current = abort;
      setStatus("parsing");
      setError("");
      void api<unknown>("/reports/parse", token, {
        method: "POST",
        body: JSON.stringify({ text, language }),
        signal: abort.signal,
      }).then((raw) => {
        if (id !== requestId.current) return;
        setResult(parseReportResponse(raw));
        setStatus("ready");
      }).catch((reason: unknown) => {
        if (id !== requestId.current || (reason instanceof Error && reason.name === "AbortError")) return;
        setError(reason instanceof Error ? reason.message : "Parse failed.");
        setStatus("error");
      });
    }, delayMs);
  }, [token, delayMs]);

  return { status, result, error, schedule, cancel };
}
