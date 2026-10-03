"""image_generate: GPT Image / Gemini image models, stored as run attachments.

The tool no longer calls DALL-E 3 (removed from the OpenAI API) or returns
expiring URLs; the LLM-facing description and schema change accordingly:
aspect_ratio replaces fixed DALL-E sizes, quality is low/medium/high/auto,
and n allows variations.

Revision ID: i8m9g0e1n2r3
Revises: r4u5s6a7g8e9
Create Date: 2026-10-03
"""
import json

from alembic import op
import sqlalchemy as sa


revision = "i8m9g0e1n2r3"
down_revision = "r4u5s6a7g8e9"
branch_labels = None
depends_on = None

_DESCRIPTION = "Generate images from a text description. The images are saved to the run and shown to the user automatically — describe what you made, but don't paste links or file paths."
_SCHEMA = {
    "type": "object",
    "properties": {
        "prompt": {
            "type": "string",
            "maxLength": 4000,
            "description": "Detailed description: subject, style, composition, colors, lighting. Put any text that must appear in the image in quotes."
        },
        "aspect_ratio": {
            "type": "string",
            "enum": [
                "1:1",
                "3:2",
                "2:3",
                "4:3",
                "3:4",
                "16:9",
                "9:16"
            ],
            "description": "Default 1:1. 16:9 / 3:2 / 4:3 landscape, 9:16 / 2:3 / 3:4 portrait."
        },
        "quality": {
            "type": "string",
            "enum": [
                "auto",
                "low",
                "medium",
                "high"
            ],
            "description": "Default auto. low is faster and cheaper (drafts); high for final assets."
        },
        "n": {
            "type": "integer",
            "minimum": 1,
            "maximum": 4,
            "description": "Number of variations (default 1)."
        }
    },
    "required": [
        "prompt"
    ]
}

_OLD_DESCRIPTION = "Generate an image from a text description."
_OLD_SCHEMA = {
    "type": "object",
    "required": ["prompt"],
    "properties": {
        "prompt": {"type": "string", "maxLength": 4000},
        "size": {"enum": ["1024x1024", "1792x1024", "1024x1792"], "type": "string"},
        "quality": {"enum": ["standard", "hd"], "type": "string"},
    },
}


def _set(description: str, schema: dict) -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE tools SET description = :d, input_schema = CAST(:s AS jsonb), updated_at = now() "
            "WHERE name = 'image_generate'"
        ),
        {"d": description, "s": json.dumps(schema)},
    )


def upgrade() -> None:
    _set(_DESCRIPTION, _SCHEMA)


def downgrade() -> None:
    _set(_OLD_DESCRIPTION, _OLD_SCHEMA)
