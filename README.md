# BlueDentist

A two-device experiment for the Soundcore Q20i. Pull from the destination while music is playing on the source. Pair the Q20i normally with each device first. Each installation manages exactly one desktop host and one mobile or Mac peer. Use a separate configuration per tester pair.

| Current source | Destination | Operation |
|---|---|---|
| Pixel on Android 17 | Windows or Mac host | Pixel foreground service disconnects headset profiles. Host connects and checks its media output. |
| Windows or Mac host | Pixel on Android 17 | Host releases its endpoint. Pixel connects its bonded, associated Q20i and probes the route with silent media. |
| Windows or Mac host and Mac peer | Either direction | Mac uses blueutil for the link and SwitchAudioSource for the output. |
| Windows or Mac host | iPhone | Open the app on iPhone, pull, and use its route picker or Control Center if necessary. The app checks its media route. |
| Playing iPhone | Other device | Unsupported. iOS lacks a public general-purpose command to disconnect the system headset. A suspended app also cannot serve as an always-on LAN helper. |

## Desktop setup

1. On Windows the portable BlueDentist.exe can run each command below in place of python helper.py, including the **window** command for the pull button. Alternatively install Python 3.12 to run from source. On Windows, put the English SoundVolumeView.exe on PATH. Identify the Q20i stereo render endpoint in its window and copy the exact **Item ID**. Keep Item ID, Device State and Default Multimedia columns enabled. The helper uses the Windows Bluetooth service API to disable or enable Audio Sink and Hands-Free profiles for the paired hardware address. Driver support varies. Enabling a service can reinstall its driver and change the endpoint ID. This may require elevation. On macOS install `brew install blueutil switchaudio-osx` and use the exact output name from `SwitchAudioSource -a -t output` as the endpoint. Allow Bluetooth access.
2. Run the following from the desktop directory, substituting your paired address and endpoint. Setup prints a secret token once. Store it privately. The configuration is in Q20iPull/settings.json under the Windows per-user local app-data folder or the Mac home folder. Give the token only to the peer. On a shared Mac restrict the file to your account with `chmod 600 ~/Q20iPull/settings.json`.
3. Keep the desktop awake and the helper running. Locking the screen is fine for testing. Use a trusted HTTPS reverse proxy to reach its loopback port. One option is Tailscale on both devices, signed into the same private tailnet, followed by `tailscale serve --bg http://127.0.0.1:18762` on the host. Enter the private HTTPS URL printed by Serve on the peer. Keep this endpoint private. The token grants control of this headset. Do not enable Funnel.
4. Run **python window.py** for a desktop pull button, or use the **pull** command to listen there. A shortcut can run this same command. Use the peer app button to listen on the peer.

```
python helper.py init --address AA:BB:CC:DD:EE:FF --endpoint "EXACT OUTPUT ID OR NAME"
python helper.py serve
python helper.py pull
```

## Pixel 6a

Update to Android 17 (API 37). Install BlueDentist-debug.apk on the Pixel for the local test build. Open the android directory in Android Studio with SDK 37, JDK 17 and Gradle 9.3.1, or install the debug APK produced by a successful GitHub Actions run. Enter the URL and token. Tap **Authorize Q20i**, allow Nearby Devices and local network access, then tap **Authorize Q20i** again and select the headset. Put the Q20i in discovery mode if it is absent from the system chooser. Tap **Start helper** and leave its foreground service running. Reopen and start it after reboot or force-stop. Wifi, VPN, battery restrictions and Doze affect reachability. The UI requires neither ADB nor wireless debugging.

## Apple

On a Mac with Xcode installed, run `brew install xcodegen` then `cd apple && xcodegen generate && open BlueDentist.xcodeproj`. Choose the Mac or Phone scheme. For a physical iPhone set your development team and a unique bundle ID, enable Developer Mode, and build to the phone. Sharing an iPhone installation through TestFlight requires signing and an Apple developer account. The simulator cannot validate Bluetooth audio. The Mac target needs Homebrew blueutil and switchaudio-osx, the headset address and the exact output name. Alternatively the Python host can reside on the Mac for Mac/iPhone or Mac/Pixel tests. Enter the same HTTPS URL and secret token in the Apple app. The token is retained only for the process lifetime. Keep the Mac app running. Keep the iPhone app open for a pull to iPhone.

## Acceptance test and recovery

Play continuous audio on the source. Lock it. Pull on the destination only, then play a known track there. Confirm sound through the Q20i, check that the source does not reclaim it, and repeat in reverse. Audio already playing may fall back to the old device's speakers. Per-app routing can differ from the system media route. Test with non-sensitive audio first. The prototype does not transfer the song, manage call continuity, or enforce a permanent priority against future explicit OS reconnects.

Each pull serializes release then acquire. A failed acquisition can leave the headset released. The helper reports the failure; retry from the destination. Windows service settings persist across restarts. To restore the Windows profiles locally, stop the helper, then from the desktop directory run `python helper.py restore`. If the stored endpoint ID changed, use SoundVolumeView to obtain the new one and update the local settings file. Native builds and a two-way hardware test are separate checks. The automated coordination tests use simulated adapters.


