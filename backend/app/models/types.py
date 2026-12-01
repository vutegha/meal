"""Types de colonnes partagés par les modèles."""

from sqlalchemy import Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.core.crypto import decrypt_field, encrypt_field


class EncryptedText(TypeDecorator[str]):
    """Texte chiffré à l'écriture et déchiffré à la lecture (app/core/crypto.py)."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        return None if value is None else encrypt_field(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        return None if value is None else decrypt_field(value)
