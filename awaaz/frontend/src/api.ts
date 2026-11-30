export type Role = "citizen" | "field_officer" | "supervisor" | "district_admin";
export type Locale = "en" | "hi" | "te";

export type User = {
  id: string;
  username: string;
  display_name: string;
  role: Role;
  department_id: string | null;
  suggested_department_id: string | null;
  preferred_language: Locale;
};

export type Complaint = {
  id: string;
  reference: string;
  citizen_id: string;
  title: string;
  original_description: string;
  original_transcript: string;
  description: string;
  language: Locale;
  category_slug: string;
  subcategory_slug: string;
  priority: "low" | "normal" | "high";
  safety_flags: string[];
  affected_count: number | null;
  location_text: string;
  locality: string;
  village: string;
  ward: string;
  panchayat: string;
  municipality: string;
  district: string;
  state_name: string;
  postal_code: string;
  latitude: number | null;
  longitude: number | null;
  routing_state: string;
  routing_confidence: number;
  authority_decision: string;
  status: string;
  assigned_to: string | null;
  department_id: string | null;
  due_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ComplaintDetail = {
  complaint: Complaint;
  events: {
    id: string;
    actor_id: string | null;
    actor_role: string;
    event_type: string;
    from_status: string | null;
    to_status: string | null;
    message: string;
    created_at: string;
  }[];
  evidence: {
    id: string;
    file_name: string;
    description: string;
    content_type: string;
    uploaded_by: string;
    verification_status: string;
    created_at: string;
    url: string;
  }[];
};

export type Category = {
  id: string;
  slug: string;
  labels: Record<string, string>;
  parent_id: string | null;
};

export type AuthResult = { access_token: string; user: User; expires_in: number };

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export type ApiOptions = RequestInit & { skipUnauthorized?: boolean };

export async function api<T>(
  path: string,
  token?: string,
  options: ApiOptions = {},
): Promise<T> {
  const { skipUnauthorized: _skipUnauthorized, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (requestOptions.body && !(requestOptions.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, { ...requestOptions, headers });
  } catch {
    throw new ApiError("Network unavailable. Your submission has not reached AWAAZ.", 0);
  }
  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined" && !options.skipUnauthorized) {
      window.dispatchEvent(new Event("awaaz-unauthorized"));
    }
    const body = await response.json().catch(() => ({})) as { detail?: string };
    throw new ApiError(body.detail ?? `Request failed (${response.status}).`, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function uploadImages(
  complaintId: string,
  files: File[],
  token: string,
  evidenceType: string,
  onProgress: (percent: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("description", "");
    for (const file of files) form.append("files", file, file.name);
    const request = new XMLHttpRequest();
    request.open(
      "POST",
      `/api/v1/complaints/${encodeURIComponent(complaintId)}/evidence?evidence_type=${encodeURIComponent(evidenceType)}`,
    );
    request.setRequestHeader("Authorization", `Bearer ${token}`);
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    request.onerror = () => reject(new ApiError("Evidence upload failed. Retry from the complaint.", 0));
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve();
      else {
        let detail = `Evidence upload failed (${request.status}).`;
        try {
          detail = (JSON.parse(request.responseText) as { detail?: string }).detail ?? detail;
        } catch {
          // Keep the readable status message when the server response is not JSON.
        }
        reject(new ApiError(detail, request.status));
      }
    };
    request.send(form);
  });
}
