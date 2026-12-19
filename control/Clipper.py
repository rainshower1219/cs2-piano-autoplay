# Local replacement for the original WinRM controller.
# The control end and the "desktop" run on the same PC, so every remote
# PowerShell call becomes an ordinary local call. Class name and method
# signatures are kept so app.py / main.py keep working unchanged.
import os
import shutil
import subprocess
import sys

import config

config.ensure_pylibs()


class RemoteWindowsController:
    def __init__(self, ip=None, username=None, password=None, transport=None, work_dir=None):
        # ip/username/password are accepted for compatibility and ignored.
        self.ip = ip or "127.0.0.1"
        self.current_dir = work_dir or config.WORK_DIR
        os.makedirs(self.current_dir, exist_ok=True)
        print(f"OK 本地模式，工作目录: {self.current_dir}")

    # ------------------------------------------------------------------ utils
    def _p(self, name):
        return os.path.join(self.current_dir, *str(name).replace("/", os.sep).split(os.sep))

    def _run(self, args, cwd=None):
        env = os.environ.copy()
        if os.path.isdir(config.PYLIBS):
            env["PYTHONPATH"] = config.PYLIBS + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        workdir = cwd or self.current_dir
        print("RUN", " ".join(str(a) for a in args))
        return subprocess.run(args, cwd=workdir, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")

    def _report(self, result, ok_msg, fail_msg):
        if result.returncode == 0:
            print(ok_msg)
            return True
        tail = (result.stderr or result.stdout or "").strip().splitlines()[-4:]
        # Console code page here is GBK; keep diagnostics ASCII so they always print.
        safe = [line.encode("ascii", "replace").decode("ascii") for line in tail]
        print(fail_msg + (" | " + " | ".join(safe) if safe else ""))
        return False

    # -------------------------------------------------------------- remote API
    def change_directory(self, target_dir):
        try:
            os.makedirs(target_dir, exist_ok=True)
            self.current_dir = target_dir
            print(f"OK 已切换到目录: {target_dir}")
            return True
        except Exception as e:
            print(f"FAIL 切换目录失败: {e}")
            return False

    def copy_file(self, source_file, destination_file):
        try:
            src = self._p(source_file)
            dst = self._p(destination_file)
            if not os.path.exists(src):
                print(f"FAIL 源文件不存在: {src}")
                return False
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            print(f"OK 文件复制完成: {destination_file}")
            return True
        except Exception as e:
            print(f"FAIL 复制文件失败: {e}")
            return False

    def delete_file(self, filename):
        try:
            path = self._p(filename)
            if not os.path.exists(path):
                print(f"文件不存在，跳过: {filename}")
                return True
            os.remove(path)
            print(f"OK 文件删除成功: {filename}")
            return True
        except Exception as e:
            print(f"FAIL 删除文件失败: {e}")
            return False

    def list_files(self, pattern="*"):
        try:
            files = sorted(os.listdir(self.current_dir))
            print(f"目录 {self.current_dir} 下的文件: {len(files)} 个")
            for f in files:
                print("  -", f)
            return files
        except Exception as e:
            print(f"FAIL 列出文件失败: {e}")
            return []

    def check_ffmpeg(self):
        try:
            result = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True)
            if result.returncode == 0:
                print("OK FFmpeg 已安装:", result.stdout.splitlines()[0])
                return True
        except Exception:
            pass
        print("FAIL FFmpeg 未安装或不在 PATH 中")
        return False

    def remote_pwd(self):
        print(f"当前目录: {self.current_dir}")
        return self.current_dir

    # ------------------------------------------------------------- ffmpeg jobs
    def resize_video(self, input_video, output_video, resolution="48x27", quality="medium"):
        src, dst = self._p(input_video), self._p(output_video)
        if not os.path.exists(src):
            print(f"FAIL 输入文件不存在: {src}")
            return False
        args = ["ffmpeg", "-i", src, "-vf", f"scale={resolution}:flags=lanczos",
                "-c:v", "libx264", "-crf", "23", "-preset", quality, "-c:a", "copy", "-y", dst]
        return self._report(self._run(args), f"OK 视频缩放完成: {output_video}", "FAIL 视频缩放失败")

    def resize_video_with_progress(self, input_video, output_video, resolution="48x27"):
        return self.resize_video(input_video, output_video, resolution)

    def ClipLocal(self):
        """Run the desktop-side Clipper.py (template match + cut the intro)."""
        print("开始运行本地剪辑脚本 Clipper.py")
        result = self._run([config.PYTHON, os.path.join(config.DESKTOP_DIR, "Clipper.py")])
        return self._report(result, "OK 剪辑脚本运行完成", "FAIL 剪辑脚本运行失败")

    def ClipFixed(self, start=0.3):
        """Trim a fixed offset from tmp.mkv into output.mkv (no scene detection)."""
        src, dst = self._p("tmp.mkv"), self._p("output.mkv")
        args = [config.FFMPEG, "-ss", str(start), "-i", src, "-c", "copy", "-y", dst]
        return self._report(self._run(args), "OK 固定裁剪完成", "FAIL 固定裁剪失败")

    def finalClip(self, persent=0.75, relative_path="", input_name="0-0.mkv", output_name="output.mp4"):
        src = self._p(f"{relative_path}/{input_name}")
        dst = self._p(f"{relative_path}/{output_name}")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        vf = f"crop=iw*{persent}:ih*{persent}:0:0,scale=1920:1080"
        args = [config.FFMPEG, "-i", src, "-vf", vf, "-y", dst]
        print("合成最终视频:", " ".join(args))
        return self._report(self._run(args), "OK 最终合成完成", "FAIL 最终合成失败")

    def RemoteClip(self, input_name1="input1.mkv", input_name2="input2.mkv",
                   input_name3="input3.mkv", input_name4="input4.mkv",
                   relative_path="", output_name="output.mkv"):
        names = [input_name1, input_name2, input_name3, input_name4]
        args = [config.PYTHON, os.path.join(config.DESKTOP_DIR, "video_grid.py"), "-i"]
        for n in names:
            args.append(self._p(f"{relative_path}/{n}") if n else "empty")
        out = self._p(f"{relative_path}/{output_name}")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        args += ["-o", out]
        print("合成视频:", " ".join(args))
        return self._report(self._run(args), "OK 四宫格合成完成", "FAIL 四宫格合成失败")


if __name__ == "__main__":
    remote = RemoteWindowsController()
    remote.check_ffmpeg()
    remote.change_directory(config.WORK_DIR)
    remote.remote_pwd()
    remote.list_files()
