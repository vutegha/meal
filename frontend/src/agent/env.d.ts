/** Version de l'application (package.json), inscrite à la construction. */
declare const __APP_VERSION__: string;

interface ImportMetaEnv {
  readonly VITE_API_ORIGIN?: string;
  readonly VITE_SITE_ORIGIN?: string;
}
