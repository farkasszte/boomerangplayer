"""Windows-specific volume control and Recycle Bin helpers."""

import logging
import os
import subprocess
import sys
import time

logger = logging.getLogger("BoomerangPlayer")


def _log_debug(msg):
    if "--debug" in sys.argv:
        logger.debug(msg)


def get_system_volume_control():
    """Initialize COM and connect to Pycaw system endpoint volume control."""
    if sys.platform != 'win32':
        return None
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import comtypes
            from comtypes import CLSCTX_ALL, GUID
            try:
                comtypes.CoInitialize()
            except OSError:
                pass

            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            IID_IAudioEndpointVolume = "{5CDF2C82-841E-4546-9722-0CF74078229A}"

            def try_link_flexible(device_obj):
                if not device_obj:
                    return None
                potential_targets = [device_obj]
                try:
                    for attr in dir(device_obj):
                        try:
                            val = getattr(device_obj, attr)
                            if hasattr(val, 'Activate'):
                                potential_targets.append(val)
                        except (AttributeError, comtypes.COMError):
                            continue
                except (AttributeError, comtypes.COMError):
                    pass

                for target in potential_targets:
                    try:
                        iid = getattr(IAudioEndpointVolume, '_iid_', IID_IAudioEndpointVolume)
                        try:
                            interface = target.Activate(GUID(iid), CLSCTX_ALL, None)
                            if interface:
                                return interface.QueryInterface(IAudioEndpointVolume)
                        except (AttributeError, comtypes.COMError):
                            continue
                    except (AttributeError, comtypes.COMError, OSError):
                        continue
                return None

            try:
                test_dev = AudioUtilities.GetSpeakers()
                ctrl = try_link_flexible(test_dev)
                if ctrl:
                    return ctrl
            except (comtypes.COMError, OSError, NameError, AttributeError):
                pass

            try:
                for d in AudioUtilities.GetAllDevices():
                    ctrl = try_link_flexible(d)
                    if ctrl:
                        return ctrl
            except (comtypes.COMError, OSError, NameError, AttributeError):
                pass
    except Exception as e:
        logger.debug(f"Failed to initialize Pycaw system volume control: {e}")
    return None


def send_to_recycle_bin(path):
    """Move the specified file to the Windows Recycle Bin using SHFileOperationW."""
    _log_debug(f"send_to_recycle_bin called for path: {path}")
    if os.name != 'nt':
        try:
            if os.path.exists(path):
                os.remove(path)
                _log_debug("Non-Windows deletion succeeded")
                return True
        except Exception as e:
            _log_debug(f"Non-Windows deletion failed: {e}")
            return False
        return False

    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _pack_ = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR)
        ]

    FO_DELETE = 3
    FOF_ALLOWUNDO = 0x0040
    FOF_NOCONFIRMATION = 0x0010

    if not os.path.exists(path):
        return False

    abs_path = os.path.abspath(path)

    for attempt in range(5):
        try:
            p_from = abs_path + "\0\0"
            fileop = SHFILEOPSTRUCTW()
            fileop.hwnd = None
            fileop.wFunc = FO_DELETE
            fileop.pFrom = p_from
            fileop.pTo = None
            fileop.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION
            fileop.fAnyOperationsAborted = False
            fileop.hNameMappings = None
            fileop.lpszProgressTitle = None
            result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(fileop))
            if result == 0 and not fileop.fAnyOperationsAborted and not os.path.exists(abs_path):
                _log_debug(f"ctypes SHFileOperationW succeeded on attempt {attempt}")
                return True
            _log_debug(
                f"ctypes SHFileOperationW failed on attempt {attempt} "
                f"with code {result} (aborted: {fileop.fAnyOperationsAborted})"
            )
        except Exception as e:
            _log_debug(f"Error in send_to_recycle_bin SHFileOperationW: {e}")
        time.sleep(0.1)

    try:
        abs_path_escaped = abs_path.replace("'", "''")
        ps_cmd = [
            "powershell", "-NoProfile", "-Command",
            f"(New-Object -ComObject Shell.Application).NameSpace(10).MoveHere('{abs_path_escaped}')"
        ]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        res = subprocess.run(ps_cmd, creationflags=creationflags, capture_output=True, text=True, timeout=5)
        if not os.path.exists(abs_path):
            _log_debug("PowerShell fallback succeeded")
            return True
        _log_debug(
            f"PowerShell fallback failed: file still exists. "
            f"stdout: {res.stdout.strip()}, stderr: {res.stderr.strip()}"
        )
    except Exception as ex:
        _log_debug(f"PowerShell fallback exception: {ex}")

    _log_debug("All attempts to recycle file failed")
    return False
