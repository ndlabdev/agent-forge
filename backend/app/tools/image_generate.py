from typing import Any

from app.config import get_settings
from app.tools.base import Tool

settings = get_settings()

_MAX_PROMPT_LENGTH = 4_000
_MAX_IMAGES_PER_RUN = 5


class ImageGenerateTool(Tool):
    name = "image_generate"
    description = (
        "Generate an image from a text prompt using OpenAI's DALL-E 3. "
        "Returns a URL to the generated image. "
        "Requires OPENAI_API_KEY to be configured. "
        f"Limited to {_MAX_IMAGES_PER_RUN} images per run."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": f"Text description of the image to generate (max {_MAX_PROMPT_LENGTH} chars)",
            },
            "size": {
                "type": "string",
                "enum": ["1024x1024", "1792x1024", "1024x1792"],
                "description": "Image size. Default: 1024x1024",
            },
            "quality": {
                "type": "string",
                "enum": ["standard", "hd"],
                "description": "Image quality. Default: standard",
            },
        },
        "required": ["prompt"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._generate_count = 0

    async def _run(
        self,
        prompt: str,
        size: str = "1024x1024",
        quality: str = "standard",
        **kwargs: Any,
    ) -> str:
        if not settings.OPENAI_API_KEY:
            return "Error: OPENAI_API_KEY is not configured. Set it in .env to enable image generation."

        self._generate_count += 1
        if self._generate_count > _MAX_IMAGES_PER_RUN:
            return f"Error: image generation limit reached ({_MAX_IMAGES_PER_RUN} per run)"

        if len(prompt) > _MAX_PROMPT_LENGTH:
            return f"Error: prompt exceeds {_MAX_PROMPT_LENGTH} character limit"

        if size not in ("1024x1024", "1792x1024", "1024x1792"):
            size = "1024x1024"

        if quality not in ("standard", "hd"):
            quality = "standard"

        import httpx

        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                "https://api.openai.com/v1/images/generations",
                headers={
                    "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "dall-e-3",
                    "prompt": prompt,
                    "n": 1,
                    "size": size,
                    "quality": quality,
                },
            )

        if resp.status_code != 200:
            error_msg = resp.json().get("error", {}).get("message", resp.text[:200])
            return f"Error: image generation failed — {error_msg}"

        data = resp.json()
        image_data = data.get("data", [{}])[0]
        image_url = image_data.get("url", "")
        revised_prompt = image_data.get("revised_prompt", "")

        lines = [
            f"Image generated successfully ({self._generate_count}/{_MAX_IMAGES_PER_RUN} images used)",
            f"URL: {image_url}",
        ]
        if revised_prompt:
            lines.append(f"Revised prompt: {revised_prompt}")

        return "\n".join(lines)
