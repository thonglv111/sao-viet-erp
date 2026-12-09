package vn.saovietnhat.erp

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.core.content.ContextCompat
import androidx.core.location.LocationCompat
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback
import com.google.android.gms.location.CurrentLocationRequest
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource

/**
 * Plugin "ViTriThat": lấy một vị trí và cờ gpsGia (vị trí do ứng dụng giả lập).
 * Lỗi: TU_CHOI_QUYEN (không cho dùng vị trí), HET_GIO (quá hetGioMs không có vị trí).
 */
@CapacitorPlugin(
    name = "ViTriThat",
    permissions = [
        Permission(
            alias = "viTri",
            strings = [Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION]
        )
    ]
)
class ViTriThatPlugin : Plugin() {

    @PluginMethod
    fun layViTri(call: PluginCall) {
        if (coQuyen()) {
            layViTriThat(call)
        } else {
            requestPermissionForAlias("viTri", call, "saukhiXinQuyen")
        }
    }

    @PermissionCallback
    private fun saukhiXinQuyen(call: PluginCall) {
        if (coQuyen()) {
            layViTriThat(call)
        } else {
            call.reject("Chưa cho phép dùng vị trí", "TU_CHOI_QUYEN")
        }
    }

    private fun coQuyen(): Boolean {
        val fine = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION)
        val coarse = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION)
        return fine == PackageManager.PERMISSION_GRANTED || coarse == PackageManager.PERMISSION_GRANTED
    }

    private fun layViTriThat(call: PluginCall) {
        val chinhXacCao = call.getBoolean("doChinhXacCao", true) ?: true
        val hetGioMs = (call.getLong("hetGioMs", 15000L) ?: 15000L).coerceIn(1000L, 60000L)

        val request = CurrentLocationRequest.Builder()
            .setPriority(if (chinhXacCao) Priority.PRIORITY_HIGH_ACCURACY else Priority.PRIORITY_BALANCED_POWER_ACCURACY)
            .setDurationMillis(hetGioMs)
            .setMaxUpdateAgeMillis(0)
            .build()

        val token = CancellationTokenSource()
        var daXong = false
        val handler = Handler(Looper.getMainLooper())

        fun ketThuc(chay: () -> Unit) {
            if (daXong) return
            daXong = true
            handler.removeCallbacksAndMessages(null)
            chay()
        }

        // Chốt chặn phụ: nếu Google Play services không trả lời đúng hạn thì báo HET_GIO.
        handler.postDelayed({
            token.cancel()
            ketThuc { call.reject("Hết giờ chờ vị trí", "HET_GIO") }
        }, hetGioMs + 3000L)

        try {
            LocationServices.getFusedLocationProviderClient(context)
                .getCurrentLocation(request, token.token)
                .addOnSuccessListener { loc ->
                    ketThuc {
                        if (loc == null) {
                            call.reject("Không lấy được vị trí", "HET_GIO")
                        } else {
                            val gia = if (Build.VERSION.SDK_INT >= 31) loc.isMock else LocationCompat.isMock(loc)
                            val ret = JSObject()
                            ret.put("latitude", loc.latitude)
                            ret.put("longitude", loc.longitude)
                            ret.put("accuracy", loc.accuracy.toDouble())
                            ret.put("gpsGia", gia)
                            call.resolve(ret)
                        }
                    }
                }
                .addOnFailureListener { e ->
                    ketThuc { call.reject(e.message ?: "Không lấy được vị trí", "HET_GIO") }
                }
        } catch (e: SecurityException) {
            ketThuc { call.reject("Chưa cho phép dùng vị trí", "TU_CHOI_QUYEN") }
        }
    }
}
