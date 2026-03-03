from pydantic import BaseModel


class AgentTemplateOut(BaseModel):
    id: str
    name: str
    description: str | None
    system_prompt: str
    model_preference: str
    tools: list[str]
    max_steps: int
    max_budget: float
    category: str
    icon: str

    model_config = {"from_attributes": True}
