# OBS WebSocket 5.x controller (OBS 28+ ships obs-websocket 5).
# Replaces the original 4.x implementation; the class API is unchanged so
# app.py / main.py keep working. Tested against obsws-python 1.8.
import config

from obsws_python import ReqClient


class OBSRecorder:
    def __init__(self, ip=None, port=None, password=None):
        """
        OBS WebSocket controller.

        Args:
            ip: OBS 所在机器，控制端同机时用 127.0.0.1
            port: obs-websocket 端口，默认 4455
            password: 连接密码，没设密码就留空
        """
        self.ip = ip or config.OBS_IP
        self.port = port or config.OBS_PORT
        self.password = config.OBS_PASSWORD if password is None else password
        self.ws = None
        self.is_connected = False

    def connect(self):
        try:
            self.ws = ReqClient(host=self.ip, port=self.port, password=self.password, timeout=5)
            version = self.ws.get_version()
            self.is_connected = True
            print(f"OK 已连接到 OBS {self.ip}:{self.port} (OBS {version.obs_version}, websocket {version.obs_web_socket_version})")
            self.apply_recording_setup()
            return True
        except Exception as e:
            print(f"FAIL 连接 OBS 失败: {e}")
            self.is_connected = False
            return False

    def apply_recording_setup(self):
        """Best effort: make OBS write tmp.mkv (mkv) into the project work dir.

        OBS stores these in its profile (outside the workspace), so changing
        them through the API avoids editing config files by hand.
        """
        try:
            self.ws.set_record_directory(config.WORK_DIR)
        except Exception as e:
            print(f"WARN 设置录像目录失败（可在 OBS 设置里手动改）: {e}")
        # 简单输出模式的格式在 [SimpleOutput] 段，高级模式在 [AdvOut] 段。
        for cat, name, value in (
            ("Output", "FilenameFormatting", "tmp"),
            ("SimpleOutput", "RecFormat2", "mkv"),
            ("AdvOut", "RecFormat2", "mkv"),
        ):
            try:
                self.ws.set_profile_parameter(cat, name, value)
            except Exception as e:
                print(f"WARN 设置 {cat}.{name} 失败（可在 OBS 设置里手动改）: {e}")

    def disconnect(self):
        if self.ws and self.is_connected:
            try:
                self.ws.disconnect()
            except Exception:
                pass
            self.is_connected = False
            print("已断开 OBS 连接")

    def set_filename(self, filename):
        # OBS 5.x 里输出文件名由录制设置决定；保留接口，暂不实现。
        pass

    def start_recording(self):
        if not self.is_connected and not self.connect():
            return False
        try:
            self.ws.start_record()
            print("开始录制")
            return True
        except Exception as e:
            print(f"开始录制失败: {e}")
            return False

    def stop_recording(self):
        if not self.is_connected:
            print("未连接到 OBS，请先调用 connect()")
            return False
        try:
            self.ws.stop_record()
            print("停止录制")
            return True
        except Exception as e:
            print(f"停止录制失败: {e}")
            return False

    def get_recording_status(self):
        if not self.is_connected:
            print("未连接到 OBS，请先调用 connect()")
            return None
        try:
            return self.ws.get_record_status()
        except Exception as e:
            print(f"获取录制状态失败: {e}")
            return None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
