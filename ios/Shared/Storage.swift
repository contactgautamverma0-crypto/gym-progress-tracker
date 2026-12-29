import Foundation
import Security

/// The key to your account, in the keychain and only on this device.
enum Keychain {
    private static var query: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "spot-me-bro",
            kSecAttrAccount as String: "key",
        ]
    }

    static func read() -> String? {
        var found: CFTypeRef?
        let ask = query.merging([kSecReturnData as String: true]) { $1 }
        guard SecItemCopyMatching(ask as CFDictionary, &found) == errSecSuccess, let data = found as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    static func write(_ key: String?) {
        SecItemDelete(query as CFDictionary)
        guard let key else { return }
        let item: [String: Any] = [
            kSecValueData as String: Data(key.utf8),
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
        ]
        SecItemAdd(query.merging(item) { $1 } as CFDictionary, nil)
    }
}

/// What's kept on the device: the last look at your account, so the app opens straight away, and sets still to send.
/// The widgets read it too.
enum Shelf {
    static let group = Bundle.main.object(forInfoDictionaryKey: "SpotAppGroup") as? String

    static let folder: URL = {
        let shared = group.flatMap { FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: $0) }
        let folder = (shared ?? .applicationSupportDirectory).appendingPathComponent("SpotMeBro", isDirectory: true)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        return folder
    }()

    static func read<Kept: Decodable>(_ name: String, as type: Kept.Type = Kept.self) -> Kept? {
        guard let data = try? Data(contentsOf: folder.appendingPathComponent(name + ".json")) else { return nil }
        return try? JSONDecoder().decode(Kept.self, from: data)
    }

    static func write<Kept: Encodable>(_ name: String, _ value: Kept) {
        guard let data = try? JSONEncoder().encode(value) else { return }
        try? data.write(
            to: folder.appendingPathComponent(name + ".json"),
            options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }

    static func empty() {
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        for file in files { try? FileManager.default.removeItem(at: file) }
    }
}
