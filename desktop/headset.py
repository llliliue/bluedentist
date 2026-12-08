import csv
import io
import subprocess
import tempfile
import time
from pathlib import Path


class WindowsHeadset:
    def __init__(self, config):
        self.config = config

    def endpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audio.csv"
            subprocess.run(["SoundVolumeView.exe", "/scomma", str(path)], check=True, timeout=5)
            raw = path.read_bytes()
        text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
        rows = csv.DictReader(io.StringIO(text))
        if not {"Item ID", "Device State", "Default Multimedia"} <= set(rows.fieldnames or []):
            raise RuntimeError("SoundVolumeView export needs English state, ID and default columns")
        return next((r for r in rows if r["Item ID"] == self.config["endpoint"]), None)

    def change(self, acquire):
        # Validate the export before making changes. A disabled service may have no endpoint.
        self.endpoint()
        from winradio import services
        services(self.config['address'], self.config['profiles'], acquire)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            row = self.endpoint()
            active = row and row["Device State"].lower() == "active"
            if not acquire and not active:
                return
            if acquire and active:
                if row["Default Multimedia"].lower() in ("render", "yes", "true"):
                    return
                subprocess.run(["SoundVolumeView.exe", "/SetDefault", self.config["endpoint"], "1"],
                               check=True, timeout=4)
            time.sleep(.4)
        raise RuntimeError("Windows did not confirm the requested headset endpoint state")


class MacHeadset:
    def __init__(self, config):
        self.address = config["address"]
        self.output = config["endpoint"]

    @staticmethod
    def run(*args):
        return subprocess.check_output(args, text=True, timeout=8).strip()

    def change(self, acquire):
        def connected():
            return self.run("blueutil", "--is-connected", self.address) == "1"
        if connected() != acquire:
            self.run("blueutil", "--connect" if acquire else "--disconnect", self.address)
        for _ in range(20):
            if connected() == acquire:
                if not acquire:
                    return
                outputs = self.run("SwitchAudioSource", "-a", "-t", "output").splitlines()
                if self.output in outputs:
                    self.run("SwitchAudioSource", "-s", self.output, "-t", "output")
                    if self.run("SwitchAudioSource", "-c", "-t", "output") == self.output:
                        return
            time.sleep(.5)
        raise RuntimeError("Mac headset connection or output did not reach the requested state")
