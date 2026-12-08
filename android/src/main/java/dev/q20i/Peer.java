package dev.q20i;

import android.app.*;
import android.bluetooth.*;
import android.content.*;
import android.media.*;
import android.os.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

public class Peer extends Service {
    Thread worker;
    final Map<Integer,BluetoothProfile> profiles = new java.util.concurrent.ConcurrentHashMap<>();
    final BluetoothProfile.ServiceListener listener = new BluetoothProfile.ServiceListener() {
        public void onServiceConnected(int type,BluetoothProfile proxy) { profiles.put(type,proxy); }
        public void onServiceDisconnected(int type) { profiles.remove(type); }
    };
    BluetoothAdapter adapter;
    public IBinder onBind(Intent i) { return null; }
    static JSONObject post(Context c,String path,JSONObject body) throws Exception {
        var prefs = c.getSharedPreferences("peer",0);
        var conn = (HttpsURLConnection)new URL(prefs.getString("url","")+path).openConnection();
        try {
            conn.setInstanceFollowRedirects(false); conn.setConnectTimeout(5000); conn.setReadTimeout(85000);
            conn.setRequestMethod("POST"); conn.setDoOutput(true);
            conn.setRequestProperty("Authorization","Bearer "+prefs.getString("token",""));
            conn.setRequestProperty("Content-Type","application/json");
            try(var out=conn.getOutputStream()){out.write(body.toString().getBytes(StandardCharsets.UTF_8));}
            int code=conn.getResponseCode();
            try(var in=code==200?conn.getInputStream():conn.getErrorStream()){
                JSONObject result=new JSONObject(new String(in.readAllBytes(),StandardCharsets.UTF_8));
                if(code!=200) throw new Exception(result.optString("error","HTTP "+code));
                return result;
            }
        } finally {conn.disconnect();}
    }
    public void onCreate() {
        super.onCreate();
        var nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("peer","Headset handoff",NotificationManager.IMPORTANCE_LOW));
        startForeground(1,new Notification.Builder(this,"peer").setContentTitle("Q20i handoff enabled")
            .setSmallIcon(android.R.drawable.ic_media_play).build());
        adapter=getSystemService(BluetoothManager.class).getAdapter();
        for(int p:new int[]{BluetoothProfile.A2DP,BluetoothProfile.HEADSET}) adapter.getProfileProxy(this,listener,p);
        worker=new Thread(this::poll); worker.start();
    }
    void poll() {
        String last="", result="";
        while(!Thread.currentThread().isInterrupted()) {
            try {
                var job=post(this,"/poll",new JSONObject());
                if(job.has("id")){
                    String id=job.getString("id");
                    if(!id.equals(last)){
                        last=id;
                        try{ change(job.getString("action")); result="ok"; }
                        catch(InterruptedException e){return;}
                        catch(Exception e){result=e.toString();}
                    }
                    post(this,"/ack",new JSONObject().put("id",id).put("result",result));
                }
            } catch(Exception e){android.util.Log.w("Q20iPull","Helper unavailable: "+e.getClass().getSimpleName());}
            try{Thread.sleep(1500);}catch(InterruptedException e){return;}
        }
    }
    void change(String action) throws Exception {
        if(!action.equals("acquire") && !action.equals("release")) throw new Exception("Unknown action");
        boolean acquire=action.equals("acquire");
        var device=adapter.getRemoteDevice(getSharedPreferences("peer",0).getString("mac",""));
        var media=profiles.get(BluetoothProfile.A2DP);
        var voice=profiles.get(BluetoothProfile.HEADSET);
        if(media==null || voice==null) throw new Exception("Bluetooth profiles unavailable");
        int rc=acquire?device.connect():device.disconnect();
        if(rc!=BluetoothStatusCodes.SUCCESS) throw new Exception("Bluetooth request returned "+rc);
        for(int i=0;i<40;i++){
            int m=media.getConnectionState(device), v=voice.getConnectionState(device);
            if(!acquire && m==0 && v==0) return;
            if(acquire && m==BluetoothProfile.STATE_CONNECTED && routedTo(device)) return;
            Thread.sleep(350);
        }
        throw new Exception("Q20i profile or media route did not reach requested state");
    }
    boolean routedTo(BluetoothDevice device) throws InterruptedException {
        var track=new AudioTrack.Builder().setAudioAttributes(new AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_MEDIA).build()).setAudioFormat(new AudioFormat.Builder()
            .setSampleRate(44100).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(44100).build();
        try {
            track.write(new byte[44100],0,44100); track.play(); Thread.sleep(100);
            var route=track.getRoutedDevice();
            return route!=null && route.getType()==AudioDeviceInfo.TYPE_BLUETOOTH_A2DP &&
                device.getAddress().equalsIgnoreCase(route.getAddress());
        } finally {track.release();}
    }
    public void onDestroy(){
        worker.interrupt();
        profiles.forEach((p,proxy)->adapter.closeProfileProxy(p,proxy));
        super.onDestroy();
    }
}

