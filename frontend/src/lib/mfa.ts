import type { Me } from "@/lib/api";

/** Un code (application, e-mail ou secours) peut être demandé pour confirmer un geste. */
export function asksCode(me: Pick<Me, "totp_enabled" | "email_otp_enabled"> | undefined): boolean {
  return !!me && (me.totp_enabled || !!me.email_otp_enabled);
}

/** Indication sous un champ de code de confirmation, selon les méthodes actives. */
export function codeHintKey(me: Pick<Me, "totp_enabled" | "email_otp_enabled"> | undefined) {
  if (me?.email_otp_enabled && me.totp_enabled) return "auth.otpHintBoth";
  if (me?.email_otp_enabled) return "auth.otpHintEmail";
  return "account.recoveryHint";
}
