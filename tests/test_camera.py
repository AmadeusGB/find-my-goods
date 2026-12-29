from pathlib import Path

import numpy as np


def test_camera_uses_the_platform_default_backend(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "camera_client"))
    import camera_utils

    calls = []

    class FakeCamera:
        def isOpened(self):
            return True

        def set(self, property_id, value):
            return True

        def get(self, property_id):
            return 0

    cap = FakeCamera()

    def open_camera(*args):
        calls.append(args)
        return cap

    monkeypatch.setattr(camera_utils.cv2, "VideoCapture", open_camera)
    assert camera_utils.init_camera(2) is cap
    assert calls == [(2,)]


def test_similar_frames_do_not_save_or_upload_again(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "camera_client"))
    import camera_operations as camera

    still = np.full((120, 160, 3), 90, dtype=np.uint8)
    similar = np.full_like(still, 91)
    changed = similar.copy()
    changed[69:86, 99:116] = 28
    frames = iter([(True, still), (True, similar), (True, changed), (False, None)])
    times = iter([100, 101, 101, 102, 102, 103, 103, 104])
    uploaded = []

    class FakeCamera:
        def isOpened(self):
            return True

        def read(self):
            return next(frames)

    monkeypatch.setattr(camera.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(camera, "init_camera", lambda index: FakeCamera())
    monkeypatch.setattr(camera, "release_camera", lambda cap: None)
    monkeypatch.setattr(camera, "detect_motion", lambda *args, **kwargs: False)
    monkeypatch.setattr(camera.cv2, "imshow", lambda *args: None)
    monkeypatch.setattr(camera.cv2, "waitKey", lambda delay: -1)
    monkeypatch.setattr(camera, "upload_image", lambda *args: uploaded.append(args))

    camera.capture_images(0, 1, 10, tmp_path, 60, 4000, 1, "study", "png")

    assert len(list(tmp_path.glob("*.png"))) == len(uploaded) == 2
    assert uploaded[0][0] != uploaded[1][0]
    assert [photo[1] for photo in uploaded] == ["study", "study"]
    for _, _, timestamp in uploaded:
        assert camera.datetime.fromisoformat(timestamp).utcoffset() is not None
