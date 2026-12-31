package com.kabam.bigrobot.launcher;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Bitmap;
import android.graphics.BlurMaskFilter;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.os.BatteryManager;
import android.os.Handler;
import android.os.Looper;
import android.text.InputFilter;
import android.text.Spanned;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 变形金刚：百炼为战 (同人重生版) 纯原生 Java 8 科幻 HUD 启动器视图
 * 零外部图片、零 XML、零第三方依赖，仅依赖 android.jar (minSdk 21+)
 */
public class CyberLauncherView extends FrameLayout {

    // ==================== 回调接口（对接 UnityPlayerActivity） ====================

    public interface LauncherCallback {
        /** 点击进入纪念版 · 赛博博物馆 */
        void onLaunchMuseum(String configJson);

        /** 点击进入成长版 · 打怪升级 PVP */
        void onLaunchProgression(String profileId, String profileName, String configJson);

        /** 倒计时暂停或恢复状态变更 */
        void onCountdownStateChanged(boolean isPaused, int remainingSeconds);

        /** 点击新建小号 */
        void onCreateAltAccount(String newAccountName);

        /** 修改成长版角色名 */
        void onRenameAccount(String profileId, String newAccountName);

        /** 切换成长版存档槽位 */
        void onSwitchAccount(String profileId);

        /** 软删除（隐藏）成长版小号，不删实际存档文件 */
        void onHideAltAccount(String profileId);

        /** 修改指挥官代号 */
        void onCommanderNameChanged(String newCommanderName);

        /** 点击清理历史日志，返回清理结果提示文本（如 "已清理 3 个文件 (1.2 MB)"） */
        String onCleanOldLogs();

        /** 配置保存或变更通知 */
        void onConfigSaved(String configJson);
    }

    // ==================== 配色常量 ====================

    private static final int COL_BG_TOP = 0xFF050A12;
    private static final int COL_BG_BOTTOM = 0xFF0B1526;

    private static final int COL_CYAN = 0xFF38BDF8;
    private static final int COL_CYAN_BRIGHT = 0xFF7DD3FC;
    private static final int COL_CYAN_DARK = 0xFF0B1D33;
    private static final int COL_CYAN_BTN_START = 0xFF0E3A5D;
    private static final int COL_CYAN_BTN_END = 0xFF155E75;

    private static final int COL_GREEN = 0xFF34D399;
    private static final int COL_GREEN_BRIGHT = 0xFF6EE7B7;
    private static final int COL_GREEN_DARK = 0xFF09221E;
    private static final int COL_GREEN_BTN_START = 0xFF0D4A38;
    private static final int COL_GREEN_BTN_END = 0xFF065F46;

    private static final int COL_AMBER = 0xFFFBBF24;
    private static final int COL_ROSE = 0xFFFB7185;
    private static final int COL_PURPLE = 0xFFA855F7;

    private static final int COL_TEXT_MAIN = 0xFFF1F5F9;
    private static final int COL_TEXT_SUB = 0xFF94A3B8;
    private static final int COL_TEXT_DIM = 0xFF64748B;
    private static final int COL_PANEL_DARK = 0xE60A1322;

    // ==================== 状态与配置数据 ====================

    private final LauncherCallback callback;
    private final LauncherConfig config = new LauncherConfig();
    private final Handler uiHandler = new Handler(Looper.getMainLooper());

    private boolean isZh = true;
    private boolean isCountdownPaused = true; // 默认与设计图一致显示暂停，可通过 startAutoCountdown(5) 开启
    private int countdownSeconds = 5;
    private boolean defaultLaunchMuseum = true;

    private String activeProfileId = "prog_main";
    private String activeProfileLabel = "主号: prog_main (上次登录)";

    // 需要动态刷新的 UI 控件引用
    private TextView tvCountdownMain;
    private TextView tvCountdownSub;
    private TextView tvCommanderTop;
    private TextView tvLangSwitch;
    private TextView tvClock;
    private TextView tvBattery;
    private TextView tvProgressionProfileBadge;
    private TextView tvNoticeBar;

    // 浮层容器（用于隐藏的调试菜单、改名弹窗、JSON 预览弹窗）
    private FrameLayout modalLayer;

    private final Runnable countdownTicker = new Runnable() {
        @Override
        public void run() {
            if (isCountdownPaused) {
                return;
            }
            if (countdownSeconds <= 0) {
                isCountdownPaused = true;
                updateCountdownText();
                if (callback != null) {
                    if (defaultLaunchMuseum) {
                        callback.onLaunchMuseum(config.toJsonString());
                    } else {
                        callback.onLaunchProgression(activeProfileId, activeProfileLabel, config.toJsonString());
                    }
                }
                return;
            }
            updateCountdownText();
            countdownSeconds--;
            uiHandler.postDelayed(this, 1000L);
        }
    };

    private final Runnable clockTicker = new Runnable() {
        @Override
        public void run() {
            updateSystemStatus();
            uiHandler.postDelayed(this, 15000L);
        }
    };

    // ==================== 构造方法 ====================

    public CyberLauncherView(Context context, LauncherCallback callback) {
        this(context, null, callback);
    }

    public CyberLauncherView(Context context, String initialJson, LauncherCallback callback) {
        super(context);
        this.callback = callback;
        if (!TextUtils.isEmpty(initialJson)) {
            config.loadFromJson(initialJson);
            isZh = !"en".equalsIgnoreCase(config.launcherLanguage);
        }
        initRootLayout(context);
        updateSystemStatus();
        uiHandler.postDelayed(clockTicker, 15000L);
    }

    // ==================== 对外控制 API ====================

    private String[] availableProfileIds = new String[0];
    private String[] availableProfileLabels = new String[0];

    /** 设置倒计时归零时的默认启动目标与当前成长版档案 */
    public void setAutoLaunchTarget(boolean museum, String profileId, String profileLabel) {
        this.defaultLaunchMuseum = museum;
        if (!TextUtils.isEmpty(profileId)) {
            this.activeProfileId = profileId;
        }
        if (!TextUtils.isEmpty(profileLabel)) {
            this.activeProfileLabel = profileLabel;
            if (tvProgressionProfileBadge != null) {
                tvProgressionProfileBadge.setText(profileLabel);
            }
        }
        updateCountdownText();
    }

    /** 设置可切换的成长版存档列表 */
    public void setAvailableProfiles(String[] ids, String[] labels) {
        this.availableProfileIds = ids != null ? ids : new String[0];
        this.availableProfileLabels = labels != null ? labels : new String[0];
    }

    /** 启动自动倒计时（例如传入 5 秒） */
    public void startAutoCountdown(int seconds) {
        uiHandler.removeCallbacks(countdownTicker);
        this.countdownSeconds = Math.max(1, seconds);
        this.isCountdownPaused = false;
        updateCountdownText();
        uiHandler.postDelayed(countdownTicker, 1000L);
        if (callback != null) {
            callback.onCountdownStateChanged(false, countdownSeconds);
        }
    }

    /** 暂停或恢复倒计时 */
    public void toggleCountdownPause() {
        uiHandler.removeCallbacks(countdownTicker);
        isCountdownPaused = !isCountdownPaused;
        if (!isCountdownPaused) {
            if (countdownSeconds <= 0) {
                countdownSeconds = 3;
            }
            uiHandler.postDelayed(countdownTicker, 1000L);
        }
        updateCountdownText();
        if (callback != null) {
            callback.onCountdownStateChanged(isCountdownPaused, countdownSeconds);
        }
    }

    /** 获取当前完整 JSON 配置字符串 */
    public String getConfigJson() {
        return config.toJsonString();
    }

    /** 处理返回键：若当前有弹窗打开则优先关闭弹窗，返回 true 表示已消费 */
    public boolean handleBackPressed() {
        if (modalLayer != null && modalLayer.getVisibility() == View.VISIBLE) {
            closeModal();
            return true;
        }
        return false;
    }

    /** 在 Activity.onDestroy() 中调用，清理定时器防止内存泄漏 */
    public void destroy() {
        uiHandler.removeCallbacksAndMessages(null);
    }

    // ==================== 主界面构建 ====================

    private void initRootLayout(Context ctx) {
        setBackground(new CyberBackgroundDrawable());

        LinearLayout mainColumn = new LinearLayout(ctx);
        mainColumn.setOrientation(LinearLayout.VERTICAL);
        mainColumn.setPadding(dp(18), dp(6), dp(18), dp(5));
        addView(mainColumn, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));

        // 1. 顶部栏
        mainColumn.addView(buildTopHeader(ctx), new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT));

        // 2. 中部左右双栏：左侧纪念版 + 右侧成长版（适配 16:9 与 20:9/21:9 超宽屏）
        LinearLayout dualRow = new LinearLayout(ctx);
        dualRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams dualLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, 0, 1.0f);
        dualLp.topMargin = dp(8);

        dualRow.addView(buildMuseumCard(ctx), new LinearLayout.LayoutParams(
                0, LayoutParams.MATCH_PARENT, 1.0f));

        LinearLayout.LayoutParams rightCardLp = new LinearLayout.LayoutParams(
                0, LayoutParams.MATCH_PARENT, 1.0f);
        rightCardLp.leftMargin = dp(12);
        dualRow.addView(buildProgressionCard(ctx), rightCardLp);

        mainColumn.addView(dualRow, dualLp);

        // 3. 底部声明与工具栏
        LinearLayout.LayoutParams footerLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        footerLp.topMargin = dp(6);
        mainColumn.addView(buildBottomFooter(ctx), footerLp);

        // 5. 顶层悬浮模态框层（用于调试面板 / 改名 / JSON 预览）
        modalLayer = new FrameLayout(ctx);
        modalLayer.setBackgroundColor(0xCC030712);
        modalLayer.setVisibility(View.GONE);
        modalLayer.setClickable(true);
        modalLayer.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                closeModal();
            }
        });
        addView(modalLayer, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
    }

    // -------------------- 1. 顶部栏 --------------------

    private View buildTopHeader(Context ctx) {
        LinearLayout topRow = new LinearLayout(ctx);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);

        // 左侧：完整金属切角装甲铭牌（主标题单行不截断）
        LinearLayout leftBrand = new LinearLayout(ctx);
        leftBrand.setOrientation(LinearLayout.VERTICAL);
        leftBrand.setGravity(Gravity.CENTER_HORIZONTAL);
        leftBrand.setPadding(dp(12), dp(5), dp(12), dp(5));
        leftBrand.setBackground(new CyberHudFrameDrawable(
                0xF00A192F, 0xF0071222, COL_CYAN, dp(10), dp(10), dp(10), dp(10), true, true));

        TextView tvGameTitle = makeText(ctx, "TRANSFORMERS: FORGED TO FIGHT", 13.5f, COL_TEXT_MAIN, true);
        tvGameTitle.setTypeface(Typeface.create("sans-serif-condensed", Typeface.BOLD));
        tvGameTitle.setSingleLine(true);
        tvGameTitle.setEllipsize(TextUtils.TruncateAt.END);
        tvGameTitle.setShadowLayer(dp(4), 0, 0, 0xAA38BDF8);
        leftBrand.addView(tvGameTitle);

        TextView tvSubTitle = makeText(ctx,
                isZh ? "百炼为战 · 同人重生版 v2.8" : "Forged to Fight · Revival Edition v2.8",
                9.5f, COL_CYAN_BRIGHT, true);
        tvSubTitle.setSingleLine(true);
        leftBrand.addView(tvSubTitle);

        TextView tvBranch = makeText(ctx,
                isZh ? "基于Darabat正向重构分支" : "Based on Darabat Revival Branch",
                8f, COL_TEXT_SUB, false);
        tvBranch.setSingleLine(true);
        tvBranch.setPadding(dp(8), dp(1), dp(8), dp(1));
        tvBranch.setBackground(new CyberHudFrameDrawable(
                0xCC0D1B2E, 0xCC0D1B2E, 0x6664748B, dp(4), dp(4), dp(4), dp(4), false, false));
        LinearLayout.LayoutParams branchLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        branchLp.topMargin = dp(2);
        leftBrand.addView(tvBranch, branchLp);

        topRow.addView(leftBrand, new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.30f));

        // 中央：倒计时状态盒
        LinearLayout centerBox = new LinearLayout(ctx);
        centerBox.setOrientation(LinearLayout.VERTICAL);
        centerBox.setGravity(Gravity.CENTER);
        centerBox.setPadding(dp(14), dp(6), dp(14), dp(6));
        centerBox.setBackground(new CyberHudFrameDrawable(
                0xD90A1424, 0xD9102038, 0x9938BDF8, dp(8), dp(8), dp(8), dp(8), true, true));
        centerBox.setClickable(true);
        centerBox.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                toggleCountdownPause();
            }
        });

        tvCountdownMain = makeText(ctx, "", 11, COL_AMBER, true);
        tvCountdownMain.setGravity(Gravity.CENTER);
        centerBox.addView(tvCountdownMain);

        tvCountdownSub = makeText(ctx, "", 10, COL_TEXT_SUB, false);
        tvCountdownSub.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams subCdLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        subCdLp.topMargin = dp(2);
        centerBox.addView(tvCountdownSub, subCdLp);

        updateCountdownText();

        LinearLayout.LayoutParams centerLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
        centerLp.leftMargin = dp(8);
        centerLp.rightMargin = dp(8);
        topRow.addView(centerBox, centerLp);

        // 右侧：指挥官改名按钮 + 系统状态 + 语言切换
        LinearLayout rightArea = new LinearLayout(ctx);
        rightArea.setOrientation(LinearLayout.VERTICAL);
        rightArea.setGravity(Gravity.END);

        LinearLayout rightTopLine = new LinearLayout(ctx);
        rightTopLine.setOrientation(LinearLayout.HORIZONTAL);
        rightTopLine.setGravity(Gravity.CENTER_VERTICAL);

        // 指挥官胶囊按钮
        LinearLayout cmdrPill = new LinearLayout(ctx);
        cmdrPill.setOrientation(LinearLayout.HORIZONTAL);
        cmdrPill.setGravity(Gravity.CENTER_VERTICAL);
        cmdrPill.setPadding(dp(10), dp(4), dp(10), dp(4));
        cmdrPill.setBackground(new CyberHudFrameDrawable(
                0xE60E1B2E, 0xE6152842, 0xAA38BDF8, dp(5), dp(5), dp(5), dp(5), false, false));
        cmdrPill.setClickable(true);
        cmdrPill.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                pauseIfRunning();
                showRenameCommanderDialog();
            }
        });

        View userIcon = new View(ctx);
        userIcon.setBackground(new CyberIconDrawable(CyberIconDrawable.ICON_USER, COL_CYAN));
        cmdrPill.addView(userIcon, new LinearLayout.LayoutParams(dp(12), dp(12)));

        tvCommanderTop = makeText(ctx, "", 10, COL_TEXT_MAIN, true);
        LinearLayout.LayoutParams cmdrTxtLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        cmdrTxtLp.leftMargin = dp(5);
        cmdrPill.addView(tvCommanderTop, cmdrTxtLp);
        refreshCommanderLabel();

        rightTopLine.addView(cmdrPill);

        // 状态小图标组 (Wi-Fi / Battery / Clock)
        View wifiIcon = new View(ctx);
        wifiIcon.setBackground(new CyberIconDrawable(CyberIconDrawable.ICON_WIFI, COL_TEXT_MAIN));
        LinearLayout.LayoutParams wifiLp = new LinearLayout.LayoutParams(dp(13), dp(13));
        wifiLp.leftMargin = dp(10);
        rightTopLine.addView(wifiIcon, wifiLp);

        View batIcon = new View(ctx);
        batIcon.setBackground(new CyberIconDrawable(CyberIconDrawable.ICON_BATTERY, COL_GREEN));
        LinearLayout.LayoutParams batIconLp = new LinearLayout.LayoutParams(dp(15), dp(11));
        batIconLp.leftMargin = dp(6);
        rightTopLine.addView(batIcon, batIconLp);

        tvBattery = makeText(ctx, "100%", 10, COL_TEXT_MAIN, false);
        LinearLayout.LayoutParams batTxtLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        batTxtLp.leftMargin = dp(3);
        rightTopLine.addView(tvBattery, batTxtLp);

        tvClock = makeText(ctx, "20:27", 11, COL_TEXT_MAIN, true);
        LinearLayout.LayoutParams clockLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        clockLp.leftMargin = dp(8);
        rightTopLine.addView(tvClock, clockLp);

        rightArea.addView(rightTopLine);

        // 第二行：语言切换按钮
        tvLangSwitch = makeText(ctx,
                isZh ? "语言: 简体中文 ⇄" : "Language: English ⇄",
                10, COL_CYAN_BRIGHT, true);
        tvLangSwitch.setPadding(dp(8), dp(3), dp(8), dp(3));
        tvLangSwitch.setBackground(new CyberHudFrameDrawable(
                0x990A1424, 0x990A1424, 0x5538BDF8, dp(4), dp(4), dp(4), dp(4), false, false));
        tvLangSwitch.setClickable(true);
        tvLangSwitch.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                pauseIfRunning();
                isZh = !isZh;
                config.launcherLanguage = isZh ? "zh" : "en";
                notifyConfigChanged();
                rebuildEntireView();
            }
        });
        LinearLayout.LayoutParams langLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        langLp.topMargin = dp(4);
        rightArea.addView(tvLangSwitch, langLp);

        topRow.addView(rightArea, new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.15f));
        return topRow;
    }

    // -------------------- 2. 纪念版 · 赛博博物馆卡片 --------------------

    private View buildMuseumCard(Context ctx) {
        LinearLayout card = new LinearLayout(ctx);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(8), dp(16), dp(9));
        card.setBackground(new CyberHudFrameDrawable(
                0xEB0A182B, 0xEB06101D, COL_CYAN, dp(12), dp(12), dp(12), dp(12), true, true));

        // 标题行
        TextView tvTitle = makeText(ctx,
                isZh ? "纪念版 · 赛博博物馆"
                        : "MUSEUM & TRIBUTE EDITION",
                15f, COL_TEXT_MAIN, true);
        tvTitle.setShadowLayer(dp(3), 0, 0, 0x6638BDF8);
        card.addView(tvTitle);

        View cyanDivider = new View(ctx);
        cyanDivider.setBackground(new GradientDividerDrawable(COL_CYAN));
        LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, dp(1.5f));
        divLp.topMargin = dp(4);
        card.addView(cyanDivider, divLp);

        // 特性徽章行
        LinearLayout badgeRow = new LinearLayout(ctx);
        badgeRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams badgeRowLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        badgeRowLp.topMargin = dp(6);

        badgeRow.addView(makeBadgePill(ctx,
                isZh ? "全人物满配 · 纯离线 · 实验田" : "All Bots Maxed · Offline · Sandbox",
                COL_TEXT_MAIN, 0xCC0D1B2A, 0x6664748B));

        View badge2 = makeBadgePill(ctx,
                isZh ? "满级全角色 · 自由测试" : "Full Roster · Free Practice",
                COL_TEXT_SUB, 0xCC0D1B2A, 0x5564748B);
        LinearLayout.LayoutParams b2Lp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        b2Lp.leftMargin = dp(6);
        badgeRow.addView(badge2, b2Lp);
        card.addView(badgeRow, badgeRowLp);

        // 卡片内部纵向操作区（上方大入口按钮 + 下方高级设置按钮）
        LinearLayout actionCol = new LinearLayout(ctx);
        actionCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams actionColLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, 0, 1.0f);
        actionColLp.topMargin = dp(10);

        // 上方：进入纪念版主按钮
        LinearLayout btnMuseum = new LinearLayout(ctx);
        btnMuseum.setOrientation(LinearLayout.HORIZONTAL);
        btnMuseum.setGravity(Gravity.CENTER_VERTICAL);
        btnMuseum.setPadding(dp(16), dp(10), dp(16), dp(10));
        btnMuseum.setBackground(new CyberHudFrameDrawable(
                COL_CYAN_BTN_START, COL_CYAN_BTN_END, COL_CYAN_BRIGHT,
                dp(10), dp(10), dp(10), dp(10), false, true));
        btnMuseum.setClickable(true);
        btnMuseum.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                uiHandler.removeCallbacks(countdownTicker);
                isCountdownPaused = true;
                updateCountdownText();
                if (callback != null) {
                    callback.onLaunchMuseum(config.toJsonString());
                }
            }
        });

        View gamepadIcon = new View(ctx);
        gamepadIcon.setBackground(new CyberIconDrawable(CyberIconDrawable.ICON_GAMEPAD, COL_CYAN_BRIGHT));
        btnMuseum.addView(gamepadIcon, new LinearLayout.LayoutParams(dp(28), dp(28)));

        LinearLayout museumBtnTexts = new LinearLayout(ctx);
        museumBtnTexts.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams mTxtLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
        mTxtLp.leftMargin = dp(12);

        museumBtnTexts.addView(makeText(ctx,
                isZh ? "进入纪念版 · 赛博博物馆" : "ENTER CYBER MUSEUM EDITION",
                14.5f, COL_TEXT_MAIN, true));
        TextView tvMuseumDesc = makeText(ctx,
                isZh ? "一键进入离线沙盒，全英雄满级解锁，自由阵容测试与练习"
                        : "Instant offline sandbox with all bots maxed out for free testing",
                10, 0xFFBAE6FD, false);
        tvMuseumDesc.setMaxLines(2);
        tvMuseumDesc.setEllipsize(TextUtils.TruncateAt.END);
        museumBtnTexts.addView(tvMuseumDesc);
        btnMuseum.addView(museumBtnTexts, mTxtLp);

        actionCol.addView(btnMuseum, new LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0, 1.35f));

        // 下方：隐藏调试菜单 / 高级设置触发框
        LinearLayout btnDebugTrigger = new LinearLayout(ctx);
        btnDebugTrigger.setOrientation(LinearLayout.VERTICAL);
        btnDebugTrigger.setGravity(Gravity.CENTER_VERTICAL);
        btnDebugTrigger.setPadding(dp(12), dp(6), dp(12), dp(6));
        btnDebugTrigger.setBackground(new CyberHudFrameDrawable(
                0xE60A1628, 0xE60F223D, 0xAA38BDF8, dp(8), dp(8), dp(8), dp(8), false, false));
        btnDebugTrigger.setClickable(true);
        btnDebugTrigger.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                pauseIfRunning();
                showDebugSettingsModal();
            }
        });

        LinearLayout debugHeaderLine = new LinearLayout(ctx);
        debugHeaderLine.setOrientation(LinearLayout.HORIZONTAL);
        debugHeaderLine.setGravity(Gravity.CENTER_VERTICAL);

        View gearIcon = new View(ctx);
        gearIcon.setBackground(new CyberIconDrawable(CyberIconDrawable.ICON_GEAR, COL_CYAN_BRIGHT));
        debugHeaderLine.addView(gearIcon, new LinearLayout.LayoutParams(dp(14), dp(14)));

        TextView tvDebugTitle = makeText(ctx,
                isZh ? "调试菜单 / 高级设置" : "Debug & Advanced Settings",
                11, COL_TEXT_MAIN, true);
        LinearLayout.LayoutParams dbgTitleLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
        dbgTitleLp.leftMargin = dp(6);
        debugHeaderLine.addView(tvDebugTitle, dbgTitleLp);

        View chevronIcon = new View(ctx);
        chevronIcon.setBackground(new CyberIconDrawable(CyberIconDrawable.ICON_CHEVRON_DOWN, COL_CYAN));
        debugHeaderLine.addView(chevronIcon, new LinearLayout.LayoutParams(dp(12), dp(12)));

        btnDebugTrigger.addView(debugHeaderLine);

        TextView tvDebugSub = makeText(ctx,
                isZh ? "六道轮回难度、能量加气、操作手势、画质微调、特权调试"
                        : "Tune Karma 6 difficulty, power gain, gestures & graphics",
                9, COL_TEXT_SUB, false);
        tvDebugSub.setMaxLines(1);
        tvDebugSub.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams dbgSubLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        dbgSubLp.topMargin = dp(3);
        btnDebugTrigger.addView(tvDebugSub, dbgSubLp);

        LinearLayout.LayoutParams dbgLp = new LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0, 0.85f);
        dbgLp.topMargin = dp(8);
        actionCol.addView(btnDebugTrigger, dbgLp);

        card.addView(actionCol, actionColLp);
        return card;
    }

    // -------------------- 3. 成长版 · 打怪升级 PVP 卡片 --------------------

    private View buildProgressionCard(Context ctx) {
        LinearLayout card = new LinearLayout(ctx);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(8), dp(16), dp(9));
        card.setBackground(new CyberHudFrameDrawable(
                0xEB0A211B, 0xEB061412, COL_GREEN, dp(12), dp(12), dp(12), dp(12), true, true));

        // 标题行
        TextView tvTitle = makeText(ctx,
                isZh ? "成长版 · 打怪升级 PVP"
                        : "PROGRESSION & PVP EDITION",
                15f, COL_TEXT_MAIN, true);
        tvTitle.setShadowLayer(dp(3), 0, 0, 0x6634D399);
        card.addView(tvTitle);

        View greenDivider = new View(ctx);
        greenDivider.setBackground(new GradientDividerDrawable(COL_GREEN));
        LinearLayout.LayoutParams gDivLp = new LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, dp(1.5f));
        gDivLp.topMargin = dp(4);
        card.addView(greenDivider, gDivLp);

        // 特性与主号徽章行
        LinearLayout badgeRow = new LinearLayout(ctx);
        badgeRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams badgeRowLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        badgeRowLp.topMargin = dp(6);

        badgeRow.addView(makeBadgePill(ctx,
                isZh ? "升级闯关 · 副本推图 · 天梯竞技" : "Story Quests · Campaigns · Arena PVP",
                COL_TEXT_MAIN, 0xCC0A1C19, 0x6664748B));

        tvProgressionProfileBadge = makeBadgePill(ctx,
                activeProfileLabel,
                COL_GREEN_BRIGHT, 0xCC0A1C19, 0x6634D399);
        tvProgressionProfileBadge.setClickable(true);
        tvProgressionProfileBadge.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                pauseIfRunning();
                showSwitchAccountDialog();
            }
        });
        LinearLayout.LayoutParams pBadgeLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        pBadgeLp.leftMargin = dp(6);
        badgeRow.addView(tvProgressionProfileBadge, pBadgeLp);
        card.addView(badgeRow, badgeRowLp);

        // 卡片内部纵向操作区（上方大入口按钮 + 下方并排「新建小号」「修改角色名」）
        LinearLayout actionCol = new LinearLayout(ctx);
        actionCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams actionColLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, 0, 1.0f);
        actionColLp.topMargin = dp(10);

        // 上方：进入成长版主按钮
        LinearLayout btnProg = new LinearLayout(ctx);
        btnProg.setOrientation(LinearLayout.HORIZONTAL);
        btnProg.setGravity(Gravity.CENTER_VERTICAL);
        btnProg.setPadding(dp(16), dp(10), dp(16), dp(10));
        btnProg.setBackground(new CyberHudFrameDrawable(
                COL_GREEN_BTN_START, COL_GREEN_BTN_END, COL_GREEN_BRIGHT,
                dp(10), dp(10), dp(10), dp(10), false, true));
        btnProg.setClickable(true);
        btnProg.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                uiHandler.removeCallbacks(countdownTicker);
                isCountdownPaused = true;
                updateCountdownText();
                if (callback != null) {
                    callback.onLaunchProgression(activeProfileId, activeProfileLabel, config.toJsonString());
                }
            }
        });

        View swordsIcon = new View(ctx);
        swordsIcon.setBackground(new CyberIconDrawable(CyberIconDrawable.ICON_SWORDS, COL_GREEN_BRIGHT));
        btnProg.addView(swordsIcon, new LinearLayout.LayoutParams(dp(28), dp(28)));

        LinearLayout progBtnTexts = new LinearLayout(ctx);
        progBtnTexts.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams pTxtLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
        pTxtLp.leftMargin = dp(12);

        progBtnTexts.addView(makeText(ctx,
                isZh ? "进入成长版 · 打怪升级" : "ENTER PROGRESSION & PVP",
                14.5f, COL_TEXT_MAIN, true));
        TextView tvProgDesc = makeText(ctx,
                isZh ? "传统成长历程，副本推图闯关，天梯竞技与多小号存档"
                        : "Classic progression, story chapters, arena PVP & multi-account slots",
                10, 0xFFA7F3D0, false);
        tvProgDesc.setMaxLines(2);
        tvProgDesc.setEllipsize(TextUtils.TruncateAt.END);
        progBtnTexts.addView(tvProgDesc);
        btnProg.addView(progBtnTexts, pTxtLp);

        actionCol.addView(btnProg, new LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0, 1.35f));

        // 下方：并排的「+ 新建小号」与「✎ 修改角色名」
        LinearLayout bottomAccountRow = new LinearLayout(ctx);
        bottomAccountRow.setOrientation(LinearLayout.HORIZONTAL);

        View btnNewAlt = makeSmallAccountButton(ctx,
                CyberIconDrawable.ICON_PLUS,
                isZh ? "新建小号" : "New Alt Account",
                isZh ? "创建全新游戏角色" : "Create fresh save slot",
                new OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        pauseIfRunning();
                        showAccountActionDialog(true);
                    }
                });
        bottomAccountRow.addView(btnNewAlt, new LinearLayout.LayoutParams(
                0, LayoutParams.MATCH_PARENT, 1.0f));

        View btnSwitchAcc = makeSmallAccountButton(ctx,
                CyberIconDrawable.ICON_SWORDS,
                isZh ? "切换小号" : "Switch Slot",
                isZh ? "选择已有存档" : "Pick save slot",
                new OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        pauseIfRunning();
                        showSwitchAccountDialog();
                    }
                });
        LinearLayout.LayoutParams switchLp = new LinearLayout.LayoutParams(
                0, LayoutParams.MATCH_PARENT, 1.0f);
        switchLp.leftMargin = dp(8);
        bottomAccountRow.addView(btnSwitchAcc, switchLp);

        View btnRenameChar = makeSmallAccountButton(ctx,
                CyberIconDrawable.ICON_EDIT,
                isZh ? "修改角色名" : "Rename Profile",
                isZh ? "修改当前成长版名称" : "Edit active save name",
                new OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        pauseIfRunning();
                        showAccountActionDialog(false);
                    }
                });
        LinearLayout.LayoutParams renameLp = new LinearLayout.LayoutParams(
                0, LayoutParams.MATCH_PARENT, 1.0f);
        renameLp.leftMargin = dp(8);
        bottomAccountRow.addView(btnRenameChar, renameLp);

        LinearLayout.LayoutParams botRowLp = new LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0, 0.85f);
        botRowLp.topMargin = dp(8);
        actionCol.addView(bottomAccountRow, botRowLp);

        card.addView(actionCol, actionColLp);
        return card;
    }

    private View makeSmallAccountButton(Context ctx, int iconType, String title, String sub, OnClickListener listener) {
        LinearLayout btn = new LinearLayout(ctx);
        btn.setOrientation(LinearLayout.HORIZONTAL);
        btn.setGravity(Gravity.CENTER_VERTICAL);
        btn.setPadding(dp(12), dp(3), dp(12), dp(3));
        btn.setBackground(new CyberHudFrameDrawable(
                0xE60A1D1B, 0xE60E2B27, 0x9934D399, dp(6), dp(6), dp(6), dp(6), false, false));
        btn.setClickable(true);
        btn.setOnClickListener(listener);

        View icon = new View(ctx);
        icon.setBackground(new CyberIconDrawable(iconType, COL_GREEN_BRIGHT));
        btn.addView(icon, new LinearLayout.LayoutParams(dp(14), dp(14)));

        LinearLayout textCol = new LinearLayout(ctx);
        textCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
        tLp.leftMargin = dp(8);

        textCol.addView(makeText(ctx, title, 11, COL_TEXT_MAIN, true));
        TextView tvSub = makeText(ctx, sub, 9, COL_TEXT_SUB, false);
        tvSub.setMaxLines(1);
        tvSub.setEllipsize(TextUtils.TruncateAt.END);
        textCol.addView(tvSub);

        btn.addView(textCol, tLp);
        return btn;
    }

    // -------------------- 4. 底部声明与工具栏 --------------------

    private View buildBottomFooter(Context ctx) {
        LinearLayout footerWrap = new LinearLayout(ctx);
        footerWrap.setOrientation(LinearLayout.VERTICAL);

        // 社区声明条（点击弹出完整说明）
        tvNoticeBar = makeText(ctx,
                isZh ? "社区声明: 本版本由玩家社区免费分享与维护。欢迎非商业转载，请保留原始贡献者署名，严禁商业牟利。 [点击查看详情]"
                        : "Community Notice: Maintained free by fans. Non-commercial sharing welcome with original credits preserved. [Details]",
                9, COL_TEXT_SUB, false);
        tvNoticeBar.setGravity(Gravity.CENTER);
        tvNoticeBar.setPadding(dp(8), dp(2), dp(8), dp(4));
        tvNoticeBar.setClickable(true);
        tvNoticeBar.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                pauseIfRunning();
                showCommunityInfoModal();
            }
        });
        footerWrap.addView(tvNoticeBar);

        // 底部功能按钮 + 署名栏
        LinearLayout bar = new LinearLayout(ctx);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);

        // 左侧三枚工具按钮
        bar.addView(makeFooterToolBtn(ctx, CyberIconDrawable.ICON_REFRESH,
                isZh ? "恢复默认" : "Reset", new OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        pauseIfRunning();
                        config.resetToDefaults();
                        isZh = true;
                        notifyConfigChanged();
                        Toast.makeText(getContext(), "已恢复默认参数设置", Toast.LENGTH_SHORT).show();
                        rebuildEntireView();
                    }
                }));

        View btnClean = makeFooterToolBtn(ctx, CyberIconDrawable.ICON_TRASH,
                isZh ? "清理日志" : "Clean Logs", new OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        pauseIfRunning();
                        String msg = null;
                        if (callback != null) {
                            msg = callback.onCleanOldLogs();
                        }
                        if (TextUtils.isEmpty(msg)) {
                            msg = isZh ? "历史日志清理指令已执行" : "Old logs cleaned";
                        }
                        Toast.makeText(getContext(), msg, Toast.LENGTH_SHORT).show();
                    }
                });
        LinearLayout.LayoutParams cleanLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        cleanLp.leftMargin = dp(8);
        bar.addView(btnClean, cleanLp);

        View btnJson = makeFooterToolBtn(ctx, CyberIconDrawable.ICON_JSON,
                isZh ? "查看JSON配置" : "View JSON", new OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        pauseIfRunning();
                        showJsonPreviewModal();
                    }
                });
        LinearLayout.LayoutParams jsonLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        jsonLp.leftMargin = dp(8);
        bar.addView(btnJson, jsonLp);

        // 右侧署名信息
        TextView tvCredits = makeText(ctx,
                isZh ? "Mod开发: kmc | 内容策划: RinRin | 测试: Kiko | 创意: 风压  康刻尔"
                        : "Mod Dev: kmc | Design: RinRin | QA: Kiko | Creative: 風壓  康刻尔",
                10, COL_TEXT_SUB, false);
        tvCredits.setGravity(Gravity.END);
        LinearLayout.LayoutParams creditLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
        creditLp.leftMargin = dp(12);
        bar.addView(tvCredits, creditLp);

        footerWrap.addView(bar);
        return footerWrap;
    }

    private View makeFooterToolBtn(Context ctx, int iconType, String label, OnClickListener listener) {
        LinearLayout btn = new LinearLayout(ctx);
        btn.setOrientation(LinearLayout.HORIZONTAL);
        btn.setGravity(Gravity.CENTER_VERTICAL);
        btn.setPadding(dp(10), dp(5), dp(10), dp(5));
        btn.setBackground(new CyberHudFrameDrawable(
                0xCC0D1726, 0xCC16243B, 0x6638BDF8, dp(5), dp(5), dp(5), dp(5), false, false));
        btn.setClickable(true);
        btn.setOnClickListener(listener);

        View ic = new View(ctx);
        ic.setBackground(new CyberIconDrawable(iconType, COL_CYAN_BRIGHT));
        btn.addView(ic, new LinearLayout.LayoutParams(dp(12), dp(12)));

        TextView tv = makeText(ctx, label, 10, COL_TEXT_MAIN, false);
        LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        tLp.leftMargin = dp(5);
        btn.addView(tv, tLp);
        return btn;
    }

    // ==================== 隐藏调试菜单与弹窗实现 ====================

    /** 1. 纪念版 · 调试菜单 / 高级设置完整弹窗（涵盖战斗设置 + 画质设置 + 特权开关） */
    private void showDebugSettingsModal() {
        final Context ctx = getContext();
        modalLayer.removeAllViews();

        LinearLayout dialogBox = new LinearLayout(ctx);
        dialogBox.setOrientation(LinearLayout.VERTICAL);
        dialogBox.setPadding(dp(16), dp(12), dp(16), dp(12));
        dialogBox.setBackground(new CyberHudFrameDrawable(
                0xF7091220, 0xF70D1B30, COL_CYAN, dp(12), dp(12), dp(12), dp(12), true, true));
        dialogBox.setClickable(true);

        // 顶部标题与标签切换栏
        LinearLayout header = new LinearLayout(ctx);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);

        TextView tvHead = makeText(ctx,
                isZh ? "纪念版调试与高级配置 (DEBUG & TUNING)" : "MUSEUM DEBUG & ADVANCED SETTINGS",
                14, COL_CYAN_BRIGHT, true);
        header.addView(tvHead, new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f));

        final TextView tabBattle = makeTabChip(ctx, isZh ? "战斗与特权调试" : "Combat & Debug", true);
        final TextView tabGraphics = makeTabChip(ctx, isZh ? "画质与性能微调" : "Graphics & FPS", false);
        header.addView(tabBattle);
        LinearLayout.LayoutParams tab2Lp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        tab2Lp.leftMargin = dp(8);
        header.addView(tabGraphics, tab2Lp);

        TextView btnCloseX = makeText(ctx, "  ✕  ", 14, COL_TEXT_SUB, true);
        btnCloseX.setClickable(true);
        btnCloseX.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                closeModal();
            }
        });
        LinearLayout.LayoutParams closeLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        closeLp.leftMargin = dp(10);
        header.addView(btnCloseX, closeLp);

        dialogBox.addView(header);

        // 内容滚动区
        ScrollView scrollView = new ScrollView(ctx);
        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, 0, 1.0f);
        scrollLp.topMargin = dp(8);
        scrollLp.bottomMargin = dp(8);

        final LinearLayout battleContainer = buildBattleSettingsContent(ctx);
        final LinearLayout graphicsContainer = buildGraphicsSettingsContent(ctx);
        graphicsContainer.setVisibility(View.GONE);

        FrameLayout tabHost = new FrameLayout(ctx);
        tabHost.addView(battleContainer);
        tabHost.addView(graphicsContainer);
        scrollView.addView(tabHost);
        dialogBox.addView(scrollView, scrollLp);

        tabBattle.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                battleContainer.setVisibility(View.VISIBLE);
                graphicsContainer.setVisibility(View.GONE);
                updateTabChipStyle(tabBattle, true);
                updateTabChipStyle(tabGraphics, false);
            }
        });

        tabGraphics.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                battleContainer.setVisibility(View.GONE);
                graphicsContainer.setVisibility(View.VISIBLE);
                updateTabChipStyle(tabBattle, false);
                updateTabChipStyle(tabGraphics, true);
            }
        });

        // 底部保存返回 & 保存并直接进入纪念版按钮
        LinearLayout bottomRow = new LinearLayout(ctx);
        bottomRow.setOrientation(LinearLayout.HORIZONTAL);
        bottomRow.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);

        TextView btnSaveBack = makeText(ctx,
                isZh ? "保存并返回主页" : "Save & Return", 11, COL_TEXT_MAIN, true);
        btnSaveBack.setPadding(dp(16), dp(7), dp(16), dp(7));
        btnSaveBack.setBackground(new CyberHudFrameDrawable(
                0xCC13233A, 0xCC1B3152, COL_CYAN, dp(6), dp(6), dp(6), dp(6), false, false));
        btnSaveBack.setClickable(true);
        btnSaveBack.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                notifyConfigChanged();
                closeModal();
            }
        });
        bottomRow.addView(btnSaveBack);

        TextView btnSaveAndEnter = makeText(ctx,
                isZh ? "保存并进入纪念版" : "Save & Enter Museum", 11, COL_TEXT_MAIN, true);
        btnSaveAndEnter.setPadding(dp(18), dp(7), dp(18), dp(7));
        btnSaveAndEnter.setBackground(new CyberHudFrameDrawable(
                COL_CYAN_BTN_START, COL_CYAN_BTN_END, COL_CYAN_BRIGHT,
                dp(6), dp(6), dp(6), dp(6), false, true));
        btnSaveAndEnter.setClickable(true);
        btnSaveAndEnter.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                notifyConfigChanged();
                closeModal();
                if (callback != null) {
                    callback.onLaunchMuseum(config.toJsonString());
                }
            }
        });
        LinearLayout.LayoutParams enterLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        enterLp.leftMargin = dp(10);
        bottomRow.addView(btnSaveAndEnter, enterLp);

        dialogBox.addView(bottomRow);

        FrameLayout.LayoutParams dlgLp = new FrameLayout.LayoutParams(
                (int) (getResources().getDisplayMetrics().widthPixels * 0.88f),
                (int) (getResources().getDisplayMetrics().heightPixels * 0.86f),
                Gravity.CENTER);
        modalLayer.addView(dialogBox, dlgLp);
        modalLayer.setVisibility(View.VISIBLE);
    }

    private LinearLayout buildBattleSettingsContent(Context ctx) {
        LinearLayout col = new LinearLayout(ctx);
        col.setOrientation(LinearLayout.VERTICAL);

        // 1. 六道轮回挑战难度
        col.addView(makeSegmentSelector(ctx,
                isZh ? "六道轮回挑战难度 (Boss HP/ATK)" : "Karma 6 Challenge Difficulty",
                new String[]{
                        isZh ? "正常剧情 (1.0x)" : "Standard (1.0x)",
                        isZh ? "狂暴进阶 (5.0x)" : "Brutal (5.0x)",
                        isZh ? "六道极意 (10.0x)" : "Nightmare (10.0x)"
                },
                config.challengeHpMultiplier <= 1.5 ? 0 : (config.challengeHpMultiplier <= 5.5 ? 1 : 2),
                COL_ROSE,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        config.challengeHpMultiplier = (index == 0) ? 1.0 : (index == 1 ? 5.0 : 10.0);
                    }
                }));

        // 2. 能量加气模式
        col.addView(makeSegmentSelector(ctx,
                isZh ? "能量加气模式 (Power Gain)" : "Power Gain Rate",
                new String[]{
                        isZh ? "官方原版 (1.0x)" : "Stock (1.0x)",
                        isZh ? "重生快充 (我方3x / 敌0.5x)" : "Revival (P3x / E0.5x)",
                        isZh ? "畅快压制 (我方3x / 敌0.2x)" : "Dominance (P3x / E0.2x)"
                },
                config.enemyManaGain >= 0.8 ? 0 : (config.enemyManaGain >= 0.4 ? 1 : 2),
                COL_CYAN,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        config.enemyManaGain = (index == 0) ? 1.0 : (index == 1 ? 0.5 : 0.2);
                        config.playerManaGain = (index == 0) ? 1.0 : 3.0;
                    }
                }));

        // 3. AI 战斗难度与侵略性
        col.addView(makeSegmentSelector(ctx,
                isZh ? "AI 战斗难度与侵略性" : "AI Difficulty & Aggression",
                new String[]{
                        isZh ? "标准量产" : "Standard",
                        isZh ? "核心过载" : "Aggressive",
                        isZh ? "宿命猎杀" : "Relentless",
                        isZh ? "六道狂乱" : "Unforgiving"
                },
                config.aiDifficulty,
                COL_PURPLE,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        config.aiDifficulty = index;
                    }
                }));

        // 3b. 渲染管线模式（低端 Mali 防卡顿/防白屏）
        col.addView(makeSegmentSelector(ctx,
                isZh ? "渲染管线模式 (低端机提帧/防白屏)" : "Render Pipeline Mode",
                new String[]{
                        isZh ? "自动 (低端Mali流畅)" : "Auto (Low-end Fast)",
                        isZh ? "高画质 (Deferred)" : "High (Deferred)",
                        isZh ? "流畅兼容 (Forward)" : "Fast (Forward)"
                },
                config.renderMode,
                COL_CYAN,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        config.renderMode = index;
                    }
                }));

        // 4. 调试日志等级
        col.addView(makeSegmentSelector(ctx,
                isZh ? "调试日志记录 (tftf/player.log)" : "Debug Logging (tftf/player.log)",
                new String[]{
                        isZh ? "关闭 (零占用推荐)" : "Off",
                        isZh ? "报错与诊断 (推荐)" : "Errors & Diag",
                        isZh ? "全部记录 (排查)" : "Full Verbose"
                },
                config.logLevel,
                COL_AMBER,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        config.logLevel = index;
                    }
                }));

        // 5. 开关矩阵（两列排布）
        LinearLayout switchesGrid = new LinearLayout(ctx);
        switchesGrid.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams gridLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        gridLp.topMargin = dp(6);

        LinearLayout leftSwitches = new LinearLayout(ctx);
        leftSwitches.setOrientation(LinearLayout.VERTICAL);
        leftSwitches.addView(makeHudSwitchRow(ctx,
                isZh ? "必杀技滑动手势 (右滑S1 / 上滑S2)" : "Selective Special Swipe (S1/S2)",
                config.enableSwipeSpecials, COL_CYAN, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.enableSwipeSpecials = checked;
                        notifyConfigChanged();
                    }
                }));
        leftSwitches.addView(makeHudSwitchRow(ctx,
                isZh ? "玩家无敌 (受击不掉血)" : "Player Invincibility",
                config.playerInvincible, COL_GREEN, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.playerInvincible = checked;
                    }
                }));
        leftSwitches.addView(makeHudSwitchRow(ctx,
                isZh ? "原创音乐扩展 (Jukebox)" : "Custom Soundtracks (Jukebox)",
                config.enableCustomMusic, COL_CYAN, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.enableCustomMusic = checked;
                    }
                }));
        leftSwitches.addView(makeHudSwitchRow(ctx,
                isZh ? "[趣味] 打地鼠模式 (拍进地下+Q弹回弹)" : "[Fun] Whack-a-Mole Mode (Smash + Bounce)",
                config.enableWhackAMole, COL_PURPLE, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.enableWhackAMole = checked;
                        notifyConfigChanged();
                    }
                }));

        LinearLayout rightSwitches = new LinearLayout(ctx);
        rightSwitches.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams rSwLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
        rSwLp.leftMargin = dp(10);

        rightSwitches.addView(makeHudSwitchRow(ctx,
                isZh ? "[特权] 敌人不动 (定身木桩)" : "[Debug] Freeze Enemy AI",
                config.freezeEnemyAi, COL_AMBER, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.freezeEnemyAi = checked;
                        notifyConfigChanged();
                    }
                }));
        rightSwitches.addView(makeHudSwitchRow(ctx,
                isZh ? "[特权] 我方开局三格满气" : "[Debug] Start Full Power (3 SP)",
                config.startFullPower, COL_AMBER, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.startFullPower = checked;
                        notifyConfigChanged();
                    }
                }));
        rightSwitches.addView(makeHudSwitchRow(ctx,
                isZh ? "记住选择，下次冷启动跳过此菜单" : "Skip Launcher Next Time",
                config.skipLauncherNextTime, COL_PURPLE, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.skipLauncherNextTime = checked;
                    }
                }));

        switchesGrid.addView(leftSwitches, new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f));
        switchesGrid.addView(rightSwitches, rSwLp);
        col.addView(switchesGrid, gridLp);

        return col;
    }

    private LinearLayout buildGraphicsSettingsContent(Context ctx) {
        final LinearLayout col = new LinearLayout(ctx);
        col.setOrientation(LinearLayout.VERTICAL);

        col.addView(makeHudSwitchRow(ctx,
                isZh ? "启用高级画质与火花预设总开关（关闭则回退原版基线防花屏）"
                        : "Enable Graphics & Spark Presets Master Switch",
                config.enableGraphicsPresets, COL_CYAN, new OnToggleListener() {
                    @Override
                    public void onToggle(boolean checked) {
                        config.enableGraphicsPresets = checked;
                    }
                }));

        // 5 档画质与帧率预设
        int presetIdx = 2;
        if ("smooth".equals(config.activePreset)) presetIdx = 0;
        else if ("stock".equals(config.activePreset)) presetIdx = 1;
        else if ("apple_cool".equals(config.activePreset)) presetIdx = 2;
        else if ("enhanced".equals(config.activePreset)) presetIdx = 3;
        else if ("ultra".equals(config.activePreset)) presetIdx = 4;

        col.addView(makeSegmentSelector(ctx,
                isZh ? "画质与帧率一键预设" : "Quality & Frame Rate Preset",
                new String[]{
                        isZh ? "竞技场省电 30帧" : "Saver 30",
                        isZh ? "跟随原版 30帧" : "Stock 30",
                        isZh ? "苹果画质 60帧" : "iOS 60",
                        isZh ? "高清火花 120帧" : "HD 120",
                        isZh ? "极限展示 120帧" : "Ultra 120"
                },
                presetIdx,
                COL_GREEN,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        String[] keys = {"smooth", "stock", "apple_cool", "enhanced", "ultra"};
                        config.applyPreset(keys[index]);
                        // 刷新画质子项显示
                        col.removeAllViews();
                        LinearLayout refreshed = buildGraphicsSettingsContent(getContext());
                        while (refreshed.getChildCount() > 0) {
                            View child = refreshed.getChildAt(0);
                            refreshed.removeViewAt(0);
                            col.addView(child);
                        }
                    }
                }));

        // 帧率上限微调
        int fpsIdx = config.targetFps == 30 ? 0 : (config.targetFps == 60 ? 1 : (config.targetFps == 120 ? 2 : 3));
        col.addView(makeSegmentSelector(ctx,
                isZh ? "目标帧率上限 (Target FPS)" : "Target Frame Rate",
                new String[]{"30 FPS", "60 FPS", "120 FPS", "144 FPS"},
                fpsIdx,
                COL_CYAN,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        int[] vals = {30, 60, 120, 144};
                        config.targetFps = vals[index];
                    }
                }));

        // 命中火花特效档位
        col.addView(makeSegmentSelector(ctx,
                isZh ? "命中火花特效档位 (EBRB Sparks)" : "Hit Spark Tier",
                new String[]{
                        isZh ? "柔和省电" : "Soft Stock",
                        isZh ? "标准增强" : "Balanced",
                        isZh ? "炽橙高爆 V10" : "Cinematic V10"
                },
                config.fxSparkTier,
                COL_AMBER,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        config.fxSparkTier = index;
                    }
                }));

        // 渲染分辨率
        int scaleIdx = 0;
        if (config.graphicsRenderScale == 50) scaleIdx = 1;
        else if (config.graphicsRenderScale == 75) scaleIdx = 2;
        else if (config.graphicsRenderScale == 85) scaleIdx = 3;
        else if (config.graphicsRenderScale == 100) scaleIdx = 4;

        col.addView(makeSegmentSelector(ctx,
                isZh ? "渲染分辨率缩放 (Render Scale)" : "Render Resolution Scale",
                new String[]{
                        isZh ? "跟随原版" : "Stock", "50%", "75%", "85%", "100%"
                },
                scaleIdx,
                COL_CYAN,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        int[] scales = {0, 50, 75, 85, 100};
                        config.graphicsRenderScale = scales[index];
                    }
                }));

        // MSAA 抗锯齿
        int msaaIdx = 0;
        if (config.graphicsMsaa == 1) msaaIdx = 1;
        else if (config.graphicsMsaa == 2) msaaIdx = 2;
        else if (config.graphicsMsaa == 4) msaaIdx = 3;
        else if (config.graphicsMsaa == 8) msaaIdx = 4;

        col.addView(makeSegmentSelector(ctx,
                isZh ? "MSAA 抗锯齿" : "MSAA Anti-Aliasing",
                new String[]{isZh ? "原版" : "Stock", isZh ? "关闭" : "Off", "2x", "4x", "8x"},
                msaaIdx,
                COL_PURPLE,
                new OnSegmentSelectListener() {
                    @Override
                    public void onSelect(int index) {
                        int[] msaa = {0, 1, 2, 4, 8};
                        config.graphicsMsaa = msaa[index];
                    }
                }));

        return col;
    }

    /** 2. 修改指挥官代号弹窗 */
    private void showRenameCommanderDialog() {
        showInputHudModal(
                isZh ? "修改指挥官代号 (COMMANDER ID)" : "EDIT COMMANDER NAME",
                isZh ? "最多 8 个汉字或 16 个英文字符，即时同步至基地与战报" : "Max 16 characters, syncs to base & battle results",
                config.commanderName,
                new OnInputConfirmListener() {
                    @Override
                    public void onConfirm(String input) {
                        String trimmed = trimToMaxUnits(input.trim(), 16);
                        if (TextUtils.isEmpty(trimmed)) {
                            trimmed = "Commander";
                        }
                        config.commanderName = trimmed;
                        refreshCommanderLabel();
                        notifyConfigChanged();
                        if (callback != null) {
                            callback.onCommanderNameChanged(trimmed);
                        }
                    }
                });
    }

    /** 3. 成长版新建小号 / 修改角色名弹窗 */
    private void showAccountActionDialog(final boolean isCreateNew) {
        String title = isCreateNew
                ? (isZh ? "新建成长版小号 (NEW SAVE SLOT)" : "CREATE ALT PROFILE")
                : (isZh ? "修改当前角色名 (RENAME PROFILE)" : "RENAME ACTIVE PROFILE");
        String hint = isCreateNew
                ? (isZh ? "输入新小号名称（例如 PROG_ALT_01）" : "Enter new profile name (e.g. PROG_ALT_01)")
                : (isZh ? "为当前成长版存档输入新名称" : "Enter new display name for current profile");
        String defVal = isCreateNew ? "PROG_ALT_01" : activeProfileId;

        showInputHudModal(title, hint, defVal, new OnInputConfirmListener() {
            @Override
            public void onConfirm(String input) {
                String clean = input.trim();
                if (TextUtils.isEmpty(clean)) {
                    return;
                }
                if (isCreateNew) {
                    activeProfileId = clean;
                    activeProfileLabel = isZh ? ("小号: " + clean + " (新建)") : ("Alt: " + clean + " (New)");
                    tvProgressionProfileBadge.setText(activeProfileLabel);
                    if (callback != null) {
                        callback.onCreateAltAccount(clean);
                    }
                } else {
                    activeProfileLabel = isZh ? ("角色: " + clean + " (已改名)") : ("Profile: " + clean);
                    tvProgressionProfileBadge.setText(activeProfileLabel);
                    if (callback != null) {
                        callback.onRenameAccount(activeProfileId, clean);
                    }
                }
            }
        });
    }

    /** 3.5. 切换成长版小号 / 存档槽位弹窗 */
    private void showSwitchAccountDialog() {
        final Context ctx = getContext();
        modalLayer.removeAllViews();

        LinearLayout box = new LinearLayout(ctx);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(14), dp(16), dp(14));
        box.setBackground(new CyberHudFrameDrawable(
                0xF709181A, 0xF70D2426, COL_GREEN_BRIGHT, dp(10), dp(10), dp(10), dp(10), true, true));
        box.setClickable(true);

        box.addView(makeText(ctx,
                isZh ? "切换成长版存档 (SWITCH SAVE SLOT)" : "SWITCH PROGRESSION PROFILE",
                13, COL_GREEN_BRIGHT, true));
        TextView tvSub = makeText(ctx,
                isZh ? "点击任意角色槽位立即切换（不同槽位数据完全独立）" : "Tap any slot to switch (saves are completely isolated)",
                10, COL_TEXT_SUB, false);
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        subLp.topMargin = dp(4);
        subLp.bottomMargin = dp(10);
        box.addView(tvSub, subLp);

        ScrollView sv = new ScrollView(ctx);
        LinearLayout list = new LinearLayout(ctx);
        list.setOrientation(LinearLayout.VERTICAL);

        if (availableProfileIds == null || availableProfileIds.length == 0) {
            list.addView(makeText(ctx, isZh ? "当前仅有一个主号存档" : "Only main profile available", 11, COL_TEXT_SUB, false));
        } else {
            for (int i = 0; i < availableProfileIds.length; i++) {
                final String pid = availableProfileIds[i];
                final String plabel = (availableProfileLabels != null && i < availableProfileLabels.length)
                        ? availableProfileLabels[i] : pid;
                final boolean isCurrent = pid != null && pid.equals(activeProfileId);

                LinearLayout row = new LinearLayout(ctx);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setPadding(dp(12), dp(10), dp(12), dp(10));
                row.setBackground(new CyberHudFrameDrawable(
                        isCurrent ? 0xE60F3830 : 0xCC0A1820,
                        isCurrent ? 0xE6144A3F : 0xCC0E222A,
                        isCurrent ? COL_GREEN_BRIGHT : 0x6634D399,
                        dp(6), dp(6), dp(6), dp(6), false, isCurrent));
                row.setClickable(true);
                row.setOnClickListener(new OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        modalLayer.setVisibility(GONE);
                        if (callback != null) {
                            callback.onSwitchAccount(pid);
                        }
                    }
                });

                LinearLayout txtCol = new LinearLayout(ctx);
                txtCol.setOrientation(LinearLayout.VERTICAL);
                txtCol.addView(makeText(ctx, plabel, 12.5f, isCurrent ? COL_GREEN_BRIGHT : COL_TEXT_MAIN, true));
                txtCol.addView(makeText(ctx, pid, 9.5f, COL_TEXT_SUB, false));
                row.addView(txtCol, new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f));

                if (isCurrent) {
                    row.addView(makeBadgePill(ctx, isZh ? "当前使用" : "ACTIVE",
                            COL_GREEN_BRIGHT, 0xCC0A1C19, COL_GREEN_BRIGHT));
                }

                // Soft-delete (hide) button for non-main alt profiles.
                if (pid != null && !"prog_main".equals(pid)) {
                    TextView btnHide = makeText(ctx, isZh ? "隐藏" : "HIDE", 10f, 0xFFF87171, true);
                    btnHide.setPadding(dp(9), dp(4), dp(9), dp(4));
                    btnHide.setBackground(new CyberHudFrameDrawable(
                            0xCC2A0D10, 0xCC3B1217, 0xAAEF4444, dp(5), dp(5), dp(5), dp(5), false, false));
                    btnHide.setClickable(true);
                    btnHide.setOnClickListener(new OnClickListener() {
                        @Override
                        public void onClick(View v) {
                            showConfirmHideAccountDialog(pid, plabel);
                        }
                    });
                    LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(
                            LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
                    hLp.leftMargin = dp(8);
                    row.addView(btnHide, hLp);
                }

                LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(
                        LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
                rLp.bottomMargin = dp(7);
                list.addView(row, rLp);
            }
        }
        sv.addView(list);
        LinearLayout.LayoutParams svLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, dp(190));
        box.addView(sv, svLp);

        LinearLayout btnRow = new LinearLayout(ctx);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);
        LinearLayout.LayoutParams brLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        brLp.topMargin = dp(10);

        TextView btnClose = makeText(ctx, isZh ? "关闭" : "CLOSE", 11.5f, COL_TEXT_MAIN, true);
        btnClose.setGravity(Gravity.CENTER);
        btnClose.setPadding(dp(18), dp(7), dp(18), dp(7));
        btnClose.setBackground(new CyberHudFrameDrawable(
                0xE6142530, 0xE61B3140, 0x8838BDF8, dp(6), dp(6), dp(6), dp(6), false, false));
        btnClose.setClickable(true);
        btnClose.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                modalLayer.setVisibility(GONE);
            }
        });
        btnRow.addView(btnClose);
        box.addView(btnRow, brLp);

        FrameLayout.LayoutParams boxLp = new FrameLayout.LayoutParams(dp(420), LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        modalLayer.addView(box, boxLp);
        modalLayer.setVisibility(VISIBLE);
    }

    /** 3.6. 软删除（隐藏）小号二次确认弹窗 */
    private void showConfirmHideAccountDialog(final String pid, final String plabel) {
        final Context ctx = getContext();
        modalLayer.removeAllViews();

        LinearLayout box = new LinearLayout(ctx);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(14), dp(16), dp(14));
        box.setBackground(new CyberHudFrameDrawable(
                0xF71A0C10, 0xF7241016, 0xFFEF4444, dp(10), dp(10), dp(10), dp(10), true, true));
        box.setClickable(true);

        box.addView(makeText(ctx,
                isZh ? "确认隐藏该小号？" : "HIDE THIS ALT PROFILE?",
                13, 0xFFF87171, true));
        TextView tvMsg = makeText(ctx,
                isZh
                        ? ("将隐藏「" + plabel + "」(" + pid + ")。\n\n• 不会删除实际存档文件，只是加入隐藏标记\n• 如需恢复，删掉 tftf/profiles/" + pid + "/hidden.txt 即可")
                        : ("Hide \"" + plabel + "\" (" + pid + ").\n\n• Save data is preserved on disk\n• Delete tftf/profiles/" + pid + "/hidden.txt to restore"),
                10.5f, COL_TEXT_SUB, false);
        LinearLayout.LayoutParams msgLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        msgLp.topMargin = dp(8);
        msgLp.bottomMargin = dp(12);
        box.addView(tvMsg, msgLp);

        LinearLayout btnRow = new LinearLayout(ctx);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);

        TextView btnCancel = makeText(ctx, isZh ? "取消" : "CANCEL", 11.5f, COL_TEXT_MAIN, true);
        btnCancel.setGravity(Gravity.CENTER);
        btnCancel.setPadding(dp(16), dp(7), dp(16), dp(7));
        btnCancel.setBackground(new CyberHudFrameDrawable(
                0xE6142530, 0xE61B3140, 0x8838BDF8, dp(6), dp(6), dp(6), dp(6), false, false));
        btnCancel.setClickable(true);
        btnCancel.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                showSwitchAccountDialog();
            }
        });
        btnRow.addView(btnCancel);

        TextView btnConfirm = makeText(ctx, isZh ? "确认隐藏" : "HIDE", 11.5f, 0xFFFFFFFF, true);
        btnConfirm.setGravity(Gravity.CENTER);
        btnConfirm.setPadding(dp(16), dp(7), dp(16), dp(7));
        btnConfirm.setBackground(new CyberHudFrameDrawable(
                0xE67F1D1D, 0xE6991B1B, 0xFFEF4444, dp(6), dp(6), dp(6), dp(6), false, false));
        btnConfirm.setClickable(true);
        btnConfirm.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                if (callback != null) {
                    callback.onHideAltAccount(pid);
                }
                showSwitchAccountDialog();
            }
        });
        LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        cLp.leftMargin = dp(10);
        btnRow.addView(btnConfirm, cLp);

        box.addView(btnRow, new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT));
        modalLayer.addView(box, new FrameLayout.LayoutParams(dp(400), LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        modalLayer.setVisibility(VISIBLE);
    }

    /** 4. JSON 配置预览弹窗 */
    private void showJsonPreviewModal() {
        final Context ctx = getContext();
        modalLayer.removeAllViews();

        LinearLayout box = new LinearLayout(ctx);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(12), dp(16), dp(12));
        box.setBackground(new CyberHudFrameDrawable(
                0xF7091220, 0xF70D1B30, COL_CYAN, dp(10), dp(10), dp(10), dp(10), true, true));
        box.setClickable(true);

        box.addView(makeText(ctx, "/data/data/com.kabam.bigrobot/files/user_settings.json", 11, COL_CYAN_BRIGHT, true));

        ScrollView sv = new ScrollView(ctx);
        sv.setBackgroundColor(0xFF040810);
        sv.setPadding(dp(10), dp(8), dp(10), dp(8));
        TextView tvJson = makeText(ctx, config.toJsonString(), 10, COL_GREEN_BRIGHT, false);
        tvJson.setTypeface(Typeface.MONOSPACE);
        tvJson.setTextIsSelectable(true);
        sv.addView(tvJson);

        LinearLayout.LayoutParams svLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, 0, 1.0f);
        svLp.topMargin = dp(8);
        svLp.bottomMargin = dp(8);
        box.addView(sv, svLp);

        TextView btnClose = makeText(ctx, isZh ? "关闭预览" : "Close", 11, COL_TEXT_MAIN, true);
        btnClose.setPadding(dp(18), dp(6), dp(18), dp(6));
        btnClose.setBackground(new CyberHudFrameDrawable(
                0xCC13233A, 0xCC1B3152, COL_CYAN, dp(5), dp(5), dp(5), dp(5), false, false));
        btnClose.setClickable(true);
        btnClose.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                closeModal();
            }
        });
        LinearLayout.LayoutParams closeLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        closeLp.gravity = Gravity.END;
        box.addView(btnClose, closeLp);

        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                (int) (getResources().getDisplayMetrics().widthPixels * 0.72f),
                (int) (getResources().getDisplayMetrics().heightPixels * 0.78f),
                Gravity.CENTER);
        modalLayer.addView(box, lp);
        modalLayer.setVisibility(View.VISIBLE);
    }

    /** 5. 社区声明与项目说明弹窗 */
    private void showCommunityInfoModal() {
        final Context ctx = getContext();
        modalLayer.removeAllViews();

        LinearLayout box = new LinearLayout(ctx);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(18), dp(14), dp(18), dp(14));
        box.setBackground(new CyberHudFrameDrawable(
                0xF7091220, 0xF70D1B30, COL_AMBER, dp(10), dp(10), dp(10), dp(10), true, true));
        box.setClickable(true);

        box.addView(makeText(ctx, isZh ? "项目说明与社区声明" : "Project Info & Community Notice", 14, COL_AMBER, true));

        String body = isZh
                ? "1. 纪念版定位：本项目为《变形金刚：百炼为战》离线纪念版，全程无需联网；所有机器人均为满级直接拥有，无需开启水晶，无账号及养成成长体系。\n\n"
                + "2. 社区分享规范：本版本由玩家社区免费维护与分享。欢迎非商业转载，但请保留原始贡献者署名及项目发布来源。禁止冒用开发者身份或将本项目修改成果宣称为个人原创。\n\n"
                + "3. 版权与开发方式：原版游戏内容版权归原版权方所有；第三方模型与模具归相关厂商及个人作者所有，本项目仅作个人测试与研究用途，开发重构过程使用了 AI 大模型与智能体辅助完成。"
                : "1. Offline Tribute: Standalone offline edition with all bots unlocked at max level out of the box.\n\n"
                + "2. Redistribution: Maintained free by the community. Non-commercial sharing welcome with original credits preserved.\n\n"
                + "3. Copyright & Dev: Original game assets belong to their respective copyright holders. Developed with AI coding agents for personal testing.";

        TextView tvBody = makeText(ctx, body, 11, COL_TEXT_MAIN, false);
        tvBody.setLineSpacing(dp(3), 1.0f);
        LinearLayout.LayoutParams bLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        bLp.topMargin = dp(10);
        bLp.bottomMargin = dp(12);
        box.addView(tvBody, bLp);

        TextView btnOk = makeText(ctx, isZh ? "我已知晓" : "Got It", 11, COL_TEXT_MAIN, true);
        btnOk.setPadding(dp(20), dp(6), dp(20), dp(6));
        btnOk.setBackground(new CyberHudFrameDrawable(
                0xCC1E293B, 0xCC334155, COL_AMBER, dp(5), dp(5), dp(5), dp(5), false, false));
        btnOk.setClickable(true);
        btnOk.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                closeModal();
            }
        });
        LinearLayout.LayoutParams okLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        okLp.gravity = Gravity.END;
        box.addView(btnOk, okLp);

        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                (int) (getResources().getDisplayMetrics().widthPixels * 0.72f),
                LayoutParams.WRAP_CONTENT,
                Gravity.CENTER);
        modalLayer.addView(box, lp);
        modalLayer.setVisibility(View.VISIBLE);
    }

    private void showInputHudModal(String title, String subtitle, String initialValue, final OnInputConfirmListener listener) {
        final Context ctx = getContext();
        modalLayer.removeAllViews();

        LinearLayout box = new LinearLayout(ctx);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(18), dp(14), dp(18), dp(14));
        box.setBackground(new CyberHudFrameDrawable(
                0xF7091220, 0xF70D1B30, COL_CYAN, dp(10), dp(10), dp(10), dp(10), true, true));
        box.setClickable(true);

        box.addView(makeText(ctx, title, 14, COL_CYAN_BRIGHT, true));
        TextView tvSub = makeText(ctx, subtitle, 10, COL_TEXT_SUB, false);
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        subLp.topMargin = dp(3);
        box.addView(tvSub, subLp);

        final EditText editText = new EditText(ctx);
        editText.setText(initialValue);
        editText.setSelection(initialValue.length());
        editText.setSingleLine(true);
        editText.setTextColor(COL_CYAN_BRIGHT);
        editText.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13);
        editText.setPadding(dp(12), dp(8), dp(12), dp(8));
        editText.setBackground(new CyberHudFrameDrawable(
                0xFF050B14, 0xFF091426, COL_CYAN, dp(6), dp(6), dp(6), dp(6), false, false));
        editText.setFilters(new InputFilter[]{
                new InputFilter() {
                    @Override
                    public CharSequence filter(CharSequence source, int start, int end, Spanned dest, int dstart, int dend) {
                        for (int i = start; i < end; i++) {
                            char c = source.charAt(i);
                            if (c == '\n' || c == '\r' || c == '\t' || c == '"' || c == '\'' || c == '\\') {
                                return "";
                            }
                        }
                        return null;
                    }
                }
        });
        LinearLayout.LayoutParams edLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        edLp.topMargin = dp(10);
        edLp.bottomMargin = dp(12);
        box.addView(editText, edLp);

        LinearLayout btnRow = new LinearLayout(ctx);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);

        TextView btnCancel = makeText(ctx, isZh ? "取消" : "Cancel", 11, COL_TEXT_SUB, true);
        btnCancel.setPadding(dp(16), dp(6), dp(16), dp(6));
        btnCancel.setBackground(new CyberHudFrameDrawable(
                0xCC13233A, 0xCC13233A, 0x6694A3B8, dp(5), dp(5), dp(5), dp(5), false, false));
        btnCancel.setClickable(true);
        btnCancel.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                hideSoftKeyboard(editText);
                closeModal();
            }
        });
        btnRow.addView(btnCancel);

        TextView btnConfirm = makeText(ctx, isZh ? "确认应用" : "Confirm", 11, COL_TEXT_MAIN, true);
        btnConfirm.setPadding(dp(18), dp(6), dp(18), dp(6));
        btnConfirm.setBackground(new CyberHudFrameDrawable(
                COL_CYAN_BTN_START, COL_CYAN_BTN_END, COL_CYAN_BRIGHT,
                dp(5), dp(5), dp(5), dp(5), false, true));
        btnConfirm.setClickable(true);
        btnConfirm.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                hideSoftKeyboard(editText);
                String val = editText.getText().toString();
                closeModal();
                listener.onConfirm(val);
            }
        });
        LinearLayout.LayoutParams okLp = new LinearLayout.LayoutParams(
                LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        okLp.leftMargin = dp(10);
        btnRow.addView(btnConfirm, okLp);

        box.addView(btnRow);

        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                (int) (getResources().getDisplayMetrics().widthPixels * 0.56f),
                LayoutParams.WRAP_CONTENT,
                Gravity.CENTER);
        modalLayer.addView(box, lp);
        modalLayer.setVisibility(View.VISIBLE);
    }

    private void closeModal() {
        if (modalLayer != null) {
            modalLayer.removeAllViews();
            modalLayer.setVisibility(View.GONE);
        }
    }

    // ==================== 内部 UI 构建辅助方法 ====================

    private interface OnSegmentSelectListener {
        void onSelect(int index);
    }

    private interface OnToggleListener {
        void onToggle(boolean checked);
    }

    private interface OnInputConfirmListener {
        void onConfirm(String input);
    }

    private View makeSegmentSelector(final Context ctx, String label, final String[] options,
                                     int initialIndex, final int accentColor,
                                     final OnSegmentSelectListener listener) {
        LinearLayout card = new LinearLayout(ctx);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(10), dp(7), dp(10), dp(7));
        card.setBackground(new CyberHudFrameDrawable(
                0xCC0D1829, 0xCC0D1829, 0x4438BDF8, dp(6), dp(6), dp(6), dp(6), false, false));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        cardLp.bottomMargin = dp(6);
        card.setLayoutParams(cardLp);

        TextView tvLabel = makeText(ctx, label, 11, COL_TEXT_MAIN, true);
        card.addView(tvLabel);

        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        rowLp.topMargin = dp(5);

        final List<TextView> pills = new ArrayList<TextView>();
        for (int i = 0; i < options.length; i++) {
            final int idx = i;
            TextView pill = makeText(ctx, options[i], 10, COL_TEXT_SUB, i == initialIndex);
            pill.setGravity(Gravity.CENTER);
            pill.setPadding(dp(6), dp(6), dp(6), dp(6));
            applySegmentPillStyle(pill, i == initialIndex, accentColor);
            pill.setClickable(true);
            pill.setOnClickListener(new OnClickListener() {
                @Override
                public void onClick(View v) {
                    for (int j = 0; j < pills.size(); j++) {
                        applySegmentPillStyle(pills.get(j), j == idx, accentColor);
                    }
                    listener.onSelect(idx);
                }
            });
            pills.add(pill);
            LinearLayout.LayoutParams pLp = new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f);
            if (i > 0) pLp.leftMargin = dp(6);
            row.addView(pill, pLp);
        }

        card.addView(row, rowLp);
        return card;
    }

    private void applySegmentPillStyle(TextView pill, boolean active, int accentColor) {
        pill.setTextColor(active ? COL_TEXT_MAIN : COL_TEXT_SUB);
        pill.setTypeface(Typeface.DEFAULT, active ? Typeface.BOLD : Typeface.NORMAL);
        int fill = active ? ((accentColor & 0x00FFFFFF) | 0x44000000) : 0xFF08101E;
        int border = active ? accentColor : 0x44334155;
        pill.setBackground(new CyberHudFrameDrawable(
                fill, fill, border, dp(4), dp(4), dp(4), dp(4), false, active));
    }

    private View makeHudSwitchRow(Context ctx, String label, boolean initialState,
                                  final int accentColor, final OnToggleListener listener) {
        final boolean[] state = new boolean[]{initialState};

        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(10), dp(7), dp(10), dp(7));
        row.setBackground(new CyberHudFrameDrawable(
                0xCC0D1829, 0xCC0D1829, 0x4438BDF8, dp(6), dp(6), dp(6), dp(6), false, false));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(6);
        row.setLayoutParams(lp);

        TextView tv = makeText(ctx, label, 10, COL_TEXT_MAIN, false);
        row.addView(tv, new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1.0f));

        final TextView badge = makeText(ctx, state[0] ? "ON" : "OFF", 10, COL_TEXT_MAIN, true);
        badge.setGravity(Gravity.CENTER);
        badge.setPadding(dp(10), dp(3), dp(10), dp(3));
        applySwitchBadgeStyle(badge, state[0], accentColor);
        row.addView(badge);

        row.setClickable(true);
        row.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View v) {
                state[0] = !state[0];
                badge.setText(state[0] ? "ON" : "OFF");
                applySwitchBadgeStyle(badge, state[0], accentColor);
                listener.onToggle(state[0]);
            }
        });

        return row;
    }

    private void applySwitchBadgeStyle(TextView badge, boolean on, int accentColor) {
        badge.setTextColor(on ? COL_TEXT_MAIN : COL_TEXT_DIM);
        int fill = on ? ((accentColor & 0x00FFFFFF) | 0x55000000) : 0xFF0A111F;
        int border = on ? accentColor : 0x55475569;
        badge.setBackground(new CyberHudFrameDrawable(
                fill, fill, border, dp(4), dp(4), dp(4), dp(4), false, on));
    }

    private TextView makeTabChip(Context ctx, String text, boolean active) {
        TextView tv = makeText(ctx, text, 11, COL_TEXT_MAIN, active);
        tv.setPadding(dp(12), dp(4), dp(12), dp(4));
        tv.setClickable(true);
        updateTabChipStyle(tv, active);
        return tv;
    }

    private void updateTabChipStyle(TextView tv, boolean active) {
        tv.setTextColor(active ? COL_CYAN_BRIGHT : COL_TEXT_SUB);
        tv.setBackground(new CyberHudFrameDrawable(
                active ? 0x3338BDF8 : 0xFF08101E,
                active ? 0x3338BDF8 : 0xFF08101E,
                active ? COL_CYAN : 0x44334155,
                dp(5), dp(5), dp(5), dp(5), false, active));
    }

    private TextView makeBadgePill(Context ctx, String text, int textColor, int fillColor, int borderColor) {
        TextView tv = makeText(ctx, text, 10, textColor, true);
        tv.setPadding(dp(9), dp(3), dp(9), dp(3));
        tv.setBackground(new CyberHudFrameDrawable(
                fillColor, fillColor, borderColor, dp(4), dp(4), dp(4), dp(4), false, false));
        return tv;
    }

    private TextView makeText(Context ctx, String text, float dpSize, int color, boolean bold) {
        TextView tv = new TextView(ctx);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, dpSize);
        tv.setTextColor(color);
        if (bold) {
            tv.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        }
        return tv;
    }

    private void refreshCommanderLabel() {
        if (tvCommanderTop != null) {
            String prefix = isZh ? "指挥官代号: " : "Commander: ";
            String editTag = isZh ? "  |  ✎ 改名" : "  |  ✎ Edit";
            tvCommanderTop.setText(prefix + config.commanderName + editTag);
        }
    }

    private void updateCountdownText() {
        if (tvCountdownMain == null || tvCountdownSub == null) return;
        if (isCountdownPaused) {
            tvCountdownMain.setTextColor(COL_AMBER);
            tvCountdownMain.setText(isZh
                    ? "[ ⏸ 倒计时已暂停 | 点击恢复自动启动 ]"
                    : "[ ⏸ COUNTDOWN PAUSED | TAP TO RESUME ]");
        } else {
            tvCountdownMain.setTextColor(COL_CYAN_BRIGHT);
            tvCountdownMain.setText(isZh
                    ? "[ ⏳ " + countdownSeconds + "s 后自动进入方舟 | 轻触屏幕暂停 ]"
                    : "[ ⏳ AUTO-LAUNCHING IN " + countdownSeconds + "s | TAP ANYWHERE TO PAUSE ]");
        }
        tvCountdownSub.setText(isZh
                ? "请选择版本或账号进入方舟"
                : "Select edition or profile to enter the Ark");
    }

    private void updateSystemStatus() {
        if (tvClock != null) {
            SimpleDateFormat sdf = new SimpleDateFormat("HH:mm", Locale.getDefault());
            tvClock.setText(sdf.format(new Date()));
        }
        if (tvBattery != null) {
            try {
                Intent batIntent = getContext().registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
                if (batIntent != null) {
                    int level = batIntent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                    int scale = batIntent.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
                    if (level >= 0 && scale > 0) {
                        int pct = Math.round((level * 100f) / scale);
                        tvBattery.setText(pct + "%");
                    }
                }
            } catch (Exception ignored) {
            }
        }
    }

    @Override
    public boolean dispatchTouchEvent(android.view.MotionEvent ev) {
        if (ev != null && ev.getActionMasked() == android.view.MotionEvent.ACTION_DOWN && !isCountdownPaused) {
            boolean hitCountdownChip = false;
            if (tvCountdownMain != null && tvCountdownMain.getParent() instanceof View) {
                View chip = (View) tvCountdownMain.getParent();
                int[] loc = new int[2];
                chip.getLocationOnScreen(loc);
                float rx = ev.getRawX();
                float ry = ev.getRawY();
                hitCountdownChip = (rx >= loc[0] && rx <= loc[0] + chip.getWidth()
                        && ry >= loc[1] && ry <= loc[1] + chip.getHeight());
            }
            if (!hitCountdownChip) {
                pauseIfRunning();
            }
        }
        return super.dispatchTouchEvent(ev);
    }

    private void pauseIfRunning() {
        if (!isCountdownPaused) {
            toggleCountdownPause();
        }
    }

    private void notifyConfigChanged() {
        if (callback != null) {
            callback.onConfigSaved(config.toJsonString());
        }
    }

    private void rebuildEntireView() {
        removeAllViews();
        initRootLayout(getContext());
        updateSystemStatus();
    }

    private void hideSoftKeyboard(View view) {
        try {
            InputMethodManager imm = (InputMethodManager) getContext().getSystemService(Activity.INPUT_METHOD_SERVICE);
            if (imm != null) {
                imm.hideSoftInputFromWindow(view.getWindowToken(), 0);
            }
        } catch (Exception ignored) {
        }
    }

    private static String trimToMaxUnits(String str, int maxUnits) {
        int units = 0;
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < str.length(); i++) {
            char ch = str.charAt(i);
            int u = (ch > 127) ? 2 : 1;
            if (units + u > maxUnits) break;
            units += u;
            sb.append(ch);
        }
        return sb.toString();
    }

    private int dp(float val) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, val, getResources().getDisplayMetrics()));
    }

    // ==================== 1. 全局六边形 + 电路板矢量背景 Drawable ====================

    private class CyberBackgroundDrawable extends Drawable {
        private final Paint bgPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint hexPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pcbLinePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pcbNodeFillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path cachedHexPath = new Path();
        private final Path cachedPcbPath = new Path();
        private int lastW = -1;
        private int lastH = -1;

        CyberBackgroundDrawable() {
            hexPaint.setStyle(Paint.Style.STROKE);
            hexPaint.setStrokeWidth(dp(1));
            hexPaint.setColor(0x1438BDF8);

            pcbLinePaint.setStyle(Paint.Style.STROKE);
            pcbLinePaint.setStrokeWidth(dp(1.2f));
            pcbLinePaint.setColor(0x2838BDF8);

            pcbNodeFillPaint.setStyle(Paint.Style.FILL);
            pcbNodeFillPaint.setColor(0xFF070E1A);
        }

        private void rebuildGeometry(int w, int h) {
            lastW = w;
            lastH = h;

            bgPaint.setShader(new LinearGradient(
                    0, 0, w, h,
                    new int[]{COL_BG_TOP, 0xFF081120, COL_BG_BOTTOM},
                    new float[]{0f, 0.5f, 1f},
                    Shader.TileMode.CLAMP));

            glowPaint.setShader(new RadialGradient(
                    w * 0.5f, h * 0.45f, Math.max(w, h) * 0.6f,
                    new int[]{0x1A0284C7, 0x0C10B981, 0x00050A12},
                    new float[]{0f, 0.55f, 1f},
                    Shader.TileMode.CLAMP));

            // 生成六边形蜂巢网格路径
            cachedHexPath.reset();
            float r = dp(24);
            float dx = (float) (r * 1.5);
            float dy = (float) (r * Math.sqrt(3.0));
            int cols = (int) (w / dx) + 2;
            int rows = (int) (h / dy) + 2;

            for (int col = 0; col < cols; col++) {
                for (int row = 0; row < rows; row++) {
                    float cx = col * dx;
                    float cy = row * dy + ((col % 2 == 1) ? dy * 0.5f : 0f);
                    for (int k = 0; k < 6; k++) {
                        double angle = Math.PI / 3.0 * k;
                        float px = (float) (cx + r * Math.cos(angle));
                        float py = (float) (cy + r * Math.sin(angle));
                        if (k == 0) cachedHexPath.moveTo(px, py);
                        else cachedHexPath.lineTo(px, py);
                    }
                    cachedHexPath.close();
                }
            }

            // 生成左右边缘 PCB 电路板走线
            cachedPcbPath.reset();
            float m = dp(10);
            // 左上走线
            cachedPcbPath.moveTo(0, h * 0.22f);
            cachedPcbPath.lineTo(m * 3, h * 0.22f);
            cachedPcbPath.lineTo(m * 5, h * 0.28f);
            cachedPcbPath.lineTo(m * 5, h * 0.42f);

            // 左下走线
            cachedPcbPath.moveTo(0, h * 0.78f);
            cachedPcbPath.lineTo(m * 2.5f, h * 0.78f);
            cachedPcbPath.lineTo(m * 4.5f, h * 0.70f);
            cachedPcbPath.lineTo(m * 4.5f, h * 0.56f);

            // 右上走线
            cachedPcbPath.moveTo(w, h * 0.26f);
            cachedPcbPath.lineTo(w - m * 3, h * 0.26f);
            cachedPcbPath.lineTo(w - m * 5, h * 0.34f);
            cachedPcbPath.lineTo(w - m * 5, h * 0.46f);

            // 右下走线
            cachedPcbPath.moveTo(w, h * 0.74f);
            cachedPcbPath.lineTo(w - m * 2.8f, h * 0.74f);
            cachedPcbPath.lineTo(w - m * 4.8f, h * 0.65f);
            cachedPcbPath.lineTo(w - m * 4.8f, h * 0.52f);
        }

        @Override
        public void draw(Canvas canvas) {
            Rect b = getBounds();
            int w = b.width();
            int h = b.height();
            if (w <= 0 || h <= 0) return;
            if (w != lastW || h != lastH) {
                rebuildGeometry(w, h);
            }

            canvas.drawRect(0, 0, w, h, bgPaint);
            canvas.drawRect(0, 0, w, h, glowPaint);
            canvas.drawPath(cachedHexPath, hexPaint);
            canvas.drawPath(cachedPcbPath, pcbLinePaint);

            // 顶部斜切金属 HUD 顶栏装饰条
            Paint headerBarPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
            headerBarPaint.setShader(new LinearGradient(0, 0, 0, dp(36), 0xEE1A293D, 0xCC0A1320, Shader.TileMode.CLAMP));
            Path barPath = new Path();
            barPath.moveTo(0, 0);
            barPath.lineTo(w, 0);
            barPath.lineTo(w, dp(34));
            barPath.lineTo(w * 0.68f, dp(34));
            barPath.lineTo(w * 0.65f, dp(16));
            barPath.lineTo(w * 0.35f, dp(16));
            barPath.lineTo(w * 0.32f, dp(34));
            barPath.lineTo(0, dp(34));
            barPath.close();
            canvas.drawPath(barPath, headerBarPaint);

            Paint barEdge = new Paint(Paint.ANTI_ALIAS_FLAG);
            barEdge.setStyle(Paint.Style.STROKE);
            barEdge.setStrokeWidth(dp(1.2f));
            barEdge.setColor(0x9964748B);
            canvas.drawPath(barPath, barEdge);

            // 绘制电路板端点焊盘圆圈
            float m = dp(10);
            float nodeR = dp(3);
            drawPcbNode(canvas, m * 5, h * 0.42f, nodeR);
            drawPcbNode(canvas, m * 4.5f, h * 0.56f, nodeR);
            drawPcbNode(canvas, w - m * 5, h * 0.46f, nodeR);
            drawPcbNode(canvas, w - m * 4.8f, h * 0.52f, nodeR);
        }

        private void drawPcbNode(Canvas canvas, float cx, float cy, float r) {
            canvas.drawCircle(cx, cy, r, pcbNodeFillPaint);
            canvas.drawCircle(cx, cy, r, pcbLinePaint);
        }

        @Override
        public void setAlpha(int alpha) {
        }

        @Override
        public void setColorFilter(ColorFilter colorFilter) {
        }

        @Override
        public int getOpacity() {
            return PixelFormat.OPAQUE;
        }
    }

    private class GradientDividerDrawable extends Drawable {
        private final int accentColor;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

        GradientDividerDrawable(int accentColor) {
            this.accentColor = accentColor;
        }

        @Override
        public void draw(Canvas canvas) {
            Rect b = getBounds();
            if (b.width() <= 0 || b.height() <= 0) return;
            int rgb = accentColor & 0x00FFFFFF;
            paint.setShader(new LinearGradient(0, 0, b.width(), 0,
                    new int[]{rgb | 0xDD000000, rgb | 0x66000000, rgb | 0x11000000},
                    new float[]{0f, 0.55f, 1f}, Shader.TileMode.CLAMP));
            canvas.drawRect(b, paint);
        }

        @Override public void setAlpha(int alpha) {}
        @Override public void setColorFilter(ColorFilter colorFilter) {}
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    // ==================== 2. 机甲切角与霓虹发光边框 Drawable ====================

    private class CyberHudFrameDrawable extends Drawable {
        private final int colorStart;
        private final int colorEnd;
        private final int borderColor;
        private final float cutTL;
        private final float cutTR;
        private final float cutBR;
        private final float cutBL;
        private final boolean drawTechHashes;
        private final boolean strongGlow;

        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint outerGlowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint midGlowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint borderPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint innerLinePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint hashPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        private final Path outerPath = new Path();
        private final Path innerPath = new Path();
        private boolean isPressed = false;
        private int lastW = -1;
        private int lastH = -1;
        private boolean lastPressed = false;
        private Bitmap cachedBmp = null;

        CyberHudFrameDrawable(int colorStart, int colorEnd, int borderColor,
                              float cutTL, float cutTR, float cutBR, float cutBL,
                              boolean drawTechHashes, boolean strongGlow) {
            this.colorStart = colorStart;
            this.colorEnd = colorEnd;
            this.borderColor = borderColor;
            this.cutTL = cutTL;
            this.cutTR = cutTR;
            this.cutBR = cutBR;
            this.cutBL = cutBL;
            this.drawTechHashes = drawTechHashes;
            this.strongGlow = strongGlow;

            outerGlowPaint.setStyle(Paint.Style.STROKE);
            outerGlowPaint.setStrokeWidth(dp(strongGlow ? 7f : 4f));
            outerGlowPaint.setStrokeJoin(Paint.Join.MITER);

            midGlowPaint.setStyle(Paint.Style.STROKE);
            midGlowPaint.setStrokeWidth(dp(strongGlow ? 3.5f : 2f));
            midGlowPaint.setStrokeJoin(Paint.Join.MITER);

            borderPaint.setStyle(Paint.Style.STROKE);
            borderPaint.setStrokeWidth(dp(strongGlow ? 1.6f : 1.1f));
            borderPaint.setStrokeJoin(Paint.Join.MITER);

            innerLinePaint.setStyle(Paint.Style.STROKE);
            innerLinePaint.setStrokeWidth(dp(0.8f));

            hashPaint.setStyle(Paint.Style.STROKE);
            hashPaint.setStrokeWidth(dp(2.0f));
        }

        private void buildChamferPath(Path path, float left, float top, float right, float bottom,
                                      float cTL, float cTR, float cBR, float cBL) {
            path.reset();
            path.moveTo(left + cTL, top);
            path.lineTo(right - cTR, top);
            path.lineTo(right, top + cTR);
            path.lineTo(right, bottom - cBR);
            path.lineTo(right - cBR, bottom);
            path.lineTo(left + cBL, bottom);
            path.lineTo(left, bottom - cBL);
            path.lineTo(left, top + cTL);
            path.close();
        }

        @Override
        public void draw(Canvas canvas) {
            Rect b = getBounds();
            int w = b.width();
            int h = b.height();
            if (w <= 0 || h <= 0) return;

            if (cachedBmp == null || w != lastW || h != lastH || isPressed != lastPressed) {
                lastW = w;
                lastH = h;
                lastPressed = isPressed;
                if (cachedBmp != null && !cachedBmp.isRecycled()) {
                    cachedBmp.recycle();
                }
                cachedBmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
                Canvas c = new Canvas(cachedBmp);
                renderFrame(c, w, h);
            }
            canvas.drawBitmap(cachedBmp, b.left, b.top, null);
        }

        private void renderFrame(Canvas canvas, int w, int h) {
            float pad = dp(strongGlow ? 5.5f : 2.0f);
            fillPaint.setShader(new LinearGradient(
                    0, 0, w, h, colorStart, colorEnd, Shader.TileMode.CLAMP));
            buildChamferPath(outerPath, pad, pad, w - pad, h - pad, cutTL, cutTR, cutBR, cutBL);
            float inPad = pad + dp(3.5f);
            buildChamferPath(innerPath, inPad, inPad, w - inPad, h - inPad,
                    Math.max(0, cutTL - dp(2)), Math.max(0, cutTR - dp(2)),
                    Math.max(0, cutBR - dp(2)), Math.max(0, cutBL - dp(2)));

            int rgb = borderColor & 0x00FFFFFF;

            if (drawTechHashes) {
                // 1. 填充渐变底色
                canvas.drawPath(outerPath, fillPaint);

                // 2. 拉丝金属灰外装甲框
                Paint metalBezel = new Paint(Paint.ANTI_ALIAS_FLAG);
                metalBezel.setStyle(Paint.Style.STROKE);
                metalBezel.setStrokeWidth(dp(3.2f));
                metalBezel.setStrokeJoin(Paint.Join.MITER);
                metalBezel.setShader(new LinearGradient(0, 0, 0, h,
                        new int[]{0xFF94A3B8, 0xFF334155, 0xFF475569, 0xFF64748B},
                        new float[]{0f, 0.35f, 0.7f, 1f}, Shader.TileMode.CLAMP));
                canvas.drawPath(outerPath, metalBezel);

                borderPaint.setColor(0xBBCBD5E1);
                borderPaint.setStrokeWidth(dp(0.8f));
                canvas.drawPath(outerPath, borderPaint);

                // 3. 真实高斯模糊内层霓虹柔光 + 清晰核心线（无任何台阶断层）
                Paint softGlow = new Paint(Paint.ANTI_ALIAS_FLAG);
                softGlow.setStyle(Paint.Style.STROKE);
                softGlow.setStrokeWidth(dp(3.0f));
                softGlow.setStrokeJoin(Paint.Join.MITER);
                softGlow.setColor(rgb | 0xAA000000);
                softGlow.setMaskFilter(new BlurMaskFilter(dp(4.5f), BlurMaskFilter.Blur.NORMAL));
                canvas.drawPath(innerPath, softGlow);

                innerLinePaint.setColor(rgb | 0xDD000000);
                innerLinePaint.setStrokeWidth(dp(1.1f));
                canvas.drawPath(innerPath, innerLinePaint);

                // 顶部中央柔和灯带
                Paint topGlow = new Paint(Paint.ANTI_ALIAS_FLAG);
                topGlow.setShader(new LinearGradient(w * 0.2f, 0, w * 0.8f, 0,
                        new int[]{rgb, rgb | 0xEE000000, rgb},
                        new float[]{0f, 0.5f, 1f}, Shader.TileMode.CLAMP));
                topGlow.setMaskFilter(new BlurMaskFilter(dp(2.5f), BlurMaskFilter.Blur.NORMAL));
                canvas.drawRect(w * 0.22f, pad + dp(2.5f), w * 0.78f, pad + dp(4.5f), topGlow);

                // 卡片右侧细腻半透明电路装饰
                Paint cardPcb = new Paint(Paint.ANTI_ALIAS_FLAG);
                cardPcb.setStyle(Paint.Style.STROKE);
                cardPcb.setStrokeWidth(dp(1.0f));
                cardPcb.setColor(rgb | 0x2E000000);
                float rx = w - dp(14);
                canvas.drawLine(rx, h * 0.22f, rx - dp(26), h * 0.22f, cardPcb);
                canvas.drawLine(rx - dp(26), h * 0.22f, rx - dp(38), h * 0.34f, cardPcb);
                canvas.drawCircle(rx - dp(38), h * 0.34f, dp(2.2f), cardPcb);
                canvas.drawLine(rx, h * 0.76f, rx - dp(20), h * 0.76f, cardPcb);
                canvas.drawLine(rx - dp(20), h * 0.76f, rx - dp(32), h * 0.64f, cardPcb);
                canvas.drawCircle(rx - dp(32), h * 0.64f, dp(2.2f), cardPcb);
            } else {
                // === 霓虹发光主按钮 / 子按钮：真实高斯外发光 + 渐变填充 + 顶部高光 ===
                if (strongGlow) {
                    Paint outerBloom = new Paint(Paint.ANTI_ALIAS_FLAG);
                    outerBloom.setStyle(Paint.Style.STROKE);
                    outerBloom.setStrokeWidth(dp(isPressed ? 4.5f : 3.5f));
                    outerBloom.setStrokeJoin(Paint.Join.MITER);
                    outerBloom.setColor(rgb | (isPressed ? 0xDD000000 : 0xAA000000));
                    outerBloom.setMaskFilter(new BlurMaskFilter(dp(5.0f), BlurMaskFilter.Blur.NORMAL));
                    canvas.drawPath(outerPath, outerBloom);
                }

                canvas.drawPath(outerPath, fillPaint);

                if (isPressed) {
                    Paint pressOverlay = new Paint(Paint.ANTI_ALIAS_FLAG);
                    pressOverlay.setColor(rgb | 0x38000000);
                    canvas.drawPath(outerPath, pressOverlay);
                }

                if (strongGlow) {
                    // 内部柔和内发光边缘
                    Paint innerBloom = new Paint(Paint.ANTI_ALIAS_FLAG);
                    innerBloom.setStyle(Paint.Style.STROKE);
                    innerBloom.setStrokeWidth(dp(2.2f));
                    innerBloom.setStrokeJoin(Paint.Join.MITER);
                    innerBloom.setColor(rgb | 0x66000000);
                    innerBloom.setMaskFilter(new BlurMaskFilter(dp(3.0f), BlurMaskFilter.Blur.INNER));
                    canvas.drawPath(outerPath, innerBloom);
                }

                borderPaint.setColor(isPressed ? 0xFFFFFFFF : borderColor);
                borderPaint.setStrokeWidth(dp(strongGlow ? 1.5f : 1.0f));
                canvas.drawPath(outerPath, borderPaint);

                if (strongGlow) {
                    Paint topSpec = new Paint(Paint.ANTI_ALIAS_FLAG);
                    topSpec.setShader(new LinearGradient(cutTL, 0, w - cutTR, 0,
                            new int[]{0x00FFFFFF, 0x88FFFFFF, 0x00FFFFFF},
                            new float[]{0f, 0.5f, 1f}, Shader.TileMode.CLAMP));
                    canvas.drawRect(pad + cutTL, pad + dp(1.2f), w - pad - cutTR, pad + dp(2.4f), topSpec);
                }
            }
        }

        @Override
        public boolean isStateful() {
            return true;
        }

        @Override
        protected boolean onStateChange(int[] stateSet) {
            boolean pressed = false;
            for (int state : stateSet) {
                if (state == android.R.attr.state_pressed) {
                    pressed = true;
                    break;
                }
            }
            if (pressed != isPressed) {
                isPressed = pressed;
                invalidateSelf();
                return true;
            }
            return false;
        }

        @Override
        public void setAlpha(int alpha) {
        }

        @Override
        public void setColorFilter(ColorFilter colorFilter) {
        }

        @Override
        public int getOpacity() {
            return PixelFormat.TRANSLUCENT;
        }
    }

    // ==================== 3. 纯代码矢量图标 Drawable ====================

    private static class CyberIconDrawable extends Drawable {
        static final int ICON_AUTOBOT = 1;
        static final int ICON_GAMEPAD = 2;
        static final int ICON_SWORDS = 3;
        static final int ICON_GEAR = 4;
        static final int ICON_CHEVRON_DOWN = 5;
        static final int ICON_USER = 6;
        static final int ICON_EDIT = 7;
        static final int ICON_PLUS = 8;
        static final int ICON_REFRESH = 9;
        static final int ICON_TRASH = 10;
        static final int ICON_JSON = 11;
        static final int ICON_WIFI = 12;
        static final int ICON_BATTERY = 13;

        private final int type;
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        CyberIconDrawable(int type, int color) {
            this.type = type;
            strokePaint.setColor(color);
            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setStrokeCap(Paint.Cap.ROUND);
            strokePaint.setStrokeJoin(Paint.Join.ROUND);

            fillPaint.setColor(color);
            fillPaint.setStyle(Paint.Style.FILL);
        }

        @Override
        public void draw(Canvas canvas) {
            Rect b = getBounds();
            float w = b.width();
            float h = b.height();
            if (w <= 0 || h <= 0) return;

            strokePaint.setStrokeWidth(Math.max(1.5f, Math.min(w, h) * 0.1f));

            switch (type) {
                case ICON_AUTOBOT: {
                    // 几何赛博坦面甲徽章
                    Path p = new Path();
                    p.moveTo(w * 0.15f, h * 0.12f);
                    p.lineTo(w * 0.50f, h * 0.22f);
                    p.lineTo(w * 0.85f, h * 0.12f);
                    p.lineTo(w * 0.90f, h * 0.55f);
                    p.lineTo(w * 0.72f, h * 0.88f);
                    p.lineTo(w * 0.50f, h * 0.82f);
                    p.lineTo(w * 0.28f, h * 0.88f);
                    p.lineTo(w * 0.10f, h * 0.55f);
                    p.close();
                    canvas.drawPath(p, strokePaint);
                    // 眼部与额头装甲线
                    canvas.drawLine(w * 0.50f, h * 0.22f, w * 0.50f, h * 0.58f, strokePaint);
                    canvas.drawLine(w * 0.22f, h * 0.44f, w * 0.42f, h * 0.50f, strokePaint);
                    canvas.drawLine(w * 0.78f, h * 0.44f, w * 0.58f, h * 0.50f, strokePaint);
                    canvas.drawLine(w * 0.30f, h * 0.68f, w * 0.70f, h * 0.68f, strokePaint);
                    break;
                }
                case ICON_GAMEPAD: {
                    RectF body = new RectF(w * 0.10f, h * 0.24f, w * 0.90f, h * 0.76f);
                    canvas.drawRoundRect(body, w * 0.22f, h * 0.22f, strokePaint);
                    // 十字键
                    canvas.drawLine(w * 0.25f, h * 0.50f, w * 0.41f, h * 0.50f, strokePaint);
                    canvas.drawLine(w * 0.33f, h * 0.40f, w * 0.33f, h * 0.60f, strokePaint);
                    // 右侧按键圆点
                    float r = w * 0.045f;
                    canvas.drawCircle(w * 0.68f, h * 0.43f, r, fillPaint);
                    canvas.drawCircle(w * 0.68f, h * 0.57f, r, fillPaint);
                    canvas.drawCircle(w * 0.60f, h * 0.50f, r, fillPaint);
                    canvas.drawCircle(w * 0.76f, h * 0.50f, r, fillPaint);
                    break;
                }
                case ICON_SWORDS: {
                    // 交叉双刃
                    canvas.drawLine(w * 0.18f, h * 0.18f, w * 0.82f, h * 0.82f, strokePaint);
                    canvas.drawLine(w * 0.82f, h * 0.18f, w * 0.18f, h * 0.82f, strokePaint);
                    canvas.drawLine(w * 0.16f, h * 0.68f, w * 0.32f, h * 0.84f, strokePaint);
                    canvas.drawLine(w * 0.84f, h * 0.68f, w * 0.68f, h * 0.84f, strokePaint);
                    break;
                }
                case ICON_GEAR: {
                    float cx = w * 0.5f, cy = h * 0.5f;
                    canvas.drawCircle(cx, cy, w * 0.22f, strokePaint);
                    for (int i = 0; i < 8; i++) {
                        double a = Math.PI / 4.0 * i;
                        canvas.drawLine(
                                (float) (cx + w * 0.28f * Math.cos(a)),
                                (float) (cy + h * 0.28f * Math.sin(a)),
                                (float) (cx + w * 0.42f * Math.cos(a)),
                                (float) (cy + h * 0.42f * Math.sin(a)),
                                strokePaint);
                    }
                    break;
                }
                case ICON_CHEVRON_DOWN: {
                    Path p = new Path();
                    p.moveTo(w * 0.20f, h * 0.35f);
                    p.lineTo(w * 0.50f, h * 0.68f);
                    p.lineTo(w * 0.80f, h * 0.35f);
                    canvas.drawPath(p, strokePaint);
                    break;
                }
                case ICON_USER: {
                    canvas.drawCircle(w * 0.5f, h * 0.32f, w * 0.18f, strokePaint);
                    RectF arc = new RectF(w * 0.20f, h * 0.56f, w * 0.80f, h * 1.05f);
                    canvas.drawArc(arc, 180, 180, false, strokePaint);
                    break;
                }
                case ICON_EDIT: {
                    Path p = new Path();
                    p.moveTo(w * 0.20f, h * 0.80f);
                    p.lineTo(w * 0.26f, h * 0.58f);
                    p.lineTo(w * 0.70f, h * 0.16f);
                    p.lineTo(w * 0.84f, h * 0.30f);
                    p.lineTo(w * 0.40f, h * 0.74f);
                    p.close();
                    canvas.drawPath(p, strokePaint);
                    break;
                }
                case ICON_PLUS: {
                    canvas.drawLine(w * 0.50f, h * 0.18f, w * 0.50f, h * 0.82f, strokePaint);
                    canvas.drawLine(w * 0.18f, h * 0.50f, w * 0.82f, h * 0.50f, strokePaint);
                    break;
                }
                case ICON_REFRESH: {
                    RectF oval = new RectF(w * 0.18f, h * 0.18f, w * 0.82f, h * 0.82f);
                    canvas.drawArc(oval, 35, 290, false, strokePaint);
                    canvas.drawLine(w * 0.78f, h * 0.20f, w * 0.82f, h * 0.38f, strokePaint);
                    canvas.drawLine(w * 0.64f, h * 0.36f, w * 0.82f, h * 0.38f, strokePaint);
                    break;
                }
                case ICON_TRASH: {
                    canvas.drawLine(w * 0.18f, h * 0.28f, w * 0.82f, h * 0.28f, strokePaint);
                    canvas.drawLine(w * 0.38f, h * 0.16f, w * 0.62f, h * 0.16f, strokePaint);
                    canvas.drawRect(w * 0.26f, h * 0.28f, w * 0.74f, h * 0.84f, strokePaint);
                    break;
                }
                case ICON_JSON: {
                    Path p = new Path();
                    p.moveTo(w * 0.36f, h * 0.18f);
                    p.lineTo(w * 0.24f, h * 0.18f);
                    p.lineTo(w * 0.24f, h * 0.44f);
                    p.lineTo(w * 0.14f, h * 0.50f);
                    p.lineTo(w * 0.24f, h * 0.56f);
                    p.lineTo(w * 0.24f, h * 0.82f);
                    p.lineTo(w * 0.36f, h * 0.82f);

                    p.moveTo(w * 0.64f, h * 0.18f);
                    p.lineTo(w * 0.76f, h * 0.18f);
                    p.lineTo(w * 0.76f, h * 0.44f);
                    p.lineTo(w * 0.86f, h * 0.50f);
                    p.lineTo(w * 0.76f, h * 0.56f);
                    p.lineTo(w * 0.76f, h * 0.82f);
                    p.lineTo(w * 0.64f, h * 0.82f);
                    canvas.drawPath(p, strokePaint);
                    break;
                }
                case ICON_WIFI: {
                    RectF r1 = new RectF(w * 0.12f, h * 0.24f, w * 0.88f, h * 0.96f);
                    RectF r2 = new RectF(w * 0.28f, h * 0.44f, w * 0.72f, h * 0.88f);
                    canvas.drawArc(r1, 225, 90, false, strokePaint);
                    canvas.drawArc(r2, 225, 90, false, strokePaint);
                    canvas.drawCircle(w * 0.50f, h * 0.76f, w * 0.06f, fillPaint);
                    break;
                }
                case ICON_BATTERY: {
                    canvas.drawRect(w * 0.08f, h * 0.20f, w * 0.84f, h * 0.80f, strokePaint);
                    canvas.drawRect(w * 0.16f, h * 0.32f, w * 0.76f, h * 0.68f, fillPaint);
                    canvas.drawRect(w * 0.86f, h * 0.36f, w * 0.94f, h * 0.64f, fillPaint);
                    break;
                }
            }
        }

        @Override
        public void setAlpha(int alpha) {
        }

        @Override
        public void setColorFilter(ColorFilter colorFilter) {
        }

        @Override
        public int getOpacity() {
            return PixelFormat.TRANSLUCENT;
        }
    }

    // ==================== 4. 配置模型与 JSON 序列化 ====================

    private static class LauncherConfig {
        String commanderName = "Commander";
        String launcherLanguage = "zh";
        String activePreset = "apple_cool";

        int aiDifficulty = 0;
        double challengeHpMultiplier = 10.0;
        double enemyManaGain = 0.5;
        double playerManaGain = 3.0;

        boolean enableGraphicsPresets = true;
        int fxSparkTier = 1;
        int graphicsRenderScale = 85;
        int graphicsMsaa = 1;
        int graphicsShadows = 4;
        int graphicsReflections = 3;
        int graphicsEffects = 3;
        int graphicsPostfx = 2;
        int graphicsFiltering = 2;
        int graphicsReflectionResolution = 256;
        int graphicsBloomResolution = 1;
        int graphicsFxResolution = 0;
        int graphicsLighting = 1;
        int graphicsGlow = 2;
        int graphicsAddedLights = 0;

        int targetFps = 60;
        int renderMode = 0;
        int logLevel = 0;
        boolean playerInvincible = false;
        boolean enableCustomMusic = true;
        boolean enableSwipeSpecials = true;
        boolean freezeEnemyAi = false;
        boolean startFullPower = false;
        boolean enableCombatDebugOverlay = false;
        boolean enableWhackAMole = false;
        boolean skipLauncherNextTime = false;

        void resetToDefaults() {
            commanderName = "Commander";
            launcherLanguage = "zh";
            aiDifficulty = 0;
            challengeHpMultiplier = 10.0;
            enemyManaGain = 0.5;
            playerManaGain = 3.0;
            enableGraphicsPresets = true;
            applyPreset("apple_cool");
            renderMode = 0;
            logLevel = 0;
            playerInvincible = false;
            enableCustomMusic = true;
            enableSwipeSpecials = true;
            freezeEnemyAi = false;
            startFullPower = false;
            enableCombatDebugOverlay = false;
            enableWhackAMole = false;
            skipLauncherNextTime = false;
        }

        void applyPreset(String preset) {
            activePreset = preset;
            if ("smooth".equals(preset)) {
                targetFps = 30;
                fxSparkTier = 0; graphicsRenderScale = 75; graphicsMsaa = 1;
                graphicsShadows = 3; graphicsReflections = 1; graphicsEffects = 2;
                graphicsPostfx = 2; graphicsFiltering = 1; graphicsReflectionResolution = 0;
                graphicsBloomResolution = 0; graphicsFxResolution = 0;
                graphicsLighting = 0; graphicsGlow = 0; graphicsAddedLights = 0;
            } else if ("stock".equals(preset)) {
                targetFps = 30;
                fxSparkTier = 0; graphicsRenderScale = 0; graphicsMsaa = 0;
                graphicsShadows = 0; graphicsReflections = 0; graphicsEffects = 0;
                graphicsPostfx = 0; graphicsFiltering = 0; graphicsReflectionResolution = 0;
                graphicsBloomResolution = 0; graphicsFxResolution = 0;
                graphicsLighting = 0; graphicsGlow = 0; graphicsAddedLights = 0;
            } else if ("enhanced".equals(preset)) {
                targetFps = 120;
                fxSparkTier = 1; graphicsRenderScale = 100; graphicsMsaa = 2;
                graphicsShadows = 4; graphicsReflections = 3; graphicsEffects = 3;
                graphicsPostfx = 2; graphicsFiltering = 2; graphicsReflectionResolution = 512;
                graphicsBloomResolution = 1; graphicsFxResolution = 1;
                graphicsLighting = 2; graphicsGlow = 2; graphicsAddedLights = 2;
            } else if ("ultra".equals(preset)) {
                targetFps = 120;
                fxSparkTier = 2; graphicsRenderScale = 100; graphicsMsaa = 4;
                graphicsShadows = 4; graphicsReflections = 3; graphicsEffects = 3;
                graphicsPostfx = 2; graphicsFiltering = 2; graphicsReflectionResolution = 512;
                graphicsBloomResolution = 1; graphicsFxResolution = 1;
                graphicsLighting = 2; graphicsGlow = 3; graphicsAddedLights = 3;
            } else {
                // 默认 apple_cool
                activePreset = "apple_cool";
                targetFps = 60;
                fxSparkTier = 1; graphicsRenderScale = 85; graphicsMsaa = 1;
                graphicsShadows = 4; graphicsReflections = 3; graphicsEffects = 3;
                graphicsPostfx = 2; graphicsFiltering = 2; graphicsReflectionResolution = 256;
                graphicsBloomResolution = 1; graphicsFxResolution = 0;
                graphicsLighting = 1; graphicsGlow = 2; graphicsAddedLights = 0;
            }
        }

        void loadFromJson(String jsonStr) {
            try {
                JSONObject o = new JSONObject(jsonStr);
                commanderName = o.optString("commander_name", commanderName);
                launcherLanguage = o.optString("launcher_language", launcherLanguage);
                aiDifficulty = o.optInt("ai_difficulty", aiDifficulty);
                challengeHpMultiplier = o.optDouble("challenge_hp_multiplier", challengeHpMultiplier);
                enemyManaGain = o.optDouble("enemy_mana_gain", enemyManaGain);
                playerManaGain = o.optDouble("player_mana_gain", playerManaGain);
                enableGraphicsPresets = o.optBoolean("enable_graphics_presets", enableGraphicsPresets);
                fxSparkTier = o.optInt("fx_spark_tier", fxSparkTier);
                graphicsRenderScale = o.optInt("graphics_render_scale", graphicsRenderScale);
                graphicsMsaa = o.optInt("graphics_msaa", graphicsMsaa);
                graphicsShadows = o.optInt("graphics_shadows", graphicsShadows);
                graphicsReflections = o.optInt("graphics_reflections", graphicsReflections);
                graphicsEffects = o.optInt("graphics_effects", graphicsEffects);
                graphicsPostfx = o.optInt("graphics_postfx", graphicsPostfx);
                graphicsFiltering = o.optInt("graphics_filtering", graphicsFiltering);
                graphicsReflectionResolution = o.optInt("graphics_reflection_resolution", graphicsReflectionResolution);
                graphicsBloomResolution = o.optInt("graphics_bloom_resolution", graphicsBloomResolution);
                graphicsFxResolution = o.optInt("graphics_fx_resolution", graphicsFxResolution);
                graphicsLighting = o.optInt("graphics_lighting", graphicsLighting);
                graphicsGlow = o.optInt("graphics_glow", graphicsGlow);
                graphicsAddedLights = o.optInt("graphics_added_lights", graphicsAddedLights);
                targetFps = o.optInt("target_fps", targetFps);
                renderMode = o.optInt("render_mode", renderMode);
                logLevel = o.optInt("log_level", logLevel);
                playerInvincible = o.optBoolean("player_invincible", playerInvincible);
                enableCustomMusic = o.optBoolean("enable_custom_music", enableCustomMusic);
                enableSwipeSpecials = o.optBoolean("enable_swipe_specials", enableSwipeSpecials);
                freezeEnemyAi = o.optBoolean("freeze_enemy_ai", freezeEnemyAi);
                startFullPower = o.optBoolean("start_full_power", startFullPower);
                enableCombatDebugOverlay = o.optBoolean("enable_combat_debug_overlay", enableCombatDebugOverlay);
                enableWhackAMole = o.optBoolean("enable_whack_a_mole", enableWhackAMole);
                skipLauncherNextTime = o.optBoolean("skip_launcher_next_time", skipLauncherNextTime);
            } catch (JSONException ignored) {
            }
        }

        String toJsonString() {
            try {
                Map<String, Object> map = new LinkedHashMap<String, Object>();
                map.put("commander_name", commanderName);
                map.put("launcher_language", launcherLanguage);
                map.put("ai_difficulty", aiDifficulty);
                map.put("challenge_hp_multiplier", challengeHpMultiplier);
                map.put("enemy_mana_gain", enemyManaGain);
                map.put("player_mana_gain", playerManaGain);
                map.put("enable_graphics_presets", enableGraphicsPresets);
                map.put("fx_spark_tier", fxSparkTier);
                map.put("graphics_render_scale", graphicsRenderScale);
                map.put("graphics_msaa", graphicsMsaa);
                map.put("graphics_shadows", graphicsShadows);
                map.put("graphics_reflections", graphicsReflections);
                map.put("graphics_effects", graphicsEffects);
                map.put("graphics_postfx", graphicsPostfx);
                map.put("graphics_filtering", graphicsFiltering);
                map.put("graphics_reflection_resolution", graphicsReflectionResolution);
                map.put("graphics_bloom_resolution", graphicsBloomResolution);
                map.put("graphics_fx_resolution", graphicsFxResolution);
                map.put("graphics_lighting", graphicsLighting);
                map.put("graphics_glow", graphicsGlow);
                map.put("graphics_added_lights", graphicsAddedLights);
                map.put("target_fps", targetFps);
                map.put("render_mode", renderMode);
                map.put("log_level", logLevel);
                map.put("player_invincible", playerInvincible);
                map.put("enable_custom_music", enableCustomMusic);
                map.put("enable_swipe_specials", enableSwipeSpecials);
                map.put("freeze_enemy_ai", freezeEnemyAi);
                map.put("start_full_power", startFullPower);
                map.put("enable_combat_debug_overlay", enableCombatDebugOverlay);
                map.put("enable_whack_a_mole", enableWhackAMole);
                map.put("skip_launcher_next_time", skipLauncherNextTime);
                return new JSONObject(map).toString(2);
            } catch (JSONException e) {
                return "{}";
            }
        }
    }
}