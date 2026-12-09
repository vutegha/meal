import { useMutation, useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field, Select } from "@/components/ui";
import { type FormRule, type Indicator, projectsApi } from "@/lib/api";
import { formsQuery } from "@/lib/queries";

import { useInvalidateProject } from "./useInvalidateProject";

/**
 * Relie un indicateur à un formulaire : nombre de réponses ou somme d'une question, avec une
 * condition et une ventilation facultatives. La valeur est ensuite proposée à chaque saisie.
 */
export function FormRuleEditor({
  orgId,
  projectId,
  indicator,
  onDone,
}: {
  orgId: string;
  projectId: string;
  indicator: Indicator;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const forms = useQuery(formsQuery(orgId, projectId));
  const current = indicator.form_rule;
  const [rule, setRule] = useState<FormRule>(
    current ?? {
      form_id: "",
      mode: "count",
      field: null,
      where: [],
      split_by: null,
      dimension: null,
      only_validated: false,
    },
  );
  const form = forms.data?.find((f) => f.id === rule.form_id);
  const questions = (form?.fields ?? []).filter((f) => f.type !== "note");
  const numbers = questions.filter((f) => f.type === "number" || f.type === "integer");
  const splitters = questions.filter((f) => f.type === "select" || f.type === "yesno");
  const where = rule.where?.[0];
  const whereField = questions.find((f) => f.key === where?.key);
  const save = useMutation({
    mutationFn: (value: FormRule | null) =>
      projectsApi.updateIndicator(orgId, projectId, indicator.id, { form_rule: value }),
    onSuccess: async () => {
      await invalidate();
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(rule);
  };
  const set = (patch: Partial<FormRule>) => setRule({ ...rule, ...patch });

  return (
    <form onSubmit={submit} className="space-y-3 bg-slate-50 p-3">
      <p className="text-xs text-slate-600">{t("formRule.intro")}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Select
          label={t("formRule.form")}
          required
          value={rule.form_id}
          onChange={(e) => set({ form_id: e.target.value, field: null, where: [], split_by: null })}
        >
          <option value="" disabled>
            –
          </option>
          {(forms.data ?? []).map((f) => (
            <option key={f.id} value={f.id}>
              {f.title}
            </option>
          ))}
        </Select>
        <Select
          label={t("formRule.mode")}
          value={rule.mode}
          onChange={(e) => set({ mode: e.target.value as "count" | "sum" })}
        >
          <option value="count">{t("formRule.count")}</option>
          <option value="sum">{t("formRule.sum")}</option>
        </Select>
        {rule.mode === "sum" && (
          <Select
            label={t("formRule.field")}
            required
            value={rule.field ?? ""}
            onChange={(e) => set({ field: e.target.value || null })}
          >
            <option value="">–</option>
            {numbers.map((f) => (
              <option key={f.key} value={f.key}>
                {f.label}
              </option>
            ))}
          </Select>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Select
          label={t("formRule.where")}
          value={where?.key ?? ""}
          onChange={(e) =>
            set({
              where: e.target.value ? [{ key: e.target.value, op: "equals", value: null }] : [],
            })
          }
        >
          <option value="">{t("formRule.allResponses")}</option>
          {questions.map((f) => (
            <option key={f.key} value={f.key}>
              {f.label}
            </option>
          ))}
        </Select>
        {where && whereField && (
          <Field
            label={t("formRule.equals")}
            list={`rule-values-${indicator.id}`}
            value={String(where.value ?? "")}
            onChange={(e) => {
              const text = e.target.value;
              const value =
                whereField.type === "yesno"
                  ? text === t("forms.yes")
                    ? true
                    : text === t("forms.no")
                      ? false
                      : text
                  : whereField.type === "number" || whereField.type === "integer"
                    ? Number(text)
                    : text;
              set({ where: [{ key: where.key, op: "equals", value }] });
            }}
          />
        )}
        <datalist id={`rule-values-${indicator.id}`}>
          {(whereField?.type === "yesno"
            ? [t("forms.yes"), t("forms.no")]
            : (whereField?.options ?? [])
          ).map((o) => (
            <option key={o} value={o} />
          ))}
        </datalist>
      </div>
      {indicator.disaggregations.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Select
            label={t("formRule.splitBy")}
            value={rule.split_by ?? ""}
            onChange={(e) =>
              set({
                split_by: e.target.value || null,
                dimension: e.target.value ? (rule.dimension ?? indicator.disaggregations[0]) : null,
              })
            }
          >
            <option value="">{t("formRule.noSplit")}</option>
            {splitters.map((f) => (
              <option key={f.key} value={f.key}>
                {f.label}
              </option>
            ))}
          </Select>
          {rule.split_by && (
            <Select
              label={t("formRule.dimension")}
              value={rule.dimension ?? ""}
              onChange={(e) => set({ dimension: e.target.value })}
            >
              {indicator.disaggregations.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </Select>
          )}
        </div>
      )}
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={!!rule.only_validated}
          onChange={(e) => set({ only_validated: e.target.checked })}
        />
        {t("formRule.onlyValidated")}
      </label>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={save.isPending}>
          {t("common.save")}
        </Button>
        {current && (
          <Button type="button" variant="danger" onClick={() => save.mutate(null)}>
            {t("formRule.remove")}
          </Button>
        )}
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
      </div>
      <ErrorText error={save.error} />
    </form>
  );
}
