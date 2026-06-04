"""Context resolution from parsed source or user-supplied context."""

from __future__ import annotations

from app.models.schemas import SemanticState
from app.semantic.code_context import context_from_program_lines
from app.semantic.quantum_semantic import collapse_state, get_superposition


def resolve_from_code_context(
    field_name: str,
    program_context: list[str] | None = None,
    user_context: dict | None = None,
) -> SemanticState:
    ctx: dict = {}
    if user_context:
        ctx.update({k.upper(): v for k, v in user_context.items()})
    if program_context:
        parsed = context_from_program_lines(program_context)
        ctx.update(parsed)

    if ctx:
        return collapse_state(field_name, ctx)
    return get_superposition(field_name)
