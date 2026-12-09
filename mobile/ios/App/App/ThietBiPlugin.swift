import Foundation
import Capacitor
import CryptoKit
import Security

/// Plugin "ThietBi": trả mã phần cứng của điện thoại cho trang web.
/// iPhone không có mã máy cố định, nên sinh một UUID lần đầu rồi cất vào Keychain
/// (còn nguyên khi gỡ cài lại app, mất khi xoá sạch máy hoặc khôi phục sang máy khác).
/// Không dùng identifierForVendor vì gỡ app là nó đổi.
@objc(ThietBiPlugin)
public class ThietBiPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "ThietBiPlugin"
    public let jsName = "ThietBi"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "layThongTin", returnType: CAPPluginReturnPromise)
    ]

    private let dichVu = "vn.saovietnhat.erp.thietbi"
    private let taiKhoan = "ma-thiet-bi"

    @objc func layThongTin(_ call: CAPPluginCall) {
        guard let maGoc = docHoacTaoMa() else {
            call.reject("Không đọc được mã điện thoại", "KHONG_DOC_DUOC_MA")
            return
        }
        let phienBan = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.0.0"
        call.resolve([
            "maThietBi": sha256Hex(maGoc),
            "heDieuHanh": "ios",
            "phienBan": phienBan
        ])
    }

    private func truyVan() -> [String: Any] {
        return [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: dichVu,
            kSecAttrAccount as String: taiKhoan
        ]
    }

    private func docHoacTaoMa() -> String? {
        var doc = truyVan()
        doc[kSecReturnData as String] = true
        doc[kSecMatchLimit as String] = kSecMatchLimitOne
        var ketQua: CFTypeRef?
        let trangThai = SecItemCopyMatching(doc as CFDictionary, &ketQua)
        if trangThai == errSecSuccess,
           let data = ketQua as? Data,
           let chuoi = String(data: data, encoding: .utf8),
           !chuoi.isEmpty {
            return chuoi
        }

        let moi = UUID().uuidString
        var them = truyVan()
        them[kSecValueData as String] = Data(moi.utf8)
        // Chỉ ở máy này, không đồng bộ iCloud, không sang máy khác qua bản sao lưu.
        them[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        let themTrangThai = SecItemAdd(them as CFDictionary, nil)
        if themTrangThai == errSecSuccess { return moi }
        if themTrangThai == errSecDuplicateItem {
            // Hai lần gọi cùng lúc: lần kia đã ghi trước, đọc lại.
            var lai = truyVan()
            lai[kSecReturnData as String] = true
            lai[kSecMatchLimit as String] = kSecMatchLimitOne
            var kq: CFTypeRef?
            if SecItemCopyMatching(lai as CFDictionary, &kq) == errSecSuccess,
               let data = kq as? Data, let s = String(data: data, encoding: .utf8) {
                return s
            }
        }
        return nil
    }

    private func sha256Hex(_ s: String) -> String {
        return SHA256.hash(data: Data(s.utf8)).map { String(format: "%02x", $0) }.joined()
    }
}
