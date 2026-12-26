"""Pydantic v2 schemas for FinPulse API requests and responses."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _validate_iso_date(value: str) -> str:
    try:
        dt.date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Date must be in YYYY-MM-DD format.") from exc
    return value


class SettingsResponse(BaseModel):
    as_of_date: str
    current_balance_paise: int
    safety_limit_paise: int
    monthly_income_paise: int
    currency: str = "INR"


class SettingsUpdateRequest(BaseModel):
    as_of_date: str | None = None
    current_balance_paise: int | None = None
    safety_limit_paise: int | None = Field(default=None, ge=0)
    monthly_income_paise: int | None = Field(default=None, ge=0)

    @field_validator("as_of_date")
    @classmethod
    def check_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v) if v is not None else None


class PlannedItemCreate(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    item_date: str
    amount_paise: int
    item_type: Literal["income", "bill", "planned_expense"]
    category: str = Field(default="Planned", max_length=60)

    @field_validator("item_date")
    @classmethod
    def check_item_date(cls, v: str) -> str:
        return _validate_iso_date(v)


class PlannedItemResponse(PlannedItemCreate):
    id: int


class GoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    target_amount_paise: int = Field(gt=0)
    current_saved_paise: int = Field(default=0, ge=0)
    target_date: str | None = None

    @field_validator("target_date")
    @classmethod
    def check_target_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v) if v is not None else None


class GoalResponse(GoalCreate):
    id: int


class ColumnMapping(BaseModel):
    date_column: str
    description_column: str
    amount_mode: Literal["signed", "debit_credit"]
    amount_column: str | None = None
    debit_column: str | None = None
    credit_column: str | None = None
    balance_column: str | None = None
    header_row_index: int = Field(default=0, ge=0)
    date_dayfirst: bool = True


class CsvPreviewResponse(BaseModel):
    filename: str
    delimiter: str
    encoding: str
    header_row_index: int
    headers: list[str]
    sample_rows: list[list[str]]
    total_data_rows: int
    suggested_mapping: ColumnMapping
    preamble_rows_skipped: int


class RejectedRow(BaseModel):
    row_number: int
    reason: str
    raw_preview: str


class CsvImportResponse(BaseModel):
    batch_id: int
    filename: str
    imported_as_of_date: str
    total_rows: int
    inserted_rows: int
    duplicate_rows: int
    rejected_rows: int
    rejected_details: list[RejectedRow]
    inferred_latest_date: str | None = None
    inferred_latest_balance_paise: int | None = None


class ImportBatchResponse(BaseModel):
    id: int
    filename: str
    imported_as_of_date: str
    total_rows: int
    inserted_rows: int
    duplicate_rows: int
    rejected_rows: int


class TransactionResponse(BaseModel):
    id: int
    tx_date: str
    description: str
    merchant_norm: str
    amount_paise: int
    balance_after_paise: int | None
    tx_type: Literal["debit", "credit"]
    category: str
    category_source: Literal["none", "rule", "ml", "user"]
    category_confidence: float | None
    is_refund_or_transfer: bool
    is_recurring: bool
    needs_review: bool


class TransactionListResponse(BaseModel):
    total: int
    items: list[TransactionResponse]


class CategoryUpdateRequest(BaseModel):
    category: str = Field(min_length=1, max_length=40)


class CategoryUpdateResponse(BaseModel):
    tx_id: int
    merchant_norm: str
    category: str
    updated_transactions: int
    training_seconds: float
    needs_review_count: int
    model_trained: bool


class CategorizeRunResponse(BaseModel):
    total_transactions: int
    user_overridden: int
    rule_matched: int
    ml_classified: int
    needs_review_count: int
    refund_or_transfer_count: int
    training_seconds: float
    sample_count: int
    model_trained: bool


class CategoryBreakdownItem(BaseModel):
    category: str
    count: int
    debit_paise: int
    credit_paise: int


class ModelRunInfo(BaseModel):
    model_name: str
    ran_as_of_date: str
    training_seconds: float
    sample_count: int
    metrics: dict


class CategorySummaryResponse(BaseModel):
    available_categories: list[str]
    total_transactions: int
    needs_review_count: int
    user_corrected_count: int
    rule_matched_count: int
    ml_classified_count: int
    refunds_transfers_count: int
    confidence_threshold: float
    by_category: list[CategoryBreakdownItem]
    last_model_run: ModelRunInfo | None = None


class DemoLoadRequest(BaseModel):
    fixture: Literal["synthetic_6m", "deck_30day"] = "synthetic_6m"
    wipe_existing: bool = True


class DemoLoadResponse(BaseModel):
    fixture: str
    as_of_date: str
    inserted_rows: int
    duplicate_rows: int
    rejected_rows: int
    current_balance_paise: int
    safety_limit_paise: int
    note: str


class WipeResponse(BaseModel):
    deleted_counts: dict[str, int]
    status: str = "wiped"


class RecurringRuleResponse(BaseModel):
    id: int
    label: str
    merchant_norm: str
    direction: Literal["income", "expense"]
    cadence: Literal["weekly", "biweekly", "monthly", "quarterly"]
    typical_amount_paise: int
    day_of_month: int | None
    next_expected_date: str | None
    status: Literal["detected", "confirmed", "dismissed"]
    is_manual: bool
    category: str
    is_upcoming: bool


class RecurringListResponse(BaseModel):
    as_of_date: str
    rules: list[RecurringRuleResponse]
    active_monthly_income_paise: int
    active_monthly_expense_paise: int
    confirmed_count: int
    detected_count: int
    dismissed_count: int


class RecurringDetectResponse(BaseModel):
    detected_new: int
    updated_existing: int
    preserved_user_rules: int
    total_active_rules: int
    linked_transactions: int


class RecurringRuleCreate(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    direction: Literal["income", "expense"]
    cadence: Literal["weekly", "biweekly", "monthly", "quarterly"]
    typical_amount_paise: int = Field(gt=0)
    next_expected_date: str
    category: str = Field(default="Bills", max_length=40)
    day_of_month: int | None = Field(default=None, ge=1, le=31)

    @field_validator("next_expected_date")
    @classmethod
    def check_next_date(cls, v: str) -> str:
        return _validate_iso_date(v)


class RecurringRuleUpdate(BaseModel):
    status: Literal["detected", "confirmed", "dismissed"] | None = None
    label: str | None = Field(default=None, min_length=1, max_length=100)
    typical_amount_paise: int | None = Field(default=None, gt=0)
    next_expected_date: str | None = None
    category: str | None = Field(default=None, max_length=40)

    @field_validator("next_expected_date")
    @classmethod
    def check_upd_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v) if v is not None else None


class ScheduledEventResponse(BaseModel):
    date: str
    label: str
    amount_paise: int
    source: str
    category: str
    rule_id: int | None = None
    is_essential: bool = False


class ForecastDayResponse(BaseModel):
    day_index: int
    date: str
    opening_balance_paise: int
    scheduled_income_paise: int
    scheduled_payments_paise: int
    variable_spend_paise: int
    closing_balance_paise: int
    lower_balance_paise: int
    upper_balance_paise: int
    events: list[ScheduledEventResponse]


class ActualBalancePoint(BaseModel):
    date: str
    actual_balance_paise: int


class BacktestResponse(BaseModel):
    origin_count: int
    test_horizon_days: int
    history_days: int
    holt_winters_mae_paise: int | None
    holt_winters_rmse_paise: int | None
    simple_average_mae_paise: int | None
    simple_average_rmse_paise: int | None
    winner: str
    elapsed_seconds: float
    note: str


class ForecastResponse(BaseModel):
    as_of_date: str
    start_date: str
    horizon_days: int
    opening_balance_paise: int
    safety_limit_paise: int
    method_used: str
    fallback_reason: str | None
    fit_seconds: float
    variable_history_days: int
    range_basis: str
    daily_error_spread_paise: int
    lowest_balance_paise: int
    lowest_balance_date: str
    ending_balance_paise: int
    ending_lower_paise: int
    ending_upper_paise: int
    backtest: BacktestResponse | None = None
    actual_history: list[ActualBalancePoint]
    days: list[ForecastDayResponse]


class AlertDriver(BaseModel):
    label: str
    date: str
    amount_paise: int
    source: str
    category: str
    is_essential: bool


class AlertItem(BaseModel):
    code: str
    severity: Literal["ok", "range_warning", "breach", "negative"]
    title: str
    date: str
    day_index: int
    balance_paise: int
    message: str


class AlertsResponse(BaseModel):
    as_of_date: str
    start_date: str
    horizon_days: int
    method_used: str
    has_alert: bool
    severity: Literal["ok", "range_warning", "breach", "negative"]
    safety_limit_paise: int
    first_breach_date: str | None
    first_breach_day_index: int | None
    first_breach_balance_paise: int | None
    first_range_breach_date: str | None
    lowest_balance_paise: int
    lowest_balance_date: str | None
    lowest_balance_day_index: int | None
    shortfall_below_limit_paise: int
    drivers: list[AlertDriver]
    summary_message: str
    alerts: list[AlertItem]


class WhatIfAdjustment(BaseModel):
    type: Literal[
        "new_emi",
        "income_change",
        "spending_reduction",
        "one_time_expense",
        "move_payment",
        "cancel_payment",
    ]
    label: str | None = Field(default=None, max_length=100)
    amount_paise: int | None = None
    delta_paise: int | None = None
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    tenure_months: int | None = Field(default=None, ge=1, le=360)
    daily_reduction_paise: int | None = Field(default=None, ge=0)
    total_reduction_paise: int | None = Field(default=None, ge=0)
    start_day: int | None = Field(default=None, ge=1, le=90)
    end_day: int | None = Field(default=None, ge=1, le=90)
    date: str | None = None
    day_index: int | None = Field(default=None, ge=1, le=90)
    rule_id: int | None = None
    new_date: str | None = None
    new_day_index: int | None = Field(default=None, ge=1, le=90)


class WhatIfRequest(BaseModel):
    scenario_name: str = Field(default="What-If Scenario", max_length=100)
    horizon_days: int = Field(default=30, ge=1, le=90)
    as_of_date: str | None = None
    start_date: str | None = None
    adjustments: list[WhatIfAdjustment] = Field(min_length=1, max_length=10)


class WhatIfAlertSubset(BaseModel):
    has_alert: bool
    severity: Literal["ok", "range_warning", "breach", "negative"]
    safety_limit_paise: int
    first_breach_date: str | None
    first_breach_day_index: int | None
    first_breach_balance_paise: int | None
    first_range_breach_date: str | None
    lowest_balance_paise: int
    lowest_balance_date: str | None
    lowest_balance_day_index: int | None
    shortfall_below_limit_paise: int
    drivers: list[AlertDriver]
    summary_message: str
    alerts: list[AlertItem]


class WhatIfResponse(BaseModel):
    scenario_name: str
    as_of_date: str
    start_date: str
    horizon_days: int
    method_used: str
    safety_limit_paise: int
    mutated_database: bool
    applied_notes: list[str]
    baseline_ending_balance_paise: int
    scenario_ending_balance_paise: int
    ending_delta_paise: int
    baseline_lowest_balance_paise: int
    scenario_lowest_balance_paise: int
    lowest_delta_paise: int
    baseline_alerts: WhatIfAlertSubset
    scenario_alerts: WhatIfAlertSubset
    baseline_days: list[ForecastDayResponse]
    scenario_days: list[ForecastDayResponse]


class AnomalyItem(BaseModel):
    tx_id: int
    tx_date: str
    description: str
    merchant_norm: str
    category: str
    amount_paise: int
    anomaly_score: float
    ratio_to_category_median: float
    ratio_to_overall_median: float
    reason: str


class AnomaliesResponse(BaseModel):
    as_of_date: str
    model_used: str
    sample_count: int
    fit_seconds: float
    flagged_count: int
    flagged_tx_ids: list[int]
    items: list[AnomalyItem]
    note: str


class HealthMetric(BaseModel):
    label: str
    value_pct: float | None
    status: str
    formula_template: str
    formula_evaluated: str
    note: str


class DiscretionaryItem(BaseModel):
    category: str
    amount_paise: int


class HealthIndicatorsResponse(BaseModel):
    as_of_date: str
    window_start: str
    window_end: str
    window_days: int
    total_income_paise: int
    total_expenses_paise: int
    net_savings_paise: int
    total_emi_paise: int
    savings_rate: HealthMetric
    emi_to_income_ratio: HealthMetric
    discretionary_breakdown: list[DiscretionaryItem]


class InsightsResponse(BaseModel):
    health: HealthIndicatorsResponse
    anomalies: AnomaliesResponse


class AssistantStatusResponse(BaseModel):
    available: bool
    ollama_url: str
    configured_model: str | None
    installed_models: list[str]
    approved_tools: list[str]
    message: str


class AssistantAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    as_of_date: str | None = None


class AssistantAskResponse(BaseModel):
    status: str
    reply: str
    tool_used: str | None
    tool_args: dict | None
    tool_result: dict | None
    verification_status: str
    blocked_numbers: list[str]
    model_used: str | None


class SmartActionItem(BaseModel):
    rank: int
    id: str
    title: str
    description: str
    adjustment: dict
    baseline_lowest_balance_paise: int
    revised_lowest_balance_paise: int
    lowest_delta_paise: int
    baseline_ending_balance_paise: int
    revised_ending_balance_paise: int
    ending_delta_paise: int
    clears_alert: bool
    revised_alert_severity: str


class SmartActionsResponse(BaseModel):
    as_of_date: str
    horizon_days: int
    shortfall_detected: bool
    shortfall_below_limit_paise: int
    baseline_lowest_balance_paise: int
    baseline_ending_balance_paise: int
    top_discretionary_categories: list[DiscretionaryItem]
    driving_payments: list[AlertDriver]
    actions: list[SmartActionItem]
    disclaimer: str
    summary: str
