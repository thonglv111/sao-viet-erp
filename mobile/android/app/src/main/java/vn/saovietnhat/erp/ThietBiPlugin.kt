package vn.saovietnhat.erp

import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import java.security.MessageDigest

/**
 * Plugin "ThietBi": trả mã phần cứng của điện thoại cho trang web.
 * maThietBi = SHA-256 hex của ANDROID_ID (duy nhất theo khoá ký app + máy, còn nguyên khi gỡ cài lại).
 */
@CapacitorPlugin(name = "ThietBi")
class ThietBiPlugin : Plugin() {

    @PluginMethod
    fun layThongTin(call: PluginCall) {
        val androidId = Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID)
        if (androidId.isNullOrEmpty()) {
            call.reject("Không đọc được mã điện thoại", "KHONG_DOC_DUOC_MA")
            return
        }
        val ret = JSObject()
        ret.put("maThietBi", sha256Hex(androidId))
        ret.put("heDieuHanh", "android")
        ret.put("phienBan", docPhienBan())
        call.resolve(ret)
    }

    private fun docPhienBan(): String {
        return try {
            val pm = context.packageManager
            val info = if (Build.VERSION.SDK_INT >= 33) {
                pm.getPackageInfo(context.packageName, PackageManager.PackageInfoFlags.of(0))
            } else {
                @Suppress("DEPRECATION")
                pm.getPackageInfo(context.packageName, 0)
            }
            info.versionName ?: "0.0.0"
        } catch (e: Exception) {
            "0.0.0"
        }
    }

    private fun sha256Hex(s: String): String {
        val bytes = MessageDigest.getInstance("SHA-256").digest(s.toByteArray(Charsets.UTF_8))
        return bytes.joinToString("") { "%02x".format(it) }
    }
}
