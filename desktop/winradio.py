"""Windows Classic Bluetooth service control using the paired device's radio."""
import ctypes as C
from ctypes import wintypes as W
from uuid import UUID


class Params(C.Structure):
    _fields_ = [("size", W.DWORD)]


class Info(C.Structure):
    _fields_ = [("size", W.DWORD), ("address", C.c_ulonglong), ("class_", W.DWORD),
                ("connected", W.BOOL), ("remembered", W.BOOL), ("authenticated", W.BOOL),
                ("seen", (W.WORD * 8)), ("used", (W.WORD * 8)), ("name", W.WCHAR * 248)]


def services(address, profiles, enable):
    api = C.WinDLL("BluetoothAPIs", use_last_error=True)
    api.BluetoothFindFirstRadio.argtypes = [C.POINTER(Params), C.POINTER(W.HANDLE)]
    api.BluetoothFindFirstRadio.restype = W.HANDLE
    api.BluetoothFindNextRadio.argtypes = [W.HANDLE, C.POINTER(W.HANDLE)]
    api.BluetoothFindRadioClose.argtypes = [W.HANDLE]
    api.BluetoothGetDeviceInfo.argtypes = [W.HANDLE, C.POINTER(Info)]
    api.BluetoothSetServiceState.argtypes = [W.HANDLE, C.POINTER(Info), C.c_void_p, W.DWORD]
    api.BluetoothSetServiceState.restype = W.DWORD
    close = C.WinDLL("kernel32").CloseHandle
    close.argtypes = [W.HANDLE]
    radio = W.HANDLE()
    search = api.BluetoothFindFirstRadio(C.byref(Params(C.sizeof(Params))), C.byref(radio))
    if not search:
        raise RuntimeError("No Bluetooth radio available")
    try:
        while True:
            try:
                info = Info()
                info.size = C.sizeof(info)
                info.address = int(address.replace(":", ""), 16)
                if api.BluetoothGetDeviceInfo(radio, C.byref(info)) == 0 and info.authenticated:
                    for profile in profiles:
                        guid = UUID("0000" + profile + "-0000-1000-8000-00805f9b34fb")
                        result = api.BluetoothSetServiceState(radio, C.byref(info),
                            C.create_string_buffer(guid.bytes_le), int(enable))
                        if result not in (0, 0x80070057):  # Includes already in requested state.
                            raise RuntimeError(f"Bluetooth profile {profile}: Windows error {result}")
                    return
            finally:
                close(radio)
            if not api.BluetoothFindNextRadio(search, C.byref(radio)):
                break
    finally:
        api.BluetoothFindRadioClose(search)
    raise RuntimeError("Configured Bluetooth address is not paired on this PC")

