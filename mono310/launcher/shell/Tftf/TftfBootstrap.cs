// Newly authored. The only scene of the shell: mounts the converted resources bundle and instantiates the root
// objects of the original boot scene (shipped by the converter as "scene/level0/<id>/<name>").
using System.Collections;
using System.IO;
using UnityEngine;

public class TftfBootstrap : MonoBehaviour
{
#if UNITY_IOS && !UNITY_EDITOR
    [System.Runtime.InteropServices.DllImport("__Internal")] static extern void TftfIosFinishInstall();
#endif

    static bool RestartApp()
    {
#if UNITY_ANDROID && !UNITY_EDITOR
        try
        {
            using (var player = new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
            using (var activity = player.GetStatic<AndroidJavaObject>("currentActivity"))
                activity.Call("tftfRestart");
            return true;
        }
        catch (System.Exception e) { Debug.LogWarning("[TFTF] restart failed: " + e.Message); return false; }
#elif UNITY_IOS && !UNITY_EDITOR
        // iOS apps cannot start themselves: tell the player to open the app again, then close it (TftfIos.mm).
        try { TftfIosFinishInstall(); return true; }
        catch (System.Exception e) { Debug.LogWarning("[TFTF] restart failed: " + e.Message); return false; }
#elif UNITY_STANDALONE_WIN && !UNITY_EDITOR
        try
        {
            string exe = System.Diagnostics.Process.GetCurrentProcess().MainModule.FileName;
            System.Diagnostics.Process.Start(exe);
            Application.Quit();
            return true;
        }
        catch (System.Exception e) { Debug.LogWarning("[TFTF] restart failed: " + e.Message); return false; }
#else
        return false;
#endif
    }

#if (UNITY_IOS || UNITY_ANDROID) && !UNITY_EDITOR
    // Write Unity runtime logs to tftf/player.log (and preserve previous session as player.prev.log)
    // controlled by launcher_settings.json "log_level": 0=Off, 1=Errors/Warnings/Diag, 2=Full Verbose.
    static readonly object _logLock = new object();
    static bool _logStarted;

    static int ReadLauncherLogLevel(string dir)
    {
#if UNITY_IOS
        int fallback = 2;
#else
        int fallback = 0;
#endif
        try
        {
            string cfgPath = Path.Combine(dir, "launcher_settings.json");
            if (!File.Exists(cfgPath)) return fallback;
            string json = File.ReadAllText(cfgPath, System.Text.Encoding.UTF8);
            var m = System.Text.RegularExpressions.Regex.Match(json, "\"log_level\"\\s*:\\s*(\\d+)");
            int lvl;
            if (m.Success && int.TryParse(m.Groups[1].Value, out lvl)) return lvl;
        }
        catch { }
        return fallback;
    }

    static bool ShouldWriteDiagLog(string msg)
    {
        if (string.IsNullOrEmpty(msg)) return false;
        return msg.StartsWith("[TFTF", System.StringComparison.Ordinal) ||
               msg.StartsWith("[DIAG]", System.StringComparison.Ordinal) ||
               msg.StartsWith("[EDC]", System.StringComparison.Ordinal) ||
               msg.StartsWith("[ODRManager]", System.StringComparison.Ordinal) ||
               msg.StartsWith("[SKILL", System.StringComparison.Ordinal) ||
               msg.StartsWith("[KITBASH]", System.StringComparison.Ordinal);
    }

    static void StartLogFile(string path, int logLevel)
    {
        if (_logStarted || logLevel <= 0) return;
        _logStarted = true;
        try
        {
            string prevPath = Path.Combine(Path.GetDirectoryName(path), "player.prev.log");
            if (File.Exists(path) && new FileInfo(path).Length > 0)
            {
                try
                {
                    if (File.Exists(prevPath)) File.Delete(prevPath);
                    File.Move(path, prevPath);
                }
                catch { }
            }
            var w = new StreamWriter(path, false, System.Text.Encoding.UTF8) { AutoFlush = true };
            long written = 0;
            const long maxBytes = 8L << 20;
            string header = string.Format(
                "[TFTF] launcher={0} logLevel={1} device={2} os={3} cpu={4} ramMB={5} gpu={6} gpuVendor={7} gpuVer={8} gpuMemMB={9} gfxAPI={10} res={11}x{12}",
                TftfLauncher.LauncherVersion, logLevel, SystemInfo.deviceModel, SystemInfo.operatingSystem,
                SystemInfo.processorType, SystemInfo.systemMemorySize,
                SystemInfo.graphicsDeviceName, SystemInfo.graphicsDeviceVendor, SystemInfo.graphicsDeviceVersion,
                SystemInfo.graphicsMemorySize, SystemInfo.graphicsDeviceType, Screen.width, Screen.height);
            w.WriteLine(header);
            written += header.Length + 2;
            Application.logMessageReceivedThreaded += (msg, stack, type) =>
            {
                bool isErr = type == LogType.Exception || type == LogType.Error || type == LogType.Assert;
                if (logLevel == 1 && !isErr && type != LogType.Warning && !ShouldWriteDiagLog(msg)) return;
                lock (_logLock)
                {
                    if (written >= maxBytes) return;
                    try
                    {
                        string line = System.DateTime.Now.ToString("HH:mm:ss.fff") + " " + type + " " + msg;
                        w.WriteLine(line);
                        written += line.Length + 2;
                        if (isErr && !string.IsNullOrEmpty(stack))
                        {
                            w.WriteLine(stack);
                            written += stack.Length + 2;
                        }
                    }
                    catch { }
                }
            };
        }
        catch (System.Exception e) { Debug.LogWarning("[TFTF] no log file: " + e.Message); }
    }
#endif

    IEnumerator Start()
    {
#if TFTF_VR
        TftfVr.Init();          // before any game code reads the screen size (TftfScreen)
#endif
        string dir = Path.Combine(Application.persistentDataPath, "tftf");
        Directory.CreateDirectory(dir);
#if (UNITY_IOS || UNITY_ANDROID) && !UNITY_EDITOR
        int logLevel = ReadLauncherLogLevel(dir);
        if (logLevel > 0) StartLogFile(Path.Combine(dir, "player.log"), logLevel);
#endif
        if (!TftfInstaller.IsInstalled(dir))
        {
            var launcher = TftfLauncher.Create(dir);
            while (!launcher.Finished) yield return null;
            Destroy(launcher.gameObject);
            // Start-up code of the game (file system, caches) ran before the files existed: begin again in a fresh
            // process so the first start is identical to every later one.
            if (TftfLauncher.RestartAfterInstall && RestartApp()) yield break;
        }
        string path = Path.Combine(dir, "resources.bundle");
        Debug.Log("[TFTF] bootstrap, bundle=" + path + " exists=" + File.Exists(path));
        if (!File.Exists(path)) { Debug.LogError("[TFTF] converted resources bundle missing"); yield break; }
        TftfProfileManager.MigrateLegacySavesIfNeeded(dir);
#if !UNITY_ANDROID || UNITY_EDITOR
        yield return TftfProfileMenu.ShowAndWait(dir);
#endif
        yield return TftfServer.Start(dir);
        TftfMuseumOverlay.Init(dir, TftfServer.ActiveEdition);
        var req = AssetBundle.LoadFromFileAsync(path);
        yield return req;
        var bundle = req.assetBundle;
        if (bundle == null) { Debug.LogError("[TFTF] resources bundle failed to load"); yield break; }
        TftfResources.Mount(bundle);
        TftfResources.MountShaderMap(Path.Combine(dir, "shadermap.txt"));
        TftfTextureProbe.Start(dir);
        TftfResources.Etc1Fix = File.Exists(Path.Combine(dir, "etc1fix.txt"));
        string museumMoves = TftfMuseumOverlay.MovesBundlePath();
        if (!string.IsNullOrEmpty(museumMoves))
        {
            var mmreq = AssetBundle.LoadFromFileAsync(museumMoves);
            yield return mmreq;
            if (mmreq.assetBundle != null) TftfResources.MountDonorMoves(mmreq.assetBundle);
            else Debug.LogError("[TFTF] museum overlay moves failed to load: " + museumMoves);
        }
        foreach (var movesName in new[] { "moves92.bundle", "moves301.bundle" })     // each is unloaded after mounting: same identity
        {
            string movesPath = Path.Combine(dir, movesName);
            if (!File.Exists(movesPath)) continue;
            var mreq = AssetBundle.LoadFromFileAsync(movesPath);
            yield return mreq;
            if (mreq.assetBundle != null) TftfResources.MountDonorMoves(mreq.assetBundle);
            else Debug.LogError("[TFTF] donor moves failed to load: " + movesName);
        }
        TftfResources.MountProjectileMoveMap(Path.Combine(dir, "proj_movemap.txt"));
        string overlayDir = Path.Combine(dir, "museum_overlay");
        if (Directory.Exists(overlayDir))
        {
            string overlayCache = Path.Combine(overlayDir, "proj_movemap_overlay.txt");
            bool stale = !File.Exists(overlayCache);
            if (!stale && !string.IsNullOrEmpty(museumMoves) && File.Exists(museumMoves))
                stale = File.GetLastWriteTimeUtc(museumMoves) > File.GetLastWriteTimeUtc(overlayCache);
            if (stale)
            {
                var overlayProj = Tftf.Convert.ProjectileMoveMapBuilder.BuildOverlayMap(
                    museumMoves, Path.Combine(dir, "moves92.bundle"), Path.Combine(dir, "moves301.bundle"), overlayDir);
                TftfResources.MergeProjectileMoveMap(overlayProj);
                try
                {
                    var sb = new System.Text.StringBuilder();
                    foreach (var kv in overlayProj)
                    {
                        int bar = kv.Key.IndexOf('|');
                        if (bar > 0) sb.Append(kv.Key.Substring(0, bar)).Append('\t').Append(kv.Key.Substring(bar + 1)).Append('\t').Append(kv.Value).Append('\n');
                    }
                    File.WriteAllText(overlayCache, sb.ToString(), System.Text.Encoding.UTF8);
                }
                catch { }
            }
            else
            {
                TftfResources.MountProjectileMoveMap(overlayCache);
            }
        }
        TftfResources.FixMaterialShaders(bundle);
        var fixer = new GameObject("TftfMaterialFixer");
        DontDestroyOnLoad(fixer);
        fixer.AddComponent<TftfMaterialFixer>();
        foreach (var name in bundle.GetAllAssetNames())
        {
            if (!name.StartsWith("scene/level0/", System.StringComparison.Ordinal)) continue;
            var src = bundle.LoadAsset<GameObject>(name);
            if (src == null) { Debug.LogError("[TFTF] boot object not loadable: " + name); continue; }
            var go = Instantiate(src);
            go.name = src.name;
        }
        Debug.Log("[TFTF] boot scene instantiated");
    }
}
