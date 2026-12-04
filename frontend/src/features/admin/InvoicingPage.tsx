import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { Textarea } from "@/components/ui/input";
import { download, fetchBlob } from "@/lib/api";
import {
  CUSTOMER_FIELDS,
  fromValues,
  type InvoiceCustomer,
  type InvoiceIssuer,
  invoicingApi,
  ISSUER_GROUPS,
  MULTILINE_FIELDS,
  type OrgInvoicing,
  type PlatformInvoicing,
  toValues,
  type Values,
} from "@/lib/invoicing";
import { adminSubscriptionsQuery } from "@/lib/queries";

import { BackOfficeTitle } from "./BackOfficeLayout";

const platformKey = ["admin", "invoicing", "platform"] as const;
const orgKey = (orgId: string) => ["admin", "invoicing", "org", orgId] as const;

/** Back-office : informations imprimées sur les factures, pour tous les clients ou pour un. */
export function InvoicingPage() {
  const { t } = useTranslation();
  const [scope, setScope] = useState("");
  const orgs = useQuery(adminSubscriptionsQuery({}));
  const items = [...(orgs.data?.items ?? [])].sort((a, b) =>
    a.organization_name.localeCompare(b.organization_name),
  );

  return (
    <>
      <BackOfficeTitle title={t("invoicing.title")} subtitle={t("invoicing.intro")} />
      <div className="max-w-xl">
        <Select
          label={t("invoicing.scope")}
          value={scope}
          onChange={(e) => setScope(e.target.value)}
        >
          <option value="">{t("invoicing.platform")}</option>
          {items.map((row) => (
            <option key={row.organization_id} value={row.organization_id}>
              {row.organization_name}
              {row.contact_email ? ` (${row.contact_email})` : ""}
            </option>
          ))}
        </Select>
      </div>
      {scope ? <OrgSettings key={scope} orgId={scope} /> : <PlatformSettings />}
    </>
  );
}

function PlatformSettings() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: platformKey, queryFn: invoicingApi.platform });
  const [message, setMessage] = useState("");
  const save = useMutation({
    mutationFn: (values: Values) => invoicingApi.updatePlatform(fromValues<InvoiceIssuer>(values)),
    onSuccess: (data) => {
      queryClient.setQueryData(platformKey, data);
      void queryClient.invalidateQueries({ queryKey: ["admin", "invoicing", "org"] });
      setMessage(t("invoicing.saved"));
    },
  });
  if (!query.data) return <ErrorText error={query.error} />;
  const data = query.data;

  return (
    <>
      <p className="text-sm text-slate-600">{t("invoicing.platformHint")}</p>
      <IssuerForm
        platform
        initial={toValues(data.issuer)}
        placeholders={toValues(data.defaults)}
        pending={save.isPending}
        error={save.error}
        message={message}
        onSubmit={(values) => {
          setMessage("");
          save.mutate(values);
        }}
      />
      {data.head_office_history && data.head_office_history.length > 0 && (
        <Card title={t("invoicing.history.title")}>
          <ul className="space-y-1 text-sm text-slate-700">
            {data.head_office_history.map((change) => (
              <li key={`${change.address}-${change.until}`}>
                {t("invoicing.history.item", {
                  address: change.address,
                  date: new Date(change.until).toLocaleDateString(),
                })}
              </li>
            ))}
          </ul>
        </Card>
      )}
      <LogoCard
        hasOwn={data.has_logo}
        imagePath={invoicingApi.platformLogoPath}
        version={data}
        ownLabel={t("invoicing.logo.own")}
        fallbackLabel={t("invoicing.logo.default")}
        removeLabel={t("invoicing.logo.remove")}
        onUpload={(file) => invoicingApi.uploadPlatformLogo(file)}
        onRemove={() => invoicingApi.deletePlatformLogo()}
        onDone={(next) => queryClient.setQueryData(platformKey, next as PlatformInvoicing)}
      />
      <Preview />
    </>
  );
}

function OrgSettings({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: orgKey(orgId), queryFn: () => invoicingApi.org(orgId) });
  const [message, setMessage] = useState("");
  const [customer, setCustomer] = useState<Values | null>(null);
  const save = useMutation({
    mutationFn: ({ issuer, customer }: { issuer: Values; customer: Values }) =>
      invoicingApi.updateOrg(orgId, {
        issuer: fromValues<InvoiceIssuer>(issuer),
        customer: fromValues<InvoiceCustomer>(customer),
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(orgKey(orgId), data);
      setMessage(t("invoicing.saved"));
    },
  });
  if (!query.data) return <ErrorText error={query.error} />;
  const data = query.data;
  const customerValues = customer ?? toValues(data.customer);

  return (
    <>
      <p className="text-sm text-slate-600">{t("invoicing.clientHint")}</p>
      <Card title={t("invoicing.groups.customer")}>
        <CustomerFields
          values={customerValues}
          namePlaceholder={data.organization_name}
          onChange={setCustomer}
        />
      </Card>
      <IssuerForm
        initial={toValues(data.issuer)}
        placeholders={toValues(data.platform)}
        pending={save.isPending}
        error={save.error}
        message={message}
        onSubmit={(issuer) => {
          setMessage("");
          save.mutate({ issuer, customer: customerValues });
        }}
      />
      <LogoCard
        hasOwn={data.has_logo}
        imagePath={data.has_logo ? invoicingApi.orgLogoPath(orgId) : invoicingApi.platformLogoPath}
        version={data}
        ownLabel={t("invoicing.logo.own")}
        fallbackLabel={t(
          data.platform_has_logo ? "invoicing.logo.inherited" : "invoicing.logo.default",
        )}
        removeLabel={t("invoicing.logo.removeOwn")}
        onUpload={(file) => invoicingApi.uploadOrgLogo(orgId, file)}
        onRemove={() => invoicingApi.deleteOrgLogo(orgId)}
        onDone={(next) => queryClient.setQueryData(orgKey(orgId), next as OrgInvoicing)}
      />
      <Preview orgId={orgId} />
    </>
  );
}

export function CustomerFields({
  values,
  namePlaceholder,
  onChange,
}: {
  values: Values;
  namePlaceholder?: string;
  onChange: (values: Values) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {CUSTOMER_FIELDS.map((field) => (
        <Field
          key={field}
          label={t(`invoicing.customer.${field}`)}
          value={values[field] ?? ""}
          placeholder={field === "name" ? namePlaceholder : undefined}
          type={field === "email" ? "email" : "text"}
          onChange={(e) => onChange({ ...values, [field]: e.target.value })}
        />
      ))}
    </div>
  );
}

function IssuerForm({
  platform = false,
  initial,
  placeholders,
  pending,
  error,
  message,
  onSubmit,
}: {
  platform?: boolean;
  initial: Values;
  placeholders: Values;
  pending: boolean;
  error: unknown;
  message: string;
  onSubmit: (values: Values) => void;
}) {
  const { t } = useTranslation();
  const [values, setValues] = useState(initial);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit(values);
  };
  return (
    <form onSubmit={submit} className="space-y-6">
      {ISSUER_GROUPS.filter((group) => platform || !("platformOnly" in group)).map((group) => (
        <Card key={group.key} title={t(`invoicing.groups.${group.key}`)}>
          {"platformOnly" in group && (
            <p className="mb-3 text-sm text-slate-600">{t("invoicing.legalHint")}</p>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            {group.fields.map((field) =>
              MULTILINE_FIELDS.includes(field) ? (
                <label key={field} className="block text-sm sm:col-span-2">
                  <span className="mb-1 block font-medium text-slate-700">
                    {t(`invoicing.issuer.${field}`)}
                  </span>
                  <Textarea
                    rows={3}
                    value={values[field] ?? ""}
                    placeholder={placeholders[field] ?? ""}
                    onChange={(e) => setValues({ ...values, [field]: e.target.value })}
                  />
                </label>
              ) : (
                <Field
                  key={field}
                  label={t(`invoicing.issuer.${field}`)}
                  hint={field === "vat_rate" ? t("invoicing.issuer.vat_hint") : undefined}
                  inputMode={field === "vat_rate" ? "decimal" : undefined}
                  value={values[field] ?? ""}
                  placeholder={placeholders[field] ?? ""}
                  onChange={(e) => setValues({ ...values, [field]: e.target.value })}
                />
              ),
            )}
          </div>
        </Card>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={pending}>
          {t("common.save")}
        </Button>
        {message && (
          <p role="status" className="text-sm text-emerald-700">
            {message}
          </p>
        )}
        <ErrorText error={error} />
      </div>
    </form>
  );
}

function LogoCard({
  hasOwn,
  imagePath,
  version,
  ownLabel,
  fallbackLabel,
  removeLabel,
  onUpload,
  onRemove,
  onDone,
}: {
  hasOwn: boolean;
  imagePath: string;
  version: unknown;
  ownLabel: string;
  fallbackLabel: string;
  removeLabel: string;
  onUpload: (file: File) => Promise<unknown>;
  onRemove: () => Promise<unknown>;
  onDone: (data: unknown) => void;
}) {
  const { t } = useTranslation();
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    let live = true;
    fetchBlob(imagePath)
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (live) setSrc(url);
      })
      .catch(() => live && setSrc(null));
    return () => {
      live = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [imagePath, version]);
  const upload = useMutation({ mutationFn: onUpload, onSuccess: onDone });
  const remove = useMutation({ mutationFn: onRemove, onSuccess: onDone });
  const choose = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) upload.mutate(file);
    event.target.value = "";
  };

  return (
    <Card title={t("invoicing.groups.logo")}>
      <div className="flex flex-wrap items-center gap-6">
        <div className="flex h-24 w-48 items-center justify-center rounded-md border border-slate-200 bg-white p-2">
          {src && (
            <img src={src} alt={t("invoicing.logo.current")} className="max-h-full max-w-full" />
          )}
        </div>
        <div className="space-y-2 text-sm">
          <p className="text-slate-600">{hasOwn ? ownLabel : fallbackLabel}</p>
          <label className="block">
            <span className="mb-1 block text-slate-700">{t("invoicing.logo.upload")}</span>
            <input
              type="file"
              accept="image/png,image/jpeg"
              disabled={upload.isPending}
              onChange={choose}
            />
          </label>
          {hasOwn && (
            <Button variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate()}>
              {removeLabel}
            </Button>
          )}
          <ErrorText error={upload.error ?? remove.error} />
        </div>
      </div>
    </Card>
  );
}

function Preview({ orgId }: { orgId?: string }) {
  const { t } = useTranslation();
  const preview = useMutation({
    mutationFn: () => download(invoicingApi.previewPath(orgId), "facture-exemple.pdf"),
  });
  return (
    <div className="flex items-center gap-3">
      <Button variant="ghost" disabled={preview.isPending} onClick={() => preview.mutate()}>
        {t("invoicing.preview")}
      </Button>
      <ErrorText error={preview.error} />
    </div>
  );
}
