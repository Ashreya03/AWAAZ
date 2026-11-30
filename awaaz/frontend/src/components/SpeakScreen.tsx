import { useEffect, useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, type Category, type Complaint, type Locale, uploadImages } from "../api";
import { useLocale } from "../locale";
import { saveDraft, type DraftPayload, type OutboxItem } from "../outbox";
import { mergeParsedFields, useDebouncedParse } from "../hooks/useDebouncedParse";
import { DemoBadge } from "./DemoBadge";
import { ManualComplaintForm } from "./ManualComplaintForm";
import { LocationButton, type ResolvedLocation } from "./LocationButton";
import { ReviewCard, type ReviewValues } from "./ReviewCard";
import type { Session } from "./AuthPanel";
import "./voice.css";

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

type PublicConfig = { demo_mode: boolean; llm_enabled: boolean; upload_backend: "disk" | "db" };

const emptyValues: ReviewValues = {
  title: "",
  description: "",
  category: "",
  subcategory: "",
  urgency: null,
  affected_count: null,
  landmark: "",
  location_text: "",
  ward: "",
};

export function SpeakScreen({
  session,
  categories,
  onSubmitted,
}: {
  session: Session;
  categories: Category[];
  onSubmitted: () => Promise<void>;
}) {
  const { t, locale } = useLocale();
  const queryClient = useQueryClient();
  const [transcript, setTranscript] = useState("");
  const [values, setValues] = useState<ReviewValues>(emptyValues);
  const [edited, setEdited] = useState<Set<keyof ReviewValues>>(() => new Set());
  const [location, setLocation] = useState<ResolvedLocation | null>(null);
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const recognition = useRef<Recognition | null>(null);
  const textarea = useRef<HTMLTextAreaElement | null>(null);
  const parse = useDebouncedParse(session.token);
  const config = useQuery({
    queryKey: ["public-config"],
    queryFn: () => api<PublicConfig>("/config/public"),
    retry: false,
    staleTime: Infinity,
  });

  useEffect(() => {
    textarea.current?.focus();
    return () => { recognition.current?.stop(); };
  }, []);

  useEffect(() => {
    if (!parse.result) return;
    const parsed = parse.result;
    setValues((current) => mergeParsedFields(current, {
      title: parsed.title ?? "",
      description: transcript || parsed.description,
      category: parsed.category ?? "",
      subcategory: parsed.subcategory ?? "",
      urgency: parsed.urgency,
      affected_count: parsed.affected_count,
      landmark: parsed.landmark ?? "",
      ...(current.location_text ? {} : { location_text: parsed.landmark ?? "" }),
    }, edited));
  }, [parse.result, transcript, edited]);

  const change = (changes: Partial<ReviewValues>) => setValues((current) => ({ ...current, ...changes }));
  const markEdited = (key: keyof ReviewValues) => setEdited((current) => new Set(current).add(key));

  const onText = (text: string) => {
    setTranscript(text);
    setValues((current) => edited.has("description")
      ? current
      : { ...current, description: text });
    parse.schedule(text, locale);
  };

  const dictate = () => {
    const browser = window as SpeechWindow;
    const RecognitionAPI = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
    if (!RecognitionAPI) {
      setError(t("speechUnavailable"));
      return;
    }
    try {
      const engine = new RecognitionAPI();
      recognition.current = engine;
      engine.lang = locale === "hi" ? "hi-IN" : locale === "te" ? "te-IN" : "en-IN";
      engine.continuous = true;
      engine.interimResults = false;
      engine.onresult = (event) => {
        const last = event.results[event.results.length - 1];
        const spoken = last?.[0]?.transcript;
        if (spoken) onText(`${transcript}${transcript ? " " : ""}${spoken}`.trim());
      };
      engine.onerror = () => { setError(t("micError")); setListening(false); };
      engine.onend = () => { recognition.current = null; setListening(false); };
      setError("");
      setListening(true);
      engine.start();
    } catch {
      setError(t("micError"));
      setListening(false);
    }
  };

  const applyLocation = (resolved: ResolvedLocation) => {
    setLocation(resolved);
    const changes: Partial<ReviewValues> = {
      location_text: resolved.location_text,
      landmark: resolved.locality || resolved.location_text,
      ward: resolved.ward.replace(/^ward-(\d+)$/i, "Ward $1"),
    };
    setValues((current) => mergeParsedFields(current, changes, edited));
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setMessage("");
    if (values.title.trim().length < 8) { setError(t("titleTooShort")); return; }
    if (values.location_text.trim().length < 3) { setError(t("locationRequired")); return; }
    if (!values.category) { setError(t("categoryRequired")); return; }
    if (files.length > 5 || files.some((file) => file.size > 12 * 1024 * 1024)) { setError(t("photoHelp")); return; }
    setBusy(true);
    const payload: DraftPayload = {
      idempotency_key: crypto.randomUUID(),
      title: values.title.trim(),
      description: values.description.trim(),
      transcript: transcript.trim(),
      language: locale as Locale,
      category_slug: values.category,
      subcategory_slug: values.subcategory || `${values.category}.other`,
      priority: values.urgency === "high" ? "high" : values.urgency === "low" ? "low" : "normal",
      safety_flags: parse.result?.safety_flag ? ["immediate_hazard"] : [],
      affected_count: values.affected_count,
      location_text: values.location_text.trim(),
      // The API's jurisdiction_id is a stored UUID. /geo/resolve returns a
      // jurisdiction *name*; leave this null so the backend matches by district.
      jurisdiction_id: null,
      locality: location?.locality ?? "",
      ward: values.ward,
      village: "",
      panchayat: "",
      municipality: "",
      district: location?.district ?? "",
      state_name: location?.state_name ?? "",
      postal_code: location?.postal_code ?? "",
      latitude: location?.latitude ?? null,
      longitude: location?.longitude ?? null,
    };
    const item: OutboxItem = {
      id: payload.idempotency_key,
      owner: session.user.id,
      payload,
      images: files.map((file) => ({ name: file.name, type: file.type, blob: file })),
      queuedAt: Date.now(),
    };
    try {
      if (!navigator.onLine) throw new ApiError(t("offline"), 0);
      const complaint = await api<Complaint>("/complaints", session.token, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (files.length) {
        try {
          await uploadImages(complaint.id, files, session.token, "photo", () => undefined);
        } catch {
          await saveDraft({ ...item, complaintId: complaint.id, reference: complaint.reference });
          setMessage(`${t("uploadError")} ${t("reference")}: ${complaint.reference}`);
          await queryClient.invalidateQueries({ queryKey: ["outbox", session.user.id] });
          await onSubmitted();
          return;
        }
      }
      setMessage(`${t("submitted")} · ${t("reference")}: ${complaint.reference}`);
      setTranscript("");
      setValues(emptyValues);
      setEdited(new Set());
      setFiles([]);
      setLocation(null);
      parse.cancel();
      await onSubmitted();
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
        setError(reason instanceof ApiError ? t("invalidRequestError") : t("error"));
      }
    } finally {
      setBusy(false);
    }
  };

  const manualCategories = categories.filter((category) => !category.parent_id);
  const hasTranscript = transcript.trim().length > 0;

  return (
    <section className="panel speak-panel">
      <div className="section-heading">
        <div><div className="eyebrow">{t("citizen")}</div><h2>{t("speakHere")}</h2></div>
        <span className="voice-badge">{config.data?.llm_enabled ? t("aiAssisted") : t("ruleBasedParser")}</span>
      </div>
      <form onSubmit={(event) => void submit(event)} className="speak-form">
        <label className="speak-label" htmlFor="speak-box">{t("speakHere")}</label>
        <textarea
          id="speak-box"
          ref={textarea}
          className="speak-box"
          lang={locale}
          autoFocus
          rows={5}
          maxLength={10000}
          value={transcript}
          onChange={(event) => onText(event.target.value)}
          placeholder={t("speakHint")}
          aria-describedby="speak-hint"
        />
        <p id="speak-hint" className="muted">{t("speakHint")}</p>
        <div className="speak-actions">
          <button type="button" className={`button voice-mic ${listening ? "button-danger" : "button-primary"}`} onClick={() => listening ? (recognition.current?.stop(), setListening(false)) : dictate()}>
            {listening ? `⏹ ${t("stop")}` : `🎤 ${t("dictate")}`}
          </button>
          <span className="voice-badges"><DemoBadge /></span>
        </div>
        {listening && <p className="inline-message" role="status">{t("recording")}</p>}
        {parse.status === "parsing" && <p className="inline-message" role="status">{t("parsing")}</p>}
        {parse.status === "error" && <p className="field-error" role="alert">{t("parseFailed")}</p>}
        {hasTranscript && parse.status === "ready" && (
          <ReviewCard
            token={session.token}
            values={values}
            edited={edited}
            method={parse.result?.method ?? null}
            transcript={transcript}
            onChange={change}
            onEdit={markEdited}
          />
        )}
        <LocationButton token={session.token} onResolved={applyLocation} />
        <details className="manual-details">
          <summary>{t("manualDetails")}</summary>
          <div className="field-grid">
            <label className="field"><span className="field-label">{t("category")}</span>
              <select value={values.category} onChange={(event) => { markEdited("category"); change({ category: event.target.value, subcategory: "" }); }}>
                <option value="">—</option>
                {manualCategories.map((category) => <option key={category.id} value={category.slug}>{category.labels[locale] ?? category.labels.en ?? category.slug}</option>)}
              </select>
            </label>
            <label className="field"><span className="field-label">{t("subcategory")}</span>
              <input value={values.subcategory} onChange={(event) => { markEdited("subcategory"); change({ subcategory: event.target.value }); }} />
            </label>
            <label className="field"><span className="field-label">{t("title")}</span>
              <input value={values.title} onChange={(event) => { markEdited("title"); change({ title: event.target.value }); }} />
            </label>
          </div>
          <ManualComplaintForm session={session} categories={categories} onSubmitted={onSubmitted} />
        </details>
        <label className="field"><span className="field-label">{t("photos")}</span>
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple capture="environment" onChange={(event) => setFiles(Array.from(event.target.files ?? []).slice(0, 5))} />
          {!!files.length && <small className="field-help">{t("photoHelp")}</small>}
        </label>
        {error && <p className="error-banner" role="alert">{error}</p>}
        {message && <p className="inline-message" role="status">{message}</p>}
        <button type="submit" className="button button-primary voice-submit" disabled={busy}>
          {busy ? t("submitting") : t("submit")}
        </button>
      </form>
    </section>
  );
}
