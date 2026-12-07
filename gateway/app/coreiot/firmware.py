"""Download assigned CoreIOT OTA packages and hand them to the serial updater."""

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from threading import Condition, Thread
from time import monotonic
from uuid import uuid4

from ..door.firmware import FirmwareError, MAX_IMAGE_BYTES
from ..door.serial_client import DoorBusy, DoorUnavailable


DEVICE_ATTRIBUTES = "v1/devices/me/attributes"
FW_REQUEST = "v2/fw/request/"
FW_RESPONSE = "v2/fw/response/"
PACKAGE_KEYS = ("fw_title", "fw_version", "fw_checksum", "fw_checksum_algorithm")
FW_TITLE = "Smart Door"
MQTT_CHUNK_BYTES = 4096
MAX_OTA_ATTEMPTS = 3
TRANSIENT_DOWNLOAD_ERRORS = {"OTA_DOWNLOAD_FAILED", "OTA_DOWNLOAD_TIMEOUT", "OTA_MQTT_DISCONNECTED"}


@dataclass(frozen=True)
class Package:
    title: str
    version: str
    sha256: str
    size: int | None = None

    @classmethod
    def read(cls, attrs):
        title, version, digest, algorithm = (attrs.get(key) for key in PACKAGE_KEYS)
        if title != FW_TITLE or not isinstance(version, str) or not 0 < len(version) <= 63:
            return None
        if not isinstance(algorithm, str) or algorithm.lower().replace("-", "") != "sha256":
            return None
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            return None
        size = attrs.get("fw_size")
        if size is not None and (type(size) is not int or size <= 0):
            return None
        return cls(title, version, digest.lower(), size)


class CloudFirmware:
    def __init__(self, cloud):
        self.cloud = cloud
        self.condition = Condition()
        self.offer = None
        self.expected_chunk = self.chunk = None
        self.thread = Thread(target=self.run, name="coreiot-ota", daemon=True)

    def connect(self, client):
        with self.condition:
            self.offer = None
            self.condition.notify_all()
        client.subscribe(DEVICE_ATTRIBUTES, qos=1)
        client.subscribe(DEVICE_ATTRIBUTES + "/response/+", qos=1)
        client.subscribe(FW_RESPONSE + "+/chunk/+", qos=1)
        self.request_assignment(client)

    def request_assignment(self, client):
        client.publish(DEVICE_ATTRIBUTES + "/request/" + str(self.cloud.generation),
                       json.dumps({"sharedKeys": ",".join((*PACKAGE_KEYS, "fw_size"))}), qos=1)

    def receive(self, message):
        topic = message.topic
        if topic.startswith(FW_RESPONSE):
            with self.condition:
                if topic == self.expected_chunk and self.chunk is None and len(message.payload) <= MQTT_CHUNK_BYTES:
                    self.chunk = bytes(message.payload)
                    self.condition.notify_all()
            return True
        reply_topic = DEVICE_ATTRIBUTES + "/response/" + str(self.cloud.generation)
        if topic not in {DEVICE_ATTRIBUTES, reply_topic}:
            return False
        if len(message.payload) > 4096 or message.retain:
            return True
        try:
            data = json.loads(message.payload)
        except (ValueError, RecursionError):
            return True
        if isinstance(data, dict):
            attrs = data.get("shared", data)
            keys = (*PACKAGE_KEYS, "fw_size")
            deleted = data.get("deleted")
            has_update = isinstance(attrs, dict) and any(key in attrs for key in keys)
            has_deleted = isinstance(deleted, list) and any(key in deleted for key in keys)
            if topic == reply_topic or has_update or has_deleted:
                offer = Package.read(attrs) if has_update and not has_deleted else None
                with self.condition:
                    self.offer = offer
                    self.condition.notify_all()
                if topic == DEVICE_ATTRIBUTES and has_update and not has_deleted and not offer:
                    self.request_assignment(self.cloud.client)
        return True

    def live(self, generation):
        return (not self.cloud.stopped.is_set() and self.cloud.connected.is_set()
                and self.cloud.generation == generation)

    def download(self, package, generation, limit):
        if package.size is not None and package.size > limit:
            raise FirmwareError("OTA_SIZE")
        request_id = uuid4().int % 2**31
        image = bytearray()
        index = 0
        chunk_size = min(MQTT_CHUNK_BYTES, package.size or MQTT_CHUNK_BYTES)
        while self.live(generation):
            suffix = f"{request_id}/chunk/{index}"
            with self.condition:
                self.expected_chunk, self.chunk = FW_RESPONSE + suffix, None
            try:
                if not self.cloud._publish(FW_REQUEST + suffix, chunk_size):
                    raise FirmwareError("OTA_DOWNLOAD_FAILED")
                deadline = monotonic() + 8
                with self.condition:
                    while self.chunk is None and self.live(generation) and monotonic() < deadline:
                        self.condition.wait(.2)
                    chunk = self.chunk
                if chunk is None:
                    raise FirmwareError("OTA_DOWNLOAD_TIMEOUT")
            finally:
                with self.condition:
                    self.expected_chunk = self.chunk = None
            if len(chunk) > chunk_size or len(chunk) > limit - len(image):
                raise FirmwareError("OTA_SIZE")
            image.extend(chunk)
            if len(chunk) < chunk_size or len(image) == package.size:
                if package.size is not None and len(image) != package.size:
                    raise FirmwareError("OTA_INCOMPLETE")
                if not image or not hmac.compare_digest(hashlib.sha256(image).hexdigest(), package.sha256):
                    raise FirmwareError("OTA_CHECKSUM_MISMATCH")
                return bytes(image)
            index += 1
        raise FirmwareError("OTA_MQTT_DISCONNECTED")

    def report(self, package, state, *, error=None, installed=False):
        values = {"target_fw_title": package.title, "target_fw_version": package.version,
                  "fw_state": state, "fw_error": error or ""}
        if installed:
            values["fw_install_completed"] = True
        return self.cloud._telemetry(values)

    def run(self):
        last_reported = last_attempt = None
        attempt_count = 0
        retry_at = 0
        while not self.cloud.stopped.wait(.3):
            generation = self.cloud.generation
            if not self.live(generation):
                continue
            with self.condition:
                package = self.offer
            door = self.cloud.access.door
            device = door.status()
            version, limit = device.get("firmware_version"), device.get("ota_max_bytes")
            if device.get("connection_state") != "ONLINE" or not version or type(limit) is not int or limit <= 0:
                continue
            if (generation, version) != last_reported:
                current = {"current_fw_title": FW_TITLE, "current_fw_version": version}
                if self.cloud._telemetry(current):
                    last_reported = generation, version
            if not package:
                continue
            # Reconnect clears the offer until CoreIOT sends it again. Keep the
            # retry budget for the same image and running firmware version.
            attempt = version, package.version, package.sha256
            if last_attempt != attempt:
                last_attempt = attempt
                attempt_count, retry_at = 0, 0
            if device.get("ota_active") or monotonic() < retry_at or attempt_count >= MAX_OTA_ATTEMPTS:
                continue
            version_pattern = r"([0-9]+)\.([0-9]+)\.([0-9]+)-ota"
            running = re.fullmatch(version_pattern, version)
            target = re.fullmatch(version_pattern, package.version)
            if running and target:
                running_numbers = tuple(map(int, running.groups()))
                target_numbers = tuple(map(int, target.groups()))
                if target_numbers < running_numbers:
                    attempt_count = MAX_OTA_ATTEMPTS
                    self.cloud.log.warning(
                        "Bỏ qua gói OTA %s vì mạch đang chạy %s.",
                        package.version, version,
                    )
                    continue
            if version == package.version:
                if self.report(package, "UPDATED"):
                    attempt_count = MAX_OTA_ATTEMPTS
                continue
            attempt_count += 1
            try:
                self.report(package, "DOWNLOADING")
                image = self.download(package, generation, min(MAX_IMAGE_BYTES, limit))
                if not self.live(generation):
                    raise FirmwareError("OTA_MQTT_DISCONNECTED")
                with self.condition:
                    if self.offer != package:
                        continue
                self.report(package, "DOWNLOADED")
                self.report(package, "VERIFIED")
                self.report(package, "UPDATING")
                door.apply_firmware(image, expected_version=package.version)
                attempt_count = MAX_OTA_ATTEMPTS
                if self.live(generation):
                    current = {"current_fw_title": FW_TITLE, "current_fw_version": package.version}
                    if self.cloud._telemetry(current):
                        last_reported = generation, package.version
                    if self.report(package, "UPDATED", installed=True):
                        last_attempt = package.version, package.version, package.sha256
            except (DoorBusy, DoorUnavailable, FirmwareError) as error:
                reason = str(error)
                self.cloud.log.warning("Cập nhật firmware %s thất bại (lần %d/%d, %s).",
                                       package.version, attempt_count, MAX_OTA_ATTEMPTS, reason)
                if self.live(generation):
                    self.report(package, "FAILED", error=reason)
                if isinstance(error, (DoorBusy, DoorUnavailable)) or reason in TRANSIENT_DOWNLOAD_ERRORS:
                    retry_at = monotonic() + 5 * attempt_count
                else:
                    attempt_count = MAX_OTA_ATTEMPTS
