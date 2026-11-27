from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class SprintDatesUpdateRequest(BaseModel):
    sprint_start_date: date = Field(description="Sprint start date (inclusive)")
    sprint_end_date: date = Field(description="Sprint end date (inclusive)")


class SprintResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sprint_id: int
    project_id: int
    sprint_name: str
    sprint_start_date: date | None
    sprint_end_date: date | None