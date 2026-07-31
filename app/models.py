from typing import List, Optional

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    area_m2: float = Field(gt=0)
    floors: int = Field(default=4, ge=1, le=50)
    budget: float = Field(gt=0)
    service_life_years: int = Field(default=30, gt=0)


class Project(ProjectCreate):
    id: int


class ClimateFactor(BaseModel):
    key: str
    label: str
    value: str
    severity: str  # "norm" | "attention" | "critical"
    note: str


class Passport(BaseModel):
    project: Project
    climate_zone_estimate: str
    freeze_thaw_cycles: int
    heating_degree_days: float
    gsop: float
    heating_period_days: int
    heating_period_mean_temp: Optional[float]
    frost_depth_m: float
    wind_load_kpa: float
    snow_load_kpa: float
    factors: List[ClimateFactor]


class ComplianceCheck(BaseModel):
    code: str
    title: str
    source: str
    status: str  # pass | fail | not_evaluated
    requirement: str
    actual: str
    note: str


class ComplianceSummary(BaseModel):
    passed: int
    failed: int
    not_evaluated: int
    total: int
    verdict: str


class MaterialSpec(BaseModel):
    element: str
    choice: str
    reason: str


class CostBreakdownItem(BaseModel):
    key: str
    label: str
    cost: float
    life_years: int


class CumulativePoint(BaseModel):
    year: int
    value: float


class ReplacementEvent(BaseModel):
    year: int
    component: str
    cost: float


class Scenario(BaseModel):
    tier: str  # economy | optimal | premium
    label: str
    construction_cost: float
    annual_heating_cost: float
    annual_heating_kwh: float
    annual_maintenance_cost: float
    replacement_total: float
    lcc: float
    u_value: float
    energy_class: str
    horizon_years: int
    fits_budget: bool
    materials: List[MaterialSpec]
    explanation: List[str]
    breakdown: List[CostBreakdownItem]
    replacement_events: List[ReplacementEvent]
    cumulative: List[CumulativePoint]
    compliance: List[ComplianceCheck]
    compliance_summary: ComplianceSummary


class BreakEven(BaseModel):
    cheaper_tier: str
    pricier_tier: str
    year: Optional[int]
    note: str


class ScenariosResponse(BaseModel):
    project_id: int
    horizon_years: int
    budget: float
    recommended_tier: str
    recommendation_reason: str
    scenarios: List[Scenario]
    break_even: List[BreakEven]


class Report(BaseModel):
    generated_at: str
    passport: Passport
    scenarios: ScenariosResponse
