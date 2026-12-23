# Test assets

`bus.jpg` is the public sample image from Ultralytics
(<https://ultralytics.com/images/bus.jpg>). It is used only as a fixture for
the real YOLO inference tests. It is not application data and is not served
by the API.

`test_detection.py` also builds small synthetic images with Pillow for
preprocessing, blank-image and API tests.

The model weight file is not stored in the repository. Download it to
`ml/models/yolo11n.pt`; see `ml/models/README.md`.
