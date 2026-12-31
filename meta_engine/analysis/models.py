"""Pydantic v2 schemas for validated, reproducible statistical meta-analysis."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from meta_engine.core.models import new_id, utc_now_iso


class OutcomeType(str, Enum):
    BINARY = "binary"
    CONTINUOUS = "continuous"
    TIME_TO_EVENT = "time_to_event"
    PROPORTION = "proportion"  # single-arm: prevalence, incidence proportion, event rate
    SINGLE_MEAN = "single_mean"  # single-arm mean
    RATE = "rate"  # single-arm: events per person-time
    RATE_RATIO = "rate_ratio"  # events per person-time in two groups
    CORRELATION = "correlation"  # how two things go together in one group of people
    ACCURACY = "accuracy"  # a test against a reference standard: pooled in accuracy.py, not by the engine
    ADJUSTED = "adjusted"  # a ratio or difference as the paper gives it, often adjusted, with its CI or SE: the generic inverse-variance method


ONE_GROUP = (OutcomeType.PROPORTION, OutcomeType.SINGLE_MEAN, OutcomeType.RATE)
RATES = (OutcomeType.RATE, OutcomeType.RATE_RATIO)


class EffectMeasure(str, Enum):
    OR = "OR"
    RR = "RR"
    RD = "RD"
    MD = "MD"
    SMD = "SMD"
    HEDGES_G = "HEDGES_G"
    HR = "HR"
    PLOGIT = "PLOGIT"  # logit-transformed proportion
    PFT = "PFT"  # Freeman-Tukey double-arcsine proportion
    MEAN = "MEAN"
    IR = "IR"  # incidence rate for 1,000 person-years, on the log scale
    IRR = "IRR"  # incidence rate ratio
    ZCOR = "ZCOR"  # correlation, pooled as Fisher's z
    ROM = "ROM"  # ratio of means, on the log scale (Friedrich 2008)


class ModelType(str, Enum):
    FIXED = "fixed"
    RANDOM = "random"


class Estimator(str, Enum):
    FE = "FE"
    DL = "DL"
    REML = "REML"
    MH = "MH"  # Mantel-Haenszel: fixed effect from the counts themselves, no correction for zero events
    PETO = "PETO"  # Peto odds ratio: fixed effect, for rare events
    GLMM = "GLMM"  # binomial-normal random-intercept logistic model (PLOGIT only)


class CIMethod(str, Enum):
    """How the random-effects confidence interval and test are calculated."""

    NORMAL = "normal"  # Wald: treats the between-study variance as if it were known
    HKSJ = "hksj"  # Hartung-Knapp-Sidik-Jonkman: t distribution with k-1 df and a rescaled SE


class ZeroEventMethod(str, Enum):
    EXCLUDE = "exclude"
    CONTINUITY_0_5 = "continuity_0.5"


class StudyInput(BaseModel):
    """Validated study-level statistical input linked to extraction provenance."""

    model_config = ConfigDict(extra="ignore")

    study_id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    report_id: str | None = None
    extraction_version_ids: list[str] = Field(default_factory=list)
    human_verified: bool = False  # must be stated explicitly; never assumed
    outcome_name: str = ""
    unit: str | None = None
    follow_up: str | None = None
    subgroup: str | None = None
    risk_of_bias: str | None = None

    # Binary outcome inputs (2x2 table)
    events_treat: int | None = Field(default=None, ge=0)
    total_treat: int | None = Field(default=None, gt=0)
    events_ctrl: int | None = Field(default=None, ge=0)
    total_ctrl: int | None = Field(default=None, gt=0)

    # Continuous outcome inputs
    mean_treat: float | None = None
    sd_treat: float | None = Field(default=None, gt=0)
    n_treat: int | None = Field(default=None, gt=1)
    mean_ctrl: float | None = None
    sd_ctrl: float | None = Field(default=None, gt=0)
    n_ctrl: int | None = Field(default=None, gt=1)

    # Single-arm inputs (proportion: events/total; mean: mean/sd/n)
    events: int | None = Field(default=None, ge=0)
    total: int | None = Field(default=None, gt=0)
    mean: float | None = None
    sd: float | None = Field(default=None, gt=0)
    n: int | None = Field(default=None, gt=1)

    # Correlation, with `n`
    r: float | None = Field(default=None, gt=-1, lt=1)

    # A result as the paper gives it (generic inverse variance): the estimate on its own scale, with its 95% CI, or the SE
    # of the estimate (of its log, for a ratio). `n`, where given, is the number of people
    estimate: float | None = None
    ci_lower: float | None = None
    ci_upper: float | None = None
    se_estimate: float | None = Field(default=None, gt=0)

    # Person-years, with `events` or with `events_treat` and `events_ctrl`
    time: float | None = Field(default=None, gt=0)
    time_treat: float | None = Field(default=None, gt=0)
    time_ctrl: float | None = Field(default=None, gt=0)

    # Groups of people were randomised, such as schools or wards: people for each group, and how alike they are
    cluster_size: float | None = Field(default=None, gt=1)
    icc: float | None = Field(default=None, ge=0, lt=1)
    # Everybody got both treatments: how closely the two values of a person go together
    pair_r: float | None = Field(default=None, gt=-1, lt=1)

    # Accuracy of a test
    tp: int | None = Field(default=None, ge=0)
    fp: int | None = Field(default=None, ge=0)
    fn: int | None = Field(default=None, ge=0)
    tn: int | None = Field(default=None, ge=0)

    # Time-to-event outcome inputs
    hr: float | None = Field(default=None, gt=0)
    log_hr: float | None = None
    se_log_hr: float | None = Field(default=None, gt=0)
    ci_lower_hr: float | None = Field(default=None, gt=0)
    ci_upper_hr: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _validate_counts_and_finiteness(self) -> StudyInput:
        import math

        if self.events_treat is not None and self.total_treat is not None:
            if self.events_treat > self.total_treat:
                raise ValueError(f"Study '{self.label}': events_treat ({self.events_treat}) exceeds total_treat ({self.total_treat}).")
        if self.events_ctrl is not None and self.total_ctrl is not None:
            if self.events_ctrl > self.total_ctrl:
                raise ValueError(f"Study '{self.label}': events_ctrl ({self.events_ctrl}) exceeds total_ctrl ({self.total_ctrl}).")
        if self.events is not None and self.total is not None and self.events > self.total:
            raise ValueError(f"Study '{self.label}': events ({self.events}) exceeds total ({self.total}).")
        if self.ci_lower_hr is not None and self.ci_upper_hr is not None:
            if self.ci_lower_hr >= self.ci_upper_hr:
                raise ValueError(f"Study '{self.label}': ci_lower_hr must be strictly less than ci_upper_hr.")
        for fname in (
            "mean_treat", "sd_treat", "mean_ctrl", "sd_ctrl", "mean", "sd", "r", "cluster_size", "icc", "pair_r", "time", "time_treat", "time_ctrl",
            "hr", "log_hr", "se_log_hr", "ci_lower_hr", "ci_upper_hr",
        ):
            val = getattr(self, fname)
            if val is not None and not math.isfinite(val):
                raise ValueError(f"Study '{self.label}': field '{fname}' must be finite, got {val}.")
        return self


class StudyEffect(BaseModel):
    """Calculated study-level effect size with variance, CI, weights, and provenance."""

    study_id: str
    label: str
    report_id: str | None = None
    extraction_version_ids: list[str] = Field(default_factory=list)
    human_verified: bool = True
    subgroup: str | None = None
    risk_of_bias: str | None = None
    effect_measure: EffectMeasure
    on_log_scale: bool
    estimate: float  # log scale for OR/RR/HR; raw scale for RD/MD/SMD/HEDGES_G
    display_estimate: float  # back-transformed for ratio measures
    se: float
    variance: float
    ci_lower: float
    ci_upper: float
    display_ci_lower: float
    display_ci_upper: float
    weight_fixed: float = 0.0
    weight_random: float = 0.0
    continuity_correction_applied: float | None = None
    direction_note: str = ""
    raw_inputs: dict[str, Any] = Field(default_factory=dict)


class HeterogeneityStats(BaseModel):
    """Cochran's Q, df, p-value, tau², I², and H²."""

    q: float
    q_df: int
    q_pvalue: float
    tau2: float
    i2: float
    h2: float
    # 95% intervals by the Q-profile method (Viechtbauer 2007), as metafor's confint(). None for one study or a fixed model
    tau2_ci_lower: float | None = None
    tau2_ci_upper: float | None = None
    i2_ci_lower: float | None = None
    i2_ci_upper: float | None = None
    h2_ci_lower: float | None = None
    h2_ci_upper: float | None = None


class PooledEstimate(BaseModel):
    """Pooled fixed-effect or random-effects meta-analysis result."""

    model: ModelType
    estimator: Estimator
    effect_measure: EffectMeasure
    on_log_scale: bool
    estimate: float
    display_estimate: float
    se: float
    ci_lower: float
    ci_upper: float
    display_ci_lower: float
    display_ci_upper: float
    ci_method: CIMethod = CIMethod.NORMAL
    # The t statistic (k-1 df) with HKSJ. None for single-arm measures, where "effect = 0" is not a meaningful hypothesis
    z_value: float | None = None
    p_value: float | None = None
    # 95% range for the true value in a new setting (random-effects, k >= 3)
    display_pi_lower: float | None = None
    display_pi_upper: float | None = None
    pi_df: int | None = None  # degrees of freedom of the prediction interval. Results from before 1.14 have none and used k - 2
    k_studies: int
    heterogeneity: HeterogeneityStats


class SubgroupResult(BaseModel):
    subgroup_name: str
    k_studies: int
    pooled_fixed: PooledEstimate
    pooled_random: PooledEstimate


class SubgroupAnalysisResult(BaseModel):
    """Subgroup pooling with formal between-subgroup interaction test (Q_between)."""

    subgroups: list[SubgroupResult]
    q_between: float
    df_between: int
    p_between: float
    interpretation_note: str


class SensitivityEntry(BaseModel):
    label: str
    k_studies: int
    display_estimate: float
    display_ci_lower: float
    display_ci_upper: float
    p_value: float | None = None
    tau2: float
    i2: float


class PublicationBiasResult(BaseModel):
    """Egger's regression test and exploratory trim-and-fill (safeguarded by k >= 10)."""

    performed: bool
    k_studies: int
    min_studies_required: int = 10
    egger_intercept: float | None = None
    egger_se: float | None = None
    egger_t: float | None = None
    egger_p: float | None = None
    trim_and_fill_k0: int | None = None
    trim_and_fill_adjusted_display: float | None = None
    # Side where studies seem to be missing. None on results saved before trim-and-fill was corrected
    trim_and_fill_side: str | None = None
    trim_and_fill_display_ci_lower: float | None = None
    trim_and_fill_display_ci_upper: float | None = None
    # Step-function selection model (Vevea and Hedges 1995), on the reported scale. None when it could not be fitted
    selection_display: float | None = None
    selection_display_ci_lower: float | None = None
    selection_display_ci_upper: float | None = None
    selection_delta: float | None = None
    selection_p: float | None = None
    selection_side: str | None = None
    selection_note: str = ""
    # PET and PEESE (Stanley and Doucouliagos 2014): the effect of a study with no sampling error
    pet_display: float | None = None
    pet_p: float | None = None
    peese_display: float | None = None
    peese_display_ci_lower: float | None = None
    peese_display_ci_upper: float | None = None
    pet_display_ci_lower: float | None = None
    pet_display_ci_upper: float | None = None
    use_peese: bool | None = None
    fail_safe_n: int | None = None
    begg_tau: float | None = None  # Begg and Mazumdar's rank correlation
    begg_p: float | None = None
    note: str = ""


class ExcludedStudy(BaseModel):
    study_id: str
    label: str
    reason: str


class MetaAnalysisConfig(BaseModel):
    """Reproducible analysis configuration snapshot."""

    outcome_name: str = "Primary Outcome"
    outcome_type: OutcomeType
    effect_measure: EffectMeasure
    estimator: Estimator = Estimator.REML
    fixed_method: Estimator = Estimator.FE  # how the fixed effect is pooled: FE (inverse variance), MH or PETO
    ci_method: CIMethod = CIMethod.NORMAL  # stays the default so that saved analyses reproduce exactly
    zero_event_method: ZeroEventMethod = ZeroEventMethod.EXCLUDE
    require_human_verified: bool = True
    alpha: float = Field(default=0.05, gt=0.0, lt=0.5)
    subgroup_analysis: bool = True
    exclude_high_rob_sensitivity: bool = True
    direction_description: str = "Positive/higher values favor treatment unless otherwise specified by outcome definition."
    # A study with means and Ns but no SD: "pooled" borrows the pooled SD of the other studies, "largest" their largest (Cochrane Handbook 6.5.2.7)
    borrow_sd: str = ""

    @model_validator(mode="after")
    def _resolve_estimator(self) -> MetaAnalysisConfig:
        if self.borrow_sd not in ("", "pooled", "largest"):
            raise ValueError("Borrow the pooled or the largest SD of the other studies.")
        if self.borrow_sd and self.outcome_type != OutcomeType.CONTINUOUS:
            raise ValueError("Only the SDs of means can be borrowed from other studies.")
        if self.fixed_method != Estimator.FE:
            if self.estimator != Estimator.FE or self.fixed_method not in (Estimator.MH, Estimator.PETO):
                raise ValueError("Mantel-Haenszel and Peto belong to the fixed-effect model.")
            if self.outcome_type == OutcomeType.ADJUSTED:
                raise ValueError("Mantel-Haenszel and Peto need the counts of each group. Results given with their CI are pooled by the inverse of their variance.")
            if self.effect_measure not in ((EffectMeasure.OR,) if self.fixed_method == Estimator.PETO else (EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.RD)):
                raise ValueError("Peto needs the odds ratio, and Mantel-Haenszel a measure for events in two groups.")
        if self.effect_measure == EffectMeasure.PLOGIT and "estimator" not in self.model_fields_set:
            self.estimator = Estimator.GLMM
        if self.estimator == Estimator.GLMM and self.effect_measure != EffectMeasure.PLOGIT:
            raise ValueError("The GLMM estimator is only available for proportions on the logit scale (PLOGIT).")
        if self.ci_method == CIMethod.HKSJ and self.estimator in (Estimator.GLMM, Estimator.FE):
            raise ValueError("The Hartung-Knapp interval needs a random-effects model fitted with REML or DL.")
        return self


class MetaAnalysisResult(BaseModel):
    """Complete, immutable, provenance-linked meta-analysis output."""

    analysis_id: str = Field(default_factory=new_id)
    project_id: str = ""
    created_at: str = Field(default_factory=utc_now_iso)
    config: MetaAnalysisConfig
    library_versions: dict[str, str] = Field(default_factory=dict)
    k_eligible: int
    k_included: int
    included_studies: list[StudyEffect]
    excluded_studies: list[ExcludedStudy] = Field(default_factory=list)
    pooled_fixed: PooledEstimate
    pooled_random: PooledEstimate
    subgroups: SubgroupAnalysisResult | None = None
    leave_one_out: list[SensitivityEntry] = Field(default_factory=list)
    sensitivity_estimators: list[SensitivityEntry] = Field(default_factory=list)
    sensitivity_rob: list[SensitivityEntry] = Field(default_factory=list)
    publication_bias: PublicationBiasResult
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    input_snapshot: list[dict[str, Any]] = Field(default_factory=list)
