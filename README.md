# Phoenix Firefighter Assistant

Phoenix is an edge AI system that supports firefighters during rescue work. A phone looks and listens for victims, an Arduino UNO Q watches the firefighter's safety, and a Snapdragon PC brings the alerts together on one dashboard for the incident commander. Detection runs on the devices themselves, without the cloud.

**Result:** Top 8 of 60 teams, Qualcomm Snapdragon Multiverse Hackathon finals, 2026.

## Team

| Member | Contribution |
|---|---|
| **Janaki R** | Arduino UNO Q firmware and deployment of the Random Forest fall detection model |
| **Sameeksha R** | Arduino Uno Q firmware, hardware assembly |
| **Shivaranjani G R** | Deployment of the audio and video ML models on the OnePlus 15 |
| **Abijay E** | Deployment of the audio and video ML models on the OnePlus 15 |
| **Shreya Narasimha Kamath** | Deployment of the monitoring website on the Snapdragon PC |

## How it works

```mermaid
flowchart TD
    A["Fire incident"] --> B["Firefighters enter the building"]
    B --> C["Arduino UNO Q<br/>gas, temperature, humidity, motion"]
    B --> D["Mobile phone<br/>camera and microphone"]
    C --> E["Hazard and fall detection"]
    D --> F["Victim and audio AI"]
    E --> G["Wi-Fi: results only"]
    F --> G
    G --> H["Snapdragon PC<br/>data aggregation and dashboard"]
    H --> I["Incident commander"]
```

### Arduino UNO Q: firefighter safety

- Reads motion (ADXL345), smoke and combustible gas (MQ-2), and temperature and humidity (DHT11).
- Classifies the last 2 seconds of motion as a fall or normal activity, using 16 features and a Random Forest.
- Combines the result with gas and temperature limits to give one status: `NORMAL`, `FALL ALERT`, `GAS WARNING`, `HEAT WARNING`, `FIRE RISK` or `CRITICAL EMERGENCY`.
- Turns on the on-board LED for any alert and sends the status to the PC over Wi-Fi.

A simpler version that uses only thresholds, with no ML model, is in `frontend/fall_detection_unoq/simple/`.

### Phone: victim detection

- Detects objects in the camera view with EfficientDet-Lite0.
- Recognises screams, shouts, alarms and other emergency sounds with YAMNet.
- Estimates roughly how far away a sound is from its loudness.
- Shows an on-screen alert, and vibrates for critical sounds.
- Sends events to the PC over Wi-Fi.

### Snapdragon PC: monitoring

`frontend/ai_pc_link/server.py` is a Flask server that collects results from both devices and shows them on one web page:

- **Firefighter safety:** the current status in green, amber or red, with motion, gas, temperature and humidity
- **Audio and camera:** the latest sounds and objects detected by the phone, with confidence and estimated distance

It also saves every update to `events.jsonl`. The folder `frontend/fall_detection_unoq/` has two smaller servers used to test the UNO Q on its own.

## Presented design and this repository

This table compares our final presentation with the code here.

| In the presentation | In this repository |
|---|---|
| Random Forest fall detection on the UNO Q | Included |
| Wi-Fi alerts to the PC | Included |
| Temperature and humidity sensing | Included. Humidity was added in December 2026 |
| CO monitoring | Uses an MQ-2 smoke and combustible gas sensor, which doesn't measure CO specifically |
| YAMNet distress audio detection | Included |
| Distance estimation and instant alerts | Included. Distance is estimated from sound |
| YOLOv8 victim detection | The app here uses EfficientDet-Lite0 |
| WhisperTiming | Not in this repository |
| Adreno GPU inference | Not configured in this code |
| Data from several devices on one dashboard | Included. The UNO Q was added to the main dashboard in December 2026 |
| Hazard map | The dashboard shows colour-coded hazard status, not a map of locations |

## Fall detection model

The model is trained on an accelerometer dataset exported from Edge Impulse: 4,528 recordings from 38 people (1,826 falls and 2,702 normal activities).

| Offline test, on people not used in training | Result |
|---|---:|
| Falls detected | 1,694 of 1,826 (92.8%) |
| Normal recordings with a false alarm | 153 of 2,702 (5.7%) |

**December 2026 update:** the original script sent the model values in a different unit and order from its training data, so it could report falls during normal activity. This was corrected, and the model was retrained on 2-second windows to match how it runs on the board. The updated version, the humidity reading and the combined dashboard have been tested with recorded and simulated data, but not yet on the hardware.

To retrain the model:

```bash
pip install scikit-learn numpy
python arduino/adxl345_test/adxl345_test/training/train_window_model.py
```

## Setup

**You need:** a PC with Python 3.10 or later, an Android phone (7.0 or later) with Android Studio, and an Arduino UNO Q with Arduino App Lab. All devices must be on the same Wi-Fi network. A phone hotspot works well.

```bash
git clone https://github.com/JanakiR2005/phoenix-firefighter-ai.git
cd phoenix-firefighter-ai
```

### 1. PC

```bash
pip install flask
python frontend/ai_pc_link/server.py
```

Open `http://localhost:5000`. Run `ipconfig` to find the PC's IPv4 address, and allow port 5000 if Windows Firewall asks.

### 2. Phone

1. Open the `frontend/` folder in Android Studio.
2. Set `PC_BASE_URL` to the PC's address in `frontend/app/src/main/java/com/example/soundclassifier/net/EventSender.kt`.
3. Run the app on the phone and allow the camera and microphone.

### 3. Arduino UNO Q

| Sensor | Connection |
|---|---|
| ADXL345 (I2C) | VCC to 3.3V, GND to GND, SDA to A4, SCL to A5, CS to 3.3V, SDO to GND |
| MQ-2 | Analog out to A0 |
| DHT11 | Data to D2 |

1. In App Lab, create an app using `sketch/sketch.ino` and `python/main.py` from `arduino/adxl345_test/adxl345_test/`.
2. Put `fall_detection_model.pkl` in the same folder as `main.py`.
3. Add these sketch libraries: Arduino_RouterBridge, Adafruit ADXL345, Adafruit Unified Sensor, Adafruit BusIO and DHT sensor library.
4. Install the Python packages: `pip3 install scikit-learn numpy joblib --break-system-packages`
5. Set `AI_PC_IP` in `main.py` to the PC's address.
6. Click **Run**. Predictions start after about 2 seconds.

If the model doesn't load, retrain it with the same scikit-learn version as the board.

## Limitations

- This is a hackathon prototype, not certified safety equipment.
- The fall data comes from recorded volunteers, not firefighters wearing protective gear.
- The MQ-2 doesn't measure carbon monoxide specifically, and its alert limit is a raw sensor value that needs calibration.
- Distance from sound is a rough estimate based on loudness.
- The devices stop sending events to the PC if the Wi-Fi connection is lost.

## Automated checks

GitHub Actions builds the Android app, compiles the Arduino sketches and checks the Python scripts. See `.github/workflows/build.yml`.

## References

- [YAMNet](https://www.tensorflow.org/hub/tutorials/yamnet)
- [EfficientDet-Lite object detection](https://www.tensorflow.org/lite/examples/object_detection/overview)
- [Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q/)
- [Arduino_RouterBridge](https://github.com/arduino-libraries/Arduino_RouterBridge)
- [Adafruit ADXL345](https://github.com/adafruit/Adafruit_ADXL345)

## License

MIT. See [LICENSE](LICENSE).
