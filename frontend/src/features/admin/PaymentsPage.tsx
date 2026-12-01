import { useTranslation } from "react-i18next";

import { PaymentsView } from "./AdminPayments";
import { BackOfficeTitle } from "./BackOfficeLayout";

export function PaymentsPage() {
  const { t } = useTranslation();
  return (
    <>
      <BackOfficeTitle
        title={t("backoffice.nav.payments")}
        subtitle={t("backoffice.paymentsIntro")}
      />
      <PaymentsView />
    </>
  );
}
