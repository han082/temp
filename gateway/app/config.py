"""Local configuration; secrets must not be logged."""

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    api_token: str
    db_path: Path = Path("data/smart-door.sqlite3")
    serial_port: str = ""
    face_camera: int | None = 0
    face_detector: str = "models/face_detection_yunet_2023mar.onnx"
    face_model: str = "models/face_recognition_sface_2021dec.onnx"
    face_threshold: float = .60
    cloud_host: str = ""
    cloud_port: int = 8883
    cloud_token: str = field(default="", repr=False)
    cloud_ca: str | None = None
    cloud_rpc: bool = False
    cloud_child: str = ""
    cloud_mqtt_tls: bool = True
    @classmethod
    def from_env(cls) -> "Settings":
        token = os.getenv("SMART_DOOR_API_TOKEN", "")
        if token and (len(token) < 24 or token == "replace-with-a-long-random-token"):
            raise ValueError("Set SMART_DOOR_API_TOKEN to a new secret of at least 24 characters")
        port = os.getenv("SMART_DOOR_SERIAL_PORT", "").strip()
        camera = os.getenv("SMART_DOOR_FACE_CAMERA", "").strip()
        threshold = float(os.getenv("SMART_DOOR_FACE_THRESHOLD", ".60"))
        if not .45 <= threshold <= .98:
            raise ValueError("SMART_DOOR_FACE_THRESHOLD must be between .45 and .98")
        host = os.getenv("SMART_DOOR_COREIOT_HOST", "").strip()
        cloud_token = os.getenv("SMART_DOOR_COREIOT_TOKEN", "")
        if bool(host) != bool(cloud_token):
            raise ValueError("Configure both CoreIOT host and token")
        tls_flag = os.getenv("SMART_DOOR_COREIOT_MQTT_TLS", "1").strip()
        if tls_flag not in {"0", "1"}:
            raise ValueError("SMART_DOOR_COREIOT_MQTT_TLS must be 0 or 1")
        mqtt_tls = tls_flag == "1"
        default_port = 8883 if mqtt_tls else 1883
        cloud_port = int(os.getenv("SMART_DOOR_COREIOT_PORT", "").strip() or default_port)
        return cls(token, db_path=Path(os.getenv("SMART_DOOR_DB_PATH", "data/smart-door.sqlite3")), serial_port=port,
                   face_camera=int(camera) if camera else cls.face_camera,
                   face_detector=os.getenv("SMART_DOOR_FACE_DETECTOR", cls.face_detector),
                   face_model=os.getenv("SMART_DOOR_FACE_MODEL", cls.face_model), face_threshold=threshold,
                   cloud_host=host, cloud_port=cloud_port,
                   cloud_token=cloud_token, cloud_ca=os.getenv("SMART_DOOR_COREIOT_CA") or None,
                   cloud_rpc=os.getenv("SMART_DOOR_COREIOT_RPC", "") == "1",
                   cloud_child=os.getenv("SMART_DOOR_COREIOT_CHILD", "").strip(),
                   cloud_mqtt_tls=mqtt_tls)
