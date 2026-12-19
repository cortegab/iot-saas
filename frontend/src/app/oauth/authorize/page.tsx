"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { LoadingSkeleton } from "@/components/ui/LoadingSkeleton";
import { Select } from "@/components/ui/Select";
import { AuthCard, AuthScreen } from "@/components/auth/AuthCard";
import { ApiRequestError, apiClient } from "@/lib/api-client";
import type { components } from "@/types/api";
import { useT } from "@/lib/i18n";

type Preview = components["schemas"]["AuthorizePreview"];
type Redirect = components["schemas"]["AuthorizeRedirect"];

const PARAMS = ["client_id", "redirect_uri", "response_type", "scope", "state"] as const;
type Params = Record<(typeof PARAMS)[number], string>;

/** Account linking consent (docs/plans/alexa-voice-ai.md, PR 1): Alexa sends
 * the person here; they choose a workspace and allow or cancel, and go back
 * to Alexa with a code or an error. Outside the (auth) and (app) groups:
 * signed-out people sign in first and come back to this same address. */
export default function AuthorizePage() {
  const t = useT();
  const router = useRouter();
  const { status, accessToken } = useAuth();
  const [search, setSearch] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [me, setMe] = useState<string | null>(null);
  const [tenantId, setTenantId] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => setSearch(window.location.search), []);

  const params = useMemo<Params | null>(() => {
    if (search === null) return null;
    const q = new URLSearchParams(search);
    return Object.fromEntries(PARAMS.map((k) => [k, q.get(k) ?? ""])) as Params;
  }, [search]);

  useEffect(() => {
    if (status === "unauthenticated" && search !== null) {
      router.replace(`/login?next=${encodeURIComponent(`/oauth/authorize${search}`)}`);
    }
  }, [status, search, router]);

  useEffect(() => {
    if (status !== "authenticated" || !accessToken || !params) return;
    apiClient
      .get<Preview>(`/oauth/authorize/request?${new URLSearchParams(params).toString()}`, { accessToken })
      .then((p) => {
        setPreview(p);
        setTenantId(p.workspaces.find((w) => w.can_link)?.tenant_id ?? "");
      })
      .catch((err) => setLoadError(err instanceof ApiRequestError ? err.message : t("auth.link.openFailed")));
    apiClient
      .get<{ email: string }>("/auth/me", { accessToken })
      .then((u) => setMe(u.email))
      .catch(() => setMe(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status, accessToken, params]);

  async function decide(decision: "allow" | "deny") {
    if (!params) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.post<Redirect>("/oauth/authorize/request", { accessToken }, {
        ...params,
        decision,
        tenant_id: decision === "allow" ? tenantId : null,
      });
      // Leaves the app for the linking app's own address (Amazon's).
      window.location.assign(res.redirect_url);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : t("auth.link.failed"));
      setBusy(false);
    }
  }

  let body;
  if (loadError) {
    body = (
      <AuthCard title={t("auth.link.unusableTitle")} description={loadError} />
    );
  } else if (!preview) {
    body = (
      <AuthCard title={t("auth.link.opening")}>
        <LoadingSkeleton rows={2} rowClassName="h-10" />
      </AuthCard>
    );
  } else {
    const app = preview.client_name;
    const linkable = preview.workspaces.some((w) => w.can_link);
    body = (
      <AuthCard title={t("auth.link.title", { app })} description={t("auth.link.intro", { app })}>
        <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm text-ink">
          {preview.scopes.map((s) => (
            <li key={s}>{s === "devices:control" || s === "assistant:use" ? t(`auth.link.scopes.${s}`) : s}</li>
          ))}
        </ul>
        {preview.scopes.includes("devices:control") && (
          <p className="text-meta text-ink-muted">{t("auth.link.rulesNote")}</p>
        )}
        {linkable ? (
          <Field label={t("auth.link.workspace")}>
            <Select value={tenantId} onChange={(e) => setTenantId(e.target.value)}>
              {preview.workspaces.map((w) => (
                <option key={w.tenant_id} value={w.tenant_id} disabled={!w.can_link}>
                  {w.can_link ? w.name : t("auth.link.needsAdmin", { name: w.name })}
                </option>
              ))}
            </Select>
          </Field>
        ) : (
          <p role="alert" className="text-sm text-status-error">
            {t("auth.link.noWorkspace")}
          </p>
        )}
        {me && <p className="text-meta text-ink-muted">{t("auth.link.signedInAs", { email: me })}</p>}
        {error && (
          <p role="alert" className="text-sm text-status-error">
            {error}
          </p>
        )}
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => void decide("deny")} disabled={busy} className="flex-1">
            {t("auth.link.deny")}
          </Button>
          <Button onClick={() => void decide("allow")} disabled={busy || !linkable || !tenantId} className="flex-1">
            {busy ? t("auth.link.linking") : t("auth.link.allow")}
          </Button>
        </div>
      </AuthCard>
    );
  }

  return <AuthScreen>{body}</AuthScreen>;
}
