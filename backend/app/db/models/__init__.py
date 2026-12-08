from app.db.models.auth import AllowedUser
from app.db.models.battery import (
    BatteryCondition,
    BatteryConsequenceAttribute,
    BatteryDesignAttribute,
    BatteryDischargeHistory,
    BatteryScoreDetail,
    BatterySpec,
    BatteryTempDecayCoef,
)
from app.db.models.cable import (
    CableCondition,
    CableConsequenceAttribute,
    CableDesignAttribute,
    CableScoreDetail,
    CableSpec,
)
from app.db.models.equipment import Equipment, EquipmentType
from app.db.models.extra import EquipmentExtraAttribute
from app.db.models.history import DataChange, DataChangeRow, DiagnosisHistory, ScoreHistory
from app.db.models.jobs import DataJobLock, ScoreRefreshRun
from app.db.models.gis import (
    GisConsequenceAttribute,
    GisDesignAttribute,
    GisDiagnosis,
    GisOperation,
    GisScoreDetail,
    GisSf6Reading,
)
from app.db.models.readings import (
    DesignAttribute,
    DielectricTest,
    DgaReading,
    FuranReading,
    LoadCondition,
    OilTest,
    PeriodicInspection,
    TransformerSpec,
)
from app.db.models.scoring import ScoreSnapshot, TransformerScoreDetail
from app.db.models.switchgear import (
    SwitchgearCondition,
    SwitchgearConsequenceAttribute,
    SwitchgearDesignAttribute,
    SwitchgearScoreDetail,
    SwitchgearSpec,
)
from app.db.models.ups import (
    UpsCondition,
    UpsConsequenceAttribute,
    UpsDesignAttribute,
    UpsScoreDetail,
    UpsSpec,
)
from app.db.models.vdp import (
    VdpCondition,
    VdpConsequenceAttribute,
    VdpDesignAttribute,
    VdpScoreDetail,
    VdpSpec,
)

__all__ = [
    "DataChange",
    "DataChangeRow",
    "ScoreHistory",
    "DiagnosisHistory",
    "DataJobLock",
    "ScoreRefreshRun",
    "AllowedUser",
    "Equipment",
    "EquipmentType",
    "EquipmentExtraAttribute",
    "DgaReading",
    "FuranReading",
    "DielectricTest",
    "OilTest",
    "LoadCondition",
    "PeriodicInspection",
    "DesignAttribute",
    "TransformerSpec",
    "ScoreSnapshot",
    "TransformerScoreDetail",
    "GisOperation",
    "GisDiagnosis",
    "GisSf6Reading",
    "GisConsequenceAttribute",
    "GisDesignAttribute",
    "GisScoreDetail",
    "CableSpec",
    "CableCondition",
    "CableConsequenceAttribute",
    "CableDesignAttribute",
    "CableScoreDetail",
    "SwitchgearSpec",
    "SwitchgearCondition",
    "SwitchgearConsequenceAttribute",
    "SwitchgearDesignAttribute",
    "SwitchgearScoreDetail",
    "UpsSpec",
    "UpsCondition",
    "UpsConsequenceAttribute",
    "UpsDesignAttribute",
    "UpsScoreDetail",
    "VdpSpec",
    "VdpCondition",
    "VdpConsequenceAttribute",
    "VdpDesignAttribute",
    "VdpScoreDetail",
    "BatterySpec",
    "BatteryCondition",
    "BatteryConsequenceAttribute",
    "BatteryDesignAttribute",
    "BatteryScoreDetail",
    "BatteryDischargeHistory",
    "BatteryTempDecayCoef",
]
