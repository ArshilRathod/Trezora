"""Pydantic schemas for structured multi-agent messages and tool arguments."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class InvestigationPlan(BaseModel):
    objective: str = Field(..., description="Core treasury objective extracted from the user request")
    target_entity_code: str = Field(default="US", description="Primary legal entity code under investigation")
    horizon_days: int = Field(default=30, ge=1, le=90)
    duration_days: int = Field(default=30, ge=1, le=180)
    fx_stress_pair: Optional[str] = Field(default="USD/SGD")
    fx_stress_rate: Optional[float] = Field(default=1.46)
    planned_agents: List[str] = Field(default_factory=list)
    rationale: str = ""


class AgentMessage(BaseModel):
    agent_name: str
    status: str
    reasoning_summary: str
    evidence_refs: List[str] = Field(default_factory=list)
    data: Dict[str, Any] = Field(default_factory=dict)


class InvestigationRequest(BaseModel):
    query: str = Field(
        default="Investigate the upcoming US subsidiary liquidity shortage, identify optimal low-cost funding, stress test USD/SGD FX exposure, and verify policy compliance.",
        min_length=3,
    )
    entity_code: Optional[str] = Field(default="US")
    horizon_days: int = Field(default=30, ge=7, le=90)
    duration_days: int = Field(default=30, ge=1, le=180)
    fx_stress_rate: Optional[float] = Field(default=1.46, gt=0)
    custom_source_limits: Optional[Dict[str, float]] = None
    auto_submit_approval: bool = False
