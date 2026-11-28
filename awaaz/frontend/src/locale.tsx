import { createContext, useContext } from "react";
import en from "./locales/en.json";
import hi from "./locales/hi.json";
import te from "./locales/te.json";
import type { Locale } from "./api";

const dictionaries: Record<Locale, Record<string, string>> = { en, hi, te };
type LocaleContextValue = { locale: Locale; setLocale: (locale: Locale) => void; t: (key: string) => string };
export const LocaleContext = createContext<LocaleContextValue>({
  locale: "en",
  setLocale: () => undefined,
  t: (key) => dictionaries.en[key] ?? key,
});
export const useLocale = () => useContext(LocaleContext);
