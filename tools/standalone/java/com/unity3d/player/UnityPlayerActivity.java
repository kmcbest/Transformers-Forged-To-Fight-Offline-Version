package com.unity3d.player;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.Display;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Enumeration;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

public class UnityPlayerActivity extends Activity implements IUnityPlayerLifecycleEvents
{
    private static final String TAG = "TFTF_STANDALONE";
    private static final String PAYLOAD_PREFIX = "assets/tftf_payload/";
    private static final String EXPECTED_READY = "9";
    private static final String EXPECTED_REV = "920shaders-v21-balance-class-rating";
    private static final String EXPECTED_SERVER_REV = "v21-balance-class-rating";
    private static final String EXPECTED_WAD = "asset_cache/odr/EAC011835656A43F907C26C42789C06A0C8B7EB8.wad";

    protected UnityPlayer mUnityPlayer; // don't change the name of this variable; referenced from native code
    private boolean mUnpacking = false;
    private boolean mUnityStarted = false;
    private final Handler mUiHandler = new Handler(Looper.getMainLooper());
    private Runnable mCountdownTask = null;
    private int mCountdownSec = 5;
    private boolean mCountdownActive = true;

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
        if (mUnityStarted) return;
        mUnityStarted = true;
        cancelCountdown();
        syncServerRev();
        String cmdLine = updateUnityCommandLineArguments(getIntent().getStringExtra("unity"));
        getIntent().putExtra("unity", cmdLine);

        mUnityPlayer = new UnityPlayer(this, this);
        setContentView(mUnityPlayer);
        mUnityPlayer.requestFocus();
    }

    private void cancelCountdown()
    {
        mCountdownActive = false;
        if (mCountdownTask != null)
        {
            mUiHandler.removeCallbacks(mCountdownTask);
            mCountdownTask = null;
        }
    }

    private File getProfilesRoot()
    {
        File base = getExternalFilesDir(null);
        File root = new File(base, "tftf/profiles");
        if (!root.exists()) root.mkdirs();
        File museum = new File(root, "museum");
        if (!museum.exists()) museum.mkdirs();
        File progMain = new File(root, "prog_main");
        if (!progMain.exists())
        {
            progMain.mkdirs();
            writeTextFile(new File(progMain, "slot_name.txt"), "主号");
        }
        return root;
    }

    private static String readTextFile(File f)
    {
        if (f == null || !f.exists()) return "";
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new FileReader(f)))
        {
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
        }
        catch (Exception ignored) {}
        return sb.toString().trim();
    }

    private static void writeTextFile(File f, String content)
    {
        try
        {
            File p = f.getParentFile();
            if (p != null && !p.exists()) p.mkdirs();
            try (FileOutputStream out = new FileOutputStream(f))
            {
                out.write((content == null ? "" : content).getBytes(StandardCharsets.UTF_8));
            }
        }
        catch (Exception ignored) {}
    }

    private static void deleteRecursive(File f)
    {
        if (f == null || !f.exists()) return;
        if (f.isDirectory())
        {
            File[] children = f.listFiles();
            if (children != null)
            {
                for (File c : children) deleteRecursive(c);
            }
        }
        f.delete();
    }

    private String[] loadActiveProfile()
    {
        // Returns [profile_id, edition, display_name]; first-launch default is museum.
        File active = new File(getProfilesRoot(), "active_profile.json");
        if (active.exists())
        {
            try
            {
                JSONObject obj = new JSONObject(readTextFile(active));
                String pid = obj.optString("profile_id", "museum");
                String ed = obj.optString("edition", "museum");
                String dn = obj.optString("display_name", "museum".equals(ed) ? "纪念版 · 赛博博物馆" : pid);
                if (!pid.isEmpty()) return new String[] { pid, ed, dn };
            }
            catch (Exception ignored) {}
        }
        return new String[] { "museum", "museum", "纪念版 · 赛博博物馆" };
    }

    private void saveActiveProfile(String profileId, String edition, String displayName)
    {
        try
        {
            File root = getProfilesRoot();
            File slotDir = new File(root, profileId);
            if (!slotDir.exists()) slotDir.mkdirs();
            JSONObject obj = new JSONObject();
            obj.put("profile_id", profileId);
            obj.put("edition", edition);
            obj.put("display_name", displayName);
            obj.put("auto_launch", false);
            writeTextFile(new File(root, "active_profile.json"), obj.toString(2));
        }
        catch (Exception e)
        {
            Log.w(TAG, "Failed to save active_profile.json", e);
        }
    }

    private List<File> listProgressionSlots()
    {
        File root = getProfilesRoot();
        File[] all = root.listFiles();
        List<File> res = new ArrayList<>();
        if (all == null) return res;
        Arrays.sort(all, new Comparator<File>()
        {
            @Override public int compare(File a, File b) { return a.getName().compareToIgnoreCase(b.getName()); }
        });
        for (File d : all)
        {
            if (d.isDirectory() && "prog_main".equals(d.getName())) res.add(d);
        }
        for (File d : all)
        {
            if (d.isDirectory() && d.getName().startsWith("prog_") && !"prog_main".equals(d.getName())) res.add(d);
        }
        return res;
    }

    private void launchSelected(String profileId, String edition, String displayName, boolean resumeAfterStart)
    {
        saveActiveProfile(profileId, edition, displayName);
        startUnity();
        if (resumeAfterStart && mUnityPlayer != null)
        {
            mUnityPlayer.resume();
            mUnityPlayer.windowFocusChanged(true);
        }
    }

    private void showProfileSelectorAndStart(final boolean resumeAfterStart)
    {
        cancelCountdown();
        final float d = getResources().getDisplayMetrics().density;
        final String[] last = loadActiveProfile();
        final String lastId = last[0];
        final String lastEd = last[1];
        final String lastName = last[2];

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.parseColor("#0B0E14"));

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        int pad = (int) (20 * d);
        root.setPadding(pad, pad, pad, pad);
        scroll.addView(root);

        TextView title = new TextView(this);
        title.setText("TRANSFORMERS: FORGED TO FIGHT");
        title.setTextColor(Color.WHITE);
        title.setTextSize(20f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        root.addView(title);

        final TextView countdownView = new TextView(this);
        final String defaultLabel = "museum".equals(lastEd) ? "纪念版 · 赛博博物馆" : ("成长版 · 打怪升级PVP - " + lastName);
        countdownView.setText("5 秒后自动进入上次选项：【" + defaultLabel + "】");
        countdownView.setTextColor(Color.parseColor("#5EC8FF"));
        countdownView.setTextSize(14f);
        countdownView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams cdLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        cdLp.topMargin = (int) (8 * d);
        root.addView(countdownView, cdLp);

        Button pauseBtn = new Button(this);
        pauseBtn.setText("暂停倒计时");
        pauseBtn.setTextColor(Color.WHITE);
        pauseBtn.setBackgroundColor(Color.parseColor("#2A3342"));
        LinearLayout.LayoutParams pauseLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        pauseLp.topMargin = (int) (6 * d);
        pauseBtn.setOnClickListener(new View.OnClickListener()
        {
            @Override public void onClick(View v)
            {
                cancelCountdown();
                countdownView.setText("倒计时已暂停，请选择版本或小号：");
            }
        });
        root.addView(pauseBtn, pauseLp);

        // Edition A: Museum
        Button museumBtn = new Button(this);
        museumBtn.setText("纪念版 · 赛博博物馆\n（全人物满配 · 纯离线 · 实验田）");
        museumBtn.setTextColor(Color.WHITE);
        museumBtn.setTextSize(16f);
        museumBtn.setTypeface(Typeface.DEFAULT_BOLD);
        museumBtn.setBackgroundColor(Color.parseColor("#2268B5"));
        LinearLayout.LayoutParams mLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        mLp.topMargin = (int) (14 * d);
        museumBtn.setOnClickListener(new View.OnClickListener()
        {
            @Override public void onClick(View v)
            {
                launchSelected("museum", "museum", "纪念版 · 赛博博物馆", resumeAfterStart);
            }
        });
        root.addView(museumBtn, mLp);

        // Edition B header + New Slot
        LinearLayout progHeader = new LinearLayout(this);
        progHeader.setOrientation(LinearLayout.HORIZONTAL);
        progHeader.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams phLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        phLp.topMargin = (int) (16 * d);
        root.addView(progHeader, phLp);

        TextView progTitle = new TextView(this);
        progTitle.setText("成长版 · 打怪升级PVP");
        progTitle.setTextColor(Color.parseColor("#E8EEF7"));
        progTitle.setTextSize(16f);
        progTitle.setTypeface(Typeface.DEFAULT_BOLD);
        LinearLayout.LayoutParams ptLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        progHeader.addView(progTitle, ptLp);

        Button addBtn = new Button(this);
        addBtn.setText("+ 新建小号");
        addBtn.setTextColor(Color.WHITE);
        addBtn.setBackgroundColor(Color.parseColor("#2E3A4D"));
        addBtn.setOnClickListener(new View.OnClickListener()
        {
            @Override public void onClick(View v)
            {
                cancelCountdown();
                File rootDir = getProfilesRoot();
                for (int i = 1; i <= 99; i++)
                {
                    String id = String.format("prog_alt_%02d", i);
                    File dir = new File(rootDir, id);
                    if (!dir.exists())
                    {
                        dir.mkdirs();
                        writeTextFile(new File(dir, "slot_name.txt"), "小号 " + i);
                        break;
                    }
                }
                showProfileSelectorAndStart(resumeAfterStart);
            }
        });
        progHeader.addView(addBtn);

        // Progression slot rows
        for (final File slotDir : listProgressionSlots())
        {
            final String slotId = slotDir.getName();
            String savedName = readTextFile(new File(slotDir, "slot_name.txt"));
            final String slotName = savedName.isEmpty() ? ("prog_main".equals(slotId) ? "主号" : slotId) : savedName;

            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            rowLp.topMargin = (int) (8 * d);
            root.addView(row, rowLp);

            Button enterBtn = new Button(this);
            String mark = ("progression".equals(lastEd) && slotId.equals(lastId)) ? " [上次]" : "";
            enterBtn.setText("进入 · " + slotName + " (" + slotId + ")" + mark);
            enterBtn.setTextColor(Color.WHITE);
            enterBtn.setBackgroundColor(Color.parseColor("#248554"));
            enterBtn.setOnClickListener(new View.OnClickListener()
            {
                @Override public void onClick(View v)
                {
                    launchSelected(slotId, "progression", slotName, resumeAfterStart);
                }
            });
            row.addView(enterBtn, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

            Button renameBtn = new Button(this);
            renameBtn.setText("改名");
            renameBtn.setTextColor(Color.WHITE);
            renameBtn.setBackgroundColor(Color.parseColor("#2E3A4D"));
            renameBtn.setOnClickListener(new View.OnClickListener()
            {
                @Override public void onClick(View v)
                {
                    cancelCountdown();
                    final EditText input = new EditText(UnityPlayerActivity.this);
                    input.setText(slotName);
                    new AlertDialog.Builder(UnityPlayerActivity.this)
                            .setTitle("重命名小号")
                            .setView(input)
                            .setPositiveButton("确定", new DialogInterface.OnClickListener()
                            {
                                @Override public void onClick(DialogInterface dialog, int which)
                                {
                                    String nn = input.getText().toString().trim();
                                    if (!nn.isEmpty()) writeTextFile(new File(slotDir, "slot_name.txt"), nn);
                                    showProfileSelectorAndStart(resumeAfterStart);
                                }
                            })
                            .setNegativeButton("取消", null)
                            .show();
                }
            });
            row.addView(renameBtn);

            if (!"prog_main".equals(slotId))
            {
                Button delBtn = new Button(this);
                delBtn.setText("删档");
                delBtn.setTextColor(Color.WHITE);
                delBtn.setBackgroundColor(Color.parseColor("#9E2B2B"));
                delBtn.setOnClickListener(new View.OnClickListener()
                {
                    @Override public void onClick(View v)
                    {
                        cancelCountdown();
                        new AlertDialog.Builder(UnityPlayerActivity.this)
                                .setTitle("确认删除小号？")
                                .setMessage("将永久删除小号「" + slotName + "」(" + slotId + ") 的全部存档，不可恢复。")
                                .setPositiveButton("确认删档", new DialogInterface.OnClickListener()
                                {
                                    @Override public void onClick(DialogInterface dialog, int which)
                                    {
                                        deleteRecursive(slotDir);
                                        showProfileSelectorAndStart(resumeAfterStart);
                                    }
                                })
                                .setNegativeButton("取消", null)
                                .show();
                    }
                });
                row.addView(delBtn);
            }
        }

        setContentView(scroll);

        mCountdownSec = 5;
        mCountdownActive = true;
        mCountdownTask = new Runnable()
        {
            @Override public void run()
            {
                if (!mCountdownActive || isFinishing() || mUnityStarted) return;
                mCountdownSec--;
                if (mCountdownSec <= 0)
                {
                    launchSelected(lastId, lastEd, lastName, resumeAfterStart);
                }
                else
                {
                    countdownView.setText(mCountdownSec + " 秒后自动进入上次选项：【" + defaultLabel + "】");
                    mUiHandler.postDelayed(this, 1000L);
                }
            }
        };
        mUiHandler.postDelayed(mCountdownTask, 1000L);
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
                            showProfileSelectorAndStart(true);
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
        showProfileSelectorAndStart(true);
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
