from typing import Any

from pydantic import BaseModel, ConfigDict


class JobResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    counts: dict[str, Any]
