import Foundation
import Capacitor
import CoreLocation

/// Plugin "ViTriThat": lấy một vị trí và cờ gpsGia (vị trí do phần mềm giả lập hoặc phụ kiện).
/// Lỗi: TU_CHOI_QUYEN (không cho dùng vị trí), HET_GIO (quá hetGioMs không có vị trí).
@objc(ViTriThatPlugin)
public class ViTriThatPlugin: CAPPlugin, CAPBridgedPlugin, CLLocationManagerDelegate {
    public let identifier = "ViTriThatPlugin"
    public let jsName = "ViTriThat"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "layViTri", returnType: CAPPluginReturnPromise)
    ]

    private var manager: CLLocationManager?
    private var cuocGoi: CAPPluginCall?
    private var hetGio: DispatchWorkItem?

    @objc func layViTri(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            if self.cuocGoi != nil {
                call.reject("Đang lấy vị trí, thử lại sau", "DANG_BAN")
                return
            }
            self.cuocGoi = call

            let m = CLLocationManager()
            m.delegate = self
            let chinhXacCao = call.getBool("doChinhXacCao") ?? true
            m.desiredAccuracy = chinhXacCao ? kCLLocationAccuracyBest : kCLLocationAccuracyHundredMeters
            self.manager = m

            let ms = min(max(call.getInt("hetGioMs") ?? 15000, 1000), 60000)
            let viec = DispatchWorkItem { [weak self] in
                self?.manager?.stopUpdatingLocation()
                self?.ketThucLoi("Hết giờ chờ vị trí", "HET_GIO")
            }
            self.hetGio = viec
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(ms), execute: viec)

            self.xuLyQuyen(m)
        }
    }

    private func xuLyQuyen(_ m: CLLocationManager) {
        switch m.authorizationStatus {
        case .notDetermined:
            // Kết quả đến ở locationManagerDidChangeAuthorization.
            m.requestWhenInUseAuthorization()
        case .denied, .restricted:
            ketThucLoi("Chưa cho phép dùng vị trí", "TU_CHOI_QUYEN")
        default:
            m.requestLocation()
        }
    }

    public func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        guard cuocGoi != nil else { return }
        switch manager.authorizationStatus {
        case .notDetermined:
            break
        case .denied, .restricted:
            ketThucLoi("Chưa cho phép dùng vị trí", "TU_CHOI_QUYEN")
        default:
            manager.requestLocation()
        }
    }

    public func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let call = cuocGoi, let loc = locations.last else { return }
        var gia = false
        if #available(iOS 15.0, *) {
            if let nguon = loc.sourceInformation {
                gia = nguon.isSimulatedBySoftware || nguon.isProducedByAccessory
            }
        }
        let ketQua: [String: Any] = [
            "latitude": loc.coordinate.latitude,
            "longitude": loc.coordinate.longitude,
            "accuracy": loc.horizontalAccuracy,
            "gpsGia": gia
        ]
        donDep()
        call.resolve(ketQua)
    }

    public func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        if let e = error as? CLError, e.code == .denied {
            ketThucLoi("Chưa cho phép dùng vị trí", "TU_CHOI_QUYEN")
        } else {
            ketThucLoi("Không lấy được vị trí", "HET_GIO")
        }
    }

    private func ketThucLoi(_ thongBao: String, _ ma: String) {
        guard let call = cuocGoi else { return }
        donDep()
        call.reject(thongBao, ma)
    }

    private func donDep() {
        hetGio?.cancel()
        hetGio = nil
        manager?.delegate = nil
        manager = nil
        cuocGoi = nil
    }
}
