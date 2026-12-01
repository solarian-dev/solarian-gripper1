"""
solarian-gripper1 Robstride module

A parallel gripper driven by a single Robstride L7. Same finger kinematics
and aperture-in-millimetres command space as the Feetech variant; only the
actuator backend differs.

* **Real hardware** — normalized command -> motor counts via the Robstride
  calibration (recorded closed/open positions).
* **Simulation** — the same normalized command drives both jaw joints via
  ``sim_joint`` and ``sim_followers`` in ``conf_gripper_robstride.yaml``. Each
  joint uses the limits its URDF exported.

Trajectory upsampling uses the core GripperModule scalar path
(``interpolator_type: scalar`` in yaml): sparse ``SCHEDULE_J`` / ``MOVE_J`` / ``SERVO_J``
apertures are in **millimetres**, interpolated at the module rate, then
converted to normalized servo ``[-100, 100]`` on write.
"""

from logging import getLogger

import numpy as np
from pydantic import model_validator

from solarian.core.actuator_module import SPEED_BACKSTOP_MARGIN
from solarian.core.gripper_module import GripperConfig, GripperModule
from solarian.core.ik import FrameOffset
from solarian_robstride.actuator import RobstrideServo
from solarian_robstride.protocol import PROTOCOL_CPR, RunMode, params_for_model
from solarian_gripper1.aperture import (
    APERTURE_CLOSED_MM,
    APERTURE_OPEN_MM,
    resolve_aperture_limits,
)

logger = getLogger("module")


class Gripper1RobstrideConfig(GripperConfig):
    """Config for the Robstride-actuated solarian-gripper1.

    ``aperture_closed_mm`` / ``aperture_open_mm`` are the physical finger
    aperture (fingertip separation) at the two ends of travel. They must
    match the servo calibration and the joint's range in the MJCF. Defaults are
    ruler measurements (fully closed 0 mm, fully open 85 mm).
    """

    aperture_closed_mm: float = APERTURE_CLOSED_MM
    aperture_open_mm: float = APERTURE_OPEN_MM

    @model_validator(mode="after")
    def _reject_legacy_cad_limits(self) -> "Gripper1RobstrideConfig":
        self.aperture_closed_mm, self.aperture_open_mm = resolve_aperture_limits(
            self.aperture_closed_mm, self.aperture_open_mm
        )
        return self


class Gripper1RobstrideModule(GripperModule):
    config_class = Gripper1RobstrideConfig

    # CAD ``tcp`` in the ``flange`` frame (gripper1_robstride.xml). +Z of flange.
    # test_tcp_site checks these against the sites to 1e-6.
    tcp_from_flange = FrameOffset(
        pos=(0.0, 0.0, 0.21415),
        quat=(1.0, 0.0, 0.0, 0.0),
    )

    # Single logical actuator, matching the single physical Robstride L7.
    # Declared so the core scalar interpolator knows which field to drive.
    scalar_actuator = "gripper"
    gripper = RobstrideServo(model="el05")

    def initialize(self):
        super().initialize()
        lo, hi = self.scalar_limits()
        source = "measured table" if self.cfg.aperture_table else "linear endpoints"
        logger.info(
            "Gripper1 Robstride '%s': aperture %.1f–%.1f mm ↔ servo -100–100 (%s)",
            self.name,
            lo,
            hi,
            source,
        )

        # Run mode only takes while the motor is disabled. The bus enables onto
        # the present position, so torque-on holds, not slams.
        self.disable_torque()
        self.configure_components(
            {"run_mode": int(RunMode.POSITION_CSP)}, component_names=["gripper"]
        )
        self.apply_motor_params()
        self.enable_torque()
        # After the enable: a disabled motor ignores a limit_spd write.
        self.apply_speed_backstop()

    def apply_speed_backstop(self):
        """``limit_spd`` = margin x ``max_speed``, converted from mm/s to rad/s.

        The aperture mapping is not linear, so the conversion takes its steepest
        stretch: wherever the jaws are, a move at ``max_speed`` stays under it.
        """
        max_speed = self.cfg.max_speed
        mm_per_s = float(max_speed if isinstance(max_speed, (int, float)) else max_speed[0])
        table = self.cfg.aperture_table
        if table is not None:
            norm_per_mm = float(
                np.max(np.abs(np.diff(table.norm) / np.diff(table.aperture_mm)))
            )
        else:
            lo, hi = self.scalar_limits()
            norm_per_mm = 200.0 / abs(hi - lo)
        cfg = self.actuators["gripper"].cfg
        if cfg.real_range_min is None or cfg.real_range_max is None:
            logger.warning(
                "Gripper1 Robstride '%s': not calibrated, so mm/s cannot be converted "
                "to a motor speed; the motor keeps its own speed cap.",
                self.name,
            )
            return
        ticks_per_norm = abs(cfg.real_range_max - cfg.real_range_min) / 200.0
        params = params_for_model(cfg.model)
        rad_per_tick = (params.p_max - params.p_min) / (PROTOCOL_CPR - 1)
        limit = SPEED_BACKSTOP_MARGIN * mm_per_s * norm_per_mm * ticks_per_norm * rad_per_tick
        self.configure_components({"limit_spd": limit}, component_names=["gripper"])
        logger.info(
            "Gripper1 Robstride '%s': motor speed cap %.2f rad/s (%.0f mm/s x %.1f)",
            self.name,
            limit,
            mm_per_s,
            SPEED_BACKSTOP_MARGIN,
        )
