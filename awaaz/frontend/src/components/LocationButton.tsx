import { useState } from "react";
import { api } from "../api";
import { useLocale } from "../locale";
import { DemoBadge } from "./DemoBadge";

export type ResolvedLocation = {
  latitude: number | null;
  longitude: number | null;
  locality: string;
  location_text: string;
  ward: string;
  district: string;
  state_name: string;
  postal_code: string;
  jurisdiction: string | null;
  simulated_routing: boolean;
  source: string;
};

const demoWards = [
  { label: "1", lat: 21.15, lng: 79.08 },
  { label: "2", lat: 21.142, lng: 79.095 },
  { label: "3", lat: 21.155, lng: 79.1 },
  { label: "4", lat: 21.1458, lng: 79.0882 },
  { label: "5", lat: 21.138, lng: 79.078 },
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function parseGeoResponse(raw: unknown): ResolvedLocation {
  if (!isRecord(raw)) throw new Error("Invalid location response.");
  const address = isRecord(raw.address) ? raw.address : {};
  const parts = [asString(address.road), asString(address.suburb), asString(address.city)]
    .filter((part) => part.length > 0);
  const wardId = asString(raw.ward_id);
  const wardLabel = wardId.replace(/^ward-(\d+)$/i, "Ward $1");
  return {
    latitude: typeof raw.lat === "number" ? raw.lat : null,
    longitude: typeof raw.lng === "number" ? raw.lng : null,
    locality: asString(address.suburb) || asString(address.road),
    location_text: parts.join(", ") || `${wardLabel || "Demo ward"}, Example District`,
    ward: wardId,
    district: asString(raw.jurisdiction),
    state_name: asString(address.state),
    postal_code: asString(address.postcode),
    jurisdiction: asString(raw.jurisdiction) || null,
    simulated_routing: raw.simulated_routing === true,
    source: asString(raw.source),
  };
}

export function LocationButton({ token, onResolved }: {
  token: string;
  onResolved: (location: ResolvedLocation) => void;
}) {
  const { t } = useLocale();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [simulated, setSimulated] = useState(false);
  const [offline, setOffline] = useState(false);

  const resolve = async (lat: number, lng: number) => {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const raw = await api<unknown>("/geo/resolve", token, {
        method: "POST",
        body: JSON.stringify({ lat, lng }),
      });
      const location = parseGeoResponse(raw);
      setSimulated(location.simulated_routing);
      setOffline(location.source === "offline");
      setMessage(t("locationAdded"));
      onResolved(location);
    } catch {
      setError(t("locationFailed"));
    } finally {
      setBusy(false);
    }
  };

  const useGps = () => {
    setError("");
    if (!navigator.geolocation) {
      setError(t("locationUnsupported"));
      return;
    }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      (position) => { void resolve(position.coords.latitude, position.coords.longitude); },
      (reason) => {
        setBusy(false);
        setError(reason.code === reason.PERMISSION_DENIED ? t("locationDenied") : t("locationFailed"));
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 },
    );
  };

  return (
    <div className="voice-location">
      <div className="button-row">
        <button type="button" className="button button-accent" onClick={useGps} disabled={busy}>
          {busy ? t("locationResolving") : t("useMyLocation")}
        </button>
      </div>
      <div className="demo-ward-chips" role="group" aria-label={t("pickDemoWard")}>
        <span className="voice-chip-label">{t("pickDemoWard")}</span>
        {demoWards.map((ward) => (
          <button type="button" className="voice-chip" key={ward.label} onClick={() => void resolve(ward.lat, ward.lng)} disabled={busy}>
            {t("ward")} {ward.label}
          </button>
        ))}
      </div>
      {message && <p className="inline-message" role="status">{message}</p>}
      {error && <p className="field-error" role="alert">{error}</p>}
      {simulated && <p className="inline-message" role="status">{t("demoRouting")}</p>}
      {(simulated || offline) && <DemoBadge />}
    </div>
  );
}
