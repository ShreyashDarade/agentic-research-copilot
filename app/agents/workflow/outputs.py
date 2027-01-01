"""Schemas the chat model must fill in.

They are flat and have no length limits, because providers support different JSON Schema
keywords. The steps enforce the limits instead.
"""

from typing import Literal

from pydantic import BaseModel, Field


class ResearchPlan(BaseModel):
    questions: list[str] = Field(description="Specific questions that sources can answer")


class ExtractedClaim(BaseModel):
    text: str = Field(description="One factual statement in a single sentence")
    evidence_ids: list[str] = Field(description='IDs of the supporting evidence, such as "E1"')


class ExtractedClaims(BaseModel):
    claims: list[ExtractedClaim] = Field(description="The claims, most important first")


class ClaimVerdict(BaseModel):
    reason: str = Field(description="One sentence comparing the claim with the evidence")
    status: Literal["supported", "weakly_supported", "unsupported"]
 