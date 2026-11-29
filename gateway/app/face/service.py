"""Local webcam, YuNet detection and SFace embeddings."""
from collections import deque
from hashlib import sha256
from math import fsum, isfinite, sqrt
from pathlib import Path
import sqlite3
from threading import Condition, Event, Thread
from time import monotonic
from datetime import timedelta
from uuid import uuid4

from ..access import utc_now


def normalize(vector):
    size = sqrt(fsum(value * value for value in vector))
    if not size or not isfinite(size) or len(vector) != 128:
        raise ValueError("Invalid embedding")
    return [float(value) / size for value in vector]


def match(vector, users, threshold):
    scores = []
    for user_id, name, vectors in users:
        if vectors:
            scores.append((max(fsum(x*y for x, y in zip(vector, known)) for known in vectors), user_id, name))
    scores.sort(reverse=True)
    if scores and scores[0][0] >= threshold and (len(scores) == 1 or scores[0][0] - scores[1][0] >= .05):
        return scores[0]
    return None


class FaceService:
    def __init__(self, settings, access):
        self.settings, self.access, self.store = settings, access, access.store
        self.condition = Condition()
        self.stop_event = Event()
        self.thread = None
        self.ready = False
        self.error = "CAMERA_DISABLED"
        self.model = None
        self.preview = None
        self.latest = None
        self.quality = None
        self.samples = deque(maxlen=20)
        self.enrolling = False
        self.latency = None
        self.decision = "WAITING"
        self.matches = deque(maxlen=3)
        self.empty_frames = 0
        self.require_empty = False
        self.last_action = float("-inf")
        self.start()

    def start(self):
        if self.settings.face_camera is not None:
            self.error = "STARTING"
            self.thread = Thread(target=self._run, name="face-camera", daemon=True)
            self.thread.start()

    def close(self):
        self.stop_event.set()
        with self.condition:
            self.condition.notify_all()
        if self.thread:
            self.thread.join(4)

    def status(self):
        with self.condition:
            return {"enabled": self.ready, "model": self.model,
                    "reason": self.error, "threshold": self.settings.face_threshold, "decision": self.decision,
                    "latency_ms": self.latency, "faces": self.latest[0] if self.latest else None,
                    "enrolling": self.enrolling}

    def image(self):
        with self.condition:
            if not self.latest or monotonic() - self.latest[2] > 2 or self.preview is None:
                return None
            return self.preview, self.quality, len(self.samples)

    def enroll(self, name):
        with self.condition:
            if not self.ready or self.enrolling:
                raise ValueError("Camera unavailable or enrollment in progress")
            self.enrolling = True
            self.matches.clear()
            self.empty_frames = 0
            self.require_empty = True
            self.samples.clear()
            try:
                # Wait for three new, spaced frames from the camera worker.
                self.condition.wait_for(lambda: len(self.samples) >= 3 or not self.ready
                                        or self.stop_event.is_set(), timeout=8)
                if len(self.samples) < 3 or not self.ready:
                    raise ValueError("Need three clear frames with exactly one face")
                vectors = [vector for _, vector in list(self.samples)[-3:]]
                if any(fsum(a*b for a,b in zip(vectors[0], v)) < .55 for v in vectors[1:]):
                    raise ValueError("The enrollment frames must show the same person")
                return self.store.enroll(name, self.model, vectors)
            finally:
                self.samples.clear()
                self.enrolling = False

    def test(self):
        with self.condition:
            if not self.ready or not self.latest or monotonic() - self.latest[2] > 2:
                raise ValueError("No fresh camera frame")
            faces, vector, _ = self.latest
            quality, threshold = self.quality, self.settings.face_threshold
            found = match(vector, self.store.users(self.model), threshold) if vector is not None else None
        return {"faces": faces, "matched": bool(found), "score": round(found[0], 3) if found else None,
                "name": found[2] if found else None,
                "quality": quality, "threshold": threshold}

    def _recognize_frame(self, count, vector, now):
        if self.enrolling or self.stop_event.is_set():
            return
        if count == 0:
            self.matches.clear()
            self.empty_frames += 1
            if self.empty_frames >= 4:
                self.require_empty = False
            return
        self.empty_frames = 0
        if self.require_empty or now - self.last_action < 8:
            return
        found = match(vector, self.store.users(self.model), self.settings.face_threshold) if count == 1 and vector is not None else None
        if found is None:
            self.matches.clear()
            return
        _, user_id, name = found
        self.matches.append(user_id)
        if self.matches.count(user_id) < self.matches.maxlen:
            return
        self.matches.clear()
        self.require_empty, self.last_action = True, now
        self.store.record("FACE_ACCESS_GRANTED", {
            "decision": "GRANTED", "actor": name, "user_id": user_id, "mode": "serial",
        })
        self.access.open(str(uuid4()), "FACEID", utc_now() + timedelta(seconds=5), name)
        self.decision = "GRANTED"

    def _run(self):
        capture = None
        try:
            import cv2
            detector_path, model_path = (Path(x) for x in (self.settings.face_detector, self.settings.face_model))
            digest = sha256(model_path.read_bytes()).hexdigest()[:16]
            detector = cv2.FaceDetectorYN.create(str(detector_path), "", (320, 320), .9, .3, 100)
            recognizer = cv2.FaceRecognizerSF.create(str(model_path), "")
            capture = cv2.VideoCapture(self.settings.face_camera)
            if not capture.isOpened():
                raise RuntimeError("CAMERA_NOT_AVAILABLE")
            with self.condition:
                self.model = "SFace-" + digest
                self.ready, self.error = True, None
            self._frames(cv2, capture, detector, recognizer)
        except (ImportError, FileNotFoundError):
            self.error = "INSTALL_MODELS_AND_OPENCV"
        except Exception:
            self.error = "CAMERA_OR_MODEL_ERROR"
        finally:
            if capture is not None:
                capture.release()
            with self.condition:
                self.ready, self.preview, self.latest = False, None, None
                self.condition.notify_all()

    def _frames(self, cv, capture, detector, recognizer):
        while not self.stop_event.wait(.18):
            start = monotonic()
            ok, frame = capture.read()
            if not ok:
                raise RuntimeError("Camera frame unavailable")
            height, width = frame.shape[:2]
            if width > 640:
                frame = cv.resize(frame, (640, max(1, round(height*640/width))))
            height, width = frame.shape[:2]
            detector.setInputSize((width, height))
            _, faces = detector.detect(frame)
            count, vector = (0 if faces is None else len(faces)), None
            quality = "NO_FACE" if count == 0 else "MULTIPLE_FACES"
            if count == 1:
                x, y, w, h = faces[0][:4]
                if min(w, h) < 80:
                    quality = "TOO_FAR"
                elif x < 0 or y < 0 or x+w > width or y+h > height:
                    quality = "OUT_OF_FRAME"
                else:
                    aligned = recognizer.alignCrop(frame, faces[0])
                    gray = cv.cvtColor(aligned, cv.COLOR_BGR2GRAY)
                    if not 40 <= gray.mean() <= 220:
                        quality = "LIGHTING"
                    elif cv.Laplacian(gray, cv.CV_64F).var() < 35:
                        quality = "BLUR"
                    else:
                        vector = normalize(recognizer.feature(aligned).reshape(-1))
                        quality = "READY"
            ok, jpg = cv.imencode(".jpg", frame, [cv.IMWRITE_JPEG_QUALITY, 75])
            now = monotonic()
            with self.condition:
                self.preview = jpg.tobytes() if ok else None
                self.latest = (count, vector, now)
                self.quality = quality
                self.latency = round((now-start)*1000)
                if self.enrolling and vector is not None and (not self.samples or now-self.samples[-1][0]>=.6):
                    self.samples.append((now, vector))
                    self.condition.notify_all()
                try:
                    self._recognize_frame(count, vector, now)
                except sqlite3.Error:
                    self.matches.clear()
                    self.decision = "DATABASE_ERROR"
