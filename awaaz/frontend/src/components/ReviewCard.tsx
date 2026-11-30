import { useEffect, useState, type ReactNode } from "react";
import { api, type Locale } from "../api";
import { useLocale } from "../locale";
import type { Urgency } from "../hooks/useDebouncedParse";
import { DemoBadge } from "./DemoBadge";

export type OfficeLookup = {
  office: { name: string; address: string; hours: string } | null;
  officials: { role: string; name: string }[];
  schemes: { name: string; note: string }[];
  demo_data: boolean;
};

export type ReviewValues = {
  title: string;
  description: string;
  category: string;
  subcategory: string;
  urgency: Urgency | null;
  affected_count: number | null;
  landmark: string;
  location_text: string;
  ward: string;
};

const emptyOffice: OfficeLookup = { office: null, officials: [], schemes: [], demo_data: false };

function Row({ label, children }: { label: string; children: ReactNode }) {
  return <div className="voice-review-row"><span>{label}</span><div>{children}</div></div>;
}

export function ReviewCard({
  token,
  values,
  edited,
  method,
  transcript,
  onChange,
  onEdit,
}: {
  token: string;
  values: ReviewValues;
  edited: ReadonlySet<keyof ReviewValues>;
  method: "rules" | "llm" | null;
  transcript: string;
  onChange: (changes: Partial<ReviewValues>) => void;
  onEdit: (key: keyof ReviewValues) => void;
}) {
  const { t, locale } = useLocale();
  const [office, setOffice] = useState<OfficeLookup>(emptyOffice);
  const [officeLoading, setOfficeLoading] = useState(false);

  const category = values.category;
  const subcategory = values.subcategory;
  const ward = values.ward;

  useEffect(() => {
    if (!category) {
      setOffice(emptyOffice);
      return;
    }
    const abort = new AbortController();
    setOfficeLoading(true);
    const params = new URLSearchParams({ category });
    if (subcategory) params.set("subcategory", subcategory);
    if (ward) params.set("ward_id", ward);
    void api<unknown>(`/offices/lookup?${params.toString()}`, token, { signal: abort.signal })
      .then((raw) => {
        const data = (raw ?? {}) as Partial<OfficeLookup>;
        setOffice({
          office: data.office ?? null,
          officials: Array.isArray(data.officials) ? data.officials : [],
          schemes: Array.isArray(data.schemes) ? data.schemes : [],
          demo_data: data.demo_data === true,
        });
      })
      .catch(() => { if (!abort.signal.aborted) setOffice(emptyOffice); })
      .finally(() => { if (!abort.signal.aborted) setOfficeLoading(false); });
    return () => abort.abort();
  }, [category, subcategory, ward, token]);

  const readBack = () => {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const lines = [
      values.title,
      values.description || transcript,
      `${t("category")}: ${values.category}`,
      `${t("location")}: ${values.location_text}`,
      `${t("responsibleOffice")}: ${office.office?.name ?? ""}`,
    ];
    const utterance = new SpeechSynthesisUtterance(lines.filter(Boolean).join(". "));
    utterance.lang = locale === "hi" ? "hi-IN" : locale === "te" ? "te-IN" : "en-IN";
    window.speechSynthesis.speak(utterance);
  };

  return (
    <section className="panel review-card" aria-label={t("reviewCard")}>
      <div className="section-heading">
        <div><div className="eyebrow">{t("reviewCard")}</div><h2>{values.title || t("reviewCard")}</h2></div>
        <button type="button" className="button button-quiet" onClick={readBack}>◖ {t("readBack")}</button>
      </div>
      <div className="voice-badges">
        <span className="voice-badge">{method === "llm" ? t("aiAssisted") : t("ruleBasedParser")}</span>
        {office.demo_data && <DemoBadge />}
      </div>
      <Row label={t("category")}>
        <input value={values.category} onChange={(event) => { onEdit("category"); onChange({ category: event.target.value }); }} aria-label={t("category")} />
      </Row>
      <Row label={t("subcategory")}>
        <input value={values.subcategory} onChange={(event) => { onEdit("subcategory"); onChange({ subcategory: event.target.value }); }} aria-label={t("subcategory")} />
      </Row>
      <Row label={t("title")}>
        <input value={values.title} onChange={(event) => { onEdit("title"); onChange({ title: event.target.value }); }} aria-label={t("title")} />
      </Row>
      <Row label={t("description")}>
        <textarea rows={4} lang={locale as Locale} value={values.description} onChange={(event) => { onEdit("description"); onChange({ description: event.target.value }); }} aria-label={t("description")} />
      </Row>
      <Row label={t("priority")}>
        <select value={values.urgency ?? "normal"} onChange={(event) => { onEdit("urgency"); onChange({ urgency: event.target.value as Urgency }); }} aria-label={t("priority")}>
          <option value="low">{t("low")}</option><option value="normal">{t("normal")}</option><option value="high">{t("high")}</option>
        </select>
      </Row>
      <Row label={t("affectedCount")}>
        <input type="number" min="1" max="1000000" inputMode="numeric" value={values.affected_count ?? ""} onChange={(event) => { onEdit("affected_count"); onChange({ affected_count: event.target.value ? Number(event.target.value) : null }); }} aria-label={t("affectedCount")} />
      </Row>
      <Row label={t("location")}>
        <input value={values.location_text} onChange={(event) => { onEdit("location_text"); onChange({ location_text: event.target.value }); }} aria-label={t("location")} />
      </Row>
      <Row label={t("landmark")}>
        <input value={values.landmark} onChange={(event) => { onEdit("landmark"); onChange({ landmark: event.target.value }); }} aria-label={t("landmark")} />
      </Row>
      <Row label={t("ward")}>
        <input value={values.ward} onChange={(event) => { onEdit("ward"); onChange({ ward: event.target.value }); }} aria-label={t("ward")} />
      </Row>
      <div className="voice-office">
        <strong>{t("responsibleOffice")}</strong>
        {officeLoading && <p className="muted">{t("loading")}</p>}
        {!officeLoading && !office.office && <p className="muted">{t("empty")}</p>}
        {office.office && <>
          <p>{office.office.name}</p>
          <p className="muted">{office.office.address} · {office.office.hours}</p>
          {office.officials.map((person) => <p key={`${person.role}-${person.name}`} className="muted">{person.role}: {person.name}</p>)}
          {!!office.schemes.length && <div className="muted">
            <strong>{t("relatedSchemes")}</strong>
            {office.schemes.map((scheme) => <p key={scheme.name}>{scheme.name} · {scheme.note || t("informationalOnly")}</p>)}
          </div>}
        </>}
      </div>
      {edited.size > 0 && <p className="muted">{t("reviewCard")}: {edited.size}</p>}
    </section>
  );
}
