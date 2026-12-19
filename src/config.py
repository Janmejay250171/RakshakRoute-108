"""Core configuration and clinical/corridor constants for RakshakRoute-108."""

from dataclasses import dataclass
from enum import Enum


class AmbulanceTier(str, Enum):
    BLS = "BLS"
    ALS = "ALS"


class ClinicalState(str, Enum):
    MINOR = "MINOR"
    AIRWAY_UNSTABLE = "AIRWAY_UNSTABLE"
    SEVERE_TBI = "SEVERE_TBI"
    HEMORRHAGIC_SHOCK = "HEMORRHAGIC_SHOCK"


class TimeOfDay(str, Enum):
    DAY = "DAY"
    NIGHT_2AM = "NIGHT_2AM"


class WeatherCondition(str, Enum):
    DRY = "DRY"
    MONSOON_RAIN = "MONSOON_RAIN"
    MONSOON_CUTOFF = "MONSOON_CUTOFF"


@dataclass(frozen=True)
class CorridorSpeedProfile:
    """Empirical speed assumptions (km/h) for NH-55 Cuttack-Dhenkanal-Angul-Talcher.

    NH-55 has active four-laning bottlenecks, incomplete flyovers, and unmarked diversions
    between Manguli-Dhenkanal-Meramandali-Banarpal, plus monsoon waterlogging hotspots.
    Values represent mean ambulance travel speeds (marked explicitly as parametric until
    calibrated with corridor probe timings).
    """

    finished_4lane_day_kmh: float = 58.0
    finished_4lane_night_kmh: float = 48.0
    construction_zone_day_kmh: float = 30.0
    construction_zone_night_kmh: float = 23.0
    feeder_rural_day_kmh: float = 34.0
    feeder_rural_night_kmh: float = 26.0
    monsoon_speed_multiplier: float = 0.65
    monsoon_cutoff_penalty_min: float = 35.0


@dataclass(frozen=True)
class ClinicalDriveLimits:
    """Clinician-reviewed drive-time ceilings (minutes) for TBI vs Hemorrhagic Shock.

    Updated 2026-12-19 per anonymous clinical review (PhD Scholar, AIIMS Rishikesh):
    - Severe TBI (GCS <= 13, patent airway): BLS capped at 30 min (no advanced airway/O2
      titration); ALS tolerates 60 min (endotracheal/suction/oxygenation en route to CT+OT).
      Reviewer noted exact TBI cutoff depends on patient vitals (ERCP override enabled).
    - Hemorrhagic Shock (SBP < 90 mmHg): tightened from 15 min -> 10 min BLS ceiling because
      BLS lacks IV crystalloids/TXA/blood-product resuscitation; ALS tolerates 30 min.
    - Airway unstable direct-hub override: raised from 12 min -> 15 min (recommended 15-20 min).
    """

    bls_tbi_max_drive_min: float = 30.0
    als_tbi_max_drive_min: float = 60.0
    bls_shock_max_drive_min: float = 10.0
    als_shock_max_drive_min: float = 30.0
    airway_direct_trauma_override_min: float = 15.0


@dataclass(frozen=True)
class BypassPolicyParams:
    """Unified parameters for Equations 1-3."""

    theta_capability: float = 0.65
    delta_extra_drive_bls_min: float = 25.0
    delta_extra_drive_als_min: float = 40.0
    govt_stabilization_min: float = 18.0
    govt_second_amb_wait_min: float = 52.0
    private_transfer_ban_penalty_min: float = 85.0
    handover_turnaround_min: float = 20.0
    fleet_depletion_alert_min: float = 120.0
    target_thresholds_min: tuple[int, ...] = (45, 60, 90)


DEFAULT_SPEEDS = CorridorSpeedProfile()
DEFAULT_DRIVE_LIMITS = ClinicalDriveLimits()
DEFAULT_POLICY = BypassPolicyParams()
