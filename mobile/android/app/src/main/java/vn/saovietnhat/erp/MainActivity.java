package vn.saovietnhat.erp;

import android.os.Bundle;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        // Plugin native viết tại chỗ: phải đăng ký TRƯỚC super.onCreate.
        registerPlugin(ThietBiPlugin.class);
        registerPlugin(ViTriThatPlugin.class);
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
    }
}
