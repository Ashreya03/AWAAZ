import { useLocale } from "../locale";

export function DemoBadge({ label }: { label?: string }) {
  const { t } = useLocale();
  return <span className="voice-badge voice-badge-demo">{label ?? t("demoData")}</span>;
}
