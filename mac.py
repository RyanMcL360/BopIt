# get_mac.py -- print this board's ESP-NOW (Wi-Fi station) MAC address.

import network

try:
    sta = network.WLAN(network.WLAN.IF_STA)   
except AttributeError:
    sta = network.WLAN(network.STA_IF)        # older firmware
sta.active(True)                      

mac = sta.config('mac')              # 6 bytes
print('MAC (for labelling):  ', ':'.join('%02x' % b for b in mac))
print('MAC (paste into code):', mac)
