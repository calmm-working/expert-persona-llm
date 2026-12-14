"""YAML loader utilities for expert persona configurations."""

from __future__ import annotations

from pathlib import Path

import yaml

from persona_llm.persona.schema import PersonaConfig


def load_persona(path: str | Path) -> PersonaConfig:
    """Load and validate a PersonaConfig from a YAML file."""
    file_path = Path(path)
    raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Persona file must contain a YAML mapping: {file_path}")
    return PersonaConfig.model_validate(raw)


def list_personas(experts_dir: str | Path) -> list[PersonaConfig]:
    """Load all non-template (`_*.yaml`) persona files from `experts_dir`."""
    directory = Path(experts_dir)
    personas: list[PersonaConfig] = []
    for path in sorted(directory.glob("*.yaml")):
        if path.stem.startswith("_"):
            continue
        personas.append(load_persona(path))
    return personas
