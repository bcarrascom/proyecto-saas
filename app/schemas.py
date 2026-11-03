"""Modelos Pydantic para validar la entrada de formularios."""

import re

from pydantic import BaseModel, ValidationError, field_validator, model_validator

from app.services.clientes import normalizar_email, normalizar_telefono, validar_cumple


class RegistroCliente(BaseModel):
    nombre: str
    telefono: str | None = None
    email: str | None = None
    cumple_dia: int | None = None
    cumple_mes: int | None = None
    cumple_anio: int | None = None
    consentimiento: bool = False

    @field_validator("*", mode="before")
    @classmethod
    def vacio_es_none(cls, valor):
        # Los formularios HTML mandan "" para los campos vacíos.
        if isinstance(valor, str) and not valor.strip():
            return None
        return valor

    @field_validator("nombre", mode="before")
    @classmethod
    def validar_nombre(cls, valor):
        nombre = re.sub(r"\s+", " ", valor or "").strip()
        if not 2 <= len(nombre) <= 80:
            raise ValueError("Ingresa tu nombre.")
        return nombre

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, valor):
        return normalizar_telefono(valor) if valor else None

    @field_validator("email")
    @classmethod
    def validar_email(cls, valor):
        return normalizar_email(valor) if valor else None

    @model_validator(mode="after")
    def validar_conjunto(self):
        if not self.telefono and not self.email:
            raise ValueError("Ingresa tu teléfono o tu correo (al menos uno).")
        validar_cumple(self.cumple_dia, self.cumple_mes, self.cumple_anio)
        if not self.consentimiento:
            raise ValueError("Debes aceptar la política de privacidad para continuar.")
        return self


MENSAJES_POR_CAMPO = {
    "nombre": "Ingresa tu nombre.",
    "cumple_dia": "Revisa la fecha de cumpleaños.",
    "cumple_mes": "Revisa la fecha de cumpleaños.",
    "cumple_anio": "El año de nacimiento no es válido.",
}


def mensajes_de_error(error: ValidationError) -> list[str]:
    """Mensajes en español y sin duplicados, listos para mostrar en el formulario."""
    mensajes = []
    for detalle in error.errors():
        if detalle["type"] == "value_error":
            mensaje = str(detalle["ctx"]["error"])
        else:  # errores de tipo (ej. "abc" en un número): mensaje genérico por campo
            campo = detalle["loc"][0] if detalle["loc"] else ""
            mensaje = MENSAJES_POR_CAMPO.get(campo, "Revisa los datos ingresados.")
        if mensaje not in mensajes:
            mensajes.append(mensaje)
    return mensajes
