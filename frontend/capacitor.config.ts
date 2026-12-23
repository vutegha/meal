import type { CapacitorConfig } from "@capacitor/cli";

/** Application mobile des agents : projets Android et iPhone dans mobile/, à la racine du dépôt. */
const config: CapacitorConfig = {
  appId: "com.ledinitiatives.trasseo.agent",
  appName: "Trasséo Agent",
  webDir: "dist-agent",
  android: { path: "../mobile/android" },
  ios: { path: "../mobile/ios" },
  plugins: {
    // Fermé par l'application quand le premier écran est prêt.
    SplashScreen: { launchAutoHide: false, backgroundColor: "#0F5F58" },
    // Application ouverte : les pastilles suffisent, sans bandeau par-dessus la saisie.
    PushNotifications: { presentationOptions: [] },
  },
};

export default config;
