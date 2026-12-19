from MidiMusicPlayer import *
from Clipper import *
from obs_controller import *
import requests as realrequests
import os
from time import sleep
import config

url = config.ESP32_URL


start = """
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






if __name__ == "__main__":

    obs = OBSRecorder()
    obs.connect()

    remote = RemoteWindowsController()
    remote.change_directory(config.WORK_DIR)
    remote.list_files()


    player = MidiMusicPlayer()
    name = os.environ.get("CS2_MIDI_NAME", "song")
    player.play_midi(f"{name}.mid",400)

    print("len: ",len(player.lua_script))
    index = 0
    faild_list = []
    for lua_script in player.get_script():
        # 发送 POST 请求

        response = realrequests.post(url, data=start)
        obs.start_recording()
        sleep(15)
        begin ="""
delay(50)
keyPressed({0x20})
delay(50)
keyReleased()
delay(50)\n
"""
#give weapon_deagle
        begin = """
delay(50)
keyPressed({HID_KEY_V})
delay(50)
keyReleased()
delay(50)
keyPressed({HID_KEY_BACKSPACE})
delay(50)
keyReleased()
delay(50)
keyInput("")
delay(50)
keyPressed({HID_KEY_ENTER})
delay(50)
keyReleased()
delay(50)
keyPressed({HID_KEY_ESCAPE})
delay(50)
keyReleased()
delay(50)
"""
        begin = ""
        #response = realrequests.post(url, data=)
        # print(lua_script)
        duration = 0

        start_time =time.time()
        response = realrequests.post(url, data=begin+lua_script)
        end_time = time.time()
        duration += (end_time - start_time)*1000
        print(f"duration: {duration} ms")

        if duration<10000:
            faild_list.append(index)
        print(response)
        sleep(3)
        obs.stop_recording()
        remote.copy_file("tmp.mkv",f"output/{name}/{index}.mkv")
        # remote.resize_video("tmp.mkv", f"output/{name}_{index}.mkv", "1920x1080")
        remote.delete_file("tmp.mkv")
        print(index)
        remote.list_files()
        index+=1
    print("faild list: ",faild_list)
    with open("faild.txt","w") as f:
        for item in faild_list:
            f.write(f"{item}\n")
