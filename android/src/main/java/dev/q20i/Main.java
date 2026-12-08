package dev.q20i;

import android.app.*;
import android.bluetooth.*;
import android.companion.*;
import android.content.*;
import android.os.Bundle;
import android.widget.*;
import java.util.regex.Pattern;
import org.json.JSONObject;

public class Main extends Activity {
    EditText host, token;
    LinearLayout layout;
    TextView status;
    void button(String title, Runnable action) {
        Button b = new Button(this); b.setText(title); layout.addView(b);
        b.setOnClickListener(v -> { try { action.run(); } catch(Exception e) { show(e.toString()); } });
    }
    void show(String text) { runOnUiThread(() -> status.setText(text)); }
    public void onCreate(Bundle state) {
        super.onCreate(state);
        var prefs = getSharedPreferences("peer",0);
        layout = new LinearLayout(this); layout.setOrientation(1); setContentView(layout);
        host = new EditText(this); host.setSingleLine(); host.setHint("Private HTTPS helper URL");
        host.setText(prefs.getString("url","")); layout.addView(host);
        token = new EditText(this); token.setSingleLine(); token.setInputType(129);
        token.setHint("Helper token"); token.setText(prefs.getString("token","")); layout.addView(token);
        status = new TextView(this); layout.addView(status);
        button("Authorize Q20i", () -> {
            if (checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT) != 0 ||
                checkSelfPermission("android.permission.ACCESS_LOCAL_NETWORK") != 0) {
                requestPermissions(new String[]{android.Manifest.permission.BLUETOOTH_CONNECT,
                    "android.permission.ACCESS_LOCAL_NETWORK"},1); return;
            }
            associate();
        });
        button("Start helper", () -> {
            prefs.edit().putString("url",host.getText().toString().trim().replaceAll("/+$",""))
                .putString("token",token.getText().toString().trim()).apply();
            if (prefs.getString("mac","").isEmpty()) { show("Authorize the paired Q20i first."); return; }
            startForegroundService(new Intent(this,Peer.class)); show("Helper started.");
        });
        button("Pull to this Pixel", () -> new Thread(() -> {
            try { Peer.post(this,"/pull/peer",new JSONObject()); show("Q20i media route verified."); }
            catch(Exception e) { show(e.getMessage()); }
        }).start());
        button("Stop helper", () -> { stopService(new Intent(this,Peer.class)); show("Helper stopped."); });
    }
    void associate() {
        var filter = new BluetoothDeviceFilter.Builder().setNamePattern(Pattern.compile("(?i).*q20i.*")).build();
        var request = new AssociationRequest.Builder().addDeviceFilter(filter).build();
        getSystemService(CompanionDeviceManager.class).associate(request,getMainExecutor(),
            new CompanionDeviceManager.Callback() {
                public void onAssociationPending(android.content.IntentSender sender) {
                    try { startIntentSenderForResult(sender,2,null,0,0,0); }
                    catch(Exception e) { show(e.toString()); }
                }
                public void onAssociationCreated(AssociationInfo info) {
                    getSharedPreferences("peer",0).edit().putString("mac",info.getDeviceMacAddress().toString()).apply();
                    show("Q20i authorized.");
                }
                public void onFailure(CharSequence message) { show(String.valueOf(message)); }
            });
    }
}
