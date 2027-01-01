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

import com.kabam.bigrobot.launcher.CyberLauncherView;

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
    private static final String EXPECTED_REV = "920shaders-v56-blitzwing-sunstreaker-fix";
    private static final String EXPECTED_WAD = "asset_cache/odr/EAC011835656A43F907C26C42789C06A0C8B7EB8.wad";

    protected UnityPlayer mUnityPlayer; // don't change the name of this variable; referenced from native code
    private CyberLauncherView mLauncherView = null;
    private boolean mUnpacking = false;
    private boolean mUnityStarted = false;
    private final Handler mUiHandler = new Handler(Looper.getMainLooper());
    private Runnable mCountdownTask = null;
    private int mCountdownSec = 5;
    private boolean mCountdownActive = true;

    private void applyFullscreenNotchFix()
    {
        try
        {
            Window w = getWindow();
            if (w == null) return;
            w.addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
            if (Build.VERSION.SDK_INT >= 28)
            {
                WindowManager.LayoutParams lp = w.getAttributes();
                lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
                w.setAttributes(lp);
            }
            View decor = w.getDecorView();
            if (decor != null)
            {
                decor.setBackgroundColor(0xFF050A12);
                decor.setSystemUiVisibility(
                        View.SYSTEM_UI_FLAG_FULLSCREEN
                                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
            }
        }
        catch (Throwable ignored) {}
    }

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
        String apkStamp = "unknown";
        try
        {
            android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            apkStamp = pi.versionCode + "_" + pi.lastUpdateTime;
        }
        catch (Exception ignored) {}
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
        if (!apkStamp.equals(current))
        {
            File extracted = new File(base, "tftf/Server/.extracted");
            if (extracted.exists())
            {
                boolean deleted = extracted.delete();
                Log.i(TAG, "APK updated (" + current + " -> " + apkStamp + "), deleted .extracted=" + deleted);
            }
            // Force Unity to re-extract global-metadata.dat from the updated APK even if buildGUID didn't change
            File il2cppVer = new File(base, "il2cpp/unity.ver");
            if (il2cppVer.exists())
            {
                boolean deletedVer = il2cppVer.delete();
                Log.i(TAG, "APK updated, deleted il2cpp/unity.ver=" + deletedVer);
            }
            File il2cppMeta = new File(base, "il2cpp/Metadata/global-metadata.dat");
            if (il2cppMeta.exists())
            {
                boolean deletedMeta = il2cppMeta.delete();
                Log.i(TAG, "APK updated, deleted il2cpp/Metadata/global-metadata.dat=" + deletedMeta);
            }
            refreshUiAtlasesFromApk(base);
            File parent = revFile.getParentFile();
            if (parent != null && !parent.exists()) parent.mkdirs();
            try (FileOutputStream out = new FileOutputStream(revFile))
            {
                out.write(apkStamp.getBytes(StandardCharsets.UTF_8));
            }
            catch (Exception ignored) {}
        }
    }

    private void refreshUiAtlasesFromApk(File base)
    {
        String atlasPrefix = PAYLOAD_PREFIX + "tftf/base/assets/ui/bundles/uitextures/fte/atlases/";
        String fightLandingPrefix = PAYLOAD_PREFIX + "odr/fightlanding/";
        String redeemersPrefix = PAYLOAD_PREFIX + "odr/redeemers/";
        String sharedAnimEntry = PAYLOAD_PREFIX + "tftf/museum_overlay/character_anim_procedural.assetbundle";
        String sharedMovesEntry = PAYLOAD_PREFIX + "tftf/museum_overlay/moves.assetbundle";
        String resourcesBundleEntry = PAYLOAD_PREFIX + "tftf/resources.bundle";
        try (ZipFile zip = new ZipFile(getApplicationInfo().sourceDir))
        {
            Enumeration<? extends ZipEntry> entries = zip.entries();
            byte[] buf = new byte[65536];
            int count = 0;
            while (entries.hasMoreElements())
            {
                ZipEntry e = entries.nextElement();
                String name = e.getName();
                if (e.isDirectory()) continue;
                boolean isAtlas = name.startsWith(atlasPrefix) && name.endsWith(".png");
                boolean isPoster = name.startsWith(fightLandingPrefix) && (name.endsWith(".jpg") || name.endsWith(".png"));
                boolean isRedeemer = name.startsWith(redeemersPrefix) && name.endsWith(".png");
                boolean isSharedAnim = name.equals(sharedAnimEntry) || name.equals(sharedMovesEntry) || name.equals(resourcesBundleEntry);
                if (!isAtlas && !isPoster && !isRedeemer && !isSharedAnim) continue;
                String rel = name.substring(PAYLOAD_PREFIX.length());
                File outFile = new File(base, rel);
                File p = outFile.getParentFile();
                if (p != null && !p.exists()) p.mkdirs();
                try (InputStream in = zip.getInputStream(e);
                     FileOutputStream out = new FileOutputStream(outFile))
                {
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                }
                count++;
            }
            Log.i(TAG, "Refreshed " + count + " UI atlases/posters/redeemers from APK");
        }
        catch (Exception ex)
        {
            Log.w(TAG, "refreshUiAtlasesFromApk failed: " + ex);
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
            if (d.isDirectory() && d.getName().startsWith("prog_") && !"prog_main".equals(d.getName()))
            {
                if (new File(d, "hidden.txt").exists()) continue;
                res.add(d);
            }
        }
        return res;
    }

    private void launchSelected(String profileId, String edition, String displayName, boolean resumeAfterStart)
    {
        if (mLauncherView != null)
        {
            mLauncherView.destroy();
            mLauncherView = null;
        }
        saveActiveProfile(profileId, edition, displayName);
        startUnity();
        if (resumeAfterStart && mUnityPlayer != null)
        {
            mUnityPlayer.resume();
            mUnityPlayer.windowFocusChanged(true);
        }
    }

    private File getLauncherSettingsFile()
    {
        File base = getExternalFilesDir(null);
        return base == null ? null : new File(base, "tftf/launcher_settings.json");
    }

    private void showProfileSelectorAndStart(final boolean resumeAfterStart)
    {
        cancelCountdown();
        if (mLauncherView != null)
        {
            mLauncherView.destroy();
            mLauncherView = null;
        }
        final String[] last = loadActiveProfile();
        final String lastId = last[0];
        final String lastEd = last[1];

        final List<File> slots = listProgressionSlots();
        final File mainSlotDir = slots.isEmpty() ? new File(getProfilesRoot(), "prog_main") : slots.get(0);
        String initProgId = (!"museum".equals(lastEd) && lastId != null && lastId.startsWith("prog_")) ? lastId : mainSlotDir.getName();
        File initProgDir = new File(getProfilesRoot(), initProgId);
        if (!initProgDir.exists()) initProgDir.mkdirs();
        String savedSlotName = readTextFile(new File(initProgDir, "slot_name.txt"));
        if (savedSlotName.isEmpty()) savedSlotName = "prog_main".equals(initProgId) ? "主号" : initProgId;
        final String[] curProgId = new String[] { initProgId };
        final String[] curProgName = new String[] { savedSlotName };

        File cfgFile = getLauncherSettingsFile();
        String savedJson = (cfgFile != null && cfgFile.exists()) ? readTextFile(cfgFile) : null;

        mLauncherView = new CyberLauncherView(this, savedJson, new CyberLauncherView.LauncherCallback()
        {
            @Override
            public void onLaunchMuseum(String configJson)
            {
                File f = getLauncherSettingsFile();
                if (f != null && configJson != null) writeTextFile(f, configJson);
                launchSelected("museum", "museum", "纪念版 · 赛博博物馆", resumeAfterStart);
            }

            @Override
            public void onLaunchProgression(String profileId, String profileName, String configJson)
            {
                File f = getLauncherSettingsFile();
                if (f != null && configJson != null) writeTextFile(f, configJson);
                String pid = (profileId != null && profileId.startsWith("prog_")) ? profileId : curProgId[0];
                launchSelected(pid, "progression", curProgName[0], resumeAfterStart);
            }

            @Override
            public void onCountdownStateChanged(boolean isPaused, int remainingSeconds)
            {
            }

            @Override
            public void onCreateAltAccount(String newAccountName)
            {
                File rootDir = getProfilesRoot();
                if (rootDir == null) return;
                for (int i = 1; i <= 99; i++)
                {
                    String id = String.format("prog_alt_%02d", i);
                    File f = new File(rootDir, id);
                    if (!f.exists())
                    {
                        f.mkdirs();
                        String nm = (newAccountName != null && !newAccountName.trim().isEmpty())
                                ? newAccountName.trim() : ("小号 " + i);
                        writeTextFile(new File(f, "slot_name.txt"), nm);
                        curProgId[0] = id;
                        curProgName[0] = nm;
                        saveActiveProfile(id, "progression", nm);
                        if (mLauncherView != null)
                        {
                            mLauncherView.setAutoLaunchTarget(false, id, "当前: " + nm + " (" + id + ")");
                            List<File> curSlots = listProgressionSlots();
                            String[] ids = new String[curSlots.size()];
                            String[] labels = new String[curSlots.size()];
                            for (int s = 0; s < curSlots.size(); s++)
                            {
                                File sd = curSlots.get(s);
                                String sid = sd.getName();
                                String sn = readTextFile(new File(sd, "slot_name.txt"));
                                ids[s] = sid;
                                labels[s] = sn.isEmpty() ? ("prog_main".equals(sid) ? "主号" : sid) : sn;
                            }
                            mLauncherView.setAvailableProfiles(ids, labels);
                        }
                        break;
                    }
                }
            }

            @Override
            public void onRenameAccount(String profileId, String newAccountName)
            {
                if (newAccountName == null || newAccountName.trim().isEmpty()) return;
                String nm = newAccountName.trim();
                String pid = curProgId[0];
                File slotDir = new File(getProfilesRoot(), pid);
                if (!slotDir.exists()) slotDir.mkdirs();
                writeTextFile(new File(slotDir, "slot_name.txt"), nm);
                curProgName[0] = nm;
                if (mLauncherView != null)
                {
                    mLauncherView.setAutoLaunchTarget("museum".equals(lastEd), pid, "当前: " + nm + " (" + pid + ")");
                    List<File> curSlots = listProgressionSlots();
                    String[] ids = new String[curSlots.size()];
                    String[] labels = new String[curSlots.size()];
                    for (int s = 0; s < curSlots.size(); s++)
                    {
                        File sd = curSlots.get(s);
                        String sid = sd.getName();
                        String sn = readTextFile(new File(sd, "slot_name.txt"));
                        ids[s] = sid;
                        labels[s] = sn.isEmpty() ? ("prog_main".equals(sid) ? "主号" : sid) : sn;
                    }
                    mLauncherView.setAvailableProfiles(ids, labels);
                }
            }

            @Override
            public void onSwitchAccount(String profileId)
            {
                if (profileId == null || !profileId.startsWith("prog_")) return;
                File slotDir = new File(getProfilesRoot(), profileId);
                if (!slotDir.exists()) return;
                String sn = readTextFile(new File(slotDir, "slot_name.txt"));
                if (sn.isEmpty()) sn = "prog_main".equals(profileId) ? "主号" : profileId;
                curProgId[0] = profileId;
                curProgName[0] = sn;
                saveActiveProfile(profileId, "progression", sn);
                if (mLauncherView != null)
                {
                    mLauncherView.setAutoLaunchTarget(false, profileId, "当前: " + sn + " (" + profileId + ")");
                }
            }

            @Override
            public void onHideAltAccount(String profileId)
            {
                if (profileId == null || !profileId.startsWith("prog_") || "prog_main".equals(profileId)) return;
                File root = getProfilesRoot();
                File slotDir = new File(root, profileId);
                if (!slotDir.exists()) return;
                // Soft-delete: keep all save files intact; delete hidden.txt to restore.
                writeTextFile(new File(slotDir, "hidden.txt"), "hidden_at=" + System.currentTimeMillis() + "\n");
                if (profileId.equals(curProgId[0]))
                {
                    File mainDir = new File(root, "prog_main");
                    String mainName = readTextFile(new File(mainDir, "slot_name.txt"));
                    if (mainName.isEmpty()) mainName = "主号";
                    curProgId[0] = "prog_main";
                    curProgName[0] = mainName;
                    saveActiveProfile("prog_main", "progression", mainName);
                    if (mLauncherView != null)
                    {
                        mLauncherView.setAutoLaunchTarget(false, "prog_main", "当前: " + mainName + " (prog_main)");
                    }
                }
                if (mLauncherView != null)
                {
                    List<File> curSlots = listProgressionSlots();
                    String[] ids = new String[curSlots.size()];
                    String[] labels = new String[curSlots.size()];
                    for (int s = 0; s < curSlots.size(); s++)
                    {
                        File sd = curSlots.get(s);
                        String sid = sd.getName();
                        String sn = readTextFile(new File(sd, "slot_name.txt"));
                        ids[s] = sid;
                        labels[s] = sn.isEmpty() ? ("prog_main".equals(sid) ? "主号" : sid) : sn;
                    }
                    mLauncherView.setAvailableProfiles(ids, labels);
                }
            }

            @Override
            public void onCommanderNameChanged(String newCommanderName)
            {
            }

            @Override
            public String onCleanOldLogs()
            {
                File base = getExternalFilesDir(null);
                if (base == null) return "未找到日志目录";
                int count = 0;
                long bytes = 0L;
                for (String rel : new String[] { "tftf/server.log", "tftf/player.log", "tftf/player.prev.log" })
                {
                    File lf = new File(base, rel);
                    if (lf.exists())
                    {
                        bytes += lf.length();
                        if (lf.delete()) count++;
                    }
                }
                return "已清理 " + count + " 个日志文件 (" + (bytes / 1024L) + " KB)";
            }

            @Override
            public void onConfigSaved(String configJson)
            {
                File f = getLauncherSettingsFile();
                if (f != null && configJson != null) writeTextFile(f, configJson);
            }
        });

        String badge = "当前: " + curProgName[0] + " (" + curProgId[0] + ")";
        mLauncherView.setAutoLaunchTarget("museum".equals(lastEd), curProgId[0], badge);
        List<File> initSlots = listProgressionSlots();
        String[] initIds = new String[initSlots.size()];
        String[] initLabels = new String[initSlots.size()];
        for (int s = 0; s < initSlots.size(); s++)
        {
            File sd = initSlots.get(s);
            String sid = sd.getName();
            String sn = readTextFile(new File(sd, "slot_name.txt"));
            initIds[s] = sid;
            initLabels[s] = sn.isEmpty() ? ("prog_main".equals(sid) ? "主号" : sid) : sn;
        }
        mLauncherView.setAvailableProfiles(initIds, initLabels);
        setContentView(mLauncherView);
        mLauncherView.startAutoCountdown(5);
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
        applyFullscreenNotchFix();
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

    @Override public void onBackPressed()
    {
        if (mLauncherView != null && mLauncherView.handleBackPressed()) return;
        super.onBackPressed();
    }

    @Override protected void onDestroy ()
    {
        if (mLauncherView != null) { mLauncherView.destroy(); mLauncherView = null; }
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
