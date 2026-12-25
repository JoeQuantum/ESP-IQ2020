from pathlib import Path
import subprocess

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import text_sensor
from esphome.const import ENTITY_CATEGORY_DIAGNOSTIC
from . import ns, IQ2020Component

CONF_IQ2020_SERVER = "iq2020_server"
CONF_SENSOR_IQ_LAST_RESPONSE = "iq_last_response"
CONF_SENSOR_FIRMWARE_REVISION = "firmware_revision"
CONF_SENSOR_VERSION = "versionstr"
CONF_SENSOR_RTC_DATETIME = "rtc_datetime"
CONF_SENSOR_SALT_MODULE_STATUS = "salt_module_status"
CONF_SENSOR_SALT_LEVEL_FRIENDLY = "salt_level_friendly"

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(CONF_IQ2020_SERVER): cv.use_id(IQ2020Component),
        cv.Optional(CONF_SENSOR_IQ_LAST_RESPONSE): cv.All(
            cv.requires_component("time"),
            text_sensor.text_sensor_schema(
                icon="mdi:clock-check-outline", entity_category=ENTITY_CATEGORY_DIAGNOSTIC
            ),
        ),
        cv.Optional(CONF_SENSOR_FIRMWARE_REVISION): text_sensor.text_sensor_schema(
            icon="mdi:source-commit", entity_category=ENTITY_CATEGORY_DIAGNOSTIC
        ),
        cv.Optional(CONF_SENSOR_VERSION): text_sensor.text_sensor_schema(
            icon="mdi:information"
        ),
        cv.Optional(CONF_SENSOR_RTC_DATETIME): text_sensor.text_sensor_schema(
            icon="mdi:clock-outline"
        ),
        cv.Optional(CONF_SENSOR_SALT_MODULE_STATUS): text_sensor.text_sensor_schema(
            icon="mdi:water-check"
        ),
        cv.Optional(CONF_SENSOR_SALT_LEVEL_FRIENDLY): text_sensor.text_sensor_schema(
            icon="mdi:water-opacity"
        ),
    }
)


def component_revision(component=Path(__file__).resolve().parent):
    """Use the checkout ESPHome actually loaded, never the build directory."""
    root = component.parent.parent
    if not (root / ".git").exists():
        return "unknown"

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(component), *args],
            stderr=subprocess.DEVNULL, text=True, timeout=5,
        ).strip()

    try:
        # Do not attribute an untracked copy to an enclosing configuration repo.
        git("ls-files", "--error-unmatch", "iq2020.cpp")
        revision = git("rev-parse", "--verify", "HEAD")[:12]
        dirty = git("diff", "--name-only", "HEAD", "--", ".")
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return revision + ("-dirty" if dirty else "")


async def to_code(config):
    server = await cg.get_variable(config[CONF_IQ2020_SERVER])
    
    if CONF_SENSOR_IQ_LAST_RESPONSE in config:
        sens = await text_sensor.new_text_sensor(config[CONF_SENSOR_IQ_LAST_RESPONSE])
        cg.add(server.set_iq_last_response_sensor(sens))

    if CONF_SENSOR_FIRMWARE_REVISION in config:
        sens = await text_sensor.new_text_sensor(config[CONF_SENSOR_FIRMWARE_REVISION])
        cg.add(sens.publish_state(component_revision()))

    if CONF_SENSOR_VERSION in config:
        sens = await text_sensor.new_text_sensor(config[CONF_SENSOR_VERSION])
        cg.add(server.set_version_sensor(sens))
    
    if CONF_SENSOR_RTC_DATETIME in config:
        sens = await text_sensor.new_text_sensor(config[CONF_SENSOR_RTC_DATETIME])
        cg.add(server.set_rtc_datetime_sensor(sens))

    if CONF_SENSOR_SALT_MODULE_STATUS in config:
        sens = await text_sensor.new_text_sensor(config[CONF_SENSOR_SALT_MODULE_STATUS])
        cg.add(server.set_salt_module_status_sensor(sens))

    if CONF_SENSOR_SALT_LEVEL_FRIENDLY in config:
        sens = await text_sensor.new_text_sensor(config[CONF_SENSOR_SALT_LEVEL_FRIENDLY])
        cg.add(server.set_salt_level_friendly_sensor(sens))
