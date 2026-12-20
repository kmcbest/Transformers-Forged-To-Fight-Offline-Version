package com.explodingbarrel;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;

/** Starts the standalone Go server binary (Stage 4: Legible completely removed). */
public final class TftfProcess {
    private TftfProcess() {}

    public static Process start(String executable, String workingDirectory, String logPath,
                                String odrPath, String port) throws Exception {
        return start(executable, workingDirectory, logPath, odrPath, port, null, null);
    }

    private static boolean isHostX86_64() {
        String[] abis = android.os.Build.SUPPORTED_ABIS;
        return abis != null && abis.length > 0 && "x86_64".equals(abis[0]);
    }

    public static Process start(String executable, String workingDirectory, String logPath,
                                String odrPath, String port, String logDir, String edition) throws Exception {
        File defaultBin = new File(executable);
        File nativeDir = defaultBin.getParentFile();
        File goBin = defaultBin;
        if (nativeDir != null) {
            if (isHostX86_64()) {
                File x64Bin = new File(nativeDir, "libtftf_server_x64.so");
                if (x64Bin.isFile()) goBin = x64Bin;
            } else {
                File armBin = new File(nativeDir, "libtftf_server.so");
                if (armBin.isFile()) goBin = armBin;
            }
        }
        ProcessBuilder builder = new ProcessBuilder(goBin.getAbsolutePath());
        builder.environment().put("GODEBUG", "asyncpreemptoff=1");
        builder.directory(new File(workingDirectory));
        builder.redirectErrorStream(true);
        builder.environment().put("HTTP_PORT", port);
        builder.environment().put("LEGIBLE_BIND", "127.0.0.1");
        builder.environment().put("TFTF_TUTORIAL_BLOCKLIST", "");
        builder.environment().put("TFTF_ODR_DIR", odrPath);
        if (logDir != null && !logDir.isEmpty()) {
            builder.environment().put("TFTF_LOG_DIR", logDir);
        }
        if (edition != null && !edition.isEmpty()) {
            builder.environment().put("TFTF_EDITION", edition);
        }
        final Process child = builder.start();
        final File log = new File(logPath);
        Thread logger = new Thread(new Runnable() {
            @Override public void run() {
                try (BufferedReader input = new BufferedReader(new InputStreamReader(
                            child.getInputStream(), StandardCharsets.UTF_8));
                     PrintWriter output = new PrintWriter(new OutputStreamWriter(
                            new FileOutputStream(log, false), StandardCharsets.UTF_8), true)) {
                    String line;
                    while ((line = input.readLine()) != null) output.println(line);
                } catch (Exception e) {
                    android.util.Log.e("TftfProcess", "Could not capture server output", e);
                }
            }
        }, "TftfServerLog");
        logger.setDaemon(true);
        logger.start();
        return child;
    }

    public static void stop(Process child) {
        if (child != null) child.destroy();
    }
}
