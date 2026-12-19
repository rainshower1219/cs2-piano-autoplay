from MidiMusicPlayer import *
from Clipper import *
from obs_controller import *
import requests as realrequests
import time
from time import sleep
import Tree
import config


class FinalController:
    def __init__(self, work_path = None,obs_ip=None,rm_ip=None,rm_user=None,rm_pass=None,rm_transport='ntlm'):
        work_path = work_path or config.WORK_DIR
        self.obs = OBSRecorder(obs_ip or config.OBS_IP, config.OBS_PORT, config.OBS_PASSWORD)
        self.obs.connect()

        self.remote = RemoteWindowsController(work_dir=work_path)
        self.remote.change_directory(work_path)
        self.player = MidiMusicPlayer()

        self.url = config.ESP32_URL


        self.tree = None
        self.faild_list = []
        self.left_list = []

        self.start = """
delay(50)
keyPressed({HID_KEY_V})
delay(50)
keyReleased()
delay(50)
keyPressed({HID_KEY_BACKSPACE})
delay(50)
keyReleased()
delay(50)
keyInput("kill")
delay(50)
keyPressed({HID_KEY_ENTER})
delay(50)
keyReleased()
delay(50)
keyPressed({HID_KEY_ESCAPE})
delay(50)
keyReleased()
"""
        self.begin_types = ['weapon_deagle','weapon_ak47','weapon_awp','weapon_m4a1']
        self.begin = ""
        self.name = ""

    def setup_begin(self,begin_script):
        self.begin = begin_script

    def begin_script_type(self,script_type):
        self.setup_begin(f"""
delay(50)
keyPressed({{HID_KEY_V}})
delay(50)
keyReleased()
delay(50)
keyPressed({HID_KEY_BACKSPACE})
delay(50)
keyReleased()
delay(50)
keyInput("give {script_type}")
delay(50)
keyPressed({{HID_KEY_ENTER}})
delay(50)
keyReleased()
delay(50)
keyPressed({{HID_KEY_ESCAPE}})
delay(50)
keyReleased()
delay(50)
""")


    def setup(self, midi_path,midi_name,threshold=400):
        self.name = midi_name
        self.player.play_midi(f"{midi_path+midi_name}.mid",threshold)
        script_len = len(self.player.lua_script)

        self.tree = Tree.myQuaterTree(script_len)

        for index in range(script_len):
            self.left_list.append(index)
        self.faild_list = []



        # 检查是否存在记录文件
        if os.path.exists(f"{self.name}_faild.txt"):
            with open(f"{self.name}_faild.txt","r") as f:
                lines = f.readlines()
                self.faild_list = [int(line.strip()) for line in lines]
        else:
            with open(f"{self.name}_faild.txt","w") as f:
                for item in self.faild_list:
                    f.write(f"{item}\n")


        if os.path.exists(f"{self.name}_left.txt"):
            with open(f"{self.name}_left.txt","r") as f:
                lines = f.readlines()
                self.left_list = [int(line.strip()) for line in lines]
        else:
            with open(f"{self.name}_left.txt","w") as f:
                for item in self.left_list:
                    f.write(f"{item}\n")


    def play(self):
        if not self.tree:
            return

        while not self.tree.isDone():
            layer,index = self.tree.recursive_found_false(0,0,0)
            print("layer: "+str(layer)+" index: "+str(index))
            if layer != None:
                if layer == self.tree.layer_num - 1:
                    self.oneCycleWithCheckWithID(layer,index)
                else:
                    leafs = self.tree.get_leafs(layer,index)
                    name1 = f"{layer+1}-{leafs[0][1]}.mkv" if leafs[0][0] != -1 else ""
                    name2 = f"{layer+1}-{leafs[1][1]}.mkv" if leafs[1][0] != -1 else ""
                    name3 = f"{layer+1}-{leafs[2][1]}.mkv" if leafs[2][0] != -1 else ""
                    name4 = f"{layer+1}-{leafs[3][1]}.mkv" if leafs[3][0] != -1 else ""
                    self.remote.RemoteClip(input_name1 = name1,input_name2 = name2,input_name3 = name3,input_name4 = name4,relative_path = f"output/{self.name}",output_name = f"{layer}-{index}.mkv")
                    if name1 != "":
                        self.remote.delete_file(f"output/{self.name}/{name1}")
                    if name2 != "":
                        self.remote.delete_file(f"output/{self.name}/{name2}")
                    if name3 != "":
                        self.remote.delete_file(f"output/{self.name}/{name3}")
                    if name4 != "":
                        self.remote.delete_file(f"output/{self.name}/{name4}")

                    pass


                self.tree.layers[layer][index][1] = True

        self.remote.finalClip(self.tree.small_grid_width/self.tree.big_grid_width,f"output/{self.name}",f"0-0.mkv",f"{self.name}.mp4")
        self.remote.delete_file(f"output/{self.name}/0-0.mkv")
        if len(self.faild_list) == 0 and len(self.left_list) == 0:
            os.remove(f"{self.name}_faild.txt")
            os.remove(f"{self.name}_left.txt")

    def oneCycleWithCheckWithID(self,layer,index):
        scripts_num = len(self.player.lua_script)
        if self.tree.layers[layer][index][0] >= scripts_num:
            return
        lua_script = self.player.lua_script[self.tree.layers[layer][index][0]]

        self.oneCycleWithCheck(layer,index,lua_script)

    def oneCycleWithCheck(self, layer,index,lua_script):
        id = self.tree.layers[layer][index][0]
        if id in self.left_list:
            self.oneCycle(layer,index,lua_script)
            if id in self.faild_list:
                for i in range(3):
                    self.oneCycle(layer,index,lua_script)
                    if id not in self.faild_list:
                        break
                    print(f"Retrying {index}, attempt {i+1}/3")
                    if i<2:
                        time.sleep(5)
                    else:
                        print(f"{index} failed after 3 attempts.")

    def oneCycle(self, layer,index,lua_script):
        id = self.tree.layers[layer][index][0]
        # Teleport BEFORE recording so the console overlay is never captured.
        body = lua_script
        if lua_script.startswith("resetPianoPos"):
            first, _, rest = lua_script.partition("\n")
            realrequests.post(self.url, data="setSens(3.95)\n" + first, timeout=180)
            time.sleep(1)
            body = rest
        self.obs.start_recording()
        sleep(1)
        start_time = time.time()
        realrequests.post(self.url, data="setSens(3.95)\n" + body, timeout=1800)
        duration = (time.time() - start_time) * 1000
        print(f"duration: {duration} ms")
        sleep(1)
        self.obs.stop_recording()
        if duration < 3000:
            self.faild_list.append(id)
            print(index, " faild.")
            with open(f"{self.name}_faild.txt", "w") as f:
                for item in self.faild_list:
                    f.write(f"{item}\n")
        else:
            self.remote.ClipFixed(0.3)
            time.sleep(1)
            self.remote.copy_file("output.mkv", f"output/{self.name}/{layer}-{index}.mkv")
            self.remote.delete_file("output.mkv")
            self.remote.delete_file("tmp.mkv")
            print(index, " done.")
            self.left_list.remove(id)
            with open(f"{self.name}_left.txt", "w") as f:
                for item in self.left_list:
                    f.write(f"{item}\n")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Record MIDI tracks in CS2 and compose the grid video.")
    parser.add_argument("midi_name", help="MIDI filename stem inside CS2_MIDI_DIR (without .mid)")
    parser.add_argument("--threshold", type=int, default=400,
                        help="minimum ms between notes on the same track")
    args = parser.parse_args()

    controller = FinalController()
    controller.setup(midi_path=config.MIDI_DIR + os.sep, midi_name=args.midi_name, threshold=args.threshold)
    # controller.begin_script_type("weapon_ak47")
    controller.play()
