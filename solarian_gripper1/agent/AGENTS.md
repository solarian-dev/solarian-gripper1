### solarian-gripper1

<!-- Added to the AGENTS.md of every project that installs this plugin. -->

- Provides: `Gripper1FeetechModule` (`from solarian_gripper1.gripper_feetech import Gripper1FeetechModule`, entry points `gripper-1` and `gripper-1-feetech`) and `Gripper1RobstrideModule` (`gripper-1-robstride`, needs the `robstride` extra), a one-servo parallel gripper with a wrist camera. Sim models: `MJCF_FEETECH_PATH` and `MJCF_ROBSTRIDE_PATH` from `solarian_gripper1`, each exporting `flange`, `camera` and `tcp` sites.
- One actuator, `gripper`. Command it in millimetres of aperture (`{"gripper": {"value": 40.0}}`, about 85 fully open, 0 closed), with the action field declared `ActuatorField(MyRobot.gripper.gripper.pos, unit=APERTURE_UNIT)` (`from solarian.core.gripper_module import APERTURE_UNIT`). Observed, `gripper.pos` is normalized (-100 closed, 100 open); for millimetres in observations, add an `aperture_mm` `CalculatedField` whose processor maps that position through the module yaml's `aperture_table` (`solarian.core.aperture_table.ApertureTable`).
- Config: `solarian install` seeds none. Copy `conf_gripper_feetech.yaml` (or `conf_gripper_robstride.yaml`) from the installed package to `conf/modules/<attribute>.yaml`, set the servo `id`, and replace `port: /dev/ttyUSB0` with `${deployment.actuator_port_<attribute>}`. The scene `prefix` must match the yaml's (`gripper/` by default).
- Before trusting apertures on hardware, run `solarian calibrate` on the gripper (ending fully closed), then `solarian calibrate-gripper-ranges`, which records the measured `aperture_table`. Without it the mm to servo map is a straight line the linkage does not follow.
- Give the arm this variant's tool point: `ik_tcp=Gripper1FeetechModule.tcp_from_flange`.
