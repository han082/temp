import re
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile

Import("env")


def export_firmware(target, source, env):
    firmware = Path(source[0].get_abspath())
    destination = Path(target[0].get_abspath())
    destination.parent.mkdir(parents=True, exist_ok=True)

    with NamedTemporaryFile(dir=destination.parent, suffix=".tmp", delete=False) as staging:
        staged_file = Path(staging.name)
    try:
        copyfile(firmware, staged_file)
        staged_file.replace(destination)
    finally:
        staged_file.unlink(missing_ok=True)


defines = dict(
    option for option in env.get("CPPDEFINES", [])
    if isinstance(option, (list, tuple)) and len(option) == 2
)
version = str(defines.get("SMART_DOOR_FIRMWARE_VERSION", "")).strip(r'\"')
version = re.sub(r"[^A-Za-z0-9._+-]", "-", version).strip(".-")
filename = f"{env['PIOENV']}-{version}.bin" if version else f"{env['PIOENV']}.bin"
destination = Path(env.subst("$PROJECT_DIR")) / "ota-bin" / filename

# A file target also restores a missing export when firmware.bin is up to date.
ota_image = env.Command(
    str(destination),
    "$BUILD_DIR/${PROGNAME}.bin",
    env.VerboseAction(export_firmware, "Exporting OTA firmware to $TARGET"),
)
env.Precious(ota_image)
env.Depends(env.Alias("buildprog"), ota_image)
