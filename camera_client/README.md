# Camera client / 摄像头客户端

Start the API and install dependencies as shown in the [quick start](../README.md). 中文启动步骤见[项目首页](../README_ZH.md)。

```sh
python camera_client/main.py --device 0 --mode photo --location "living room"
```

OpenCV chooses a camera backend for the operating system. Device indices depend on your machine. Each run uses one camera connected to this computer; start one process per camera. Network cameras are not supported. Photo and video modes use a desktop preview. Press **q** in the preview or **Ctrl+C** in the terminal to stop.

| Option | Default | Applies to |
| --- | --- | --- |
| `--device` | Required | Camera index. Try `0` first. |
| `--mode` | Required | `photo` or `video`. |
| `--duration` | 600 seconds | Both modes. |
| `--location` | `unknown` | Photo metadata and local video filenames. |
| `--interval` | 60 seconds | Time between scheduled photo captures. |
| `--detection_interval` | 1 second | Time between motion checks. |
| `--threshold` | 60 | Motion mask threshold. |
| `--min_contour_area` | 4000 | Minimum pixel area of a moving region. |
| `--image_format` | `webp` | Photo format. Also accepts `jpg`, `jpeg` and `png`. |

Photo mode saves frames under `photos/` and uploads them to the local API. It tries a motion capture after three consecutive checks that detect motion. It compares the whole frame and smaller regions with the last saved frame before skipping a capture. Video mode writes an MP4 under `videos/` without uploading it.
