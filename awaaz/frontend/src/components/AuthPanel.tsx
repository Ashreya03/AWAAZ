import { useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api, ApiError, type AuthResult, type Locale, type Role, type User } from "../api";
import { useLocale } from "../locale";
import "./voice.css";

export type Session = { token: string; user: User };

export const SESSION_KEY = "awaaz-session-v2";
const LEGACY_SESSION_KEY = "awaaz-session";
const DEMO_PASSWORD = "Awaaz-demo-2026";

const languages: Locale[] = ["en", "hi", "te"];
const demoAccounts: { role: Role; username: string }[] = [
  { role: "citizen", username: "demo-citizen" },
  { role: "field_officer", username: "demo-field-water" },
  { role: "supervisor", username: "demo-supervisor-water" },
  { role: "district_admin", username: "demo-district-admin" },
];

type PublicConfig = { demo_mode: boolean; llm_enabled: boolean; upload_backend: "disk" | "db" };

function validSession(value: unknown): value is Session {
  if (typeof value !== "object" || value === null) return false;
  const session = value as Partial<Session>;
  return typeof session.token === "string" && session.token.length > 0
    && typeof session.user === "object" && session.user !== null
    && typeof session.user.id === "string" && session.user.id.length > 0;
}

export function writeSession(session: Session): void {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export function clearSession(): void {
  localStorage.removeItem(SESSION_KEY);
  sessionStorage.removeItem(LEGACY_SESSION_KEY);
}

export function readSession(): Session | null {
  try {
    const stored = localStorage.getItem(SESSION_KEY) ?? sessionStorage.getItem(LEGACY_SESSION_KEY);
    if (!stored) return null;
    const parsed: unknown = JSON.parse(stored);
    if (!validSession(parsed)) {
      clearSession();
      return null;
    }
    writeSession(parsed);
    sessionStorage.removeItem(LEGACY_SESSION_KEY);
    return parsed;
  } catch {
    clearSession();
    return null;
  }
}

function errorKey(status: number): string {
  if (status === 0) return "networkError";
  if (status === 401) return "sessionError";
  if (status === 403) return "permissionError";
  if (status === 409) return "conflictError";
  if (status === 413) return "fileTooLargeError";
  if (status === 422) return "invalidRequestError";
  if (status === 429) return "rateLimitError";
  if (status >= 500) return "serviceError";
  return "invalidRequestError";
}

function Field({ label, error, children }: { label: string; error?: string; children: ReactNode }) {
  return <label className="field"><span className="field-label">{label}</span>{children}{error && <small className="field-error">{error}</small>}</label>;
}

export function AuthPanel({ onAuth }: { onAuth: (result: AuthResult) => void }) {
  const { t, locale, setLocale } = useLocale();
  const [registering, setRegistering] = useState(false);
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState("");
  const config = useQuery({
    queryKey: ["public-config"],
    queryFn: () => api<PublicConfig>("/config/public"),
    retry: false,
    staleTime: Infinity,
  });
  const demoVisible = config.data?.demo_mode ?? true;

  const mutation = useMutation({
    mutationFn: (values: { identifier: string; password: string; name: string }) => {
      const body = registering
        ? { username: values.identifier, password: values.password, name: values.name, preferred_language: locale }
        : { username: values.identifier, password: values.password };
      return api<AuthResult>(registering ? "/auth/register" : "/auth/login", undefined, {
        method: "POST",
        body: JSON.stringify(body),
      });
    },
    onSuccess: onAuth,
    onError: (reason) => setNotice(t(errorKey(reason instanceof ApiError ? reason.status : 0))),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const schema = z.object({
      identifier: z.string().trim().min(3, { message: t("identifierValidation") }).max(64),
      password: z.string().min(registering ? 12 : 1, { message: registering ? t("passwordValidation") : t("passwordRequired") }).max(256),
      name: registering ? z.string().trim().min(2, { message: t("nameValidation") }).max(120) : z.string().optional(),
    });
    const parsed = schema.safeParse({ identifier, password, name });
    if (!parsed.success) {
      const next: Record<string, string> = {};
      for (const issue of parsed.error.issues) {
        const key = String(issue.path[0] ?? "");
        if (key && !next[key]) next[key] = issue.message;
      }
      setErrors(next);
      setNotice("");
      return;
    }
    setErrors({});
    setNotice("");
    mutation.mutate({ identifier: parsed.data.identifier, password: parsed.data.password, name: parsed.data.name ?? "" });
  };

  const demoLogin = (username: string) => {
    setErrors({});
    setNotice("");
    mutation.mutate({ identifier: username, password: DEMO_PASSWORD, name: "" });
  };

  return (
    <section className="login-layout">
      <div className="hero-panel">
        <div className="eyebrow"><span className="status-dot" /> {t("tagline")}</div>
        <h1>{t("loginTitle")}</h1>
        <p className="hero-copy">{t("loginBody")}</p>
        <div className="hero-steps" aria-label="AWAAZ workflow">
          <span><b>01</b>{t("speakHere")}</span><span className="step-arrow" aria-hidden="true">→</span>
          <span><b>02</b>{t("reviewCard")}</span><span className="step-arrow" aria-hidden="true">→</span>
          <span><b>03</b>{t("confirmFix")}</span>
        </div>
      </div>
      <div className="auth-card">
        <div className="card-kicker">{registering ? t("register") : t("login")}</div>
        <h2>{registering ? t("register") : t("login")}</h2>
        <form onSubmit={submit} className="stack-form" noValidate>
          {registering && <Field label={t("name")} error={errors.name}>
            <input autoComplete="name" value={name} onChange={(event) => setName(event.target.value)} />
          </Field>}
          <Field label={t("identifier")} error={errors.identifier}>
            <input autoComplete="username" inputMode="email" value={identifier} onChange={(event) => setIdentifier(event.target.value)} required />
          </Field>
          <Field label={t("password")} error={errors.password}>
            <input type="password" autoComplete={registering ? "new-password" : "current-password"} value={password} onChange={(event) => setPassword(event.target.value)} required />
          </Field>
          <Field label={t("preferredLanguage")}>
            <select value={locale} onChange={(event) => setLocale(event.target.value as Locale)}>
              {languages.map((language) => <option key={language} value={language}>{language === "en" ? "English" : language === "hi" ? "हिन्दी" : "తెలుగు"}</option>)}
            </select>
          </Field>
          {notice && <p className="error-banner" role="alert">{notice}</p>}
          <button className="button button-primary button-wide" disabled={mutation.isPending}>
            {mutation.isPending ? t("loading") : registering ? t("register") : t("login")}
          </button>
        </form>
        <button className="text-button" onClick={() => { setRegistering(!registering); setErrors({}); setNotice(""); }}>
          {registering ? t("login") : t("register")}
        </button>
        {demoVisible && <details className="demo-accounts">
          <summary>{t("demoAccounts")}</summary>
          <p className="muted">{t("demoAutoFill")}</p>
          <div className="demo-buttons">
            {demoAccounts.map((account) => (
              <button key={account.username} className="demo-button" onClick={() => demoLogin(account.username)} disabled={mutation.isPending}>
                <span>{t(account.role)}</span><b>{account.username.replace("demo-", "")}</b>
              </button>
            ))}
          </div>
        </details>}
      </div>
    </section>
  );
}

export function SignOutButton({ onSignOut }: { onSignOut: () => void }) {
  const { t } = useLocale();
  return <button className="button button-quiet" onClick={onSignOut}>{t("signOut")}</button>;
}
