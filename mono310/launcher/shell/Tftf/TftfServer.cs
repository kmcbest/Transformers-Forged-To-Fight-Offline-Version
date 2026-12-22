// Newly authored. Starts the offline game server inside the app: Android's ProcessBuilder launches
// the Legible interpreter shipped as liblegible.so, while the authored server scripts ship as
// StreamingAssets/tftf_server.zip. iOS cannot start processes: the interpreter is linked into the app
// (liblegible_ios.a, launcher/shell/ios) and runs on a thread. System.Diagnostics.Process is kept for editor/PC runs.
using System.Collections;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using UnityEngine;
using UnityEngine.Networking;

public static class TftfServer
{
    public const int Port = 18080;
    public static string ActiveEdition { get; private set; } = TftfProfileManager.EditionMuseum;
    public static string ActiveProfileDir { get; private set; } = "";
#if UNITY_ANDROID && !UNITY_EDITOR
    static AndroidJavaObject process;
#elif UNITY_IOS && !UNITY_EDITOR
    [System.Runtime.InteropServices.DllImport("__Internal")]
    static extern int tftf_legible_run(string root, string script, string log, string env);
    static System.Threading.Thread process;
#else
    static Process process;
#endif

    static void CopySaves(string source, string destination)
    {
        if (!Directory.Exists(source)) return;
        Directory.CreateDirectory(destination);
        foreach (string path in Directory.GetFiles(source, "*", SearchOption.AllDirectories))
        {
            string target = Path.Combine(destination, path.Substring(source.Length + 1));
            Directory.CreateDirectory(Path.GetDirectoryName(target));
            if (!File.Exists(target) || File.GetLastWriteTimeUtc(path) >= File.GetLastWriteTimeUtc(target)) File.Copy(path, target, true);
        }
    }

    public static IEnumerator Start(string root)
    {
        if (System.Environment.GetEnvironmentVariable("TFTF_EXTERNAL_SERVER") == "1")
        {
            string extEd = System.Environment.GetEnvironmentVariable("TFTF_EDITION");
            ActiveEdition = string.IsNullOrEmpty(extEd) ? TftfProfileManager.EditionMuseum : extEd;
            string extLog = System.Environment.GetEnvironmentVariable("TFTF_LOG_DIR");
            if (!string.IsNullOrEmpty(extLog)) ActiveProfileDir = extLog;
            UnityEngine.Debug.Log("[TFTF] external server mode, reusing 127.0.0.1:" + Port + " edition=" + ActiveEdition);
            for (int i = 0; i < 100; i++)
            {
                try { using (var probe = new System.Net.Sockets.TcpClient()) { probe.Connect("127.0.0.1", Port); yield break; } }
                catch { }
                yield return new WaitForSeconds(0.1f);
            }
            UnityEngine.Debug.LogError("[TFTF] external server not listening on :" + Port);
            yield break;
        }
        string serverDir = Path.Combine(root, "Server");
        string marker = Path.Combine(serverDir, ".extracted");
        string stamp = Application.version + "/" + Application.buildGUID;
        if (!File.Exists(marker) || File.ReadAllText(marker) != stamp)
        {
            var req = UnityWebRequest.Get(TftfLauncher.StreamUrl("tftf_server.zip"));
            yield return req.SendWebRequest();
            if (req.result != UnityWebRequest.Result.Success)
            {
                UnityEngine.Debug.LogError("[TFTF] server package missing: " + req.error);
                yield break;
            }
            string zipPath = Path.Combine(root, "tftf_server.zip");
            File.WriteAllBytes(zipPath, req.downloadHandler.data);
            // Save files survive payload upgrades and a process dying halfway through extraction.
            string saved = Path.Combine(root, "server-save-backup");
            CopySaves(Path.Combine(serverDir, "logs"), saved);
            if (Directory.Exists(serverDir)) Directory.Delete(serverDir, true);
            using (var za = new ZipArchive(File.OpenRead(zipPath), ZipArchiveMode.Read))
                foreach (var entry in za.Entries)
                {
                    if (entry.Name.Length == 0) continue;
                    string target = Path.Combine(root, entry.FullName);
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    using (var src = entry.Open()) using (var dst = File.Create(target)) src.CopyTo(dst);
                }
            CopySaves(saved, Path.Combine(serverDir, "logs"));
            File.Delete(zipPath);
            File.WriteAllText(marker, stamp);
        }
        Directory.CreateDirectory(Path.Combine(root, "odr"));
        TftfStaticServer.Start(Path.Combine(root, "odr"));
        TftfProfileManager.MigrateLegacySavesIfNeeded(root);
        var activeProfile = TftfProfileManager.ReadActiveProfile(root);
        string logDir = TftfProfileManager.ProfileDir(root, activeProfile.profile_id);
        string edition = string.IsNullOrEmpty(activeProfile.edition) ? TftfProfileManager.EditionMuseum : activeProfile.edition;
        ActiveEdition = edition;
        ActiveProfileDir = logDir;
        Directory.CreateDirectory(logDir);
        UnityEngine.Debug.Log("[TFTF] active profile: id=" + activeProfile.profile_id + " edition=" + edition + " logDir=" + logDir);
        string log = Path.Combine(root, "server.log");
#if UNITY_IOS && !UNITY_EDITOR
        if (process == null)     // the interpreter lives as long as the app (it cannot be stopped from outside)
        {
            string env = "HTTP_PORT=" + Port + "\nTFTF_NO_SHELL=1\nLEGIBLE_BIND=127.0.0.1\nTFTF_TUTORIAL_BLOCKLIST=\nTFTF_ODR_DIR=" + Path.Combine(root, "odr") + "\nTFTF_LOG_DIR=" + logDir + "\nTFTF_EDITION=" + edition + "\n";
            process = new System.Threading.Thread(() =>
            {
                int code = tftf_legible_run(root, "Server/run_local.lbl", log, env);
                UnityEngine.Debug.LogError("[TFTF] server stopped, code " + code + " (see server.log)");
            }) { IsBackground = true, Name = "TftfLegible" };     // the library runs the interpreter on its own large-stack thread
            process.Start();
            UnityEngine.Debug.Log("[TFTF] server thread started");
        }
#else
        string exe = ServerExecutable();
        if (!File.Exists(exe)) { UnityEngine.Debug.LogError("[TFTF] interpreter missing: " + exe); yield break; }
#endif
#if UNITY_ANDROID && !UNITY_EDITOR
        // TftfProcess automatically prefers sibling libtftf_server.so (supervising liblegible.so on 18081).
        using (var bridge = new AndroidJavaClass("com.explodingbarrel.TftfProcess"))
        {
            process = bridge.CallStatic<AndroidJavaObject>("start", exe, root, log,
                Path.Combine(root, "odr"), Port.ToString(), logDir, edition);
        }
        UnityEngine.Debug.Log("[TFTF] server process started through Android");
#elif UNITY_IOS && !UNITY_EDITOR
#else
        string goExe = Path.Combine(Path.GetDirectoryName(exe) ?? ".", "tftf_server.exe");
        bool useGo = File.Exists(goExe);
        var psi = useGo
            ? new ProcessStartInfo(goExe)
            : new ProcessStartInfo(exe, "run Server/run_local.lbl");
        psi.WorkingDirectory = root;
        psi.UseShellExecute = false;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.CreateNoWindow = true;
        psi.EnvironmentVariables["HTTP_PORT"] = Port.ToString();
        psi.EnvironmentVariables["LEGIBLE_BIND"] = "127.0.0.1";     // only this phone may talk to the game server
        psi.EnvironmentVariables["TFTF_TUTORIAL_BLOCKLIST"] = "";   // every tutorial request succeeds (see README)
        psi.EnvironmentVariables["TFTF_ODR_DIR"] = Path.Combine(root, "odr");
        psi.EnvironmentVariables["TFTF_LOG_DIR"] = logDir;
        psi.EnvironmentVariables["TFTF_EDITION"] = edition;
        if (useGo)
        {
            psi.EnvironmentVariables["TFTF_LEGIBLE_BIN"] = exe;
            psi.EnvironmentVariables["TFTF_LEGIBLE_PORT"] = "18081";
        }
        var sw = new StreamWriter(log, false) { AutoFlush = true };
        process = new Process { StartInfo = psi };
        process.OutputDataReceived += (s, e) => { if (e.Data != null) lock (sw) sw.WriteLine(e.Data); };
        process.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (sw) sw.WriteLine(e.Data); };
        process.Start();
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        UnityEngine.Debug.Log("[TFTF] server started (" + (useGo ? "go" : "legible") + ") pid=" + process.Id);
#endif
        Application.quitting += Stop;
        // The game fetches its manifest right away; hold the boot until the listener accepts connections.
        for (int i = 0; i < 300; i++)
        {
            try { using (var probe = new System.Net.Sockets.TcpClient()) { probe.Connect("127.0.0.1", Port); UnityEngine.Debug.Log("[TFTF] server listening after " + i * 0.1f + "s"); yield break; } }
            catch { }
            yield return new WaitForSeconds(0.1f);
        }
        UnityEngine.Debug.LogError("[TFTF] server did not start listening");
    }

    public static void Stop()
    {
#if UNITY_ANDROID && !UNITY_EDITOR
        try
        {
            if (process != null)
            {
                using (var bridge = new AndroidJavaClass("com.explodingbarrel.TftfProcess"))
                    bridge.CallStatic("stop", process);
                process.Dispose();
                process = null;
            }
        }
        catch { }
#elif UNITY_IOS && !UNITY_EDITOR
        // the in-process interpreter ends with the app
#else
        try { if (process != null && !process.HasExited) process.Kill(); } catch { }
#endif
    }

    // Windows: legible.exe sits next to the game executable (copied there by the packaging step).
    static string ServerExecutable()
    {
#if UNITY_STANDALONE_WIN
        return Path.GetFullPath(Path.Combine(Application.dataPath, "../legible.exe"));
#else
        return NativeLibraryDir() + "/liblegible.so";
#endif
    }

    static string NativeLibraryDir()
    {
#if UNITY_ANDROID && !UNITY_EDITOR
        using (var player = new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
        using (var activity = player.GetStatic<AndroidJavaObject>("currentActivity"))
        using (var info = activity.Call<AndroidJavaObject>("getApplicationInfo"))
            return info.Get<string>("nativeLibraryDir");
#else
        return ".";
#endif
    }
}
