"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Building2, ChevronRight } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { Button } from "@/components/ui/Button";
import { Callout } from "@/components/ui/Callout";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { AuthCard } from "@/components/auth/AuthCard";
import { GoogleSignIn } from "@/components/auth/GoogleSignIn";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { ApiRequestError, apiClient } from "@/lib/api-client";
import { toRole } from "@/lib/permissions";
import { safeNext } from "@/lib/safe-next";
import { useQueryParam } from "@/lib/use-query-param";
import type { components } from "@/types/api";
import { useT } from "@/lib/i18n";

type TokenPairResponse = components["schemas"]["TokenPairResponse"];

/** Sign in (DESIGN.md §10). One generic error (never "no such email"),
 * show/hide password, a Caps Lock hint once two attempts have failed, "Keep
 * me signed in" (unchecked, the session ends with the browser), and a
 * workspace choice when the account belongs to more than one. */
export default function LoginPage() {
  const { adoptSession } = useAuth();
  const router = useRouter();
  const t = useT();
  const nextParam = useQueryParam("next");
  const resetParam = useQueryParam("reset");
  const next = safeNext(nextParam ?? null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [failures, setFailures] = useState(0);
  const [capsOn, setCapsOn] = useState(false);
  const [choosing, setChoosing] = useState<TokenPairResponse | null>(null);
  const [keep, setKeep] = useState(false);

  function enter(data: TokenPairResponse, tenantId?: string) {
    adoptSession(data, tenantId, { keep });
    router.replace(next);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const data = await apiClient.post<TokenPairResponse>("/auth/login", {}, { email, password });
      // An explicit destination (an invite link, a deep link) wins; otherwise
      // more than one workspace means asking which one.
      if (data.memberships.length > 1 && !nextParam) setChoosing(data);
      else enter(data);
    } catch (err) {
      setFailures((n) => n + 1);
      setError(
        err instanceof ApiRequestError && err.status === 401
          ? t("auth.login.mismatch")
          : t("auth.login.failed"),
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (choosing) {
    return (
      <AuthCard title={t("auth.login.chooseTitle")} description={t("auth.login.chooseDescription", { email, count: choosing.memberships.length })}>
        <ul aria-label={t("common.workspaces")} className="flex flex-col gap-2">
          {choosing.memberships.map((m) => {
            const role = toRole(m.role);
            return (
              <li key={m.tenant_id}>
                <button
                  type="button"
                  onClick={() => enter(choosing, m.tenant_id)}
                  className="flex w-full items-center gap-3 rounded-lg border border-border bg-canvas px-3.5 py-3 text-left hover:border-accent"
                >
                  <span className="grid h-9 w-9 shrink-0 place-items-center rounded-md bg-accent-muted text-accent">
                    <Building2 aria-hidden size={17} />
                  </span>
                  <span className="flex min-w-0 flex-1 flex-col">
                    <strong className="truncate text-sm font-semibold text-ink">{m.tenant_name}</strong>
                    <span className="text-xs text-ink-muted">{role ? t(`roles.${role}`) : m.role}</span>
                  </span>
                  <ChevronRight aria-hidden size={16} className="text-ink-muted" />
                </button>
              </li>
            );
          })}
        </ul>
        <p className="text-xs text-ink-muted">{t("auth.login.chooseHint")}</p>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title={t("auth.login.title")}
      description={t("auth.login.description")}
      footer={
        <>
          {t("auth.login.noAccount")}{" "}
          <Link href="/register" className="font-medium text-accent hover:underline">
            {t("auth.login.createWorkspace")}
          </Link>
        </>
      }
    >
      <GoogleSignIn
        onSession={(data) => (data.memberships.length > 1 && !nextParam ? setChoosing(data) : enter(data))}
        onError={setError}
      />
      <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-3.5">
        {resetParam === "1" && <Callout>{t("auth.login.passwordChanged")}</Callout>}
        {error && (
          <Callout tone="error">
            <span role="alert">
              <strong className="font-semibold">{error}</strong>
              {failures >= 2 && <span className="block">{t("auth.login.capsHint")}</span>}
            </span>
          </Callout>
        )}
        <Field label={t("auth.email")}>
          <Input type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field
          label={t("auth.password")}
          warning={failures >= 2 && capsOn ? t("auth.login.capsOn") : undefined}
          action={
            <Link href="/forgot-password" className="text-xs font-medium text-accent hover:underline">
              {t("auth.login.forgot")}
            </Link>
          }
        >
          <PasswordInput required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} onCapsLock={setCapsOn} />
        </Field>
        <label className="flex cursor-pointer items-start gap-2 text-sm text-ink">
          <input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} className="mt-[3px] accent-[var(--color-accent)]" />
          {t("auth.login.keep")}
        </label>
        <Button type="submit" disabled={submitting} className="w-full">
          {submitting ? t("auth.login.signingIn") : t("auth.signIn")}
        </Button>
      </form>
    </AuthCard>
  );
}
