# ESP32-S3 firmware

ESP-IDF 5.x project for the USB-HID / Lua piano controller.

1. In `main/tusb_hid_example_main.c`, replace `YOUR_WIFI_SSID` and
   `YOUR_WIFI_PASSWORD` with your own Wi-Fi credentials.
2. Build and flash for an ESP32-S3 board with native USB-OTG:

```powershell
idf.py set-target esp32s3
idf.py -p COMx build flash monitor
```

Required components (TinyUSB, Lua, mDNS) are declared in
`main/idf_component.yml` and resolved by the IDF component manager.

The board exposes `POST /run` and advertises `remote-hid.local` via mDNS.
The HTTP endpoint has no authentication: keep it on a trusted local network.
