import Foundation
import SwiftUI
#if os(iOS)
import AVFAudio
import AVKit
#endif

struct Failure: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

#if os(macOS)
func utility(_ name: String, _ args: [String]) throws -> String {
    let paths = ["/opt/homebrew/bin/", "/usr/local/bin/"]
    guard let path = paths.map({ $0 + name }).first(where: FileManager.default.isExecutableFile(atPath:)) else {
        throw Failure("Install " + name + " with Homebrew.")
    }
    let process = Process(), pipe = Pipe()
    process.executableURL = URL(fileURLWithPath: path)
    process.arguments = args
    process.standardOutput = pipe
    try process.run()
    let deadline = Date().addingTimeInterval(8)
    while process.isRunning && Date() < deadline { Thread.sleep(forTimeInterval: 0.1) }
    if process.isRunning { process.terminate(); throw Failure(name + " timed out") }
    guard process.terminationStatus == 0 else { throw Failure(name + " failed") }
    return String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        .trimmingCharacters(in: .whitespacesAndNewlines)
}

func switchMac(acquire: Bool, address: String, output: String) throws {
    func connected() throws -> Bool { try utility("blueutil", ["--is-connected", address]) == "1" }
    if try connected() != acquire {
        _ = try utility("blueutil", [acquire ? "--connect" : "--disconnect", address])
    }
    for _ in 0..<24 {
        if try connected() == acquire {
            if !acquire { return }
            if (try? utility("SwitchAudioSource", ["-s", output, "-t", "output"])) != nil,
               try utility("SwitchAudioSource", ["-c", "-t", "output"]) == output { return }
        }
        Thread.sleep(forTimeInterval: 0.4)
    }
    throw Failure("The Mac did not confirm the requested headset state.")
}
#else
struct RoutePicker: UIViewRepresentable {
    func makeUIView(context: Context) -> AVRoutePickerView { AVRoutePickerView() }
    func updateUIView(_ view: AVRoutePickerView, context: Context) {}
}
#endif

@MainActor final class Peer: ObservableObject {
    @Published var server = UserDefaults.standard.string(forKey: "server") ?? ""
    @Published var token = ""
    @Published var address = UserDefaults.standard.string(forKey: "address") ?? ""
    @Published var output = UserDefaults.standard.string(forKey: "output") ?? "soundcore Q20i"
    @Published var status = "Enter the private helper URL and token."
    @Published var running = false
    private var worker: Task<Void, Never>?

    func post(_ path: String, _ body: [String:String] = [:]) async throws -> [String:String] {
        guard let base = URL(string: server), base.scheme == "https", base.host != nil else {
            throw Failure("Enter an HTTPS URL.")
        }
        var request = URLRequest(url: base.appendingPathComponent(path))
        request.httpMethod = "POST"
        request.timeoutInterval = 85
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(body)
        let (bytes, response) = try await URLSession.shared.data(for: request)
        let result = try JSONDecoder().decode([String:String].self, from: bytes)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else {
            throw Failure(result["error"] ?? "Helper rejected request")
        }
        return result
    }

    func perform(_ action: String) async throws {
        guard ["acquire", "release"].contains(action) else { throw Failure("Unknown action") }
        #if os(macOS)
        let mac = address, name = output
        try await Task.detached { try switchMac(acquire: action == "acquire", address: mac, output: name) }.value
        #else
        guard action == "acquire" else { throw Failure("iOS cannot remotely release this headset.") }
        status = "Select Q20i with the output picker or in Control Center."
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.playback, options: [.mixWithOthers])
        try session.setActive(true)
        defer { try? session.setActive(false) }
        for _ in 0..<45 {
            if session.currentRoute.outputs.contains(where: {
                $0.portType == .bluetoothA2DP && $0.portName.localizedCaseInsensitiveContains("q20i")
            }) { return }
            try await Task.sleep(nanoseconds: 500_000_000)
        }
        throw Failure("iPhone did not confirm a Q20i media route.")
        #endif
    }

    func start() {
        guard !running else { return }
        running = true
        UserDefaults.standard.set(server, forKey: "server")
        UserDefaults.standard.set(address, forKey: "address")
        UserDefaults.standard.set(output, forKey: "output")
        worker = Task {
            var last = "", outcome = ""
            while !Task.isCancelled {
                do {
                    let job = try await post("poll")
                    if let id = job["id"], let action = job["action"] {
                        if last != id {
                            last = id
                            do { try await perform(action); outcome = "ok" }
                            catch { outcome = error.localizedDescription }
                        }
                        _ = try await post("ack", ["id":id, "result":outcome])
                    } else if last.isEmpty { status = "Ready" }
                } catch { status = error.localizedDescription }
                try? await Task.sleep(nanoseconds: 1_500_000_000)
            }
        }
    }
    func pull() {
        Task {
            do { _ = try await post("pull/peer"); status = "Q20i output confirmed." }
            catch { status = error.localizedDescription }
        }
    }
}

@main struct BlueDentist: App {
    @StateObject private var peer = Peer()
    var body: some Scene {
        WindowGroup {
            Form {
                TextField("Private HTTPS helper URL", text: $peer.server)
                SecureField("Helper token", text: $peer.token)
                #if os(macOS)
                TextField("Q20i Bluetooth address", text: $peer.address)
                TextField("Exact Q20i output name", text: $peer.output)
                #endif
                Button("Start helper") { peer.start() }.disabled(peer.running)
                Button("Pull to this device") { peer.pull() }.disabled(!peer.running)
                #if os(iOS)
                HStack { Text("Choose audio output"); RoutePicker().frame(width: 44, height: 44) }
                #endif
                Text(peer.status)
            }.padding()
        }
    }
}
