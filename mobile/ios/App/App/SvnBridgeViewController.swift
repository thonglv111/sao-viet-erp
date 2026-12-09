import UIKit
import Capacitor

/// Cầu nối Capacitor có đăng ký thêm hai plugin native viết tại chỗ.
/// Trang tải từ server.url gọi được chúng qua registerPlugin('ThietBi') / registerPlugin('ViTriThat').
class SvnBridgeViewController: CAPBridgeViewController {
    override open func capacitorDidLoad() {
        bridge?.registerPluginInstance(ThietBiPlugin())
        bridge?.registerPluginInstance(ViTriThatPlugin())
    }
}
