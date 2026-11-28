import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, Navigate, Route, Routes, useNavigate, useParams } from "react-router-dom";
import {
  api,
  ApiError,
  type AuthResult,
  type Category,
  type Complaint,
  type ComplaintDetail as ComplaintData,
  type Locale,
  type Role,
  type User,
  uploadImages,
} from "./api";
import { LocaleContext, useLocale } from "./locale";
import {
  asFile,
  clearOwnerDrafts,
  deleteDraft,
  getDrafts,
  saveDraft,
  type DraftPayload,
  type OutboxItem,
} from "./outbox";

type Session = { token: string; user: User };
type SpeechResult = { transcript: string };
type RecognitionEvent = { results: ArrayLike<ArrayLike<SpeechResult>> };
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
type RecognitionConstructor = new () => Recognition;
type SpeechWindow = Window & {
  SpeechRecognition?: RecognitionConstructor;
  webkitSpeechRecognition?: RecognitionConstructor;
};

const localeCodes: Locale[] = ["en", "hi", "te"];
const demoAccounts: { role: Role; username: string }[] = [
  { role: "citizen", username: "demo-citizen" },
  { role: "field_officer", username: "demo-field-water" },
  { role: "supervisor", username: "demo-supervisor-water" },
  { role: "district_admin", username: "demo-district-admin" },
];

function readSession(): Session | null {
  try {
    const stored = sessionStorage.getItem("awaaz-session");
    return stored ? (JSON.parse(stored) as Session) : null;
  } catch {
    sessionStorage.removeItem("awaaz-session");
    return null;
  }
}

function statusKey(status: string): string {
  return `status_${status}`;
}

function translatedEvent(t: (key: string) => string, prefix: "event" | "notification", eventType: string): string {
  const key = `${prefix}_${eventType}`;
  const translated = t(key);
  return translated === key ? t(prefix === "event" ? "event_status" : "notificationUpdate") : translated;
}

function friendlyError(error: unknown, t: (key: string) => string): string {
  if (error instanceof ApiError) {
    const key = error.status === 0 ? "networkError"
      : error.status === 401 ? "sessionError"
        : error.status === 403 ? "permissionError"
          : error.status === 404 ? "notFoundError"
            : error.status === 409 ? "conflictError"
              : error.status === 413 ? "fileTooLargeError"
                : error.status === 422 ? "invalidRequestError"
                  : error.status === 429 ? "rateLimitError"
                    : error.status >= 500 ? "serviceError"
                      : "invalidRequestError";
    return t(key);
  }
  return t("error");
}

function labelForCategory(category: Category, locale: Locale): string {
  return category.labels[locale] ?? category.labels.en ?? category.slug;
}

function classifyKeywords(text: string, categories: Category[]) {
  const normalized = text.toLocaleLowerCase();
  const terms: Record<string, string[]> = {
    water: ["water", "pipe", "leak", "tap", "पानी", "जल", "नल", "नीరు", "పైప్", "లీక్", "కుళాయి"],
    roads: ["road", "pothole", "footpath", "street", "सड़क", "गड्ढा", "రోడ్డు", "గుంత"],
    sanitation: ["garbage", "waste", "toilet", "trash", "कचरा", "शौचालय", "చెత్త", "మరుగుదొడ్డి"],
    drainage: ["drain", "sewage", "flood", "नाली", "सीवेज", "కాలువ", "మురుగునీరు"],
    lighting: ["light", "electric", "power", "बत्ती", "बिजली", "దీపం", "విద్యుత్"],
    public_spaces: ["park", "shelter", "public building", "पार्क", "बस आश्रय", "పార్క్", "బస్ షెల్టర్"],
    environment: ["pollution", "tree", "noise", "प्रदूषण", "पेड़", "కాలుష్యం", "చెట్టు"],
  };
  const matches = Object.entries(terms)
    .map(([slug, words]) => ({ slug, count: words.filter((word) => normalized.includes(word)).length }))
    .filter((item) => item.count > 0)
    .sort((left, right) => right.count - left.count);
  const match = matches[0];
  if (!match || !categories.some((item) => !item.parent_id && item.slug === match.slug)) return null;
  return { slug: match.slug, matchCount: match.count };
}

function App() {
  const [session, setSession] = useState<Session | null>(readSession);
  const [appNotice, setAppNotice] = useState("");
  const [locale, setLocaleState] = useState<Locale>(() => {
    const saved = localStorage.getItem("awaaz-language");
    return localeCodes.includes(saved as Locale) ? (saved as Locale) : "en";
  });
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const setLocale = (next: Locale) => {
    setLocaleState(next);
    localStorage.setItem("awaaz-language", next);
    if (session) {
      void api<User>("/auth/language", session.token, {
        method: "PATCH",
        body: JSON.stringify({ preferred_language: next }),
      }).then((user) => {
        const updated = { ...session, user };
        sessionStorage.setItem("awaaz-session", JSON.stringify(updated));
        setSession(updated);
      }).catch((error: unknown) => {
        setAppNotice(error instanceof ApiError ? friendlyError(error, (key) => awaitlessLocale(locale)[key] ?? key) : awaitlessLocale(locale).languageSaveFailed);
      });
    }
  };

  useEffect(() => {
    if (!session) return;
    void api<User>("/auth/me", session.token)
      .then((user) => {
        const updated = { ...session, user };
        setSession(updated);
        setLocaleState(user.preferred_language);
        localStorage.setItem("awaaz-language", user.preferred_language);
      })
      .catch(() => {
        sessionStorage.removeItem("awaaz-session");
        setSession(null);
      });
  }, []);

  const onAuth = (result: AuthResult) => {
    const next = { token: result.access_token, user: result.user };
    sessionStorage.setItem("awaaz-session", JSON.stringify(next));
    setSession(next);
    setLocaleState(result.user.preferred_language);
    localStorage.setItem("awaaz-language", result.user.preferred_language);
    queryClient.clear();
    navigate("/");
  };

  const signOut = async () => {
    if (session) await clearOwnerDrafts(session.user.id);
    sessionStorage.removeItem("awaaz-session");
    setSession(null);
    queryClient.clear();
    navigate("/");
  };

  return (
    <LocaleContext.Provider value={{
      locale,
      setLocale,
      t: (key) => {
        const dictionary = locale === "hi"
          ? (awaitlessLocale("hi"))
          : locale === "te" ? awaitlessLocale("te") : awaitlessLocale("en");
        return dictionary[key] ?? awaitlessLocale("en")[key] ?? key;
      },
    }}>
      <a className="skip-link" href="#main">{awaitlessLocale(locale).skip}</a>
      <Header session={session} onSignOut={signOut} />
      {appNotice && <div className="app-notice" role="status">{appNotice}<button onClick={() => setAppNotice("")}>×</button></div>}
      <main id="main" className="page-shell">
        <Routes>
          <Route path="/login" element={session ? <Navigate to="/" replace /> : <Login onAuth={onAuth} />} />
          <Route path="/" element={session ? <Dashboard session={session} /> : <Login onAuth={onAuth} />} />
          <Route path="/complaints/:id" element={session ? <ComplaintPage session={session} /> : <Navigate to="/login" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <Footer />
    </LocaleContext.Provider>
  );
}

export default App;

function awaitlessLocale(locale: Locale): Record<string, string> {
  if (locale === "hi") return hindi;
  if (locale === "te") return telugu;
  return english;
}

import english from "./locales/en.json";
import hindi from "./locales/hi.json";
import telugu from "./locales/te.json";

function Header({ session, onSignOut }: { session: Session | null; onSignOut: () => void }) {
  const { locale, setLocale, t } = useLocale();
  const online = useNetworkStatus();
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [notificationError, setNotificationError] = useState("");
  const queryClient = useQueryClient();
  const notifications = useQuery({
    queryKey: ["notifications", session?.user.id],
    queryFn: () => api<{
      id: string;
      complaint_id: string | null;
      event_type: string;
      content: string;
      created_at: string;
      read_at: string | null;
    }[]>("/notifications", session?.token),
    enabled: !!session,
    refetchInterval: session ? 30000 : false,
  });
  const markRead = async (id: string) => {
    if (!session) return;
    try {
      await api(`/notifications/${id}/read`, session.token, { method: "PATCH" });
      await queryClient.invalidateQueries({ queryKey: ["notifications", session.user.id] });
    } catch (error) {
      setNotificationError(friendlyError(error, t));
    }
  };
  const unreadCount = notifications.data?.filter((item) => !item.read_at).length ?? 0;
  return (
    <header className="topbar">
      <Link to="/" className="brand" aria-label="AWAAZ home">
        <span className="brand-mark" aria-hidden="true">आ</span>
        <span><strong>AWAAZ</strong><small>{t("tagline")}</small></span>
      </Link>
      <div className="topbar-actions">
        <span className={`network-pill ${online ? "online" : "offline"}`} role="status">
          <span aria-hidden="true">●</span> {online ? t("online") : t("offline")}
        </span>
        <label className="language-control">
          <span className="sr-only">{t("preferredLanguage")}</span>
          <select value={locale} onChange={(event) => setLocale(event.target.value as Locale)} aria-label={t("preferredLanguage")}>
            <option value="en">English</option>
            <option value="hi">हिन्दी</option>
            <option value="te">తెలుగు</option>
          </select>
        </label>
        {session && <div className="notification-menu">
          <button className="button button-quiet notification-button" aria-expanded={notificationsOpen} aria-label={`${t("notifications")} (${unreadCount})`} onClick={() => setNotificationsOpen(!notificationsOpen)}>
            ♧ {t("notifications")} {unreadCount > 0 && <span className="notification-count">{unreadCount}</span>}
          </button>
          {notificationsOpen && <div className="notification-popover" role="region" aria-label={t("notifications")}>
            <strong>{t("notifications")}</strong>
            {notificationError && <p className="field-error" role="alert">{notificationError}</p>}
            {!notifications.data?.length && <p className="muted">{t("noNotifications")}</p>}
            {notifications.data?.slice(0, 8).map((item) => <div className={`notification-item ${item.read_at ? "" : "unread"}`} key={item.id}>
              {item.complaint_id
                ? <Link to={`/complaints/${item.complaint_id}`} onClick={() => void markRead(item.id)}>{translatedEvent(t, "notification", item.event_type)}</Link>
                : <span>{translatedEvent(t, "notification", item.event_type)}</span>}
              <small>{new Date(item.created_at).toLocaleString(locale)}</small>
            </div>)}
          </div>}
        </div>}
        {session && <button className="button button-quiet" onClick={onSignOut}>{t("signOut")}</button>}
      </div>
    </header>
  );
}

function useNetworkStatus() {
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  return online;
}

function Footer() {
  const { t } = useLocale();
  return <footer className="page-footer"><span>AWAAZ · {t("tagline")}</span><span>{t("privacy")}</span></footer>;
}

function Login({ onAuth }: { onAuth: (result: AuthResult) => void }) {
  const { t, locale } = useLocale();
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState("");
  const schema = z.object({
    username: z.string().min(3, { message: t("usernameValidation") }).max(64),
    password: z.string().min(registering ? 12 : 1, { message: registering ? t("passwordValidation") : t("passwordRequired") }).max(256),
    name: registering
      ? z.string().min(2, { message: t("nameValidation") }).max(120)
      : z.string().optional(),
  });
  const form = useForm<{ username: string; password: string; name?: string }>({
    resolver: zodResolver(schema),
    defaultValues: { username: "", password: "", name: "" },
  });
  const mutation = useMutation({
    mutationFn: async (values: { username: string; password: string; name?: string }) => {
      const path = registering ? "/auth/register" : "/auth/login";
      const body = registering
        ? { username: values.username, password: values.password, name: values.name, preferred_language: locale }
        : { username: values.username, password: values.password };
      return api<AuthResult>(path, undefined, { method: "POST", body: JSON.stringify(body) });
    },
    onSuccess: onAuth,
    onError: (reason) => setError(friendlyError(reason, t)),
  });
  const submit = form.handleSubmit((values) => {
    setError("");
    mutation.mutate(values);
  });

  const demoLogin = (username: string) => {
    setError("");
    mutation.mutate({ username, password: "Awaaz-demo-2026" });
  };

  return (
    <section className="login-layout">
      <div className="hero-panel">
        <div className="eyebrow"><span className="status-dot" /> {t("tagline")}</div>
        <h1>{t("loginTitle")}</h1>
        <p className="hero-copy">{t("loginBody")}</p>
        <div className="hero-steps" aria-label="AWAAZ workflow">
          <span><b>01</b>{t("newComplaint")}</span><span className="step-arrow" aria-hidden="true">→</span>
          <span><b>02</b>{t("operations")}</span><span className="step-arrow" aria-hidden="true">→</span>
          <span><b>03</b>{t("confirmFix")}</span>
        </div>
        <div className="demo-notice">
          <strong>{t("demo")}</strong>
          <p>{t("demoPass")} <code>Awaaz-demo-2026</code></p>
          <div className="demo-buttons">
            {demoAccounts.map((account) => (
              <button key={account.username} className="demo-button" onClick={() => demoLogin(account.username)}>
                <span>{t(account.role)}</span><b>{account.username.replace("demo-", "")}</b>
              </button>
            ))}
          </div>
          <p className="notice-muted">{t("attention")}</p>
        </div>
      </div>
      <div className="auth-card">
        <div className="card-kicker">{registering ? t("register") : t("login")}</div>
        <h2>{registering ? t("register") : t("login")}</h2>
        <form onSubmit={submit} className="stack-form">
          {registering && <Field label={t("name")} error={form.formState.errors.name?.message}>
            <input autoComplete="name" {...form.register("name")} required minLength={2} />
          </Field>}
          <Field label={t("username")} error={form.formState.errors.username?.message}>
            <input autoComplete="username" {...form.register("username")} required minLength={3} />
          </Field>
          <Field label={t("password")} error={form.formState.errors.password?.message}>
            <input type="password" autoComplete={registering ? "new-password" : "current-password"} {...form.register("password")} required minLength={registering ? 12 : 1} />
          </Field>
          {error && <ErrorBanner>{error}</ErrorBanner>}
          <button className="button button-primary button-wide" disabled={mutation.isPending}>
            {mutation.isPending ? t("loading") : registering ? t("register") : t("login")}
          </button>
        </form>
        <button className="text-button" onClick={() => { setRegistering(!registering); setError(""); }}>
          {registering ? t("login") : t("register")}
        </button>
      </div>
    </section>
  );
}

function Dashboard({ session }: { session: Session }) {
  const { t, locale } = useLocale();
  const citizen = session.user.role === "citizen";
  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: () => api<Category[]>("/categories", session.token),
  });
  const complaintsQuery = useQuery({
    queryKey: ["complaints", session.user.id],
    queryFn: () => api<Complaint[]>("/complaints", session.token),
  });
  const draftsQuery = useQuery({
    queryKey: ["outbox", session.user.id],
    queryFn: () => getDrafts(session.user.id),
    enabled: citizen,
  });
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [retryMessage, setRetryMessage] = useState("");
  const queryClient = useQueryClient();
  const categories = categoriesQuery.data ?? [];
  const complaints = complaintsQuery.data ?? [];

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["complaints", session.user.id] }),
      queryClient.invalidateQueries({ queryKey: ["outbox", session.user.id] }),
    ]);
  };

  const retryItem = async (item: OutboxItem) => {
    if (!isOnline) {
      setRetryMessage(t("offline"));
      return;
    }
    try {
      let complaintId = item.complaintId;
      let reference = item.reference;
      if (!complaintId) {
        const created = await api<Complaint>("/complaints", session.token, {
          method: "POST",
          body: JSON.stringify(item.payload),
        });
        complaintId = created.id;
        reference = created.reference;
        item = { ...item, complaintId, reference };
        await saveDraft(item);
      }
      if (item.images.length) {
        await uploadImages(complaintId, item.images.map(asFile), session.token, "photo", () => undefined);
      }
      await deleteDraft(item.id);
      setRetryMessage(`${t("submitted")}: ${reference}`);
      await refresh();
    } catch (reason) {
      setRetryMessage(friendlyError(reason, t));
      await refresh();
    }
  };

  useEffect(() => {
    const update = () => setIsOnline(navigator.onLine);
    const retry = () => {
      void getDrafts(session.user.id).then((items) => {
        for (const item of items) void retryItem(item);
      });
    };
    window.addEventListener("online", update);
    window.addEventListener("online", retry);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("online", retry);
      window.removeEventListener("offline", update);
    };
  }, [session.token, session.user.id, isOnline]);

  const openCount = complaints.filter((item) => !["verified", "closed"].includes(item.status)).length;
  const body = session.user.role === "district_admin"
    ? <AdminOverview session={session} complaints={complaints} />
    : null;

  return (
    <div className="dashboard">
      <section className="welcome-row">
        <div>
          <div className="eyebrow">{session.user.role === "citizen" ? t("citizen") : t("operations")}</div>
          <h1>{session.user.role === "citizen" ? `${t("home")}, ${session.user.display_name}` : `${t("operations")}, ${session.user.display_name}`}</h1>
          <p className="muted">{session.user.role === "citizen" ? t("loginBody") : t("operationsScope")}</p>
        </div>
        <div className="metric-card"><span>{citizen ? t("openCases") : t("openCases")}</span><strong>{openCount}</strong></div>
      </section>

      {session.user.role === "district_admin" && <>
        {body}
        <AdminConfigPanel session={session} categories={categories} onChanged={refresh} />
      </>}

      {citizen && (
        <>
          <ComplaintForm session={session} categories={categories} onSubmitted={refresh} />
          <section className="panel outbox-panel">
            <div className="section-heading"><div><div className="eyebrow">{t("outbox")}</div><h2>{t("outbox")}</h2></div><span className="count-chip">{draftsQuery.data?.length ?? 0}</span></div>
            {retryMessage && <p className="inline-message" role="status">{retryMessage}</p>}
            {!draftsQuery.data?.length && <p className="muted">{t("empty")}</p>}
            {draftsQuery.data?.map((draft) => (
              <div className="outbox-item" key={draft.id}>
                <div><strong>{draft.reference ? `${t("reference")}: ${draft.reference}` : t("queued")}</strong><p>{draft.payload.title}</p></div>
                <div className="outbox-actions">
                  <button className="button button-small" onClick={() => void retryItem(draft)}>{t("retry")}</button>
                  <button className="text-button danger-text" onClick={() => void deleteDraft(draft.id).then(refresh)}>{t("deleteDraft")}</button>
                </div>
              </div>
            ))}
          </section>
        </>
      )}

      <section className="panel">
        <div className="section-heading">
          <div><div className="eyebrow">{citizen ? t("home") : t("operations")}</div><h2>{citizen ? t("home") : session.user.role === "field_officer" ? t("field_officer") : session.user.role === "supervisor" ? t("supervisor") : t("district_admin")}</h2></div>
          <span className="count-chip">{complaints.length}</span>
        </div>
        {complaintsQuery.isLoading && <p>{t("loading")}</p>}
        {complaintsQuery.isError && <ErrorBanner>{t("error")}</ErrorBanner>}
        {!complaintsQuery.isLoading && complaints.length === 0 && <p className="muted">{t("empty")}</p>}
        <div className="complaint-list">
          {complaints.map((item) => (
            <Link to={`/complaints/${item.id}`} className="complaint-row" key={item.id}>
              <div className="case-icon" aria-hidden="true">{item.category_slug.slice(0, 1).toUpperCase()}</div>
              <div className="case-main">
                <div className="case-title-line"><strong>{item.title}</strong>{item.reference.includes("-SIM-") && <span className="sim-tag">{t("simulated")}</span>}</div>
                <div className="case-meta"><span>{item.reference}</span><span>{item.location_text}</span><span>{new Date(item.updated_at).toLocaleDateString(locale)}</span></div>
              </div>
              <span className={`status-badge status-${item.status}`}>{t(statusKey(item.status))}</span>
              <span className="row-chevron" aria-hidden="true">›</span>
            </Link>
          ))}
        </div>
      </section>
      {citizen && <ResourceLinks session={session} />}
    </div>
  );
}

function ComplaintForm({
  session,
  categories,
  onSubmitted,
}: {
  session: Session;
  categories: Category[];
  onSubmitted: () => Promise<void>;
}) {
  const { t, locale } = useLocale();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [transcript, setTranscript] = useState("");
  const [categorySlug, setCategorySlug] = useState("");
  const [subcategorySlug, setSubcategorySlug] = useState("");
  const [priority, setPriority] = useState("normal");
  const [locationText, setLocationText] = useState("");
  const [jurisdictionId, setJurisdictionId] = useState("");
  const [locality, setLocality] = useState("");
  const [ward, setWard] = useState("");
  const [village, setVillage] = useState("");
  const [panchayat, setPanchayat] = useState("");
  const [municipality, setMunicipality] = useState("");
  const [district, setDistrict] = useState("");
  const [stateName, setStateName] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [affectedCount, setAffectedCount] = useState("");
  const [latitude, setLatitude] = useState<number | null>(null);
  const [longitude, setLongitude] = useState<number | null>(null);
  const [safety, setSafety] = useState<string[]>([]);
  const [files, setFiles] = useState<File[]>([]);
  const [reviewed, setReviewed] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [progress, setProgress] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<Recognition | null>(null);
  const roots = categories.filter((category) => !category.parent_id);
  const children = categories.filter((category) => category.parent_id === roots.find((item) => item.slug === categorySlug)?.id);
  const heuristic = useMemo(
    () => classifyKeywords(`${title} ${description} ${transcript}`, roots),
    [title, description, transcript, categories],
  );
  const queryClient = useQueryClient();
  const jurisdictionsQuery = useQuery({
    queryKey: ["jurisdictions"],
    queryFn: () => api<{ id: string; name: string; district: string; state_name: string }[]>("/jurisdictions", session.token),
  });

  useEffect(() => {
    if (!categorySlug && roots.length) setCategorySlug(roots.find((item) => item.slug === "water")?.slug ?? roots[0].slug);
  }, [roots, categorySlug]);

  const dictate = () => {
    const browser = window as SpeechWindow;
    const RecognitionAPI = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
    if (!RecognitionAPI) {
      setError(t("speechUnavailable"));
      return;
    }
    try {
      const recognition = new RecognitionAPI();
      recognitionRef.current = recognition;
      recognition.lang = locale === "hi" ? "hi-IN" : locale === "te" ? "te-IN" : "en-IN";
      recognition.continuous = true;
      recognition.interimResults = false;
      recognition.onresult = (event) => {
        const result = event.results[event.results.length - 1];
        if (result?.[0]?.transcript) {
          setTranscript((existing) => `${existing}${existing ? " " : ""}${result[0].transcript}`.trim());
        }
      };
      recognition.onerror = () => {
        setError(t("micError"));
        setListening(false);
      };
      recognition.onend = () => {
        recognitionRef.current = null;
        setListening(false);
      };
      setError("");
      setListening(true);
      recognition.start();
    } catch {
      setListening(false);
      setError(t("micError"));
    }
  };

  const speakInstructions = () => {
    if (!("speechSynthesis" in window)) {
      setMessage(t("speechUnavailable"));
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(`${t("newComplaint")}. ${t("description")}. ${t("location")}.`);
    utterance.lang = locale === "hi" ? "hi-IN" : locale === "te" ? "te-IN" : "en-IN";
    window.speechSynthesis.speak(utterance);
  };

  const askLocation = () => {
    setError("");
    if (!navigator.geolocation) {
      setError(t("error"));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLatitude(position.coords.latitude);
        setLongitude(position.coords.longitude);
        setMessage(`${position.coords.latitude.toFixed(5)}, ${position.coords.longitude.toFixed(5)}`);
      },
      () => setError(t("error")),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 },
    );
  };

  const payload = (): DraftPayload => ({
    idempotency_key: crypto.randomUUID(),
    title: title.trim(),
    description: description.trim(),
    transcript: transcript.trim(),
    language: locale,
    category_slug: categorySlug,
    subcategory_slug: subcategorySlug || `${categorySlug}.other`,
    priority,
    safety_flags: safety,
    affected_count: affectedCount ? Number(affectedCount) : null,
    location_text: locationText.trim(),
    jurisdiction_id: jurisdictionId || null,
    locality: locality.trim(),
    ward: ward.trim(),
    village: village.trim(),
    panchayat: panchayat.trim(),
    municipality: municipality.trim(),
    district: district.trim(),
    state_name: stateName.trim(),
    postal_code: postalCode.trim(),
    latitude,
    longitude,
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!reviewed) {
      setError(t("confirmReview"));
      return;
    }
    if (files.length > 5 || files.some((file) => file.size > 12 * 1024 * 1024)) {
      setError(t("photoHelp"));
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    const submission = payload();
    const item: OutboxItem = {
      id: submission.idempotency_key,
      owner: session.user.id,
      payload: submission,
      images: files.map((file) => ({ name: file.name, type: file.type, blob: file })),
      queuedAt: Date.now(),
    };
    try {
      if (!navigator.onLine) throw new ApiError(t("offline"), 0);
      const complaint = await api<Complaint>("/complaints", session.token, {
        method: "POST",
        body: JSON.stringify(submission),
      });
      if (files.length) {
        try {
          setProgress(0);
          await uploadImages(complaint.id, files, session.token, "photo", setProgress);
        } catch {
          await saveDraft({ ...item, complaintId: complaint.id, reference: complaint.reference });
          setMessage(`${t("uploadError")} ${t("reference")}: ${complaint.reference}`);
          await queryClient.invalidateQueries({ queryKey: ["outbox", session.user.id] });
          await onSubmitted();
          return;
        }
      }
      setMessage(`${t("submitted")} · ${t("reference")}: ${complaint.reference}`);
      setTitle("");
      setDescription("");
      setTranscript("");
      setFiles([]);
      setReviewed(false);
      setLocationText("");
      setJurisdictionId("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["complaints", session.user.id] }),
        onSubmitted(),
      ]);
    } catch (reason) {
      if (reason instanceof ApiError && (reason.status === 0 || reason.status >= 500)) {
        try {
          await saveDraft(item);
          setMessage(`${t("queued")}. ${t("reference")} —`);
          await queryClient.invalidateQueries({ queryKey: ["outbox", session.user.id] });
        } catch {
          setError(t("error"));
        }
      } else {
        setError(friendlyError(reason, t));
      }
    } finally {
      setBusy(false);
      setProgress(null);
    }
  };

  const toggleSafety = (flag: string, checked: boolean) => {
    setSafety((current) => checked ? [...new Set([...current, flag])] : current.filter((value) => value !== flag));
  };
  const applyCategorySuggestion = () => {
    if (!heuristic) return;
    setCategorySlug(heuristic.slug);
    setSubcategorySlug("");
  };

  return (
    <section className="panel create-panel">
      <div className="section-heading">
        <div><div className="eyebrow">{t("citizen")}</div><h2>{t("newComplaint")}</h2></div>
        <button type="button" className="button button-quiet" onClick={speakInstructions} aria-label={t("speak")}>◖ {t("speak")}</button>
      </div>
      <p className="muted">{t("noAudio")}</p>
      <form className="complaint-form" onSubmit={submit}>
        <div className="voice-panel">
          <div className="voice-icon" aria-hidden="true">◉</div>
          <div className="voice-copy"><strong>{t("transcript")}</strong><span>{t("speechProvider")}</span></div>
          <button type="button" className={`button ${listening ? "button-danger" : "button-accent"}`} onClick={() => {
            if (listening) {
              recognitionRef.current?.stop();
              setListening(false);
            } else dictate();
          }}>{listening ? t("stop") : t("dictate")}</button>
        </div>
        {listening && <p className="inline-message" role="status">{t("recording")}</p>}
        <Field label={t("title")}>
          <input value={title} onChange={(event) => setTitle(event.target.value)} minLength={8} maxLength={180} required />
        </Field>
        <Field label={t("description")}>
          <textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={3} maxLength={10000} />
        </Field>
        <Field label={t("transcript")}>
          <textarea value={transcript} onChange={(event) => setTranscript(event.target.value)} rows={4} maxLength={10000} placeholder={t("transcript")} />
        </Field>
        {heuristic && <div className="heuristic-card">
          <div><strong>{t("heuristicSuggestion")}</strong><p>{t("heuristicLimits")}</p></div>
          <span>{labelForCategory(roots.find((item) => item.slug === heuristic.slug)!, locale)} · {t("keywordMatches")}: {heuristic.matchCount}</span>
          <button type="button" className="button button-small" onClick={applyCategorySuggestion}>{t("useSuggestion")}</button>
        </div>}
        <div className="missing-info-note"><strong>{t("missingInfo")}</strong><span>{!title.trim() ? t("title") : ""}{!title.trim() && !locationText.trim() ? " · " : ""}{!locationText.trim() ? t("location") : ""}{title.trim() && locationText.trim() ? t("none") : ""}</span><small>{t("nextStepNote")}</small></div>
        <div className="field-grid">
          <Field label={t("category")}>
            <select value={categorySlug} onChange={(event) => { setCategorySlug(event.target.value); setSubcategorySlug(""); }} required>
              {roots.map((category) => <option key={category.id} value={category.slug}>{labelForCategory(category, locale)}</option>)}
            </select>
          </Field>
          <Field label={t("subcategory")}>
            <select value={subcategorySlug} onChange={(event) => setSubcategorySlug(event.target.value)}>
              <option value="">{t("subcategory")} —</option>
              {children.map((category) => <option key={category.id} value={category.slug}>{labelForCategory(category, locale)}</option>)}
            </select>
          </Field>
          <Field label={t("priority")}>
            <select value={priority} onChange={(event) => setPriority(event.target.value)}>
              <option value="low">{t("low")}</option><option value="normal">{t("normal")}</option><option value="high">{t("high")}</option>
            </select>
          </Field>
          <Field label={t("affectedCount")}>
            <input type="number" min="1" max="1000000" value={affectedCount} onChange={(event) => setAffectedCount(event.target.value)} inputMode="numeric" />
          </Field>
        </div>
        <div className="field-grid">
          <Field label={t("jurisdiction")}>
            <select value={jurisdictionId} onChange={(event) => {
              const selected = jurisdictionsQuery.data?.find((item) => item.id === event.target.value);
              setJurisdictionId(event.target.value);
              if (selected) {
                setDistrict(selected.district);
                setStateName(selected.state_name);
              }
            }}>
              <option value="">{t("jurisdiction")} —</option>
              {jurisdictionsQuery.data?.map((item) => <option value={item.id} key={item.id}>{item.name} · {item.district}</option>)}
            </select>
          </Field>
          <Field label={t("location")}><input value={locationText} onChange={(event) => setLocationText(event.target.value)} required minLength={3} maxLength={240} /></Field>
          <Field label={t("locality")}><input value={locality} onChange={(event) => setLocality(event.target.value)} /></Field>
          <Field label={t("ward")}><input value={ward} onChange={(event) => setWard(event.target.value)} /></Field>
          <Field label={t("village")}><input value={village} onChange={(event) => setVillage(event.target.value)} /></Field>
          <Field label={t("panchayat")}><input value={panchayat} onChange={(event) => setPanchayat(event.target.value)} /></Field>
          <Field label={t("municipality")}><input value={municipality} onChange={(event) => setMunicipality(event.target.value)} /></Field>
          <Field label={t("district")}><input value={district} onChange={(event) => setDistrict(event.target.value)} /></Field>
          <Field label={t("state")}><input value={stateName} onChange={(event) => setStateName(event.target.value)} /></Field>
          <Field label={t("postal")}><input value={postalCode} onChange={(event) => setPostalCode(event.target.value)} maxLength={16} inputMode="numeric" /></Field>
        </div>
        <div className="location-tools"><p>{t("gpsNote")}</p><button type="button" className="button button-small" onClick={askLocation}>{t("gps")}</button>{latitude !== null && <span className="coordinate-pill">{latitude.toFixed(5)}, {longitude?.toFixed(5)}</span>}</div>
        <fieldset className="safety-fieldset">
          <legend>{t("safety")}</legend>
          <label className="check-label"><input type="checkbox" checked={safety.includes("immediate_hazard")} onChange={(event) => toggleSafety("immediate_hazard", event.target.checked)} />{t("safetyHazard")}</label>
          <label className="check-label"><input type="checkbox" checked={safety.includes("people_at_risk")} onChange={(event) => toggleSafety("people_at_risk", event.target.checked)} />{t("safetyPeople")}</label>
        </fieldset>
        <Field label={t("photos")} help={t("photoHelp")}>
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple capture="environment" onChange={(event) => setFiles(Array.from(event.target.files ?? []).slice(0, 5))} />
          {!!files.length && <span className="file-list">{files.map((file) => file.name).join(" · ")}</span>}
        </Field>
        <div className="review-box">
          <strong>{t("review")}</strong>
          <p>{title || t("title")} · {roots.find((item) => item.slug === categorySlug) ? labelForCategory(roots.find((item) => item.slug === categorySlug)!, locale) : ""} · {locationText || t("location")}</p>
          {transcript && <blockquote>{transcript}</blockquote>}
          <label className="check-label"><input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} />{t("confirmReview")}</label>
        </div>
        {error && <ErrorBanner>{error}</ErrorBanner>}
        {message && <p className="inline-message" role="status">{message}</p>}
        {progress !== null && <div className="upload-progress"><span>{t("uploading")} · {progress}%</span><progress max="100" value={progress} /></div>}
        <button className="button button-primary button-wide" disabled={busy || categories.length === 0}>
          {busy ? t("submitting") : t("submit")}
        </button>
      </form>
    </section>
  );
}

function ComplaintPage({ session }: { session: Session }) {
  const { id } = useParams();
  const { t, locale } = useLocale();
  const queryClient = useQueryClient();
  const [error, setError] = useState("");
  const detailQuery = useQuery({
    queryKey: ["complaint", id, session.user.id],
    queryFn: () => api<ComplaintData>(`/complaints/${encodeURIComponent(id ?? "")}`, session.token),
    enabled: !!id,
  });
  const workQuery = useQuery({
    queryKey: ["complaint-work", id, session.user.id],
    queryFn: () => api<{
      plans: { id: string; work_type: string; team: string; materials: string; equipment: string; dependencies: string; expected_end: string | null; approval_status: string; approval_note: string; created_at: string }[];
      records: { id: string; kind: string; summary: string; details: string; delay_reason: string | null; next_action: string; created_at: string }[];
    }>(`/complaints/${encodeURIComponent(id ?? "")}/work`, session.token),
    enabled: !!id,
  });
  const departmentsQuery = useQuery({
    queryKey: ["departments"],
    queryFn: () => api<{ id: string; name: string }[]>("/departments", session.token),
    enabled: session.user.role === "district_admin",
  });
  const officersQuery = useQuery({
    queryKey: ["officers", session.user.department_id],
    queryFn: () => api<{ id: string; display_name: string; department_id: string }[]>("/staff/officers", session.token),
    enabled: session.user.role === "supervisor" || session.user.role === "district_admin",
  });
  const detail = detailQuery.data;
  const complaint = detail?.complaint;

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["complaint", id, session.user.id] }),
      queryClient.invalidateQueries({ queryKey: ["complaint-work", id, session.user.id] }),
      queryClient.invalidateQueries({ queryKey: ["complaints", session.user.id] }),
    ]);
  };

  const perform = async (path: string, method: string, body?: unknown) => {
    setError("");
    try {
      await api(path, session.token, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
      await refresh();
    } catch (reason) {
      setError(friendlyError(reason, t));
    }
  };

  if (detailQuery.isLoading) return <p className="loading-view">{t("loading")}</p>;
  if (detailQuery.isError || !detail || !complaint) return <ErrorBanner>{t("error")}</ErrorBanner>;

  const citizen = session.user.role === "citizen";
  const staff = ["field_officer", "supervisor", "district_admin"].includes(session.user.role);
  const assignedOfficer = session.user.role === "field_officer" && complaint.assigned_to === session.user.id;

  return (
    <article className="case-page">
      <Link className="back-link" to="/">← {t(citizen ? "home" : "operations")}</Link>
      {complaint.reference.includes("-SIM-") && <div className="sim-warning"><strong>{t("simulated")}</strong> · {t("attention")}</div>}
      <section className="case-hero panel">
        <div className="case-hero-top">
          <div><div className="eyebrow">{complaint.reference}</div><h1>{complaint.title}</h1></div>
          <span className={`status-badge status-${complaint.status}`}>{t(statusKey(complaint.status))}</span>
        </div>
        <p className="case-location">⌖ {complaint.location_text}</p>
        <div className="case-chip-row">
          <span className="count-chip">{complaint.category_slug} · {complaint.subcategory_slug}</span>
          <span className="count-chip">{t(`priority_${complaint.priority}`)}</span>
          {complaint.affected_count && <span className="count-chip">{complaint.affected_count} {t("affected")}</span>}
          {complaint.department_id && <span className="count-chip">{t("department")}: {complaint.department_id.slice(0, 8)}</span>}
        </div>
        {complaint.routing_state === "human_review" && <div className="routing-alert"><strong>{t("status_routing_review")}</strong><p>{t("routingReview")}</p><p>{complaint.authority_decision}</p></div>}
        {complaint.authority_decision && complaint.routing_state !== "human_review" && <p className="routing-note">{complaint.authority_decision}</p>}
        <div className="case-originals">
          <div><span>{t("descriptionLabel")}</span><p>{complaint.original_description || t("noDetails")}</p></div>
          {complaint.original_transcript && <div><span>{t("transcript")}</span><p>{complaint.original_transcript}</p></div>}
        </div>
        <div className="case-originals">
          <div><span>{t("location")}</span><p>{[complaint.locality, complaint.ward, complaint.village, complaint.panchayat, complaint.municipality, complaint.district, complaint.state_name, complaint.postal_code].filter(Boolean).join(" · ") || complaint.location_text}</p></div>
          {complaint.latitude !== null && complaint.longitude !== null &&           <div><span>{t("userProvidedGps")}</span><p>{complaint.latitude.toFixed(5)}, {complaint.longitude.toFixed(5)}</p></div>}
        </div>
        {complaint.safety_flags.length > 0 && <p className="safety-callout">{t("safety")}: {complaint.safety_flags.join(", ")}</p>}
      </section>

      {error && <ErrorBanner>{error}</ErrorBanner>}
      {staff && complaint.status === "assigned" && assignedOfficer && <button className="button button-primary" onClick={() => void perform(`/complaints/${complaint.id}/status`, "PATCH", { status: "acknowledged", message: t("acknowledge") })}>{t("acknowledge")}</button>}
      {staff && (
        <StaffActions session={session} complaint={complaint} onDone={refresh} onError={setError} />
      )}
      {workQuery.data && <WorkPlansPanel session={session} plans={workQuery.data.plans} onDone={refresh} onError={setError} />}
      {session.user.role === "district_admin" && complaint.routing_state === "human_review" && (
        <RoutingPanel session={session} complaint={complaint} departments={departmentsQuery.data ?? []} onDone={refresh} onError={setError} />
      )}
      {session.user.role === "district_admin" && complaint.status === "verified" && <button className="button button-primary" onClick={() => void perform(`/complaints/${complaint.id}/status`, "PATCH", { status: "closed", message: t("closedByDistrict") })}>{t("closeCase")}</button>}
      {(session.user.role === "supervisor" || session.user.role === "district_admin") && (
        <AssignmentPanel session={session} complaint={complaint} officers={officersQuery.data ?? []} onDone={refresh} onError={setError} />
      )}
      {citizen && complaint.status === "awaiting_citizen" && (
        <ResolutionPanel session={session} complaint={complaint} onDone={refresh} onError={setError} />
      )}
      {citizen && !["verified", "closed"].includes(complaint.status) && (
        <EscalationPanel session={session} complaint={complaint} onDone={refresh} onError={setError} />
      )}

      <div className="case-two-column">
        <section className="panel">
          <div className="section-heading"><div><div className="eyebrow">{t("timeline")}</div><h2>{t("timeline")}</h2></div></div>
          <ol className="timeline">
            {detail.events.map((event) => <li key={event.id}>
              <span className="timeline-dot" />
              <div><strong>{translatedEvent(t, "event", event.event_type)}</strong><p>{event.message}</p><small>{new Date(event.created_at).toLocaleString(locale)} · {t(event.actor_role)}</small></div>
            </li>)}
          </ol>
        </section>
        <EvidencePanel session={session} detail={detail} onDone={refresh} />
      </div>
    </article>
  );
}

function StaffActions({
  session,
  complaint,
  onDone,
  onError,
}: {
  session: Session;
  complaint: Complaint;
  onDone: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const { t } = useLocale();
  const [notes, setNotes] = useState("");
  const [delayReason, setDelayReason] = useState("");
  const [nextAction, setNextAction] = useState("");
  const [workType, setWorkType] = useState("");
  const [materials, setMaterials] = useState("");
  const [completionDescription, setCompletionDescription] = useState("");
  const [remaining, setRemaining] = useState("");
  const [resourceReason, setResourceReason] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const assigned = session.user.role !== "field_officer" || complaint.assigned_to === session.user.id;
  if (!assigned) return null;

  const record = async (kind: string, summary: string, details = "", reason?: string, action?: string) => {
    try {
      await api(`/complaints/${complaint.id}/work-records`, session.token, {
        method: "POST",
        body: JSON.stringify({ kind, summary, details, delay_reason: reason, next_action: action }),
      });
      setNotes("");
      setDelayReason("");
      setNextAction("");
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };
  const upload = async (type: string) => {
    if (!files.length) {
      onError(t("completionPhotos"));
      return false;
    }
    setUploading(true);
    try {
      await uploadImages(complaint.id, files, session.token, type, () => undefined);
      setFiles([]);
      return true;
    } catch (error) {
      onError(friendlyError(error, t));
      return false;
    } finally {
      setUploading(false);
      await onDone();
    }
  };
  const setProgress = async () => {
    await record("progress", notes.trim() || t("startWork"), notes.trim());
  };
  const createPlan = async () => {
    try {
      await api(`/complaints/${complaint.id}/work-plan`, session.token, {
        method: "POST",
        body: JSON.stringify({ work_type: workType, team: "", materials }),
      });
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };
  const submitCompletion = async () => {
    if (!(await upload("completion"))) return;
    try {
      await api(`/complaints/${complaint.id}/completion`, session.token, {
        method: "POST",
        body: JSON.stringify({ description: completionDescription, remaining_issues: remaining }),
      });
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };

  return (
    <section className="panel staff-panel">
      <div className="eyebrow">{t("operations")}</div><h2>{t(session.user.role)}</h2>
      <div className="action-grid">
        {["acknowledged", "inspection_pending"].includes(complaint.status) && <>
          <div className="action-card"><h3>{t("inspection")}</h3><Field label={t("inspectionNotes")}><textarea rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} required /></Field>
            <Field label={t("inspectionPhotos")}><input type="file" accept="image/jpeg,image/png,image/webp" multiple capture="environment" onChange={(event) => setFiles(Array.from(event.target.files ?? []).slice(0, 5))} /></Field>
            <button className="button button-primary" onClick={async () => { if (files.length && !(await upload("inspection"))) return; await record("inspection", notes.trim() || t("inspection"), notes.trim()); }}>{t("inspection")}</button>
          </div>
        </>}
        {["inspected", "planned", "delayed", "resource_wait"].includes(complaint.status) && <>
          <div className="action-card"><h3>{t("workPlan")}</h3><Field label={t("planType")}><input value={workType} onChange={(event) => setWorkType(event.target.value)} required /></Field><Field label={t("materials")}><textarea value={materials} onChange={(event) => setMaterials(event.target.value)} rows={2} /></Field><p className="muted">{t("noAllocation")}</p><button className="button" disabled={workType.trim().length < 3} onClick={() => void createPlan()}>{t("workPlan")}</button></div>
          <div className="action-card"><h3>{t("progress")}</h3><Field label={t("progress")}><textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={3} /></Field><button className="button button-accent" onClick={() => void setProgress()}>{t("startWork")}</button></div>
        </>}
        {["in_progress", "planned", "delayed", "resource_wait"].includes(complaint.status) && <>
          <div className="action-card"><h3>{t("delay")}</h3><Field label={t("delayReason")}><select value={delayReason} onChange={(event) => setDelayReason(event.target.value)}><option value="">—</option><option value="materials">{t("reason_materials")}</option><option value="weather">{t("reason_weather")}</option><option value="access">{t("reason_access")}</option><option value="staffing">{t("reason_staffing")}</option><option value="other">{t("reason_other")}</option></select></Field><Field label={t("nextAction")}><textarea value={nextAction} onChange={(event) => setNextAction(event.target.value)} rows={2} /></Field><button className="button" onClick={() => void record("delay", `${t("delay")}: ${t(`reason_${delayReason}`)}`, notes, delayReason, nextAction)} disabled={!delayReason || nextAction.trim().length < 3}>{t("delay")}</button></div>
          <div className="action-card"><h3>{t("completion")}</h3><Field label={t("completionDescription")}><textarea value={completionDescription} onChange={(event) => setCompletionDescription(event.target.value)} rows={3} /></Field><Field label={t("remainingIssues")}><textarea value={remaining} onChange={(event) => setRemaining(event.target.value)} rows={2} /></Field><Field label={t("completionPhotos")}><input type="file" accept="image/jpeg,image/png,image/webp" multiple capture="environment" onChange={(event) => setFiles(Array.from(event.target.files ?? []).slice(0, 5))} /></Field><button className="button button-primary" disabled={uploading || completionDescription.trim().length < 8} onClick={() => void submitCompletion()}>{t("completion")}</button></div>
        </>}
        {["inspected", "planned", "in_progress", "delayed"].includes(complaint.status) && <div className="action-card">
          <h3>{t("resourceRequest")}</h3>
          <Field label={t("resourceRequest")}><textarea value={resourceReason} onChange={(event) => setResourceReason(event.target.value)} rows={2} /></Field>
          <p className="muted">{t("noAllocation")}</p>
          <button className="button" disabled={resourceReason.trim().length < 5} onClick={() => void record("resource_request", resourceReason.trim(), resourceReason.trim())}>{t("resourceRequest")}</button>
        </div>}
      </div>
    </section>
  );
}

function WorkPlansPanel({
  session,
  plans,
  onDone,
  onError,
}: {
  session: Session;
  plans: { id: string; work_type: string; team: string; materials: string; equipment: string; dependencies: string; expected_end: string | null; approval_status: string; approval_note: string; created_at: string }[];
  onDone: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const { t } = useLocale();
  const [reason, setReason] = useState("");
  if (!plans.length) return null;
  const review = async (id: string, decision: "approved" | "forwarded" | "rejected") => {
    try {
      await api(`/work-plans/${id}/decision`, session.token, {
        method: "POST",
        body: JSON.stringify({ decision, reason }),
      });
      setReason("");
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };
  const canReview = session.user.role === "supervisor" || session.user.role === "district_admin";
  return <section className="panel work-plan-list">
    <div className="eyebrow">{t("workPlan")}</div><h2>{t("workPlan")}</h2>
    {plans.map((plan) => <div className="work-plan-row" key={plan.id}>
      <div><strong>{plan.work_type}</strong><span>{t(`plan_${plan.approval_status}`)}</span><p>{plan.materials || t("noDetails")}</p>{plan.expected_end && <small>{t("expectedEnd")}: {new Date(plan.expected_end).toLocaleDateString()}</small>}{plan.approval_note && <p>{plan.approval_note}</p>}</div>
      {canReview && plan.approval_status === "pending" && <div className="work-plan-review">
        <Field label={t("reviewReason")}><input value={reason} onChange={(event) => setReason(event.target.value)} /></Field>
        <div className="button-row"><button className="button button-small button-primary" disabled={reason.trim().length < 5} onClick={() => void review(plan.id, "approved")}>{t("approvePlan")}</button><button className="button button-small" disabled={reason.trim().length < 5} onClick={() => void review(plan.id, "forwarded")}>{t("forwardPlan")}</button><button className="button button-small button-danger" disabled={reason.trim().length < 5} onClick={() => void review(plan.id, "rejected")}>{t("rejectPlan")}</button></div>
      </div>}
    </div>)}
  </section>;
}

function RoutingPanel({
  session,
  complaint,
  departments,
  onDone,
  onError,
}: {
  session: Session;
  complaint: Complaint;
  departments: { id: string; name: string }[];
  onDone: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const { t } = useLocale();
  const [department, setDepartment] = useState("");
  const [reason, setReason] = useState("");
  const submit = async () => {
    try {
      await api(`/complaints/${complaint.id}/route`, session.token, {
        method: "PATCH",
        body: JSON.stringify({ department_id: department, reason }),
      });
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };
  return <section className="panel action-card"><div className="eyebrow">{t("district_admin")}</div><h2>{t("routeDepartment")}</h2>
    <Field label={t("routeDepartment")}><select value={department} onChange={(event) => setDepartment(event.target.value)}><option value="">—</option>{departments.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></Field>
    <Field label={t("routeReason")}><textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={2} /></Field>
    <button className="button button-primary" disabled={!department || reason.trim().length < 8} onClick={() => void submit()}>{t("routeDepartment")}</button>
  </section>;
}

function AssignmentPanel({
  session,
  complaint,
  officers,
  onDone,
  onError,
}: {
  session: Session;
  complaint: Complaint;
  officers: { id: string; display_name: string; department_id: string }[];
  onDone: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const { t } = useLocale();
  const [officer, setOfficer] = useState(complaint.assigned_to ?? "");
  const [reason, setReason] = useState("");
  const submit = async () => {
    try {
      await api(`/complaints/${complaint.id}/assignment`, session.token, {
        method: "POST",
        body: JSON.stringify({ officer_id: officer, reason }),
      });
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };
  return <section className="panel action-card"><div className="eyebrow">{t("supervisor")}</div><h2>{t("assign")}</h2>
    <Field label={t("officer")}><select value={officer} onChange={(event) => setOfficer(event.target.value)}><option value="">—</option>{officers.filter((item) => !complaint.department_id || item.department_id === complaint.department_id).map((item) => <option value={item.id} key={item.id}>{item.display_name}</option>)}</select></Field>
    <Field label={t("assignmentReason")}><textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={2} /></Field>
    <button className="button button-primary" disabled={!officer || reason.trim().length < 8 || complaint.routing_state === "human_review"} onClick={() => void submit()}>{t("assign")}</button>
  </section>;
}

function ResolutionPanel({
  session,
  complaint,
  onDone,
  onError,
}: {
  session: Session;
  complaint: Complaint;
  onDone: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const { t } = useLocale();
  const [note, setNote] = useState("");
  const decide = async (confirmed: boolean) => {
    try {
      await api(`/complaints/${complaint.id}/resolution`, session.token, {
        method: "POST",
        body: JSON.stringify({ confirmed, note }),
      });
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };
  return <section className="panel resolution-panel"><span className="verification-icon" aria-hidden="true">✓</span><div><div className="eyebrow">{t("status_awaiting_citizen")}</div><h2>{t("confirmFix")}</h2><p>{t("completion")}</p><Field label={t("disputeText")}><textarea value={note} onChange={(event) => setNote(event.target.value)} rows={2} /></Field><div className="button-row"><button className="button button-primary" onClick={() => void decide(true)}>{t("confirmFix")}</button><button className="button button-danger" disabled={note.trim().length < 3} onClick={() => void decide(false)}>{t("disputeFix")}</button></div></div></section>;
}

function EscalationPanel({
  session,
  complaint,
  onDone,
  onError,
}: {
  session: Session;
  complaint: Complaint;
  onDone: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const { t } = useLocale();
  const [reason, setReason] = useState("");
  const submit = async () => {
    try {
      await api(`/complaints/${complaint.id}/escalations`, session.token, {
        method: "POST",
        body: JSON.stringify({ reason }),
      });
      setReason("");
      await onDone();
    } catch (error) {
      onError(friendlyError(error, t));
    }
  };
  return <section className="panel action-card"><h2>{t("operations")}</h2><Field label={t("nextAction")}><textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={2} placeholder={t("assignmentReason")} /></Field><button className="button" disabled={reason.trim().length < 8} onClick={() => void submit()}>{t("operations")}</button></section>;
}

function EvidencePanel({ session, detail, onDone }: { session: Session; detail: ComplaintData; onDone: () => Promise<void> }) {
  const { t } = useLocale();
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const upload = async () => {
    if (!files.length) return;
    setError("");
    setLoading(true);
    try {
      await uploadImages(detail.complaint.id, files, session.token, "photo", () => undefined);
      setFiles([]);
      await onDone();
    } catch (reason) {
      setError(friendlyError(reason, t));
    } finally {
      setLoading(false);
    }
  };
  return <section className="panel evidence-panel">
    <div className="section-heading"><div><div className="eyebrow">{t("evidence")}</div><h2>{t("evidence")}</h2></div><span className="count-chip">{detail.evidence.length}</span></div>
    <div className="evidence-grid">{detail.evidence.map((item) => <EvidenceImage key={item.id} evidence={item} token={session.token} />)}</div>
    {session.user.role === "citizen" && !["closed"].includes(detail.complaint.status) && <div className="evidence-upload">
      <Field label={t("photos")}><input type="file" accept="image/jpeg,image/png,image/webp" multiple capture="environment" onChange={(event) => setFiles(Array.from(event.target.files ?? []).slice(0, 5))} /></Field>
      {files.length > 0 && <button className="button button-small" disabled={loading} onClick={() => void upload()}>{loading ? t("uploading") : t("photos")}</button>}
    </div>}
    {error && <ErrorBanner>{error}</ErrorBanner>}
    {detail.evidence.length === 0 && <p className="muted">{t("empty")}</p>}
  </section>;
}

function EvidenceImage({ evidence, token }: { evidence: ComplaintData["evidence"][number]; token: string }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let active = true;
    let objectUrl = "";
    void fetch(evidence.url, { headers: { Authorization: `Bearer ${token}` } })
      .then((response) => response.ok ? response.blob() : Promise.reject(new Error("evidenceUnavailable")))
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => setUrl(""));
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [evidence.url, token]);
  return <figure className="evidence-item">{url ? <img src={url} alt={evidence.description || evidence.file_name} loading="lazy" /> : <div className="evidence-placeholder">▧</div>}<figcaption>{evidence.description || evidence.file_name}<small>{new Date(evidence.created_at).toLocaleDateString()}</small></figcaption></figure>;
}

function AdminOverview({ session, complaints }: { session: Session; complaints: Complaint[] }) {
  const { t } = useLocale();
  const queryClient = useQueryClient();
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [escalationError, setEscalationError] = useState("");
  const { data } = useQuery({
    queryKey: ["admin-summary"],
    queryFn: () => api<{
      total: number;
      open: number;
      overdue: number;
      average_resolution_hours: number | null;
      by_department: Record<string, number>;
      issue_clusters: Record<string, number>;
      resolution_hours_by_department: Record<string, number>;
      overdue_references: string[];
      generated_at: string;
      simulated_records_included: boolean;
    }>("/admin/summary", session.token),
  });
  const escalations = useQuery({
    queryKey: ["admin-escalations"],
    queryFn: () => api<{
      id: string;
      complaint_id: string;
      reference: string;
      title: string;
      reason: string;
      status: string;
      review_note: string;
      created_at: string;
    }[]>("/admin/escalations?status=open", session.token),
  });
  const reviewEscalation = async (id: string, status: "reviewed" | "declined") => {
    setEscalationError("");
    try {
      await api(`/admin/escalations/${id}`, session.token, {
        method: "PATCH",
        body: JSON.stringify({ status, note: reviewNotes[id] }),
      });
      setReviewNotes((current) => ({ ...current, [id]: "" }));
      await queryClient.invalidateQueries({ queryKey: ["admin-escalations"] });
    } catch (error) {
      setEscalationError(friendlyError(error, t));
    }
  };
  const download = async () => {
    const response = await fetch("/api/v1/operations.csv", { headers: { Authorization: `Bearer ${session.token}` } });
    if (!response.ok) return;
    const blob = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "awaaz-report.csv";
    link.click();
    URL.revokeObjectURL(link.href);
  };
  const statusCounts = useMemo(() => {
    const result: Record<string, number> = {};
    for (const item of complaints) result[item.status] = (result[item.status] ?? 0) + 1;
    return result;
  }, [complaints]);
  return <section className="admin-panel">
    <div className="metric-grid">
      <Metric label={t("openCases")} value={data?.open ?? 0} />
      <Metric label={t("overdue")} value={data?.overdue ?? 0} />
      <Metric label={t("avgResolution")} value={data?.average_resolution_hours ?? "—"} />
      <Metric label={t("operations")} value={data?.total ?? 0} />
    </div>
    {data?.simulated_records_included && <div className="sim-warning">{t("attention")}</div>}
    <div className="panel workload-panel"><div className="section-heading"><div><div className="eyebrow">{t("operationsScope")}</div><h2>{t("operations")}</h2></div><button className="button button-small" onClick={() => void download()}>{t("downloadCsv")}</button></div>
      {Object.entries(data?.by_department ?? {}).map(([name, count]) => <div className="workload-row" key={name}><span>{name}</span><div className="bar-track"><span style={{ width: `${Math.min(100, Math.round((count / Math.max(data?.open ?? 1, 1)) * 100))}%` }} /></div><strong>{count}</strong></div>)}
      <div className="status-snapshot">{Object.entries(statusCounts).map(([status, count]) => <span key={status}>{t(statusKey(status))}: <b>{count}</b></span>)}</div>
      <div className="admin-insights">
        <div><h3>{t("issueClusters")}</h3>{Object.entries(data?.issue_clusters ?? {}).map(([name, count]) => <p key={name}>{name} <b>{count}</b></p>)}</div>
        <div><h3>{t("resolutionPerformance")}</h3>{Object.entries(data?.resolution_hours_by_department ?? {}).map(([name, hours]) => <p key={name}>{name} <b>{hours}h</b></p>)}</div>
      </div>
    </div>
    <section className="panel escalation-panel"><div className="eyebrow">{t("escalationReview")}</div><h2>{t("escalationReview")}</h2>
      {escalationError && <ErrorBanner>{escalationError}</ErrorBanner>}
      {!escalations.data?.length && <p className="muted">{t("noEscalations")}</p>}
      {escalations.data?.map((item) => <div className="escalation-row" key={item.id}>
        <Link to={`/complaints/${item.complaint_id}`}><strong>{item.reference} · {item.title}</strong></Link><p>{item.reason}</p>
        <Field label={t("reviewReason")}><textarea rows={2} value={reviewNotes[item.id] ?? ""} onChange={(event) => setReviewNotes((current) => ({ ...current, [item.id]: event.target.value }))} /></Field>
        <div className="button-row"><button className="button button-small button-primary" disabled={(reviewNotes[item.id] ?? "").trim().length < 5} onClick={() => void reviewEscalation(item.id, "reviewed")}>{t("markReviewed")}</button><button className="button button-small" disabled={(reviewNotes[item.id] ?? "").trim().length < 5} onClick={() => void reviewEscalation(item.id, "declined")}>{t("dismiss")}</button></div>
      </div>)}
    </section>
  </section>;
}

function AdminConfigPanel({
  session,
  categories,
  onChanged,
}: {
  session: Session;
  categories: Category[];
  onChanged: () => Promise<void>;
}) {
  const { t } = useLocale();
  const queryClient = useQueryClient();
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: () => api<{ id: string; name: string }[]>("/departments", session.token),
  });
  const jurisdictions = useQuery({
    queryKey: ["jurisdictions"],
    queryFn: () => api<{ id: string; name: string; district: string }[]>("/jurisdictions", session.token),
  });
  const [categorySlug, setCategorySlug] = useState("");
  const [categoryLabel, setCategoryLabel] = useState("");
  const [categoryLabelHi, setCategoryLabelHi] = useState("");
  const [categoryLabelTe, setCategoryLabelTe] = useState("");
  const [categoryParent, setCategoryParent] = useState("");
  const [departmentName, setDepartmentName] = useState("");
  const [jurisdictionName, setJurisdictionName] = useState("");
  const [district, setDistrict] = useState("");
  const [stateName, setStateName] = useState("");
  const [authority, setAuthority] = useState("");
  const [ruleCategory, setRuleCategory] = useState("");
  const [ruleSubcategory, setRuleSubcategory] = useState("");
  const [ruleJurisdiction, setRuleJurisdiction] = useState("");
  const [ruleDepartment, setRuleDepartment] = useState("");
  const [ruleLocality, setRuleLocality] = useState("");
  const [assetOwner, setAssetOwner] = useState("");
  const [ruleAuthority, setRuleAuthority] = useState("");
  const [ruleConfidence, setRuleConfidence] = useState("0.85");
  const [officeName, setOfficeName] = useState("");
  const [officeAddress, setOfficeAddress] = useState("");
  const [officePhone, setOfficePhone] = useState("");
  const [officeSource, setOfficeSource] = useState("");
  const [officeDepartment, setOfficeDepartment] = useState("");
  const [officeJurisdiction, setOfficeJurisdiction] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const submit = async (path: string, payload: unknown) => {
    setError("");
    setNotice("");
    try {
      await api(path, session.token, { method: "POST", body: JSON.stringify(payload) });
      setNotice(t("saved"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["categories"] }),
        queryClient.invalidateQueries({ queryKey: ["departments"] }),
        queryClient.invalidateQueries({ queryKey: ["jurisdictions"] }),
        queryClient.invalidateQueries({ queryKey: ["offices"] }),
        onChanged(),
      ]);
    } catch (reason) {
      setError(friendlyError(reason, t));
    }
  };
  const rootCategories = categories.filter((item) => !item.parent_id);
  const subcategories = categories.filter((item) => item.parent_id === rootCategories.find((item) => item.slug === ruleCategory)?.id);

  return <section className="panel admin-config">
    <div className="eyebrow">{t("adminConfig")}</div><h2>{t("adminConfig")}</h2>
    <p className="muted">{t("adminConfigNote")}</p>
    {notice && <p className="inline-message" role="status">{notice}</p>}
    {error && <ErrorBanner>{error}</ErrorBanner>}
    <div className="action-grid">
      <div className="action-card"><h3>{t("addCategory")}</h3>
        <Field label={t("categorySlug")}><input value={categorySlug} onChange={(event) => setCategorySlug(event.target.value)} pattern="[a-z0-9][a-z0-9_.-]*" /></Field>
        <Field label={`${t("category")} · ${t("english")}`}><input value={categoryLabel} onChange={(event) => setCategoryLabel(event.target.value)} /></Field>
        <Field label={`${t("category")} · ${t("hindi")}`}><input value={categoryLabelHi} onChange={(event) => setCategoryLabelHi(event.target.value)} /></Field>
        <Field label={`${t("category")} · ${t("telugu")}`}><input value={categoryLabelTe} onChange={(event) => setCategoryLabelTe(event.target.value)} /></Field>
        <Field label={t("categoryParent")}><select value={categoryParent} onChange={(event) => setCategoryParent(event.target.value)}><option value="">{t("rootCategory")}</option>{rootCategories.map((item) => <option value={item.id} key={item.id}>{item.labels.en}</option>)}</select></Field>
        <button className="button" disabled={categorySlug.length < 2 || !categoryLabel.trim() || !categoryLabelHi.trim() || !categoryLabelTe.trim()} onClick={() => void submit("/categories", { slug: categorySlug, labels: { en: categoryLabel, hi: categoryLabelHi, te: categoryLabelTe }, parent_id: categoryParent || null })}>{t("addCategory")}</button>
      </div>
      <div className="action-card"><h3>{t("addDepartment")}</h3>
        <Field label={t("department")}><input value={departmentName} onChange={(event) => setDepartmentName(event.target.value)} /></Field>
        <button className="button" disabled={departmentName.trim().length < 2} onClick={() => void submit("/departments", { name: departmentName })}>{t("addDepartment")}</button>
      </div>
      <div className="action-card"><h3>{t("addJurisdiction")}</h3>
        <Field label={t("jurisdiction")}><input value={jurisdictionName} onChange={(event) => setJurisdictionName(event.target.value)} /></Field>
        <Field label={t("district")}><input value={district} onChange={(event) => setDistrict(event.target.value)} /></Field>
        <Field label={t("state")}><input value={stateName} onChange={(event) => setStateName(event.target.value)} /></Field>
        <Field label={t("authority")}><input value={authority} onChange={(event) => setAuthority(event.target.value)} /></Field>
        <button className="button" disabled={jurisdictionName.trim().length < 3 || district.trim().length < 2 || stateName.trim().length < 2 || authority.trim().length < 2} onClick={() => void submit("/jurisdictions", { name: jurisdictionName, district, state_name: stateName, authority })}>{t("addJurisdiction")}</button>
      </div>
      <div className="action-card"><h3>{t("addRoutingRule")}</h3>
        <Field label={t("jurisdiction")}><select value={ruleJurisdiction} onChange={(event) => setRuleJurisdiction(event.target.value)}><option value="">—</option>{jurisdictions.data?.map((item) => <option value={item.id} key={item.id}>{item.name} · {item.district}</option>)}</select></Field>
        <Field label={t("category")}><select value={ruleCategory} onChange={(event) => { setRuleCategory(event.target.value); setRuleSubcategory(""); }}><option value="">—</option>{rootCategories.map((item) => <option value={item.id} key={item.id}>{item.labels.en}</option>)}</select></Field>
        <Field label={t("subcategory")}><select value={ruleSubcategory} onChange={(event) => setRuleSubcategory(event.target.value)}><option value="">{t("allSubcategories")}</option>{subcategories.map((item) => <option value={item.slug} key={item.id}>{item.labels.en}</option>)}</select></Field>
        <Field label={t("locality")}><input value={ruleLocality} onChange={(event) => setRuleLocality(event.target.value)} /></Field>
        <Field label={t("department")}><select value={ruleDepartment} onChange={(event) => setRuleDepartment(event.target.value)}><option value="">—</option>{departments.data?.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></Field>
        <Field label={t("assetOwner")}><input value={assetOwner} onChange={(event) => setAssetOwner(event.target.value)} /></Field>
        <Field label={t("authority")}><input value={ruleAuthority} onChange={(event) => setRuleAuthority(event.target.value)} /></Field>
        <Field label={t("ruleConfidence")}><input type="number" min="0" max="1" step="0.01" value={ruleConfidence} onChange={(event) => setRuleConfidence(event.target.value)} /></Field>
        <button className="button" disabled={!ruleJurisdiction || !ruleCategory || !ruleDepartment || ruleLocality.trim().length < 2 || assetOwner.trim().length < 2 || ruleAuthority.trim().length < 2 || Number(ruleConfidence) < 0 || Number(ruleConfidence) > 1} onClick={() => void submit("/authority-rules", { jurisdiction_id: ruleJurisdiction, category_id: ruleCategory, subcategory_slug: ruleSubcategory || null, locality_match: ruleLocality, department_id: ruleDepartment, asset_owner: assetOwner, authority: ruleAuthority, confidence: Number(ruleConfidence) })}>{t("addRoutingRule")}</button>
      </div>
      <div className="action-card"><h3>{t("addOffice")}</h3>
        <Field label={t("officeName")}><input value={officeName} onChange={(event) => setOfficeName(event.target.value)} /></Field>
        <Field label={t("location")}><input value={officeAddress} onChange={(event) => setOfficeAddress(event.target.value)} /></Field>
        <Field label={t("publicPhone")}><input value={officePhone} onChange={(event) => setOfficePhone(event.target.value)} /></Field>
        <Field label={t("sourceUrl")}><input type="url" value={officeSource} onChange={(event) => setOfficeSource(event.target.value)} /></Field>
        <Field label={t("department")}><select value={officeDepartment} onChange={(event) => setOfficeDepartment(event.target.value)}><option value="">—</option>{departments.data?.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></Field>
        <Field label={t("jurisdiction")}><select value={officeJurisdiction} onChange={(event) => setOfficeJurisdiction(event.target.value)}><option value="">—</option>{jurisdictions.data?.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></Field>
        <p className="muted">{t("unverifiedSource")}</p>
        <button className="button" disabled={officeName.trim().length < 2} onClick={() => void submit("/offices", { name: officeName, address: officeAddress, public_phone: officePhone || null, source_url: officeSource || null, department_id: officeDepartment || null, jurisdiction_id: officeJurisdiction || null })}>{t("addOffice")}</button>
      </div>
    </div>
  </section>;
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return <div className="metric-card"><span>{label}</span><strong>{value}</strong></div>;
}

function ResourceLinks({ session }: { session: Session }) {
  const { t } = useLocale();
  const { data } = useQuery({
    queryKey: ["schemes"],
    queryFn: () => api<{ id: string; name: string; description: string; source_url: string | null }[]>("/schemes", session.token),
  });
  const offices = useQuery({
    queryKey: ["offices"],
    queryFn: () => api<{ id: string; name: string; address: string; public_phone: string | null; source_url: string | null; verified_at: string | null }[]>("/offices", session.token),
  });
  return <section className="panel resources-panel"><div className="eyebrow">{t("sources")}</div><h2>{t("sources")}</h2><p className="muted">{t("schemeNotice")}</p>
    {data?.map((item) => <div className="resource-row" key={item.id}><strong>{item.name}</strong><p>{item.description}</p>{item.source_url && <a href={item.source_url} target="_blank" rel="noreferrer">{item.source_url}</a>}</div>)}
    {offices.data?.map((item) => <div className="resource-row" key={item.id}><strong>{item.name}</strong><p>{item.address || t("noDetails")}</p>{item.public_phone && <p>{t("publicPhone")}: {item.public_phone}</p>}<small>{item.verified_at ? t("sourceVerified") : t("unverifiedSource")}</small>{item.source_url && <p><a href={item.source_url} target="_blank" rel="noreferrer">{item.source_url}</a></p>}</div>)}
  </section>;
}

function Field({
  label,
  help,
  error,
  children,
}: {
  label: string;
  help?: string;
  error?: string;
  children: ReactNode;
}) {
  return <label className="field"><span className="field-label">{label}</span>{children}{help && <small className="field-help">{help}</small>}{error && <small className="field-error">{error}</small>}</label>;
}

function ErrorBanner({ children }: { children: ReactNode }) {
  return <div className="error-banner" role="alert">{children}</div>;
}
