"""Kafka envelope: deliberately not the domain event class."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class IntegrationEventMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    occurred_at: str = Field(alias="occurredAt", min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)
