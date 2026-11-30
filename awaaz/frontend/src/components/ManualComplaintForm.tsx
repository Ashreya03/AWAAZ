import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, type Category, type Complaint, uploadImages } from "../api";
import { useLocale } from "../locale";
import { saveDraft, type DraftPayload, type OutboxItem } from "../outbox";
import type { Session } from "./AuthPanel";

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

function Field({ label, help, error, children }: { label: string; help?: string; error?: string; children: ReactNode }) {
  return <label className="field"><span className="field-label">{label}</span>{children}{help && <small className="field-help">{help}</small>}{error && <small className="field-error">{error}</small>}</label>;
}

function ErrorBanner({ children }: { children: ReactNode }) {
  return <div className="error-banner" role="alert">{children}</div>;
}

function labelForCategory(category: Category, locale: string): string {
  return category.labels[locale] ?? category.labels.en ?? category.slug;
}

function classifyKeywords(text: string, categories: Category[]) {
  const normalized = text.toLocaleLowerCase();
  const terms: Record<string, string[]> = {
    water: ["water", "pipe", "leak", "tap", "पानी", "जल", "नल", "नीरु", "పైప్", "లీక్", "కుళాయి"],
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

export function ManualComplaintForm({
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
