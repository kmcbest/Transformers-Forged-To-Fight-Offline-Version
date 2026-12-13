package com.unity3d.player;

import android.app.Activity;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.Display;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.Window;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

public class UnityPlayerActivity extends Activity implements IUnityPlayerLifecycleEvents
{
    private static final String TAG = "TFTF_STANDALONE";
    private static final String PAYLOAD_PREFIX = "assets/tftf_payload/";
    private static final String EXPECTED_READY = "9";
    private static final String EXPECTED_REV = "920shaders-v10-base";
    private static final String EXPECTED_SERVER_REV = "v7-story-split-perf-fix";
    private static final String EXPECTED_WAD = "asset_cache/odr/EAC011835656A43F907C26C42789C06A0C8B7EB8.wad";

    protected UnityPlayer mUnityPlayer; // don't change the name of this variable; referenced from native code
    private boolean mUnpacking = false;

    protected String updateUnityCommandLineArguments(String cmdLine)
    {
        return cmdLine;
    }

    private boolean isDataReady()
    {
        File base = getExternalFilesDir(null);
        if (base == null) return false;
        File ready = new File(base, "tftf/ready.txt");
        File rev = new File(base, "tftf/standalone_rev.txt");
        File wad = new File(base, EXPECTED_WAD);
        if (!ready.exists() || !rev.exists() || !wad.exists() || wad.length() < 100L * 1024L * 1024L)
        {
            return false;
        }
        try (BufferedReader br = new BufferedReader(new FileReader(ready));
             BufferedReader br2 = new BufferedReader(new FileReader(rev)))
        {
            String line = br.readLine();
            String revLine = br2.readLine();
            return line != null && EXPECTED_READY.equals(line.trim())
                && revLine != null && EXPECTED_REV.equals(revLine.trim());
        }
        catch (Exception e)
        {
            return false;
        }
    }

    private void syncServerRev()
    {
        File base = getExternalFilesDir(null);
        if (base == null) return;
        File revFile = new File(base, "tftf/server_rev.txt");
        String current = "";
        if (revFile.exists())
        {
            try (BufferedReader br = new BufferedReader(new FileReader(revFile)))
            {
                String line = br.readLine();
                if (line != null) current = line.trim();
            }
            catch (Exception ignored) {}
        }
        if (!EXPECTED_SERVER_REV.equals(current))
        {
            File extracted = new File(base, "tftf/Server/.extracted");
            if (extracted.exists())
            {
                boolean deleted = extracted.delete();
                Log.i(TAG, "Server rev changed (" + current + " -> " + EXPECTED_SERVER_REV + "), deleted .extracted=" + deleted);
            }
            File parent = revFile.getParentFile();
            if (parent != null && !parent.exists()) parent.mkdirs();
            try (FileOutputStream out = new FileOutputStream(revFile))
            {
                out.write(EXPECTED_SERVER_REV.getBytes(StandardCharsets.UTF_8));
            }
            catch (Exception ignored) {}
        }
    }

    private void startUnity()
    {
        syncServerRev();
        String cmdLine = updateUnityCommandLineArguments(getIntent().getStringExtra("unity"));
        getIntent().putExtra("unity", cmdLine);

        mUnityPlayer = new UnityPlayer(this, this);
        setContentView(mUnityPlayer);
        mUnityPlayer.requestFocus();
    }

    private void showUnpackUiAndStart()
    {
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setBackgroundColor(Color.parseColor("#0B0E14"));
        int pad = (int) (32 * getResources().getDisplayMetrics().density);
        root.setPadding(pad, pad, pad, pad);

        TextView title = new TextView(this);
        title.setText("TRANSFORMERS: FORGED TO FIGHT");
        title.setTextColor(Color.WHITE);
        title.setTextSize(20f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        root.addView(title);

        final TextView status = new TextView(this);
        status.setText("Preparing game assets (first launch only)...");
        status.setTextColor(Color.parseColor("#B8C4D4"));
        status.setTextSize(14f);
        status.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams statusLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        statusLp.topMargin = (int) (16 * getResources().getDisplayMetrics().density);
        root.addView(status, statusLp);

        final ProgressBar bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setIndeterminate(false);
        bar.setMax(1000);
        bar.setProgress(0);
        LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        barLp.topMargin = (int) (20 * getResources().getDisplayMetrics().density);
        root.addView(bar, barLp);

        setContentView(root);

        new Thread(new Runnable()
        {
            @Override
            public void run()
            {
                try
                {
                    unpackPayload(bar, status);
                    runOnUiThread(new Runnable()
                    {
                        @Override
                        public void run()
                        {
                            if (isFinishing()) return;
                            mUnpacking = false;
                            startUnity();
                            if (!MultiWindowSupport.getAllowResizableWindow(UnityPlayerActivity.this))
                            {
                                mUnityPlayer.resume();
                            }
                            else
                            {
                                mUnityPlayer.resume();
                            }
                            mUnityPlayer.windowFocusChanged(true);
                        }
                    });
                }
                catch (final Exception e)
                {
                    Log.e(TAG, "Unpack failed", e);
                    runOnUiThread(new Runnable()
                    {
                        @Override
                        public void run()
                        {
                            status.setTextColor(Color.parseColor("#FF6B6B"));
                            status.setText("Failed to extract game data (check free storage >= 800 MB):\n" + e.getMessage());
                        }
                    });
                }
            }
        }, "TftfUnpack").start();
    }

    private void unpackPayload(final ProgressBar bar, final TextView status) throws Exception
    {
        File base = getExternalFilesDir(null);
        if (base == null) throw new IllegalStateException("External files directory unavailable");
        if (!base.exists() && !base.mkdirs()) throw new IllegalStateException("Cannot create " + base);

        String apkPath = getApplicationInfo().sourceDir;
        long totalBytes = 0L;
        List<ZipEntry> entries = new ArrayList<>();

        try (ZipFile zip = new ZipFile(apkPath))
        {
            Enumeration<? extends ZipEntry> en = zip.entries();
            while (en.hasMoreElements())
            {
                ZipEntry e = en.nextElement();
                String name = e.getName();
                if (e.isDirectory() || !name.startsWith(PAYLOAD_PREFIX)) continue;
                String rel = name.substring(PAYLOAD_PREFIX.length());
                if ("tftf/ready.txt".equals(rel)) continue; // written last atomically
                entries.add(e);
                long sz = e.getSize();
                if (sz > 0) totalBytes += sz;
            }

            if (entries.isEmpty())
            {
                throw new IllegalStateException("No embedded payload found in APK");
            }

            final long finalTotal = Math.max(totalBytes, 1L);
            long copied = 0L;
            long lastUiUpdate = 0L;
            byte[] buf = new byte[1024 * 1024];

            for (ZipEntry e : entries)
            {
                String rel = e.getName().substring(PAYLOAD_PREFIX.length());
                File outFile = new File(base, rel);
                File parent = outFile.getParentFile();
                if (parent != null && !parent.exists()) parent.mkdirs();

                try (InputStream in = zip.getInputStream(e);
                     FileOutputStream out = new FileOutputStream(outFile))
                {
                    int n;
                    while ((n = in.read(buf)) > 0)
                    {
                        out.write(buf, 0, n);
                        copied += n;
                        long now = System.currentTimeMillis();
                        if (now - lastUiUpdate >= 120)
                        {
                            lastUiUpdate = now;
                            final long c = copied;
                            final int permille = (int) Math.min(1000L, (c * 1000L) / finalTotal);
                            runOnUiThread(new Runnable()
                            {
                                @Override
                                public void run()
                                {
                                    bar.setProgress(permille);
                                    int pct = permille / 10;
                                    long mbDone = c / (1024L * 1024L);
                                    long mbTotal = finalTotal / (1024L * 1024L);
                                    status.setText("Extracting game assets... " + pct + "% (" + mbDone + " / " + mbTotal + " MB)");
                                }
                            });
                        }
                    }
                }
            }
        }

        File ready = new File(base, "tftf/ready.txt");
        File readyParent = ready.getParentFile();
        if (readyParent != null && !readyParent.exists()) readyParent.mkdirs();
        try (FileOutputStream out = new FileOutputStream(ready))
        {
            out.write(EXPECTED_READY.getBytes(StandardCharsets.UTF_8));
        }
        File rev = new File(base, "tftf/standalone_rev.txt");
        try (FileOutputStream out = new FileOutputStream(rev))
        {
            out.write(EXPECTED_REV.getBytes(StandardCharsets.UTF_8));
        }

        runOnUiThread(new Runnable()
        {
            @Override
            public void run()
            {
                bar.setProgress(1000);
                status.setText("Starting game...");
            }
        });
        Log.i(TAG, "Embedded payload extracted successfully (" + (totalBytes / (1024L * 1024L)) + " MB)");
    }

    private void applyPreferredRefreshRate()
    {
        if (Build.VERSION.SDK_INT < 23) return;
        try
        {
            Display display = getWindowManager().getDefaultDisplay();
            if (display == null) return;
            Display.Mode current = display.getMode();
            Display.Mode[] modes = display.getSupportedModes();
            if (current == null || modes == null) return;
            Display.Mode best = current;
            for (Display.Mode m : modes)
            {
                if (m.getPhysicalWidth() != current.getPhysicalWidth()
                        || m.getPhysicalHeight() != current.getPhysicalHeight())
                    continue;
                float hz = m.getRefreshRate();
                if (hz <= 120.5f && hz > best.getRefreshRate())
                {
                    best = m;
                }
            }
            if (best.getRefreshRate() > 120.5f)
            {
                // If current mode is >120Hz (e.g. 144Hz), prefer 120Hz if available, else 60Hz
                for (Display.Mode m : modes)
                {
                    if (m.getPhysicalWidth() != current.getPhysicalWidth()
                            || m.getPhysicalHeight() != current.getPhysicalHeight())
                        continue;
                    float hz = m.getRefreshRate();
                    if (hz <= 120.5f && (best.getRefreshRate() > 120.5f || hz > best.getRefreshRate()))
                    {
                        best = m;
                    }
                }
            }
            WindowManager.LayoutParams lp = getWindow().getAttributes();
            lp.preferredDisplayModeId = best.getModeId();
            getWindow().setAttributes(lp);
            Log.i(TAG, "Selected display refresh rate: " + best.getRefreshRate() + " Hz (modeId=" + best.getModeId() + ")");
        }
        catch (Exception e)
        {
            Log.w(TAG, "Failed to set preferred refresh rate", e);
        }
    }

    @Override protected void onCreate(Bundle savedInstanceState)
    {
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        super.onCreate(savedInstanceState);
        applyPreferredRefreshRate();

        if (!isDataReady())
        {
            mUnpacking = true;
            showUnpackUiAndStart();
            return;
        }
        startUnity();
    }

    @Override public void onUnityPlayerUnloaded() {
        moveTaskToBack(true);
    }

    @Override public void onUnityPlayerQuitted() {
    }

    @Override protected void onNewIntent(Intent intent)
    {
        setIntent(intent);
        if (mUnityPlayer != null) mUnityPlayer.newIntent(intent);
    }

    @Override protected void onDestroy ()
    {
        if (mUnityPlayer != null) mUnityPlayer.destroy();
        super.onDestroy();
    }

    @Override protected void onStop()
    {
        super.onStop();
        if (mUnityPlayer == null || !MultiWindowSupport.getAllowResizableWindow(this))
            return;
        mUnityPlayer.pause();
    }

    @Override protected void onStart()
    {
        super.onStart();
        if (mUnityPlayer == null || !MultiWindowSupport.getAllowResizableWindow(this))
            return;
        mUnityPlayer.resume();
    }

    @Override protected void onPause()
    {
        super.onPause();
        if (mUnityPlayer == null || MultiWindowSupport.getAllowResizableWindow(this))
            return;
        mUnityPlayer.pause();
    }

    @Override protected void onResume()
    {
        super.onResume();
        if (mUnityPlayer == null || MultiWindowSupport.getAllowResizableWindow(this))
            return;
        mUnityPlayer.resume();
    }

    @Override public void onLowMemory()
    {
        super.onLowMemory();
        if (mUnityPlayer != null) mUnityPlayer.lowMemory();
    }

    @Override public void onTrimMemory(int level)
    {
        super.onTrimMemory(level);
        if (mUnityPlayer != null && level == TRIM_MEMORY_RUNNING_CRITICAL)
        {
            mUnityPlayer.lowMemory();
        }
    }

    @Override public void onConfigurationChanged(Configuration newConfig)
    {
        super.onConfigurationChanged(newConfig);
        if (mUnityPlayer != null) mUnityPlayer.configurationChanged(newConfig);
    }

    @Override public void onWindowFocusChanged(boolean hasFocus)
    {
        super.onWindowFocusChanged(hasFocus);
        if (mUnityPlayer != null) mUnityPlayer.windowFocusChanged(hasFocus);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event)
    {
        if (mUnityPlayer != null && event.getAction() == KeyEvent.ACTION_MULTIPLE)
            return mUnityPlayer.injectEvent(event);
        return super.dispatchKeyEvent(event);
    }

    @Override public boolean onKeyUp(int keyCode, KeyEvent event)     { return mUnityPlayer != null ? mUnityPlayer.injectEvent(event) : super.onKeyUp(keyCode, event); }
    @Override public boolean onKeyDown(int keyCode, KeyEvent event)   { return mUnityPlayer != null ? mUnityPlayer.injectEvent(event) : super.onKeyDown(keyCode, event); }
    @Override public boolean onTouchEvent(MotionEvent event)          { return mUnityPlayer != null ? mUnityPlayer.injectEvent(event) : super.onTouchEvent(event); }
    public boolean onGenericMotionEvent(MotionEvent event)            { return mUnityPlayer != null ? mUnityPlayer.injectEvent(event) : super.onGenericMotionEvent(event); }
}
