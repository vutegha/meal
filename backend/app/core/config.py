from decimal import Decimal
from functools import lru_cache
from typing import Self
from urllib.parse import quote, urlsplit

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Valeurs d'exemple refusées en production (config.py et .env.example).
PLACEHOLDER_SECRETS = {"change-me-in-production", "remplacer-par-une-longue-valeur-aleatoire"}
MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    app_name: str = "Trasséo"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://meal:meal@localhost:5432/meal"
    # Rôle non propriétaire endossé par l'API pour que la Row Level Security s'applique.
    # Vide : pas de changement de rôle (déconseillé hors développement).
    db_app_role: str = "meal_app"
    # Migrations : compte propriétaire des tables. Vide : DATABASE_URL.
    migration_database_url: str = ""
    # Compte de connexion de l'API et du worker, créé ou mis à jour après les migrations par
    # `python -m app.scripts.db_login` : ni superutilisateur, ni propriétaire, sans aucun droit
    # tant qu'il n'a pas endossé `db_app_role`. Sans mot de passe, le script ne fait rien.
    app_db_user: str = "meal_api"
    app_db_password: str = ""
    redis_url: str = "redis://localhost:6379/0"
    # Mot de passe de Redis, gardé à part de REDIS_URL et ajouté à l'adresse par `redis_dsn`.
    redis_password: str = ""
    secret_key: str = "change-me-in-production"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    # Application mobile des agents : une mission sans réseau peut durer plusieurs semaines.
    app_refresh_token_days: int = 30
    # Équipe de la plateforme : session plus courte (heures), le back-office touche à l'argent.
    platform_admin_session_hours: int = 12
    cors_origins: list[str] = ["http://localhost:5173"]
    # Connexion : au-delà de N échecs dans la fenêtre, refus (429) jusqu'à sa fin. Un compteur
    # par adresse e-mail, un autre par adresse IP. "redis" (partagé) ou "memory".
    login_max_failures: int = 5
    login_max_failures_per_ip: int = 20
    login_window_minutes: int = 15
    login_rate_limit_storage: str = "redis"
    # Lien de réinitialisation du mot de passe : valable 24 heures, à usage unique.
    password_reset_hours: int = 24
    # Adresse publique de l'interface, pour les liens envoyés par e-mail.
    public_url: str = "https://localhost"
    # E-mails (mot de passe oublié, alertes, résumé du lundi, demandes de services). Sans
    # SMTP_HOST, aucun e-mail ne part : un administrateur de l'organisation crée alors le lien
    # de réinitialisation depuis la page Membres.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    # Chiffrement de la connexion : "auto" (SSL sur le port 465, STARTTLS sinon), "starttls",
    # "ssl" ou "none" (serveur local de test seulement).
    smtp_security: str = "auto"
    # Demandes de services de conseil (site public) : adresse de l'équipe qui y répond, et
    # nombre de demandes acceptées par adresse IP et par heure.
    # Validation de l'adresse e-mail à l'inscription : "auto" (exigée dès qu'un serveur SMTP est
    # configuré, sinon le compte est actif tout de suite), "required" ou "off". Lien valable
    # EMAIL_VERIFICATION_HOURS heures.
    email_verification: str = "auto"
    email_verification_hours: int = 48
    # Connexion avec Google ou Microsoft (OpenID Connect) : identifiants du client créé dans la
    # console du fournisseur (docs/messagerie/connexion-google-microsoft.md). Vide : bouton masqué.
    # Seul un compte Trasséo existant, de même adresse e-mail, peut entrer ainsi.
    google_client_id: str = ""
    google_client_secret: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    # "common" : comptes Microsoft professionnels et personnels ; ou l'identifiant d'un annuaire.
    microsoft_tenant: str = "common"
    services_contact_email: str = "info@ledinitiatives.com"
    services_requests_per_hour: int = 5

    # Démonstration publique (services *-demo de docker-compose, base `meal_demo` à part) :
    # compte partagé affiché sur la page de connexion, actions sur les comptes bloquées
    # (mot de passe, double authentification, suppression…), envois réels coupés. La base est
    # remise à zéro chaque nuit par `python -m app.scripts.demo_db schedule`.
    demo_mode: bool = False
    demo_email: str = "demo@traceo.com"
    # Mot de passe public du compte de démonstration, affiché sur la page de connexion de la
    # démo : à définir dans .env (DEMO_PASSWORD), jamais dans le code.
    demo_password: str = ""
    # Adresse de la démonstration, pour le bouton « Essayer la démo » du site. Vide : celle du
    # site précédée de « demo. » (demo.localhost en local).
    demo_url: str = ""
    # Heure (UTC) de la remise à zéro quotidienne de la base de démonstration.
    demo_reset_hour: int = 3

    # Stockage des fichiers : "local" (dossier) ou "s3" (MinIO, S3, R2…)
    storage_backend: str = "local"
    storage_local_path: str = "./data/files"
    s3_endpoint: str | None = None
    s3_bucket: str = "wemeal"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    # Registre des effacements (identifiants seulement), hors de la base et des sauvegardes :
    # rejoué après une restauration (app/services/erasures.py).
    erasure_log_path: str = "./data/erasures/erasures.jsonl"
    max_upload_mb: int = 25
    # Enregistrements audio et vidéo déposés comme preuves.
    max_media_mb: int = 200

    # Tâches longues : exécutées dans la requête (développement, tests) ou par le worker ARQ
    jobs_inline: bool = False

    # IA
    anthropic_api_key: str | None = None
    llm_model_extraction: str = "claude-opus-5-5"
    llm_model_drafting: str = "claude-sonnet-5-5"
    llm_model_light: str = "claude-haiku-5-5"
    # Lecture des pages scannées (images) : un modèle capable de lire l'écriture manuscrite.
    llm_model_ocr: str = "claude-sonnet-5-5"
    ocr_max_pages: int = 40
    # Transcription des enregistrements audio des activités, sur le serveur (faster-whisper) :
    # l'audio ne quitte pas le serveur. Modèles : tiny, base, small, medium, large-v3 (plus
    # précis mais plus lents et plus gourmands en mémoire). Téléchargé au premier usage dans
    # transcription_models_dir ; vide : transcription désactivée.
    transcription_model: str = "small"
    transcription_models_dir: str = "./data/models"
    transcription_device: str = "cpu"
    transcription_compute_type: str = "int8"
    transcription_cpu_threads: int = 2
    # Durée maximale d'un enregistrement transcrit, en minutes.
    max_recording_minutes: int = 90
    # Plafond mensuel des dépenses IA de chaque formule (services/billing.py). Ce réglage ajoute
    # un plafond commun à toutes les organisations, en USD (0 = seulement celui de la formule).
    ai_monthly_budget_usd: float = 0.0
    # Recherche sémantique : embeddings Voyage AI (multilingues). Sans clé, plein texte seul.
    voyage_api_key: str | None = None
    embeddings_model: str = "voyage-3.5"
    # Pages vectorisées au plus par recherche (les suivantes le seront aux recherches d'après).
    embeddings_batch_pages: int = 256
    # Taille maximale du texte envoyé en une fois (au-delà : erreur explicite, pas de troncature)
    llm_max_document_chars: int = 2_000_000

    # SMS de la redevabilité : "simulated" (aucun envoi réel), "twilio" ou "africastalking".
    # Coordonnées affichées à qui choisit de payer par virement ou mobile money ; l'équipe de la
    # plateforme confirme ensuite chaque paiement reçu depuis /admin. Vide : texte indicatif.
    payment_instructions: str = ""
    # Paiement mobile money en ligne par pawaPay (M-Pesa, Airtel Money, Orange Money en RDC).
    # Vide : le mobile money reste annoncé puis confirmé à la main depuis le back-office.
    # Bac à sable par défaut ; en production : https://api.pawapay.io
    # Prestataire du mobile money en ligne : "flexpay" (choix de Serge, 10 décembre 2026) ou
    # "pawapay". Sans jeton pour le prestataire choisi, le mobile money se confirme à la main.
    mobile_money_provider: str = "flexpay"
    # FlexPay (RDC) : jeton et code marchand donnés par FlexPay ; adresses de leur documentation
    # marchande (à confirmer avec FlexPay à l'ouverture du compte).
    flexpay_token: str = ""
    flexpay_merchant: str = ""
    flexpay_payment_url: str = "https://backend.flexpay.cd/api/rest/v1/paymentService"
    flexpay_check_url: str = "https://apicheck.flexpaie.com/api/rest/v1/check"
    pawapay_api_token: str = ""
    pawapay_base_url: str = "https://api.sandbox.pawapay.io"
    # Notifications de l'application mobile (docs/mobile/guide.md). Android : compte de service
    # Firebase (contenu du fichier JSON, tel quel ou en base64). iPhone : clé APNs du compte Apple
    # Developer (contenu du fichier .p8, tel quel ou en base64). Vides : aucun envoi.
    firebase_service_account: str = ""
    apns_key: str = ""
    apns_key_id: str = ""
    apns_team_id: str = ""
    apns_topic: str = "com.ledinitiatives.trasseo.agent"
    # Version d'essai installée depuis Xcode : serveur d'essai d'Apple.
    apns_sandbox: bool = False
    # Option « Rédaction de projets » : prix (USD) et crédits de rédaction compris chaque mois.
    # À FIXER avant la mise en vente : tant qu'une de ces valeurs est vide, l'option est annoncée
    # dans le catalogue mais ne s'achète pas.
    # Lancement gratuit (décision de Serge, 21 décembre 2026) : prix et paiements masqués, toutes
    # les fonctions ouvertes. Valeur par défaut tant que le back-office ne l'a pas réglé
    # (Back-office > Abonnements > Lancement gratuit).
    free_launch: bool = True
    drafting_addon_monthly_usd: Decimal | None = None
    drafting_addon_annual_usd: Decimal | None = None
    drafting_addon_monthly_credits: int | None = None

    @field_validator(
        "drafting_addon_monthly_usd",
        "drafting_addon_annual_usd",
        "drafting_addon_monthly_credits",
        mode="before",
    )
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        """Variable d'environnement présente mais vide (docker compose) : valeur non fixée."""
        return None if isinstance(value, str) and not value.strip() else value

    sms_provider: str = "simulated"
    # Numéro ou identifiant d'expéditeur affiché au destinataire.
    sms_sender: str = ""
    # Secret inclus dans l'URL de réception à déclarer chez le prestataire :
    # /api/v1/sms/inbound/<SMS_WEBHOOK_TOKEN>. Vide : la réception est désactivée.
    sms_webhook_token: str = ""
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    africastalking_username: str | None = None
    africastalking_api_key: str | None = None
    # WhatsApp, canal de messagerie par défaut : "auto" (WhatsApp Cloud API de Meta dès que
    # WHATSAPP_TOKEN et WHATSAPP_PHONE_NUMBER_ID sont renseignés, sinon simulé), "meta",
    # "twilio" ou "simulated" (aucun envoi réel). Guide : docs/messagerie/guide-whatsapp-meta.md.
    whatsapp_provider: str = "auto"
    # Numéro WhatsApp Twilio, ex. +14155238886 (bac à sable).
    twilio_whatsapp_sender: str = ""
    # WhatsApp Cloud API. Les anciens noms META_* restent lus.
    whatsapp_token: str | None = Field(
        default=None, validation_alias=AliasChoices("WHATSAPP_TOKEN", "META_WHATSAPP_TOKEN")
    )
    whatsapp_phone_number_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("WHATSAPP_PHONE_NUMBER_ID", "META_WHATSAPP_PHONE_NUMBER_ID"),
    )
    # Compte WhatsApp Business (WABA) : liste des modèles de message dans le back-office.
    whatsapp_business_account_id: str | None = Field(
        default=None, validation_alias=AliasChoices("WHATSAPP_BUSINESS_ACCOUNT_ID")
    )
    # Secret de l'application Meta : signature X-Hub-Signature-256 des notifications reçues.
    whatsapp_app_secret: str | None = Field(
        default=None, validation_alias=AliasChoices("WHATSAPP_APP_SECRET", "META_APP_SECRET")
    )
    # Jeton choisi librement et recopié chez Meta pour vérifier l'URL de réception
    # (/api/v1/whatsapp/webhook). Vide : SMS_WEBHOOK_TOKEN.
    whatsapp_verify_token: str = Field(
        default="", validation_alias=AliasChoices("WHATSAPP_VERIFY_TOKEN")
    )
    whatsapp_api_version: str = Field(
        default="v23.0", validation_alias=AliasChoices("WHATSAPP_API_VERSION")
    )
    # Modèles de message approuvés par Meta, seuls admis hors de la fenêtre de 24 h qui suit le
    # dernier message de la personne. Valeurs par défaut, modifiables dans le back-office.
    whatsapp_template_followup: str = Field(
        default="", validation_alias=AliasChoices("WHATSAPP_TEMPLATE_FOLLOWUP")
    )
    whatsapp_template_alert: str = Field(
        default="", validation_alias=AliasChoices("WHATSAPP_TEMPLATE_ALERT")
    )
    whatsapp_template_language: str = Field(
        default="fr", validation_alias=AliasChoices("WHATSAPP_TEMPLATE_LANGUAGE")
    )

    @field_validator(
        "whatsapp_token",
        "whatsapp_phone_number_id",
        "whatsapp_business_account_id",
        "whatsapp_app_secret",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def redis_dsn(self) -> str:
        """REDIS_URL, avec REDIS_PASSWORD s'il est défini et absent de l'adresse."""
        if not self.redis_password or "@" in self.redis_url:
            return self.redis_url
        scheme, rest = self.redis_url.split("://", 1)
        return f"{scheme}://:{quote(self.redis_password, safe='')}@{rest}"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @field_validator("public_url")
    @classmethod
    def _public_url_has_host(cls, value: str) -> str:
        """Une adresse sans nom d'hôte (SITE_ADDRESS=:80 donne « https://:80 ») casserait les
        liens des e-mails : on retombe sur localhost, avec le port s'il n'est pas standard."""
        parsed = urlsplit(value)
        if parsed.hostname:
            return value
        try:
            port = parsed.port
        except ValueError:
            port = None
        return f"http://localhost:{port}" if port and port not in (80, 443) else "http://localhost"

    @model_validator(mode="after")
    def _strong_secret(self) -> Self:
        weak = self.secret_key in PLACEHOLDER_SECRETS or len(self.secret_key) < MIN_SECRET_LENGTH
        if self.is_production and weak:
            raise ValueError(
                f"SECRET_KEY doit être une valeur aléatoire d'au moins {MIN_SECRET_LENGTH} "
                'caractères. Exemple : python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
