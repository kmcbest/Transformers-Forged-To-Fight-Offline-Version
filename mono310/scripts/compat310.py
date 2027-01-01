#!/usr/bin/env python3
"""Mechanical repairs so ILSpy output of the 3.1.0 (Unity 5.4 / mcs) assemblies compiles
under Unity 2020.3 / C# 8. Each repair class logs how many files/sites it touched.
Usage: compat310.py <Assets dir>   (also imported by assemble_project.py)
"""
import os, re, sys
from pathlib import Path
from collections import OrderedDict

LOG = OrderedDict()

def note(cls, n=1):
    LOG[cls] = LOG.get(cls, 0) + n

def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p, t): p.write_text(t, encoding="utf-8")

def match_brace(t, i):
    d = 0
    for j in range(i, len(t)):
        if t[j] == "{": d += 1
        elif t[j] == "}":
            d -= 1
            if d == 0: return j
    raise ValueError

# P20/P22/P26 and the default-valued G3 signature match froze the title screen on device (bisected); kept disabled.
SKIP = ("P20 ","P22 ","P26 ")
def replace_in(root, rel, old, new, cls, regex=False):
    if cls.startswith(SKIP): return
    p = root / rel
    if not p.exists(): return
    t = rd(p)
    n = len(re.findall(old, t)) if regex else t.count(old)
    if n:
        t = re.sub(old, new, t) if regex else t.replace(old, new)
        wr(p, t); note(cls, n)

def raid_board_start(main):
    # Offline raids use their authored map coordinates, not the original 50x50 base's
    # off-board entrance (25,45). Keep the player, start node and paths together;
    # otherwise the camera follows a player hundreds of units from clickable nodes.
    replace_in(main, "Quests/Presentation/Gameboard.cs",
               r"\t\t\tif \(currentMapTile.start && _builder.IsRaid\)\n\t\t\t\{\n(?:\t\t\t\t[^\n]*\n)*\t\t\t\}\n",
               "", "P68 raid player uses the authored start and normal path facing", regex=True)
    for condition, variable in (("tile2.start", "pos"), ("tile.start", "vector")):
        replace_in(main, "Quests/Presentation/GameboardBuilder.cs",
                   r"(?m)^[\t ]*if \(_IsRaid && " + re.escape(condition) + r"\)\n[\t ]*\{\n[\t ]*" + variable + r" = RAID_START_POS;\n[\t ]*\}\n",
                   "", "P68 raid nodes and paths use the authored start", regex=True)

def generic(root):
    for p in list(root.rglob("*.cs")):
        t = rd(p); o = t
        # G1: ILSpy marks explicit interface impls 'virtual' (illegal)
        t = re.sub(r"(?m)^(\s*)virtual (?=[\w<>\[\],\.? ]+ [\w<>\.]+\.\w+\s*(=>|\{|\())", r"\1", t)
        if t != o: note("G1 drop 'virtual' on explicit interface impl")
        # G2: mangled (_002E) compiler-generated explicit impl duplicates: drop the member
        for m in list(re.finditer(r"(?m)^[ \t]*(?:virtual )?[\w<>\[\],\.]+ System_002E\w+\s*(?=\{|\()", t)):
            pass
        while True:
            m = re.search(r"(?m)^[ \t]*(?:virtual )?[\w<>\[\],\.]+ System_002E\w+[^\n{]*\n\s*\{", t)
            if not m: break
            end = match_brace(t, t.index("{", m.start()))
            t = t[:m.start()] + t[end + 1:]
            note("G2 drop mangled _002E explicit-interface duplicate")
        # G3: ILSpy loses iterator closure captures: "T name2 = default(T);" where the method has parameter "T name"
        lines = t.split("\n"); changed = 0
        for i, ln in enumerate(lines):
            m = re.match(r"^(\s*)(.+?) (\w+?)(\d+) = default\((.+)\);\s*$", ln)
            if not m or m.group(2) != m.group(5): continue
            typ, base = m.group(2), m.group(3)
            sig = re.compile(r"[\(,]\s*" + re.escape(typ) + r" " + re.escape(base) + r"\s*[,\)]")
            if any(sig.search(lines[j]) for j in range(max(0, i - 90), i)):
                lines[i] = f"{m.group(1)}{typ} {base}{m.group(4)} = {base};"; changed += 1
        if changed:
            t = "\n".join(lines); note("G3 iterator closure alias restored (default -> parameter)", changed)
        if t != o: wr(p, t)

def specific(fp, main):
    replace_in(fp, "EB/DownloadHandlerStream.cs", "UnityEngine.Experimental.Networking", "UnityEngine.Networking",
               "S1 Experimental.Networking -> Networking")
    for rel in ("FontLocalizer.cs", "UIMaskMaterialManager.cs", "EB/Assets.cs"):
        replace_in(fp, rel, r"(?<![\w.])Tuple<", "EB.Collections.Tuple<", "S2 ambiguous Tuple<>", regex=True)
    for rel in ("GooglePlayGames/Native/ConversionUtils.cs", "GooglePlayGames/Native/NativeClient.cs"):
        replace_in(fp, rel, r"(?<![\w.])Types\.", "GooglePlayGames.Native.Cwrapper.Types.", "S3 ambiguous Types", regex=True)
    replace_in(fp, "EB/DownloadExtractor.cs", r"(?<![\w.])WebRequest\b", "EB.Net.WebRequest", "S4 ambiguous WebRequest", regex=True)
    replace_in(fp, "EB/UI/DataBinding/ProcessMemberBinding.cs",
               "const BindingFlags BindingFlags = BindingFlags.Static | BindingFlags.Public;",
               "const BindingFlags BindingFlags = System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Public;",
               "S5 const BindingFlags self-reference")
    # S8 Unity 5 -> 2020 API renames / removals
    for p in list(fp.rglob("*.cs")) + list(main.rglob("*.cs")):
        t = rd(p); o = t
        t, n = re.subn(r"(?<![\w.])Profiler\.", "UnityEngine.Profiling.Profiler.", t)
        if n: note("S8 Profiler -> UnityEngine.Profiling.Profiler", n)
        t, n = re.subn(r"\.generateMips\b", ".autoGenerateMips", t)
        if n: note("S27 RenderTexture.generateMips -> autoGenerateMips", n)
        t, n = re.subn(r"\bmipmap: ", "mipChain: ", t)
        if n: note("S9 Texture2D/Cubemap mipmap: -> mipChain:", n)
        t, n = re.subn(r"\bleaveStreamOpen: ", "leaveInnerStreamOpen: ", t)
        if n: note("S10 SslStream leaveStreamOpen -> leaveInnerStreamOpen", n)
        t, n = re.subn(r"Application\.platform (==|!=) RuntimePlatform\.(OSX|Windows)WebPlayer",
                       lambda m: "false" if m[1] == "==" else "true", t)
        if n: note("S11 WebPlayer platform checks -> constant", n)
        t, n = re.subn(r"(?<![\w.])Tuple<", "EB.Collections.Tuple<", t) if "namespace EB.Collections" not in t else (t, 0)
        if n: note("S2b ambiguous Tuple<> (any file)", n)
        t, n = re.subn(r"\[Optional\] (?!ref |out )((?:[\w.]+)(?:<[^()\[\]]*?>)?(?:\[\])?\??) (\w+)(?=\s*[,)])", r"\1 \2 = default", t)
        if n: note("S20 [Optional] param -> '= default'", n)
        t, n = re.subn(r"Application\.bundleIdentifier", "Application.identifier", t)
        if n: note("S12 Application.bundleIdentifier -> identifier", n)
        t, n = re.subn(r"System_002ECollections_002EGeneric_002EICollection_005B\w+_002Eget_Count\(\)", "base.Count", t)
        if n: note("S13 mangled get_Count call -> base.Count", n)
        if t != o: wr(p, t)
    replace_in(fp, "EB/BugReport.cs", 'CallStatic<AndroidJavaObject>("getInstance", null)',
               'CallStatic<AndroidJavaObject>("getInstance", (object[])null)', "S14 CallStatic null params overload")
    replace_in(fp, "EB/Replication/Manager.cs", "methodInfo.GetCustomAttributes(typeof(RPC), inherit: true).Length > 0",
               'Array.Exists(methodInfo.GetCustomAttributes(inherit: true), a => a.GetType().Name == "RPC")',
               "S15 legacy [RPC] attribute lookup by name")
    for rel in ("NGUIMath.cs", "NGUITools.cs", "PropertyReference.cs"):
        replace_in(fp, rel, r"(?<![\w.])Debug\.", "UnityEngine.Debug.", "S17 ambiguous Debug (System.Diagnostics vs UnityEngine)", regex=True)
    replace_in(fp, "TexturePoolManager.cs", r"(?<![\w.])Cache\.", "EB.Cache.", "S18 ambiguous Cache", regex=True)
    replace_in(main, "PerformanceManager.cs", r"(?<![\w.])TrailRenderer\b", "EB.Rendering.TrailRenderer",
               "S19 ambiguous TrailRenderer", regex=True)
    replace_in(main, "BuffValidationLogger.cs", r"(?<![\w.])Debug\.", "EB.Debug.", "S21 ambiguous Debug -> EB.Debug", regex=True)
    replace_in(main, "ReplicatedSequence.cs", r"(?<![\w.])(RPCMode|NetworkStateSynchronization)\b", r"EB.Replication.\1",
               "S22 ambiguous legacy-network enums", regex=True)
    for p in main.rglob("*.cs"):
        t = rd(p)
        if "markNoLogerReadable" in t:
            wr(p, t.replace("markNoLogerReadable", "markNoLongerReadable")); note("S23 UploadMeshData param typo fixed in 5.5+")
    replace_in(main, "MOTDWidget.cs", "new EB.Action<TransformersMOTDItem, MOTDTemplate>(HandleMOTDClick)",
               "new EB.Action<TransformersMOTDItem, MOTDTemplate>((i, d) => HandleMOTDClick(i, d))",
               "S24 method w/ optional param -> delegate lambda")
    replace_in(main, "TransformersHomeScreen.cs",
               "userProfile.GetMedalCount(), 1f, string.Empty, pitchShift: false, string.Empty, string.Empty)",
               "userProfile.GetMedalCount(), 1f, string.Empty, pitchShift: false, string.Empty, string.Empty, separators: true)",
               "S25 ambiguous overload (optional params)")
    p = main / "HeroesScreen.cs"
    if p.exists():
        t = rd(p)
        t2 = re.sub(r"foreach \(KeyValuePair<string, Building> building in Hub\.Instance\.BaseManager\.user\.buildings\)(\s*\{\s*)list\.Add\(building\.Value\);",
                    r"foreach (KeyValuePair<string, Building> buildingEntry in Hub.Instance.BaseManager.user.buildings)\1list.Add(buildingEntry.Value);", t)
        if t2 != t: wr(p, t2); note("S26 local name shadowing (CS0136)")
    replace_in(fp, "EB/Sparx/Hub.cs", "flag = AndroidClient.SkipPlayServicesInitialization();", "flag = true;",
               "S28 skip Play Services/GPG init (original GMS app id/resources unavailable; crashes on boot)")
    # --- equivalents of the IL patches in tools/patch_firstpass.py (offline revival) ---
    replace_in(fp, "EB/Sparx/EndPoint.cs",
               "protected bool HasInternetConnectivity => Application.internetReachability != NetworkReachability.NotReachable;",
               "protected bool HasInternetConnectivity => true;", "P1 EndPoint.HasInternetConnectivity -> true")
    replace_in(fp, "EB/Sparx/HttpEndPoint.cs",
               "public override bool IsHavingNetworkProblems => _retryCount >= 2 || !base.HasInternetConnectivity;",
               "public override bool IsHavingNetworkProblems => false;", "P2 HttpEndPoint.IsHavingNetworkProblems -> false")
    replace_in(fp, "EB/Sparx/PushManager.cs",
               "\t\t\telse\n\t\t\t{\n\t\t\t\tbase.State = SubSystemState.Error;\n\t\t\t}\n\t\t}\n\n\t\tpublic WebSocketState GetSocketState",
               "\t\t\telse\n\t\t\t{\n\t\t\t\tbase.State = SubSystemState.Connected;\n\t\t\t}\n\t\t}\n\n\t\tpublic WebSocketState GetSocketState",
               "P3 PushManager.OnGetPushToken without websocket -> Connected")
    # P4: keep the original "wait for every subsystem" guard (so TutorialManager has fetched before OnLoggedIn picks
    # the FTE or Home flow), but never wait more than 30s for subsystems that cannot connect offline.
    replace_in(fp, "EB/Sparx/Hub.cs",
               "\t\tprivate void SubSystemConnect()\n\t\t{\n\t\t\tDebug.Log(\"[SparxHub] SubSystemConnect\");\n",
               "\t\tprivate float _tftfConnectStart;\n\n\t\tprivate void SubSystemConnect()\n\t\t{\n\t\t\t_tftfConnectStart = UnityEngine.Time.realtimeSinceStartup;\n\t\t\tDebug.Log(\"[SparxHub] SubSystemConnect\");\n",
               "P4a Hub connect start time")
    replace_in(fp, "EB/Sparx/Hub.cs",
               "\t\t\tif (!flag)\n\t\t\t{\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tDebug.Log(\"[SparxHub] SubSystemConnected\");",
               "\t\t\tif (!flag && UnityEngine.Time.realtimeSinceStartup - _tftfConnectStart < 5f)\n\t\t\t{\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tDebug.Log(\"[SparxHub] SubSystemConnected\");",
               "P4 Hub.SubSystemConnecting waits for subsystems (5s cap)")
    replace_in(fp, "EB/Sparx/InvitesManager.cs",
               "string key = $\"{category}.{type}\";\n\t\t\tif (!privacySettings.ContainsKey(key))",
               "string key = $\"{category}.{type}\";\n\t\t\tif (privacySettings == null || !privacySettings.ContainsKey(key))",
               "P5 InvitesManager.InvitePrivacySetting null-safe")
    # logging: EB.Debug only buffers in release; mirror to logcat
    p = fp / "EB/Debug.cs"
    if p.exists():
        t = rd(p)
        for lvl, name in ((" I: ", "Log"), (" W: ", "LogWarning"), (" E: ", "LogError")):
            old = '_buffer.Push(text);\n\t\t\t\tif (Debug.LogMessageReceived != null)\n\t\t\t\t{\n\t\t\t\t\tDebug.LogMessageReceived(text, string.Empty, LogType.%s' % {"Log":"Log","LogWarning":"Warning","LogError":"Error"}[name]
            new = '_buffer.Push(text);\n\t\t\t\tUnityEngine.Debug.%s(text);\n\t\t\t\tif (Debug.LogMessageReceived != null)\n\t\t\t\t{\n\t\t\t\t\tDebug.LogMessageReceived(text, string.Empty, LogType.%s' % (name, {"Log":"Log","LogWarning":"Warning","LogError":"Error"}[name])
            if old in t:
                t = t.replace(old, new, 1); note("P6 mirror EB.Debug to UnityEngine.Debug (logcat)")
        wr(p, t)
    replace_in(fp, "EB/Sparx/Hub.cs",
               "\t\tprivate void Awake()\n\t\t{\n\t\t\tInstance = this;",
               "\t\tprivate void Awake()\n\t\t{\n\t\t\tSystem.Globalization.CultureInfo.DefaultThreadCurrentCulture = System.Globalization.CultureInfo.InvariantCulture;\n"
               "\t\t\tSystem.Globalization.CultureInfo.DefaultThreadCurrentUICulture = System.Globalization.CultureInfo.InvariantCulture;\n"
               "\t\t\tSystem.Threading.Thread.CurrentThread.CurrentCulture = System.Globalization.CultureInfo.InvariantCulture;\n\t\t\tInstance = this;",
               "P8 invariant culture (JSON floats were serialized as '304,79' on pt-BR devices)")
    replace_in(fp, "EB/Rendering/EBPostFXManager.cs", "\t\t\t\t_CurrentPostFX[i]?.Apply(src, depth, camera);",
               "\t\t\t\ttry { _CurrentPostFX[i]?.Apply(src, depth, camera); } catch (System.Exception) { }",
               "P9 post-FX effects: swallow per-effect exceptions (stub shaders -> NRE -> critical-error popup)")
    replace_in(fp, "EB/Rendering/EBPostFXManager.cs",
               "\t\t\t\tif (_CompositeShader == null)\n\t\t\t\t{\n\t\t\t\t\tDebug.LogError(\"Could not load postfx shader \" + text);\n\t\t\t\t\treturn;\n\t\t\t\t}",
               "\t\t\t\tif (_CompositeShader == null)\n\t\t\t\t{\n\t\t\t\t\t_CompositeShader = Shader.Find(\"Hidden/EB/Blit\");\n\t\t\t\t}\n\t\t\t\tif (_CompositeShader == null)\n\t\t\t\t{\n\t\t\t\t\tDebug.LogError(\"Could not load postfx shader \" + text);\n\t\t\t\t\treturn;\n\t\t\t\t}",
               "P10 generated post-FX composite shader falls back to Hidden/EB/Blit")
    # P11: Shader.Find -> ShaderFallback.Find (Resources/Shader310 copy when Shader.Find misses)
    wr(fp / "ShaderFallback.cs", """using UnityEngine;
using System.Text.RegularExpressions;

public static class ShaderFallback
{
	public static Shader Find(string name)
	{
		if (string.IsNullOrEmpty(name)) return null;
		Shader s = TftfResources.FindBundleShader(name);
		if (s != null) return s;
		s = Shader.Find(name);
		if (s != null && s.isSupported) return s;
		s = Resources.Load<Shader>("Shader310/" + Regex.Replace(name, "[^A-Za-z0-9]+", "_"));
		if (s != null) return s;
		if (name.Contains("(TextureClip)"))
		{
			string softName = name.Replace("(TextureClip)", "(SoftClip)");
			s = Shader.Find(softName);
			if (s != null && s.isSupported) return s;
			s = Resources.Load<Shader>("Shader310/" + Regex.Replace(softName, "[^A-Za-z0-9]+", "_"));
			if (s != null) return s;
		}
		// Text/font materials prefer the authored text shaders over a generated Shader310 stub. "Text" must not match "Texture"
		// (NGUI's "(TextureClip)", "Unlit/Texture"): TFTF/Text paints black texels in the vertex colour, so images got white patches.
		if (Regex.IsMatch(name, "Text(?!ure)|Font", RegexOptions.IgnoreCase))
		{
			foreach (string tfb in new string[] { "TFTF/Text", "GUI/Text Shader", "GUI/Text Shader (SoftClip)", "Unlit/Text" })
			{
				Shader t = Shader.Find(tfb);
				if (t != null && t.isSupported) return t;
			}
		}
		if (name.Contains("(SoftClip)") || name.Contains("(TextureClip)"))
		{
			bool isTxt = Regex.IsMatch(name, "Text(?!ure)|Font", RegexOptions.IgnoreCase);
			bool isAdd = name.IndexOf("Additive", System.StringComparison.OrdinalIgnoreCase) >= 0;
			s = Resources.Load<Shader>(isTxt ? "Shader310/Hidden_TFTF_Text_SoftClip_" : isAdd ? "Shader310/Hidden_EBG_UI_AdditiveColored_SoftClip_" : "Shader310/Hidden_EBG_UI_BlendColored_SoftClip_");
			if (s != null) return s;
		}
		// Never hand back null: a Material(null) throws and the game turns that into a critical error.
		foreach (string fb in new string[] { "Sprites/Default", "UI/Default", "Unlit/Transparent", "Hidden/Internal-Colored" })
		{
			s = Shader.Find(fb);
			if (s != null) return s;
		}
		Shader[] all = Resources.FindObjectsOfTypeAll<Shader>();
		return all != null && all.Length > 0 ? all[0] : null;
	}
}
""")
    for p in list(fp.rglob("*.cs")) + list(main.rglob("*.cs")):
        if p.name == "ShaderFallback.cs": continue
        t = rd(p)
        t2, n = re.subn(r"(?<![\w.])Shader\.Find\(", "ShaderFallback.Find(", t)
        if n: wr(p, t2); note("P11 Shader.Find -> ShaderFallback.Find", n)
    # D1: runtime scene diagnostics (cameras, renderers) logged every 15s; remove once rendering is understood
    wr(fp / "TftfDiag.cs", """using System.Text;
using UnityEngine;

public class TftfDiag : MonoBehaviour
{
	[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
	private static void Boot()
	{
		GameObject go = new GameObject("TftfDiag");
		DontDestroyOnLoad(go);
		go.AddComponent<TftfDiag>();
	}

	private float _next = 20f;
	private float _nextGlobals = 0f;
	private float _nextFast = 0f;
	private static bool _fastSwap;

	private static bool _lodLogged;
	private static readonly System.Collections.Generic.HashSet<int> _swapped = new System.Collections.Generic.HashSet<int>();
	private static Shader _swapShader;
	private static Shader _fxShader;
	private static Shader _skyShader;
	private static bool _skyMissLogged;

	// The game's lights only push shader globals (EBLight), so nothing casts a shadow: one real directional light follows the scene's sun
	// (_EBDirectionalLightDirection) and casts soft shadows onto and from the TFTF/PbrLite materials. tftf/noshadows.txt switches it off.
	private static Light _sun;
	private static void EnsureSun()
	{
		if (System.IO.File.Exists(System.IO.Path.Combine(Application.persistentDataPath, "tftf/noshadows.txt")))
		{
			if (_sun != null) _sun.enabled = false;
			return;
		}
		if (_sun == null)
		{
			GameObject g = new GameObject("TftfSun");
			DontDestroyOnLoad(g);
			_sun = g.AddComponent<Light>();
			_sun.type = LightType.Directional;
			_sun.color = Color.white;
			_sun.intensity = 1f;
			_sun.shadows = LightShadows.Soft;
			_sun.shadowStrength = 0.95f;
			_sun.shadowBias = 0.05f;
			_sun.shadowNormalBias = 0.4f;
			_sun.renderMode = LightRenderMode.ForcePixel;
			QualitySettings.shadows = ShadowQuality.All;
			QualitySettings.shadowResolution = ShadowResolution.VeryHigh;
			QualitySettings.shadowDistance = 35f;
			QualitySettings.shadowCascades = 2;
			QualitySettings.shadowProjection = ShadowProjection.StableFit;
			Debug.Log("[DIAG] quality before: textureLimit=" + QualitySettings.masterTextureLimit + " pixelLights=" + QualitySettings.pixelLightCount + " aniso=" + QualitySettings.anisotropicFiltering + " lodBias=" + QualitySettings.lodBias + " levels=" + string.Join(",", QualitySettings.names));
			QualitySettings.masterTextureLimit = 0;          // full-resolution textures (the game runs at the Fastest level)
			QualitySettings.pixelLightCount = Mathf.Max(4, QualitySettings.pixelLightCount);
			QualitySettings.anisotropicFiltering = AnisotropicFiltering.ForceEnable;
			QualitySettings.antiAliasing = 4;
			QualitySettings.lodBias = Mathf.Max(2f, QualitySettings.lodBias);
			Debug.Log("[DIAG] TFTF sun light created: supportsShadows=" + SystemInfo.supportsShadows + " quality=" + QualitySettings.names[QualitySettings.GetQualityLevel()] + " shadows=" + QualitySettings.shadows + " dist=" + QualitySettings.shadowDistance);
		}
		_sun.enabled = (Application.platform != RuntimePlatform.Android);
	}

	// Every frame: the key light comes from the camera's upper left front (TFTF/PbrLite reads _TftfLightDir), and the shadow light matches it.
	// fights are lit by a much brighter arena than the base and story map
	private const float DefaultExposure = 1f, DefaultSun = 2.8f, FightExposure = 0.3f, FightSun = 1.5f, FightAmbient = 1f, FightRim = 1f, FightSat = 0.95f, FightContrast = 1.05f, FightFog = 0.45f, FightWarm = 0.05f;
	private const float RobotMenuExposure = 1f, RobotMenuSat = 1f;      // robots on the squad / selection screens (not in a fight)
	private static readonly string[] TuneNames = { "exposure", "sun", "ambient", "rim", "sat", "contrast", "fog", "warm" };
	// BattleArbiter lives in the main assembly, which this first-pass script cannot reference: reach it by reflection.
	private static System.Type _arbiterType;
	private static bool InFight()
	{
		try
		{
			if (_arbiterType == null) _arbiterType = System.Type.GetType("BattleArbiter, Assembly-CSharp");
			if (_arbiterType == null) return false;
			object inst = _arbiterType.GetProperty("Instance").GetValue(null, null);
			if (inst == null) return false;
			System.Reflection.MethodInfo m = _arbiterType.GetMethod("IsCurrentState");
			foreach (string st in new string[] { "Intro", "Main", "CinematicSpecial", "WaitForKnockout", "Timeout", "Outro" })
				if ((bool)m.Invoke(inst, new object[] { st })) return true;
		}
		catch (System.Exception) { }
		return false;
	}

	// The average colour of the arena's sky texture, pushed as _TftfSky (rgb scaled up so a mid sky gives about the old fixed colour).
	private static Texture _skySampled;
	private static Vector3 _skyRgb;
	private static void SampleSky()
	{
		foreach (Renderer r in Object.FindObjectsOfType<Renderer>())
		{
			if (r.name != "Sky" || r.sharedMaterial == null) continue;
			Texture t = r.sharedMaterial.HasProperty("_MainTex") ? r.sharedMaterial.mainTexture : null;      // the donor sky has no _MainTex: asking logged an error every second
			if (t == null && r.sharedMaterial.HasProperty("_base_tex")) t = r.sharedMaterial.GetTexture("_base_tex");
			if (t == null || t == _skySampled) return;
			_skySampled = t;
			RenderTexture rt = RenderTexture.GetTemporary(8, 8, 0, RenderTextureFormat.ARGB32);
			Graphics.Blit(t, rt);
			RenderTexture prev = RenderTexture.active;
			RenderTexture.active = rt;
			Texture2D px = new Texture2D(8, 8, TextureFormat.RGBA32, false);
			px.ReadPixels(new Rect(0, 0, 8, 8), 0, 0);
			RenderTexture.active = prev;
			RenderTexture.ReleaseTemporary(rt);
			Color sum = Color.black;
			Color[] cs = px.GetPixels();
			foreach (Color c in cs) sum += c;
			Object.Destroy(px);
			Color avg = sum / cs.Length;
			Color g = new Color(Mathf.Pow(avg.r, 2.2f), Mathf.Pow(avg.g, 2.2f), Mathf.Pow(avg.b, 2.2f));      // the shader lights in linear space
			float peak = Mathf.Max(0.02f, Mathf.Max(g.r, Mathf.Max(g.g, g.b)));
			float k = Mathf.Clamp(0.34f / peak, 0.4f, 6f);                                                   // normalise so the brightest channel is about 0.34
			_skyRgb = new Vector3(g.r * k, g.g * k, g.b * k);
			Debug.Log("[DIAG] sky colour from " + t.name + " avg=" + avg + " -> " + (g * k));
			return;
		}
	}

	// The arena's baked lightmap for TFTF/PbrLite: alpha = baked sun shadow and AO in both the forward and the deferred map; the forward
	// map's rgb also holds baked local lights. Merged arenas only load the deferred one (globalMaximumLOD is maxed).
	private static Texture _lmSrc, _lmFwd;
	private static Texture ArenaLightmap()
	{
		Texture t = null;
		try
		{
			if (EB.Rendering.EBTimeOfDayManager.IsInitialized)
			{
				EB.Rendering.EBTimeOfDayManager.EBTimeOfDay tod = EB.Rendering.EBTimeOfDayManager.Instance.GetActiveTimeOfDay();
				int fwd = (int)EB.Rendering.EBLightmapSettings.eLIGHTMAP_TYPE.Forward;
				if (tod != null && tod.Lightmaps != null && tod.Lightmaps.Length > 0) t = tod.Lightmaps.Length > fwd ? tod.Lightmaps[fwd] : tod.Lightmaps[0];
			}
		}
		catch (System.Exception) { }
		if (t == _lmSrc) return _lmFwd;
		_lmSrc = t;
		_lmFwd = null;
		if (t != null && t.name.Contains("Forward_Environment")) _lmFwd = t;
		else if (t != null)
		{
			string want = t.name.Replace("Deferred_Environment", "Forward_Environment").Replace("Baked_Environment", "Forward_Environment");
			foreach (Texture2D ct in Resources.FindObjectsOfTypeAll<Texture2D>()) if (ct.name == want) { _lmFwd = ct; break; }
			if (_lmFwd == null && t.name.Contains("Deferred_Environment")) _lmFwd = t;
		}
		Debug.Log("[DIAG] arena lightmap: tod=" + (t != null ? t.name : "none") + " -> " + (_lmFwd != null ? _lmFwd.name + " " + _lmFwd.width : "none"));
		return _lmFwd;
	}

	private static float _dbgNext;
	private static string _globalsLogged;
	private static void AimSun()
	{
		if (Time.realtimeSinceStartup >= _dbgNext)
		{
			_dbgNext = Time.realtimeSinceStartup + 1f;
			float dv = 0f;
			try { string f = System.IO.Path.Combine(Application.persistentDataPath, "tftf/dbg.txt"); if (System.IO.File.Exists(f)) float.TryParse(System.IO.File.ReadAllText(f).Trim(), out dv); } catch (System.Exception) { }
			Shader.SetGlobalFloat("_TftfDebug", dv);
			bool inFight = InFight();
			string gl = "fight=" + inFight + " exp=" + Shader.GetGlobalFloat("_EBExposure") + " emisExp=" + Shader.GetGlobalFloat("_EBEmissiveExposure") + " tm=" + Shader.GetGlobalVector("_EBToneMapResponse") + " pmrem=" + Shader.GetGlobalVector("_PMREMScale") + " sunLum=" + Shader.GetGlobalVector("_EBDirectionalLightLuminanceIntensityValueShift");
			if (gl != _globalsLogged) { _globalsLogged = gl; Debug.Log("[DIAG] EB globals " + gl); }
			// lighting values, per screen type; tftf/tune.txt overrides them with "name value" lines (see TuneNames) without a rebuild
			float[] cur = inFight ? new float[] { FightExposure, FightSun, FightAmbient, FightRim, FightSat, FightContrast, FightFog, FightWarm } : new float[] { DefaultExposure, DefaultSun, 1f, 1f, 1f, 1f, 0f, 0f };
			try
			{
				string tf = System.IO.Path.Combine(Application.persistentDataPath, "tftf/tune.txt");
				if (System.IO.File.Exists(tf))
					foreach (string tl in System.IO.File.ReadAllLines(tf))
					{
						string[] kv = tl.Trim().Split(new char[] { ' ', '=', ':' }, System.StringSplitOptions.RemoveEmptyEntries);
						float tv;
						if (kv.Length != 2 || !float.TryParse(kv[1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out tv)) continue;
						string kn = kv[0].ToLowerInvariant();
						if (kn == "bloom") { TftfBloom.Amount = tv; continue; }
						if (kn == "emis") { Shader.SetGlobalFloat("_TftfEmis", tv); continue; }
						if (kn == "bloomthr") { TftfBloom.Threshold = tv; continue; }
						if (kn == "bloomgain") { TftfBloom.ThresholdGain = tv; continue; }
						// "_Name value" sets a shader global float, "v_Name value" a global vector (all four components)
						if (kv[0].StartsWith("_")) { Shader.SetGlobalFloat(kv[0], tv); continue; }
						if (kv[0].StartsWith("v_")) { Shader.SetGlobalVector(kv[0].Substring(1), new Vector4(tv, tv, tv, tv)); continue; }
						bool fightKey = kn.StartsWith("f");
						if (fightKey != inFight) continue;
						int ki = System.Array.IndexOf(TuneNames, fightKey ? kn.Substring(1) : kn);
						if (ki >= 0) cur[ki] = tv;
					}
			}
			catch (System.Exception) { }
			Shader.SetGlobalVector("_TftfTune", new Vector4(cur[0], cur[1], cur[6], cur[7]));
			Shader.SetGlobalVector("_TftfGrade", new Vector4(cur[2], cur[3], cur[4], cur[5]));
			Shader.SetGlobalVector("_TftfRobot", inFight ? new Vector4(1f, 1f, 0f, 0f) : new Vector4(RobotMenuExposure, RobotMenuSat, 0f, 0f));
			Texture lmTex = inFight ? ArenaLightmap() : null;
			Shader.SetGlobalFloat("_TftfLmOn", lmTex == null ? 0f : lmTex.name.Contains("Forward_Environment") ? 2f : 1f);
			if (lmTex != null) Shader.SetGlobalTexture("_TftfLm", lmTex);
			SampleSky();
			Shader.SetGlobalVector("_TftfSky", _skyRgb.sqrMagnitude > 0f ? new Vector4(_skyRgb.x, _skyRgb.y, _skyRgb.z, inFight ? 1f : 0.2f) : Vector4.zero);
			// dev: tftf/hide.txt lists renderer-name parts (one per line) to switch off; the matches are logged
			try
			{
				string hf = System.IO.Path.Combine(Application.persistentDataPath, "tftf/hide.txt");
				if (System.IO.File.Exists(hf))
				{
					string[] hl = System.IO.File.ReadAllLines(hf);
					foreach (Renderer hr in Object.FindObjectsOfType<Renderer>())
					{
						if (!hr.enabled) continue;
						foreach (string hp in hl) if (hp.Trim().Length > 0 && hr.name.IndexOf(hp.Trim(), System.StringComparison.OrdinalIgnoreCase) >= 0) { hr.enabled = false; Debug.Log("[TFTF] hid renderer " + hr.name); break; }
					}
				}
			}
			catch (System.Exception) { }
		}
		Camera cam = Camera.main;
		if (cam == null) foreach (Camera c in Camera.allCameras) if (c.name == "RigCamera") cam = c;
		if (cam == null) { Shader.SetGlobalVector("_TftfLightDir", Vector4.zero); return; }
		Transform t = cam.transform;
		Vector3 L = (-0.9f * t.right + new Vector3(0f, 0.55f, 0f) - 0.05f * t.forward).normalized;      // from the side: surfaces facing the camera are only partly lit
		Shader.SetGlobalVector("_TftfLightDir", new Vector4(L.x, L.y, L.z, 0f));
		if (_sun != null && _sun.enabled) _sun.transform.rotation = Quaternion.LookRotation(-L);
	}

	// The donor sky shader writes alpha 1, which TftfBloom takes as full glow (white sky): a second material rewrites the alpha.
	private static Material _skyMask;
	private static void AddSkyGlowMask(Renderer r)
	{
		Material[] ms = r.sharedMaterials;
		int q = 0;
		foreach (Material x in ms) { if (x == null) continue; if (x.name == "tftf_skymask") return; q = Mathf.Max(q, x.renderQueue); }
		if (_skyMask == null)
		{
			Shader s = ShaderFallback.Find("TFTF/SkyGlowMask");
			if (s == null || s.name != "TFTF/SkyGlowMask") return;
			_skyMask = new Material(s) { name = "tftf_skymask" };
		}
		// the donor dome may draw after the opaque scene (queue > 2000): the mask has to come right after it, not at Background+1
		Material mk = new Material(_skyMask) { name = "tftf_skymask" };
		mk.renderQueue = q + 1;
		Material[] nms = new Material[ms.Length + 1];
		ms.CopyTo(nms, 0);
		nms[ms.Length] = mk;
		r.sharedMaterials = nms;
		Debug.Log("[DIAG] sky glow mask on " + r.name + " (" + (ms.Length > 0 && ms[0] != null ? ms[0].name + " shader=" + ms[0].shader.name : "?") + ") queue=" + q);
	}

	// The donor PBR shaders draw nothing in this pipeline: give those renderers a plain textured material.
	private static void SwapPbr()
	{
		if (_swapShader == null) _swapShader = ShaderFallback.Find("TFTF/PbrLite"); if (_swapShader == null || _swapShader.name != "TFTF/PbrLite") _swapShader = ShaderFallback.Find("TFTF/LitTex"); if (_swapShader == null || (_swapShader.name != "TFTF/LitTex" && _swapShader.name != "TFTF/PbrLite")) _swapShader = ShaderFallback.Find("EBG/UI/Opaque");
		if (_swapShader == null) return;
		if (_fxShader == null) _fxShader = ShaderFallback.Find("TFTF/AddFx");
		string[] prefs = new string[] { "_base_tex", "_BaseTex", "_MainTex", "_BaseMap", "_AlbedoTex", "_Albedo", "_DiffuseTex", "_Diffuse" };
		foreach (Renderer r in Object.FindObjectsOfType<Renderer>())
		{
			if (r.name == "Sky" && EB.Rendering.EBGBuffer.GetCurrentRenderPath(EB.Rendering.EBGBuffer.eMRT_BUFFER.kMain) == EB.Rendering.EBGBuffer.eRENDER_PATH.Forward) AddSkyGlowMask(r);
			Material[] mats = r.sharedMaterials;
			bool changed = false;
			for (int i = 0; i < mats.Length; i++)
			{
				Material m = mats[i];
				if (m == null || m.shader == null) continue;
				if (m.name.EndsWith("_swap")) continue;      // already a stand-in
				string n = m.shader.name;
				// the blob "contact shadow" quads under the feet and hips use an opaque white-on-black mask on Windows/iOS stand-in shaders;
				// Android with native 9.2.0 shaders renders real ContactShadow cleanly.
				if ((Application.platform == RuntimePlatform.WindowsPlayer || Application.platform == RuntimePlatform.IPhonePlayer) && n == "EB/Misc/ContactShadow") { if (r.enabled) r.enabled = false; continue; }
				// deferred light flare sprite-sheet quads (e.g. light_flare_fx_t_lightglows) draw as 4x2 checkerboards in Forward/ForwardWithRT
				if (m.name.StartsWith("light_flare_") || m.name.Contains("lightglow")) { if (r.enabled) r.enabled = false; continue; }
				// Keep donor PBR only when this graphics API can run it. Android bundles can carry named
				// shaders without a Windows/D3D variant; those must reach the textured fallback below.
				if (n.StartsWith("Hidden/PBR") && m.shader.isSupported) continue;
				if (!(n.StartsWith("Hidden/GridReveal") || n.Length == 0 || !m.shader.isSupported)) continue;      // empty name: a donor shader that did not load (magenta)
				if (n.Length == 0 || !m.shader.isSupported)      // lights, sky and flares are drawn by the game's own deferred passes: leave them alone
				{
					string rn = r.name;
					if (rn.Contains("LightMerged") || rn.Contains("Arealight") || rn.Contains("LensFlare") || rn.Contains("Shadow")) continue;
					if (rn == "Sky" || m.name.StartsWith("skybox"))
					{
						// the sky dome's donor shader did not compile (magenta sky): its own texture on an unlit background shader
						if (_skyShader == null) _skyShader = ShaderFallback.Find("TFTF/SkyLite");
						Texture skyTex = m.HasProperty("_base_tex") ? m.GetTexture("_base_tex") : null;
						if (skyTex == null)
						{
							// a material whose shader failed exposes no properties: find the dome's texture by name (skybox_0 day, _1 night, _2 sandstorm)
							string want = m.name.Contains("skybox_1") ? "night" : m.name.Contains("skybox_2") ? "sandstorm" : "day";
							foreach (Texture2D ct in Resources.FindObjectsOfTypeAll<Texture2D>())
							{
								string tn = ct.name.ToLowerInvariant();
								if (tn.Contains("sky") && tn.Contains(want) && !tn.StartsWith("fx_")) { skyTex = ct; break; }
							}
							if (skyTex == null) foreach (Texture2D ct in Resources.FindObjectsOfTypeAll<Texture2D>()) { string tn = ct.name.ToLowerInvariant(); if (tn.Contains("sky") && !tn.StartsWith("fx_") && !tn.Contains("mist")) { skyTex = ct; break; } }
						}
						if (_skyShader == null || skyTex == null) { if (!_skyMissLogged) { _skyMissLogged = true; Debug.Log("[DIAG] sky swap skipped: shader=" + (_skyShader != null) + " tex=" + (skyTex != null) + " mat=" + m.name); } continue; }
						Material sm = new Material(_skyShader);
						sm.name = m.name + "_swap";
						sm.mainTexture = skyTex;
						mats[i] = sm; changed = true;
						Debug.Log("[DIAG] swapped sky " + m.name + " tex=" + skyTex.name);
						continue;
					}
				}
				int id = m.GetInstanceID();
				Material source = ReadDonorProperties(m);
				Texture tex = null;
				string texProp = null;
				foreach (string pn in prefs) { if (m.HasProperty(pn)) { tex = m.GetTexture(pn); if (tex != null) { texProp = pn; break; } } }
				if (tex == null) foreach (string pn in m.GetTexturePropertyNames()) { if (pn.Contains("emissive") || pn.Contains("damage") || pn.Contains("translucency") || pn.Contains("normal") || pn.Contains("composite") || pn.Contains("metallic") || pn.Contains("roughness") || pn.Contains("_ao")) continue; Texture t = m.GetTexture(pn); if (t != null) { tex = t; break; } }
				bool tftfFx = _fxShader != null && (m.renderQueue >= 2500 || m.name.StartsWith("fx_"));     // glow cards, trails, hit/special effects
				Material nm = new Material(tftfFx ? _fxShader : _swapShader);
				nm.name = m.name + "_swap";
				if (tex != null) nm.mainTexture = tex;
				// keep the texture's tiling: terrain materials tile by world units (0.035 per metre), which the default 1 turned into noise
				if (texProp != null) { nm.mainTextureScale = m.GetTextureScale(texProp); nm.mainTextureOffset = m.GetTextureOffset(texProp); }
				nm.color = Color.white;
				if (nm.HasProperty("_Blend") && n.StartsWith("Hidden/PBRTerrain")) nm.SetVector("_Blend", new Vector4(0f, 1f, 0f, 1f));      // world-projected terrain
				if (nm.HasProperty("_IsSkinned")) nm.SetFloat("_IsSkinned", r is SkinnedMeshRenderer ? 1f : 0f);
				if (nm.HasProperty("_Base2Tex") && m.HasProperty("_base2_tex") && m.HasProperty("_mask_tex") && m.GetTexture("_base2_tex") != null && m.GetTexture("_mask_tex") != null)
				{
					nm.SetTexture("_Base2Tex", m.GetTexture("_base2_tex"));
					nm.SetTexture("_MaskTex", m.GetTexture("_mask_tex"));
					Vector2 s2 = m.GetTextureScale("_base2_tex"), o2 = m.GetTextureOffset("_base2_tex"), sm = m.GetTextureScale("_mask_tex"), om = m.GetTextureOffset("_mask_tex");
					nm.SetVector("_Base2ST", new Vector4(s2.x, s2.y, o2.x, o2.y));
					nm.SetVector("_MaskST", new Vector4(sm.x, sm.y, om.x, om.y));
					nm.SetVector("_Blend", new Vector4(m.HasProperty("_blendoffset_range") ? m.GetFloat("_blendoffset_range") : 0f, m.HasProperty("_blendremap_range") ? m.GetFloat("_blendremap_range") : 1f, 1f, n.StartsWith("Hidden/PBRTerrain") ? 1f : 0f));
				}
				if (tftfFx)
				{
					// effect meshes glow with their emissive map (or base map) in their emissive tint; nothing to draw otherwise
					Texture fxTex = source.HasProperty("_emissive_tex") ? source.GetTexture("_emissive_tex") : null;
					if (fxTex == null && source.HasProperty("_base_tex")) fxTex = source.GetTexture("_base_tex");
					if (fxTex != null) nm.mainTexture = fxTex;
					Color fxCol = source.HasProperty("_emissive_intensity_col") ? source.GetColor("_emissive_intensity_col") : Color.white;
		if (fxCol.maxColorComponent < 0.01f) fxCol = Color.white;
					nm.color = fxTex != null ? fxCol : Color.black;
					if (source.HasProperty("_emissive_overbright_range")) nm.SetFloat("_EmisOver", source.GetFloat("_emissive_overbright_range"));
					if (source.HasProperty("_emissive_ramp_range")) nm.SetFloat("_EmisRamp", source.GetFloat("_emissive_ramp_range"));
					nm.SetFloat("_UseVC", r is ParticleSystemRenderer || r is TrailRenderer || r is LineRenderer ? 1f : 0f);
				}
				if (nm.HasProperty("_NormalTex"))
				{
					Texture tn = m.HasProperty("_normal_tex") ? m.GetTexture("_normal_tex") : null, tm = m.HasProperty("_metallic_tex") ? m.GetTexture("_metallic_tex") : null;
					Texture tr = m.HasProperty("_roughness_tex") ? m.GetTexture("_roughness_tex") : null, ta = m.HasProperty("_ao_tex") ? m.GetTexture("_ao_tex") : null, te = m.HasProperty("_emissive_tex") ? m.GetTexture("_emissive_tex") : null;
					if (tn != null) nm.SetTexture("_NormalTex", tn);
					if (tm != null) nm.SetTexture("_MetalTex", tm);
					if (tr != null) nm.SetTexture("_RoughTex", tr);
					if (ta != null) nm.SetTexture("_AoTex", ta);
					if (te != null) { nm.SetTexture("_EmisTex", te); if (m.HasProperty("_emissive_intensity_col")) nm.SetColor("_EmisColor", m.GetColor("_emissive_intensity_col") * 3f); }
					nm.SetVector("_Flags", new Vector4(tn != null ? 1f : 0f, tm != null ? 1f : 0f, tr != null ? 1f : 0f, ta != null ? 1f : 0f));
					nm.SetFloat("_MetalAmt", tm != null ? 1f : (m.HasProperty("_metallic_range") ? Mathf.Clamp01(m.GetFloat("_metallic_range")) : 0f));
					Texture tc = m.HasProperty("_pbr_composite_tex") ? m.GetTexture("_pbr_composite_tex") : null;      // robots: R roughness, G AO, B emissive packed together
					if (tc != null && tm == null && tr == null && ta == null)
					{
						nm.SetTexture("_CompTex", tc); nm.SetFloat("_CompOn", 1f); if (m.HasProperty("_emissive_intensity_col")) nm.SetColor("_EmisColor", m.GetColor("_emissive_intensity_col") * 3f);
						// the composite and normal maps are atlases shared by several materials: each material addresses its part through its own ST
						Vector2 cs = m.GetTextureScale("_pbr_composite_tex"), co = m.GetTextureOffset("_pbr_composite_tex");
						nm.SetVector("_CompST", new Vector4(cs.x, cs.y, co.x, co.y));
						if (tn != null) { Vector2 ns = m.GetTextureScale("_normal_tex"), no = m.GetTextureOffset("_normal_tex"); nm.SetVector("_NormalST", new Vector4(ns.x, ns.y, no.x, no.y)); nm.SetFloat("_NmMetal", 1f); }
						if (m.HasProperty("_emissive_pulse_intensity_range") && m.HasProperty("_emissive_pulse_time_range"))
							nm.SetVector("_EmisPulse", new Vector4(m.GetFloat("_emissive_pulse_intensity_range"), m.GetFloat("_emissive_pulse_time_range"), 0f, 0f));
					}
					nm.SetFloat("_RoughAmt", tr != null ? 1f : (m.HasProperty("_roughness_range") ? Mathf.Clamp01(m.GetFloat("_roughness_range")) : 0.6f));
					if (m.HasProperty("_emissive_overbright_range")) nm.SetFloat("_EmisOver", m.GetFloat("_emissive_overbright_range"));
					if (m.HasProperty("_emissive_ramp_range")) nm.SetFloat("_EmisRamp", m.GetFloat("_emissive_ramp_range"));
				}
				// static arena meshes with a lightmap uv (the donor shader name says LIGHTMAP_ON, or it did not load and lost its name)
				if (!tftfFx && nm.HasProperty("_LmOn") && r is MeshRenderer && (n.Contains("LIGHTMAP_ON") || n.Length == 0 || !m.shader.isSupported))
				{
					MeshFilter lf = r.GetComponent<MeshFilter>();
					if (lf != null && lf.sharedMesh != null && lf.sharedMesh.HasVertexAttribute(UnityEngine.Rendering.VertexAttribute.TexCoord1)) nm.SetFloat("_LmOn", 1f);
				}
				if (!tftfFx) CopyEmission(source, nm, n);
				if (source != m) Object.Destroy(source);
				mats[i] = nm; changed = true;
				if (_swapped.Add(id)) Debug.Log("[DIAG] swapped " + r.name + " shader=" + n.Substring(0, Mathf.Min(48, n.Length)) + " tex=" + (tex != null ? tex.name : "none") + " props=" + string.Join(",", m.GetTexturePropertyNames()));
			}
			ParticleSystemRenderer psr = r as ParticleSystemRenderer;
			if (psr != null && psr.trailMaterial != null && psr.trailMaterial.shader != null && IsBrokenFx(psr.trailMaterial)) ConvertFx(psr.trailMaterial);
			if (changed)
			{
				r.sharedMaterials = mats;
				// the game's renderers have Unity shadows switched off (it had its own shadow system): the TFTF sun needs them
				bool isSky = r.name == "Sky";
				r.shadowCastingMode = isSky ? UnityEngine.Rendering.ShadowCastingMode.Off : UnityEngine.Rendering.ShadowCastingMode.On;
				r.receiveShadows = !isSky;
				MeshFilter mf2 = r.GetComponent<MeshFilter>();
				Mesh m2 = mf2 != null ? mf2.sharedMesh : null;
				if (!(r is SkinnedMeshRenderer) && m2 != null && m2.isReadable && m2.colors32.Length == 0)
				{
					Color32[] white = new Color32[m2.vertexCount];
					for (int ci = 0; ci < white.Length; ci++) white[ci] = new Color32(255, 255, 255, 255);
					m2.colors32 = white;
					Debug.Log("[DIAG] painted white vertex colors on " + r.name + " (" + white.Length + ")");
				}
			}
		}
	}

	// Effect materials whose donor shader did not load draw magenta from the frame they spawn until the next SwapPbr. Converting the
	// loaded material assets themselves to TFTF/AddFx means later instances (hits, specials, trails) are already right when they appear.
	private static readonly System.Collections.Generic.HashSet<int> _fxSeen = new System.Collections.Generic.HashSet<int>();
	private static bool IsBrokenFx(Material m)
	{
		string n = m.shader.name;
		if (m.name.EndsWith("_swap") || m.name.StartsWith("skybox")) return false;
		if (m.name.Contains("LightMerged") || m.name.StartsWith("AreaLight") || m.name.StartsWith("SpotLight") || m.name.StartsWith("PointLight") || m.name.StartsWith("TubeLight")) return false;
		if (Application.platform == RuntimePlatform.Android && m.shader.isSupported) return false;
		if (n.StartsWith("EB/Particle/") && (!m.shader.isSupported || Application.platform == RuntimePlatform.WindowsPlayer)) return true;
		if (!(n.StartsWith("Hidden/PBR") || n.Length == 0 || !m.shader.isSupported)) return false;
		return m.renderQueue >= 2500 || m.name.StartsWith("fx_") || m.HasProperty("_particle_lifetime_color_tex");
	}
	private static void CopyEmission(Material source, Material target, string shaderName)
	{
		if (!target.HasProperty("_EmisCompOn")) return;
		if (shaderName.Contains("_EMISSIVE_NONE")) { target.SetFloat("_EmisOver", 0f); return; }
		Texture emission = source.HasProperty("_emissive_tex") ? source.GetTexture("_emissive_tex") : null;
		Texture packed = source.HasProperty("_pbr_composite_tex") ? source.GetTexture("_pbr_composite_tex") : null;
		if (emission == null && packed == null) return;
		if (packed != null && emission == null)
		{
			target.SetTexture("_CompTex", packed); target.SetFloat("_EmisCompOn", 1f);
			Vector2 scale = source.GetTextureScale("_pbr_composite_tex"), offset = source.GetTextureOffset("_pbr_composite_tex");
			target.SetVector("_CompST", new Vector4(scale.x, scale.y, offset.x, offset.y));
		}
		else
		{
			target.SetTexture("_EmisTex", emission);
			target.SetTextureScale("_EmisTex", source.GetTextureScale("_emissive_tex"));
			target.SetTextureOffset("_EmisTex", source.GetTextureOffset("_emissive_tex"));
		}
		if (source.HasProperty("_emissive_intensity_col")) target.SetColor("_EmisColor", source.GetColor("_emissive_intensity_col") * 3f);
		if (source.HasProperty("_emissive_overbright_range")) target.SetFloat("_EmisOver", source.GetFloat("_emissive_overbright_range"));
		if (source.HasProperty("_emissive_ramp_range")) target.SetFloat("_EmisRamp", source.GetFloat("_emissive_ramp_range"));
		if (source.HasProperty("_emissive_pulse_intensity_range") && source.HasProperty("_emissive_pulse_time_range"))
			target.SetVector("_EmisPulse", new Vector4(source.GetFloat("_emissive_pulse_intensity_range"), source.GetFloat("_emissive_pulse_time_range"), 0f, 0f));
		Debug.Log("[DIAG] restored emission " + target.name + " texture=" + (emission != null ? emission.name : packed.name));
	}

	private static Shader _propertyShader;
	private static Material ReadDonorProperties(Material material)
	{
		if (material.shader != null && material.shader.isSupported) return material;
		if (_propertyShader == null) _propertyShader = Shader.Find("TFTF/DonorProperties");
		if (_propertyShader == null) return material;
		Material copy = new Material(material);
		copy.shader = _propertyShader;
		return copy;
	}

	private static void ConvertFx(Material m)
	{
		if (_fxShader == null) _fxShader = ShaderFallback.Find("TFTF/AddFx");
		if (_fxShader == null || _fxShader.name != "TFTF/AddFx") return;
		Material source = ReadDonorProperties(m);
		Texture fxTex = source.HasProperty("_emissive_tex") ? source.GetTexture("_emissive_tex") : null;
		if (fxTex == null && source.HasProperty("_base_tex")) fxTex = source.GetTexture("_base_tex");
		if (fxTex == null && source.HasProperty("_MainTex")) fxTex = source.GetTexture("_MainTex");
		Color fxCol = source.HasProperty("_emissive_intensity_col") ? source.GetColor("_emissive_intensity_col") : Color.white;
		if (fxCol.maxColorComponent < 0.01f) fxCol = Color.white;
		float over = source.HasProperty("_emissive_overbright_range") ? source.GetFloat("_emissive_overbright_range") : 8f;
		float ramp = source.HasProperty("_emissive_ramp_range") ? source.GetFloat("_emissive_ramp_range") : 1f;
		bool particle = System.Array.IndexOf(m.GetTexturePropertyNames(), "_particle_lifetime_color_tex") >= 0;
		Debug.Log("[DIAG] fx before convert: " + source.name + " shader='" + source.shader.name + "' ok=" + source.shader.isSupported + " q=" + source.renderQueue + " texProps=" + string.Join(",", source.GetTexturePropertyNames()) + " has(_emissive_tex)=" + source.HasProperty("_emissive_tex"));
		if (source != m) Object.Destroy(source);
		m.shader = _fxShader;
		m.mainTexture = fxTex;
		m.color = fxTex != null ? fxCol : Color.black;
		m.SetFloat("_EmisOver", over);
		m.SetFloat("_EmisRamp", ramp);
		m.SetFloat("_UseVC", particle ? 1f : 0f);
		Debug.Log("[DIAG] fx material converted in place: " + m.name + " tex=" + (fxTex != null ? fxTex.name : "none"));
	}
	private static void ConvertLoadedFx()
	{
		foreach (Material m in Resources.FindObjectsOfTypeAll<Material>())
		{
			if (m == null || m.shader == null || !_fxSeen.Add(m.GetInstanceID())) continue;
			if (Application.platform == RuntimePlatform.Android && (!m.shader.isSupported || m.shader.name.Length == 0))
			{
				string lightShader = null;
				if (m.name.StartsWith("AreaLight")) lightShader = "EB/Light/AreaLight";
				else if (m.name.StartsWith("SpotLight")) lightShader = "EB/Light/SpotLight";
				else if (m.name.StartsWith("PointLight")) lightShader = "EB/Light/PointLight";
				else if (m.name.StartsWith("TubeLight")) lightShader = "EB/Light/TubeLight";
				if (lightShader != null)
				{
					Shader ls = ShaderFallback.Find(lightShader);
					if (ls != null && ls.isSupported) { m.shader = ls; Debug.Log("[DIAG] restored deferred light shader " + m.name + " -> " + ls.name); }
					continue;
				}
			}
			if (IsBrokenFx(m)) ConvertFx(m);
		}
	}

	private static void ApplyGlobals()
	{
		if (!_lodLogged) { _lodLogged = true; Debug.Log("[DIAG] globalMaximumLOD(before)=" + Shader.globalMaximumLOD + " rtCount=" + SystemInfo.supportedRenderTargetCount + " gles=" + SystemInfo.graphicsDeviceVersion); }
		Shader.globalMaximumLOD = TftfGraphicsProfile.UseForwardMode ? 1500 : 100000;
		// fallbacks only: a scene's EBRenderSettings sets these once when it activates, and the donor PBR shaders need its exposure
		// and tone map (overwriting them every second blew the story squad screen out to white)
		DefaultFloat("_EBExposure", 1f);
		DefaultFloat("_EBOneOverExposure", 1f);
		DefaultFloat("_EBSkyLuminanceScale", 1f / 32f);
		DefaultFloat("_EBEmissiveExposure", 1f);
		DefaultFloat("_AODirectInfluence", 1f);
		DefaultVector("_EBToneMapResponse", new Vector4(1f, 1f, 1f, 0f));      // x / (x + response): zero turns every lit pixel white
		DefaultVector("_EBLightmapAdjust", new Vector4(1f, 1f, 1f, 1f));
		DefaultVector("_EBDirectionalLightDirection", new Vector4(0.3f, 0.8f, -0.5f, 0f));
		DefaultVector("_EBDirectionalLightLuminanceIntensity", new Vector4(1f, 1f, 1f, 1f));
		DefaultVector("_PMREMScale", new Vector4(1f, 1f, 1f, 1f));
		Shader.SetGlobalVector("_FogParams", Vector4.zero);
		Shader.SetGlobalTexture("_lm", Texture2D.whiteTexture);
	}
	private static void DefaultFloat(string name, float v) { if (Shader.GetGlobalFloat(name) == 0f) Shader.SetGlobalFloat(name, v); }
	private static void DefaultVector(string name, Vector4 v) { if (Shader.GetGlobalVector(name).sqrMagnitude == 0f) Shader.SetGlobalVector(name, v); }

	private Camera _rig;

	private void LateUpdate()
	{
		if (_rig == null)
		{
			foreach (Camera c in Camera.allCameras) if (c.name == "RigCamera") _rig = c;
		}
		if (_rig != null) _rig.ResetProjectionMatrix();
		AimSun();
	}

	private void Update()
	{
		if (QualitySettings.skinWeights != SkinWeights.FourBones) QualitySettings.skinWeights = SkinWeights.FourBones;
		// attack and hit effects spawn mid-fight with donor shaders that did not load: swap them four times a second while a battle runs
		if (_fastSwap && Time.realtimeSinceStartup >= _nextFast) { _nextFast = Time.realtimeSinceStartup + 0.25f; ConvertLoadedFx(); SwapPbr(); }
		if (Time.realtimeSinceStartup >= _nextGlobals)
		{
			_nextGlobals = Time.realtimeSinceStartup + 1f;
			_fastSwap = InFight();
			if (!EB.Rendering.EBTimeOfDayManager.IsInitialized || EB.Rendering.EBTimeOfDayManager.Instance.GetActiveTimeOfDay() == null) ApplyGlobals();
			ConvertLoadedFx();
			SwapPbr();
			EnsureSun();
			if (EB.Rendering.EBGBuffer.GetCurrentRenderPath(EB.Rendering.EBGBuffer.eMRT_BUFFER.kMain) == EB.Rendering.EBGBuffer.eRENDER_PATH.Forward)
				foreach (Camera bc in Camera.allCameras) if (bc.name == "RigCamera" && bc.GetComponent<TftfBloom>() == null) bc.gameObject.AddComponent<TftfBloom>();
			// The 16:9 UI viewport leaves bars on wider phones: clear them to black instead of Unity's default skybox.
			RenderSettings.skybox = null;
			foreach (Camera sc in Camera.allCameras) if (sc.clearFlags == CameraClearFlags.Skybox && sc.targetTexture == null) { sc.clearFlags = CameraClearFlags.SolidColor; sc.backgroundColor = Color.black; }
		}
		if (Time.realtimeSinceStartup < _next) return;
		_next = Time.realtimeSinceStartup + 15f;
		StringBuilder sb = new StringBuilder("[DIAG] cameras:");
		foreach (Camera c in Camera.allCameras)
		{
			sb.Append(" {").Append(c.name).Append(" en=").Append(c.enabled).Append(" mask=").Append(c.cullingMask)
			  .Append(" depth=").Append(c.depth).Append(" clear=").Append(c.clearFlags).Append(" rt=").Append(c.targetTexture != null)
			  .Append(" rect=").Append(c.rect).Append(" path=").Append(c.actualRenderingPath).Append("}");
		}
		Debug.Log(sb.ToString());
		foreach (Camera cc in Camera.allCameras)
		{
			if (cc.name == "RigCamera")
			{
				cc.clearFlags = CameraClearFlags.SolidColor;
				cc.backgroundColor = Color.black;
				Debug.Log("[DIAG] RigCamera pos=" + cc.transform.position + " rot=" + cc.transform.eulerAngles + " ortho=" + cc.orthographic + " fov=" + cc.fieldOfView + " near=" + cc.nearClipPlane + " far=" + cc.farClipPlane + " hdr=" + cc.allowHDR + " msaa=" + cc.allowMSAA);
			}
		}
		foreach (UITexture ut in Object.FindObjectsOfType<UITexture>())
		{
			if (ut.mainTexture == null || ut.mainTexture.name.IndexOf("title_") < 0) continue;
			StringBuilder ub = new StringBuilder("[DIAG] UITex " + ut.mainTexture.name + " " + ut.mainTexture.width + "x" + ut.mainTexture.height + " widget=" + ut.width + "x" + ut.height + " pivot=" + ut.pivot + " lossy=" + ut.transform.lossyScale + " anchors=" + (ut.leftAnchor.target != null) + (ut.rightAnchor.target != null) + (ut.topAnchor.target != null) + (ut.bottomAnchor.target != null) + " chain:");
			for (Transform ct = ut.transform; ct != null; ct = ct.parent)
			{
				ub.Append(" /").Append(ct.name).Append("[");
				foreach (Component cc2 in ct.GetComponents<Component>()) if (cc2 != null && !(cc2 is Transform)) ub.Append(cc2.GetType().Name).Append(",");
				ub.Append("]");
			}
			Debug.Log(ub.ToString());
		}
		foreach (UIRoot ur in Object.FindObjectsOfType<UIRoot>()) Debug.Log("[DIAG] UIRoot " + ur.name + " scaling=" + ur.scalingStyle + " manualH=" + ur.manualHeight + " active=" + ur.activeHeight + " lossy=" + ur.transform.lossyScale);
		Renderer[] rs = Object.FindObjectsOfType<Renderer>();
		int on = 0, off = 0;
		var shaders = new System.Collections.Generic.Dictionary<string, int>();
		int shown = 0;
		foreach (Renderer r in rs)
		{
			if (r.enabled && r.gameObject.activeInHierarchy) on++; else off++;
			Material m = r.sharedMaterial;
			string sn = m == null ? "<nomat>" : (m.shader == null ? "<noshader>" : m.shader.name);
			int n; shaders.TryGetValue(sn, out n); shaders[sn] = n + 1;
			if (r.enabled && r.gameObject.activeInHierarchy && rs.Length < 40) { Transform tt = r.transform; string pth = tt.name; while (tt.parent != null && pth.Length < 80) { tt = tt.parent; pth = tt.name + "/" + pth; } Debug.Log("[DIAG] R " + pth + " | " + sn + " | mat=" + (m == null ? "-" : m.name) + " tex=" + (m == null || m.mainTexture == null ? "-" : m.mainTexture.name) + " q=" + (m == null ? 0 : m.renderQueue)); }
		}
		sb = new StringBuilder("[DIAG] renderers on=" + on + " off=" + off + " shaders:");
		foreach (var kv in shaders) { if (shown++ < 14) sb.Append(" ").Append(kv.Key).Append("=").Append(kv.Value); }
		Debug.Log(sb.ToString());
		Camera rig = null;
		foreach (Camera c3 in Camera.allCameras) if (c3.name == "RigCamera") rig = c3;
		if (rig != null)
		{
			Debug.Log("[DIAG] rig activeTexture=" + (rig.activeTexture != null ? rig.activeTexture.name + " " + rig.activeTexture.width + "x" + rig.activeTexture.height : "null") + " targetTexture=" + (rig.targetTexture != null) + " pixelRect=" + rig.pixelRect + " screen=" + Screen.width + "x" + Screen.height + " stackedOver=" + rig.depth + " opaque=" + rig.opaqueSortMode + " useOcc=" + rig.useOcclusionCulling + " layerCull=" + (rig.layerCullDistances != null));
			float[] lcd = rig.layerCullDistances;
			StringBuilder lb = new StringBuilder("[DIAG] layerCullDistances spherical=" + rig.layerCullSpherical + " nonzero:");
			for (int li = 0; li < lcd.Length; li++) if (lcd[li] != 0f) lb.Append(" L").Append(li).Append("=").Append(lcd[li]);
			Debug.Log(lb.ToString() + " proj=" + rig.projectionMatrix.m00.ToString("F3") + "," + rig.projectionMatrix.m11.ToString("F3") + "," + rig.projectionMatrix.m22.ToString("F3") + "," + rig.projectionMatrix.m23.ToString("F3") + " nearCullMatrixSet=" + rig.nonJitteredProjectionMatrix.m00.ToString("F3") + " worldToCamera.m23=" + rig.worldToCameraMatrix.m23.ToString("F1") + " sceneCull=" + rig.cameraType);
			Plane[] planes = GeometryUtility.CalculateFrustumPlanes(rig);
			int inMask = 0, inFrustum = 0, listed = 0;
			StringBuilder sb2 = new StringBuilder("[DIAG] visibility:");
			foreach (Renderer r in rs)
			{
				if (!r.enabled || !r.gameObject.activeInHierarchy) continue;
				bool m2 = ((1 << r.gameObject.layer) & rig.cullingMask) != 0;
				bool f2 = GeometryUtility.TestPlanesAABB(planes, r.bounds);
				if (m2) inMask++;
				if (m2 && f2) inFrustum++;
				if (r.name == "GameboardBuilder_terrain")
				{
					Material tm = r.sharedMaterial;
					StringBuilder pb = new StringBuilder("[DIAG] terrain material=" + (tm != null ? tm.name : "null") + " passCount=" + (tm != null ? tm.passCount : -1) + " queue=" + (tm != null ? tm.renderQueue : -1) + " keywords=" + (tm != null ? string.Join(",", tm.shaderKeywords) : "") + " passes:");
					if (tm != null && tm.shader != null)
					{
						for (int pi = 0; pi < tm.shader.passCount && pi < 12; pi++)
						{
							string lm = "?";
							try { lm = tm.shader.FindPassTagValue(pi, new UnityEngine.Rendering.ShaderTagId("LightMode")).name; } catch (System.Exception) { }
							pb.Append(" [").Append(pi).Append(":").Append(tm.GetPassName(pi)).Append("/LM=").Append(lm).Append(" en=").Append(tm.GetShaderPassEnabled(lm)).Append("]");
						}
					}
					Debug.Log(pb.ToString());
				}
				if (listed < 8 && r.bounds.size.magnitude > 20f)
				{
					listed++;
					Material mt = r.sharedMaterial;
					MeshFilter mf = r.GetComponent<MeshFilter>();
					Mesh ms = mf != null ? mf.sharedMesh : null;
					sb2.Append(" {").Append(r.name).Append(" vis=").Append(r.isVisible).Append(" verts=").Append(ms != null ? ms.vertexCount : -1).Append(" subs=").Append(ms != null ? ms.subMeshCount : -1)
					   .Append(" scale=").Append(r.transform.lossyScale).Append(" L=").Append(r.gameObject.layer).Append(" mask=").Append(m2).Append(" frus=").Append(f2)
					   .Append(" c=").Append(r.bounds.center).Append(" sz=").Append(r.bounds.size.magnitude.ToString("F0"))
					   .Append(" q=").Append(mt != null ? mt.renderQueue : -1).Append(" sh=").Append(mt != null && mt.shader != null ? mt.shader.name.Substring(0, Mathf.Min(40, mt.shader.name.Length)) : "-")
					   .Append(" supp=").Append(mt != null && mt.shader != null ? mt.shader.isSupported : false).Append("}");
				}
			}
			sb2.Insert(0, "[DIAG] inMask=" + inMask + " inFrustum=" + inFrustum + " ");
			Debug.Log(sb2.ToString());
		}
		SkinnedMeshRenderer[] sms = Object.FindObjectsOfType<SkinnedMeshRenderer>();
		StringBuilder sk = new StringBuilder("[DIAG] skinned=" + sms.Length + ":");
		int skShown = 0;
		foreach (SkinnedMeshRenderer sm in sms)
		{
			if (skShown++ >= 14) break;
			Mesh sh = sm.sharedMesh;
			Material m0 = sm.sharedMaterial;
			sk.Append(" {").Append(sm.name).Append(" en=").Append(sm.enabled).Append(" act=").Append(sm.gameObject.activeInHierarchy)
			  .Append(" vis=").Append(sm.isVisible).Append(" verts=").Append(sh != null ? sh.vertexCount : -1)
			  .Append(" bones=").Append(sm.bones != null ? sm.bones.Length : -1).Append(" bindposes=").Append(sh != null ? sh.bindposes.Length : -1)
			  .Append(" bpv=").Append(sh != null ? sh.GetBonesPerVertex().Length : -1)
			  .Append(" mat=").Append(m0 != null ? m0.name : "null").Append(" sh=").Append(m0 != null && m0.shader != null ? m0.shader.name : "-")
			  .Append(" b=").Append(sm.bounds.size).Append(" ctr=").Append(sm.bounds.center).Append(" L=").Append(sm.gameObject.layer)
			  .Append(" rootpos=").Append(sm.rootBone != null ? sm.rootBone.position : sm.transform.position)
			  .Append(" tex=").Append(m0 != null && m0.mainTexture != null ? m0.mainTexture.name : "none").Append("}");
		}
		Debug.Log(sk.ToString());
		GameObject b = GameObject.Find("BaseRoot(Clone)");
		if (b == null) b = GameObject.Find("BaseRoot");
		Debug.Log("[DIAG] BaseRoot=" + (b != null) + (b != null ? " active=" + b.activeInHierarchy + " pos=" + b.transform.position + " childCount=" + b.transform.childCount : ""));
	}
}

// The game's bloom (EBPostFXBloom) runs on stub shaders and draws nothing, so eyes, lights and attack effects never glowed. TFTF/PbrLite,
// TFTF/AddFx and TFTF/SkyLite write a glow mask into alpha while this camera renders (_TftfGlowOn); the mask is blurred at 1/4 and 1/8
// resolution and added back. tftf/tune.txt: "bloom 0" switches it off; "bloomthr"/"bloomgain" control the bright-pixel term.
public class TftfBloom : MonoBehaviour
{
	// Windows on Direct3D draws the donor materials with the authored stand-ins, which write emission masks: do not bloom every
	// bright surface. The donor shaders themselves (Android, and Windows on OpenGL Core) do not write the mask.
	public static readonly bool AuthoredMasks = Application.platform == RuntimePlatform.IPhonePlayer      // Metal: stand-ins only
		|| (Application.platform == RuntimePlatform.WindowsPlayer && SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.OpenGLCore);
	public static float Amount = AuthoredMasks ? 0.55f : 0.45f, Threshold = AuthoredMasks ? 0.90f : 0.80f, ThresholdGain = AuthoredMasks ? 0.12f : 1.0f;
	private static Material _mat;
	private static bool _logged;

	private void OnPreRender()
	{
		Shader.SetGlobalFloat("_TftfGlowOn", Amount > 0f ? 1f : 0f);
		if (AuthoredMasks) Shader.SetGlobalFloat("_TftfEmissiveBloomOnly", 1f);
	}
	private void OnPostRender() { Shader.SetGlobalFloat("_TftfGlowOn", 0f); }

	private static void Blur(RenderTexture a, RenderTexture b)
	{
		_mat.SetVector("_BlurDir", new Vector4(1f / a.width, 0f, 0f, 0f));
		Graphics.Blit(a, b, _mat, 1);
		_mat.SetVector("_BlurDir", new Vector4(0f, 1f / a.height, 0f, 0f));
		Graphics.Blit(b, a, _mat, 1);
	}

	private void OnRenderImage(RenderTexture src, RenderTexture dst)
	{
		if (_mat == null)
		{
			Shader s = ShaderFallback.Find("TFTF/Bloom");
			if (s != null && s.name == "TFTF/Bloom" && s.isSupported) _mat = new Material(s);
			if (!_logged) { _logged = true; Debug.Log("[DIAG] TFTF bloom shader=" + (s != null ? s.name : "null") + " ok=" + (_mat != null) + " src=" + src.width + "x" + src.height + " " + src.format); }
		}
		if (_mat == null || Amount <= 0f) { Graphics.Blit(src, dst); return; }
		int w = Mathf.Max(16, src.width / 4), h = Mathf.Max(16, src.height / 4);
		RenderTexture a = RenderTexture.GetTemporary(w, h, 0, src.format), b = RenderTexture.GetTemporary(w, h, 0, src.format);
		RenderTexture c = RenderTexture.GetTemporary(w / 2, h / 2, 0, src.format), d = RenderTexture.GetTemporary(w / 2, h / 2, 0, src.format);
		_mat.SetVector("_BloomParams", new Vector4(Threshold, ThresholdGain, Amount, AuthoredMasks ? 1f : 0f));
		Graphics.Blit(src, a, _mat, 0);
		Blur(a, b);
		Graphics.Blit(a, c);
		Blur(c, d);
		Blur(c, d);
		_mat.SetTexture("_BloomTex", a);
		_mat.SetTexture("_Bloom2Tex", c);
		Graphics.Blit(src, dst, _mat, 2);
		RenderTexture.ReleaseTemporary(a); RenderTexture.ReleaseTemporary(b); RenderTexture.ReleaseTemporary(c); RenderTexture.ReleaseTemporary(d);
	}
}
""")
    replace_in(fp, "EB/Sparx/Hub.cs",
               "System.Globalization.CultureInfo.DefaultThreadCurrentCulture = System.Globalization.CultureInfo.InvariantCulture;\n",
               "System.Globalization.CultureInfo.DefaultThreadCurrentCulture = System.Globalization.CultureInfo.InvariantCulture;\n\t\t\tif (UnityEngine.GameObject.Find(\"TftfDiag\") == null) { UnityEngine.GameObject diag = new UnityEngine.GameObject(\"TftfDiag\"); UnityEngine.Object.DontDestroyOnLoad(diag); diag.AddComponent<TftfDiag>(); }\n",
               "D2 start diagnostics from Hub.Awake")
    # P27: the ripped GraphicsSettings tiers resolved to VertexLit, so PBR forward passes never draw (black board): force Forward
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs",
               "\t\tprivate void Start()\n\t\t{\n\t\t\tCameraCutAction = delegate",
               "\t\tprivate void Start()\n\t\t{\n\t\t\tGetComponent<Camera>().renderingPath = UnityEngine.RenderingPath.Forward;\n\t\t\tCameraCutAction = delegate",
               "P27a EBDeferredCamera.Start forces Forward rendering path")
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs",
               "\t\tpublic void Setup(bool forcePostFXReset = false)\n\t\t{\n",
               "\t\tpublic void Setup(bool forcePostFXReset = false)\n\t\t{\n\t\t\tGetComponent<Camera>().renderingPath = UnityEngine.RenderingPath.Forward;\n",
               "P27b EBDeferredCamera.Setup forces Forward rendering path")
    # P71: EB.AssetManager caps its asset memory at the benchmark's memory_large_class (MB) and treats < 384 as a
    # low-memory device. Android's AndroidBenchmark reports it; elsewhere (Windows) nothing did, so the cap was 0 and every
    # load evicted assets. Fall back to a quarter of system memory, at most 1024 MB.
    replace_in(fp, "EB/Sparx/BenchmarkManager.cs",
               "hashtable[\"u_system_memory_size\"] = SystemInfo.systemMemorySize;",
               "hashtable[\"u_system_memory_size\"] = SystemInfo.systemMemorySize;\n\t\t\tif (!hashtable.ContainsKey(\"memory_large_class\") || Convert.ToSingle(hashtable[\"memory_large_class\"]) <= 0f)\n\t\t\t{\n\t\t\t\thashtable[\"memory_large_class\"] = Mathf.Min(1024, SystemInfo.systemMemorySize / 4);\n\t\t\t}",
               "P71 memory_large_class falls back to system memory")
    # D3: trace the shared-camera setup chain
    replace_in(fp, "EBSharedCameraController.cs", r"(protected virtual void OnDeferredReady\(\)\s*\{)",
               r'\1 UnityEngine.Debug.Log("[SCC] OnDeferredReady");', "D3a SCC.OnDeferredReady log", regex=True)
    replace_in(fp, "EBSharedCameraController.cs", r"(protected void CheckCameraUpdate\(\)\s*\{)",
               r'\1 UnityEngine.Debug.Log("[SCC] CheckCameraUpdate setup=" + _SetupComplete + " stack=" + _CameraStack.Count + " current=" + (_CurrentCamera == null ? "null" : _CurrentCamera.Requester));', "D3b SCC.CheckCameraUpdate log", regex=True)
    replace_in(fp, "EBSharedCameraController.cs", r"(private void SetCameraSettings\(SharedCameraSettings settings\)\s*\{)",
               r'\1 UnityEngine.Debug.Log("[SCC] SetCameraSettings req=" + (settings == null ? "null" : settings.Requester) + " far=" + (settings == null ? 0f : settings.Far) + " near=" + (settings == null ? 0f : settings.Near) + " parent=" + (settings == null || settings.Parent == null ? "null" : settings.Parent.name));', "D3c SCC.SetCameraSettings log", regex=True)
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs", "\t\t\tGetComponent<Camera>().renderingPath = UnityEngine.RenderingPath.Forward;\n\t\t\t_Setup = true;\n",
               "\t\t\tUnityEngine.Debug.Log(\"[EDC] Setup begin\");\n\t\t\tGetComponent<Camera>().renderingPath = UnityEngine.RenderingPath.Forward;\n\t\t\t_Setup = true;\n", "D3d EDC.Setup begin log")
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs", "\t\t\tif (OnSetupComplete != null)\n\t\t\t{\n\t\t\t\tOnSetupComplete();\n",
               "\t\t\tUnityEngine.Debug.Log(\"[EDC] Setup end, listeners=\" + (OnSetupComplete != null));\n\t\t\tif (OnSetupComplete != null)\n\t\t\t{\n\t\t\t\tOnSetupComplete();\n", "D3e EDC.Setup end log")
    # P28: missing localisation must not NRE the fight mode buttons
    replace_in(main, "QuestModeButton.cs", "string text = _buttonData.CategoryTitle;", "string text = _buttonData.CategoryTitle ?? string.Empty;", "P28a QuestModeButton title null-safe")
    replace_in(main, "QuestModeButton.cs", "string text2 = _buttonData.CategoryDescription;", "string text2 = _buttonData.CategoryDescription ?? string.Empty;", "P28b QuestModeButton description null-safe")
    # P33: Special 1/2 leave through the animator reaching Idle (PlayerController.OnAnimatorMove) and drop invulnerability
    # through a move-sequencer event; when either never fires the fighter stays in SpecialAttack, untouchable, and the
    # fight cannot end. Clear invulnerability on exit and fall back to Idle after a generous cap.
    replace_in(main, "PlayerSpecialAttackState.cs", "\tprivate int SpecialLevel;\n",
               "\tprivate int SpecialLevel;\n\n\tprivate float _elapsed;\n\n\tprivate const float MaxDuration = 6f;\n", "P33a special attack watchdog fields")
    replace_in(main, "PlayerSpecialAttackState.cs", "\t\tbase.StateMachine.UseSpecial(SpecialLevel);\n",
               "\t\t_elapsed = 0f;\n\t\tbase.StateMachine.UseSpecial(SpecialLevel);\n", "P33b special attack watchdog reset")
    replace_in(main, "PlayerSpecialAttackState.cs", "\t\tbase.OnExit();\n\t\tbase.StateMachine.RemoveActionFlag(",
               "\t\tbase.OnExit();\n\t\tbase.StateMachine.SetInvulnerability(invulnerable: false);\n\t\tbase.StateMachine.ToggleAttackWindow(value: true, PlayerController.AttackWindowFlags.All);\n\t\tbase.StateMachine.RemoveActionFlag(", "P33c special attack clears invulnerability on exit")
    replace_in(main, "PlayerSpecialAttackState.cs", "\tpublic override void Simulate(float deltaTime)\n\t{\n",
               "\tpublic override void Simulate(float deltaTime)\n\t{\n\t\t_elapsed += deltaTime;\n\t\tif (_elapsed > MaxDuration || (_elapsed > 0.5f && base.StateMachine.AnimatorNormalizedTime >= 1f))\n\t\t{\n\t\t\t_elapsed = 0f;\n\t\t\tbase.StateMachine.SwitchState(\"Idle\");\n\t\t\treturn;\n\t\t}\n", "P33d special attack watchdog")
    # P36: an attack closes the attack window and only a move-sequencer event reopens it; when that event never fires the
    # fighter idles with the window shut (no melee, no run, no dash) until a hit resets it. Idle means the move is over:
    # reopen the normal/special/dash windows (the heavy-hit-reaction lock is left alone).
    replace_in(main, "PlayerIdleState.cs", "\t\tbase.StateMachine.UpdateTargetVelocity(Vector3.zero);\n",
               "\t\tbase.StateMachine.UpdateTargetVelocity(Vector3.zero);\n\t\tbase.StateMachine.ToggleAttackWindow(value: true, PlayerController.AttackWindowFlags.NormalAttack | PlayerController.AttackWindowFlags.SpecialAttack | PlayerController.AttackWindowFlags.Dash);\n", "P36 idle reopens the attack window")
    # P38: fighters from the 9.2.0 character packs reference move files the 3.1.0 'moves' bundle lacks, so MoveInfo._asset
    # is null, no move events load and their attacks never hit. Fall back to the donor move files extracted into
    # Resources/movedata92 by extract_donor_moves.py.
    replace_in(main, "EB/MoveEditor/MoveInfo.cs", "\t\tpublic void DeserializeFromTextAsset()\n\t\t{\n",
               "\t\tpublic void DeserializeFromTextAsset()\n\t\t{\n\t\t\tif (_asset == null && !string.IsNullOrEmpty(_name))\n\t\t\t{\n\t\t\t\t_asset = Resources.Load<TextAsset>(\"movedata92/\" + _name);\n\t\t\t}\n", "P38 donor move data fallback")
    # P40 (shell only): the game's Resources live in the converted bundle, not in the player
    if os.environ.get("TFTF_SHELL") == "1":
        for p in list(fp.rglob("*.cs")) + list(main.rglob("*.cs")):
            if p.name == "TftfResources.cs":
                continue
            t = rd(p)
            t2, n = re.subn(r"(?<![\w])(?:UnityEngine\.)?Resources\.(Load|LoadAsync|LoadAll)\b", r"TftfResources.\1", t)
            t2 = re.sub(r"\bResourceRequest\b", "TftfRequest", t2)      # EB.Assets.LoadFromResources' request type
            if t2 != t:
                wr(p, t2); note("P40 Resources.Load -> TftfResources.Load", n)
    # P41 (shell only): the base game's assets/ folder is extracted from the user's APK into app storage by the launcher;
    # the game's file driver searches it where it would otherwise have read the APK itself.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(fp, "EB/FileSystem/FileDriver.cs", "\t\t\tManager.Log(\"Datapath: \" + Application.dataPath);\n",
                   "\t\t\tManager.Log(\"Datapath: \" + Application.dataPath);\n\t\t\tstring tftfBase = Path.Combine(Application.persistentDataPath, \"tftf/base/assets\");\n\t\t\tAddSearchPath(tftfBase, SearchOrder.First);   // registered even if the first-run installer has not copied the files yet\n", "P41 file driver searches the extracted base assets")
    # P42 (shell only): the attribution SDK (MAT) has no Java side in the shell; its binding calls it only outside the
    # editor, so switch those branches off (the default return values already exist after each branch).
    if os.environ.get("TFTF_SHELL") == "1":
        mat = fp / "MATSDK/MATBinding.cs"
        if mat.exists():
            t = rd(mat)
            wr(mat, t.replace("!Application.isEditor", "false"))
            note("P42 MATBinding attribution calls disabled", t.count("!Application.isEditor"))
    # P45 (shell only): a shader the asset-bundle loader finds for a path (an old compiled shader from a 3.1.0 bundle, which Unity
    # 2020 cannot name or use) is replaced by the authored shader with the same declared name (see TftfResources.ResolveShader)
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(fp, "EB/Assets.cs", "\t\t\tobj = AssetBundleManager.Instance.Load<T>(path);\n",
                   "\t\t\tobj = AssetBundleManager.Instance.Load<T>(path);\n\t\t\tif (obj is Shader)\n\t\t\t{\n\t\t\t\tShader tftfShader = TftfResources.ResolveShader(path);\n\t\t\t\tif (tftfShader != null)\n\t\t\t\t{\n\t\t\t\t\tobj = tftfShader;\n\t\t\t\t}\n\t\t\t}\n",
                   "P45 shaders found in bundles are replaced by the authored ones")
    # P46 (shell only): the shader a widget was saved with is a stub object of the converted bundle whose Unity name is empty;
    # the draw call asks for the declared name instead
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(fp, "UIDrawCall.cs", "string text = ((mShader != null) ? mShader.name :", "string text = ((mShader != null) ? TftfResources.NameOf(mShader) :",
                   "P46 draw calls use the declared shader name")
    # P48 (shell only): the base's defender slots are not authored, so selecting a base node made DefenderSlot.Refresh throw inside the
    # edit popup's SetEnterParams; the popup never finished opening and the base UI stayed hidden ("frozen"). The refresh is guarded.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "DefenderSlot.cs",
                   "\tpublic void Refresh(BCGEntity entity, List<string> modes, BCGEntity secondEntity = null, bool isBossFinal = false, int possibleReplacements = 0, bool shouldScaleHeroRating = false)\n\t{\n",
                   "\tpublic void Refresh(BCGEntity entity, List<string> modes, BCGEntity secondEntity = null, bool isBossFinal = false, int possibleReplacements = 0, bool shouldScaleHeroRating = false)\n\t{\n\t\ttry\n\t\t{\n\t\t\tRefreshUnguarded(entity, modes, secondEntity, isBossFinal, possibleReplacements, shouldScaleHeroRating);\n\t\t}\n\t\tcatch (System.Exception ex)\n\t\t{\n\t\t\tUnityEngine.Debug.LogWarning(\"[TFTF] DefenderSlot.Refresh failed, slot left empty: \" + ex.Message);\n\t\t}\n\t}\n\n\tprivate void RefreshUnguarded(BCGEntity entity, List<string> modes, BCGEntity secondEntity, bool isBossFinal, int possibleReplacements, bool shouldScaleHeroRating)\n\t{\n",
                   "P48 DefenderSlot.Refresh guarded")
    # P49 (shell only): the board plays a tile's post-fight dialogue on every return to the board and never asks who won, so the
    # "after winning" messages also appeared after a loss. FightFlow records the result; the dialogue is skipped after a loss.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "FightFlow.cs", "activeQuest.ResolveMatch(_matchId, matchResult, enemyHealth,",
                   "TftfFightState.LastWon = _fightResultData != null && _fightResultData.IsWin;\n\t\t\t\tactiveQuest.ResolveMatch(_matchId, matchResult, enemyHealth,",
                   "P49a FightFlow records the quest fight result")
        replace_in(main, "Quests/Presentation/Gameboard.cs", "\t\t\t\tif (postFight)\n\t\t\t\t{\n\t\t\t\t\tif (Profile.Instance.SeenPostFightDialogueNodes != null",
                   "\t\t\t\tif (postFight && !TftfFightState.LastWon)\n\t\t\t\t{\n\t\t\t\t\treturn _displayingDialogue;\n\t\t\t\t}\n\t\t\t\tif (postFight)\n\t\t\t\t{\n\t\t\t\t\tif (Profile.Instance.SeenPostFightDialogueNodes != null",
                   "P49b the post-fight dialogue is skipped after a lost fight")
    # P69: ILSpy dropped the iterator capture of onReady in HeroStatsWidget.AnimateHeroRating ("onReady2 = default").
    # G3 skips default-valued parameters (see SKIP), so restore this one alias: without it the upgrade screen never
    # gets its rating-animation callback and keeps its UiAnimation busy blocker after every level up or rank up.
    replace_in(main, "HeroStatsWidget.cs", "\t\t\tAction onReady2 = default(Action);", "\t\t\tAction onReady2 = onReady;",
               "P69 hero rating animation calls back its caller")
    # P72: the same ILSpy loss in TformDynamicScrollView.DoRecreateScrollView ("completeCb2 = default"): the expandable
    # scroll list never reported that it was rebuilt, so DynamicScrollView.DoInitialization waited forever and the
    # CRYSTALS screen (GachaPurchaseScreen) stayed an empty dimmed overlay without ever finishing its entry.
    replace_in(main, "TformDynamicScrollView.cs", "\t\tAction completeCb2 = default(Action);", "\t\tAction completeCb2 = completeCb;",
               "P72 expandable scroll lists report that they were rebuilt")
    # P73: a reused (recycled) CRYSTALS screen fills its list with the right crystals but never draws the cards, so every
    # visit after the first one in a session showed an empty list. The screen is rebuilt on each visit, as CutSceneScreen,
    # SimpleScreen and RedeemerListPopup already are.
    replace_in(main, "EB/UI/Gacha/GachaPurchaseScreen.cs", "\t\tprivate bool _canRebuild;\n",
               "\t\tprivate bool _canRebuild;\n\n\t\tprotected override bool ForceDisableRecycling => true;\n",
               "P73 the crystal list screen is rebuilt on each visit")
    # P73b: when returning from GachaRevealScreen to the still-alive GachaPurchaseScreen, DynamicScrollView.Initialize()
    # runs HandleDataAssignment() -> Init() + isRendering=true on Frame 0 before Unity invokes Start() on the newly
    # instantiated TFormGachaPurchaseItem cards. Guard Start() so it never hides already-configured cards, and ensure
    # CacheReferences/SetupListeners have run before Setup() inside Init().
    replace_in(main, "EB/UI/Gacha/TFormGachaPurchaseItem.cs",
               r"(?P<ind>\t+)_config = config;\n(?P=ind)_storeItemsInitialized = false;\n(?P=ind)_initDoneCallback = doneCallback;\n(?P=ind)Setup\(\);",
               r"\g<ind>_config = config;\n\g<ind>_storeItemsInitialized = false;\n\g<ind>_initDoneCallback = doneCallback;\n\g<ind>if (_claimButton == null && _openButton == null)\n\g<ind>{\n\g<ind>\tCacheReferences();\n\g<ind>\tSetupListeners();\n\g<ind>}\n\g<ind>Setup();",
               "P73b_1 ensure TFormGachaPurchaseItem caches refs and listeners before Setup on frame-0 Init", regex=True)
    replace_in(main, "EB/UI/Gacha/TFormGachaPurchaseItem.cs",
               r"(?P<ind>\t+)if \(uIWidget != null\)\n(?P=ind)\{\n(?P=ind)\tuIWidget\.isRendering = false;\n",
               r"\g<ind>if (uIWidget != null)\n\g<ind>{\n\g<ind>\tif (_config == null)\n\g<ind>\t{\n\g<ind>\t\tuIWidget.isRendering = false;\n\g<ind>\t}\n",
               "P73b_2 do not hide already-configured TFormGachaPurchaseItem cards when Start runs after Init", regex=True)
    # P74: fight HUD closer to the live game: each health bar shows the remaining health as a percentage at its portrait
    # end (a copy of the HUD's rating label), bot names are in capitals, and the rarity stars are logged once per fight
    # ([TFTFHUD]) because they do not show.
    wr(main / "TftfHudExtras.cs", """using UnityEngine;

public static class TftfHudExtras
{
	public static void SetPercent(HudHealthBar bar, float amount)
	{
		if (bar == null) return;
		Transform fill = Find(bar.transform, "FillBar");
		if (fill == null) return;
		Transform t = fill.parent.Find("TftfPercent");
		UILabel label = t != null ? t.GetComponent<UILabel>() : Create(bar, fill);
		if (label == null) return;
		int pct = amount <= 0.0011f ? 0 : Mathf.Clamp(Mathf.CeilToInt(amount * 100f - 0.01f), 1, 100);
		label.text = pct + "%";
		label.MarkAsChanged();
	}

	static Transform Find(Transform root, string name)
	{
		if (root.name == name) return root;
		for (int i = 0; i < root.childCount; i++)
		{
			Transform f = Find(root.GetChild(i), name);
			if (f != null) return f;
		}
		return null;
	}

	static UILabel Create(HudHealthBar bar, Transform fill)
	{
		UILabel src = null;
		Transform p = bar.transform;
		for (int i = 0; i < 6 && p != null && src == null; i++, p = p.parent)
		{
			foreach (UILabel l in p.GetComponentsInChildren<UILabel>(true))
				if (l.name == "Rating") { src = l; break; }
		}
		if (src == null)
		{
			Debug.Log("[TFTFHUD] no label to copy for the health percentage");
			return null;
		}
		GameObject go = Object.Instantiate(src.gameObject);
		go.name = "TftfPercent";
		for (int i = go.transform.childCount - 1; i >= 0; i--) Object.Destroy(go.transform.GetChild(i).gameObject);
		foreach (MonoBehaviour mb in go.GetComponents<MonoBehaviour>())
			if (!(mb is UILabel)) Object.Destroy(mb);
		// a sibling of the fill, not its child: NGUI multiplies a child widget's alpha by its parent's, and the fill's alpha is the health
		go.transform.SetParent(fill.parent, false);
		go.layer = fill.gameObject.layer;
		UILabel label = go.GetComponent<UILabel>();
		label.pivot = UIWidget.Pivot.Center;
		label.overflowMethod = UILabel.Overflow.ResizeFreely;
		label.fontSize = 24;
		label.depth = 650;
		label.alpha = 1f;
		label.color = new Color(0.9f, 0.97f, 1f, 1f);
		TftfPercentPlacer placer = go.AddComponent<TftfPercentPlacer>();
		placer.Fill = fill.GetComponent<UIWidget>();
		placer.Place();
		return label;
	}

	public static void LogStars(int rarity, UILabel stars)
	{
		TftfUiPolish.ApplyHealthBarRarityFrameFromPlayerInfo(stars, rarity);
		if (stars == null) { Debug.Log("[TFTFHUD] stars label missing, rarity=" + rarity); return; }
		Object font = stars.ambigiousFont;
		Debug.Log("[TFTFHUD] stars rarity=" + rarity + " len=" + (stars.text == null ? -1 : stars.text.Length) + " active=" + stars.gameObject.activeInHierarchy +
			" alpha=" + stars.alpha + " color=" + stars.color + " size=" + stars.width + "x" + stars.height + " fontSize=" + stars.fontSize + " font=" + (font == null ? "null" : font.name));
	}
}

// Keeps the percentage at the portrait end of its bar: the end nearer the screen edge, so it is right for both fighters
// however their bars are mirrored, and stays readable (never mirrored) while the HUD animates in.
public class TftfPercentPlacer : MonoBehaviour
{
	public UIWidget Fill;

	void LateUpdate() { Place(); }

	public void Place()
	{
		if (Fill == null) return;
		Vector3[] c = Fill.worldCorners;
		Vector3 left = (c[0] + c[1]) * 0.5f, right = (c[2] + c[3]) * 0.5f;
		Camera cam = NGUITools.FindCameraForLayer(gameObject.layer);
		bool onLeft = cam != null ? cam.WorldToViewportPoint((left + right) * 0.5f).x < 0.5f : true;
		Vector3 end = onLeft ? left : right, other = onLeft ? right : left;
		if (cam != null && cam.WorldToViewportPoint(end).x > cam.WorldToViewportPoint(other).x == onLeft) { Vector3 x = end; end = other; other = x; }
		transform.position = Vector3.Lerp(end, other, 0.15f);
		Vector3 s = transform.parent != null ? transform.parent.lossyScale : Vector3.one;
		transform.localScale = new Vector3(s.x < 0f ? -1f : 1f, s.y < 0f ? -1f : 1f, 1f);
	}
}
""")
    replace_in(main, "HudHealthBar.cs", "\t\tbase.SetNormalizedAmount(normalizedAmount);\n",
               "\t\tbase.SetNormalizedAmount(normalizedAmount);\n\t\tTftfHudExtras.SetPercent(this, normalizedAmount);\n",
               "P74 health bars show their percentage")
    replace_in(main, "HudPlayerInfo.cs", "\t\t\tuILabel.text = fighterData.BotName;\n",
               "\t\t\tuILabel.text = (fighterData.BotName ?? string.Empty).ToUpperInvariant();\n",
               "P74 HUD bot names in capitals")
    replace_in(main, "HudPlayerInfo.cs", "\t\t\tuILabel7.MarkAsChanged();\n",
               "\t\t\tuILabel7.MarkAsChanged();\n\t\t\tTftfHudExtras.LogStars(fighterData.Rarity, uILabel7);\n",
               "P74 HUD rarity stars logged")
    replace_in(main, "PauseMenuPopup.cs", "\t\tbase.SetupWindow();\n",
               "\t\tTftfUiPolish.StylePauseMenuButtons(base.gameObject);\n\t\tbase.SetupWindow();\n",
               "P74b PauseMenuPopup glossy emerald buttons")
    replace_in(main, "RBParticleMoveEvent.cs", "\tprivate void Emit(MoveSequencer target)\n\t{\n\t\tVector3 vector = Vector3.zero;",
               "\tprivate void Emit(MoveSequencer target)\n\t{\n\t\tif (!TftfSparkFx.AllowNativeRbParticleEmit(this))\n\t\t{\n\t\t\treturn;\n\t\t}\n\t\tVector3 vector = Vector3.zero;",
               "P74c RBParticleMoveEvent respects fx_spark_tier")
    # P64 (shell only): PVPRaidFlow rebuilds its board after combat, unlike QuestFlow's ResumeBoard path.
    # Process the queued battlecomplete/fightlost/battle actions once the HUD is ready, including a retry after a loss.
    if os.environ.get("TFTF_SHELL") == "1":
        raid_board_start(main)
        replace_in(main, "PVPRaidFlow.cs",
                   '\t\tWindowManager.Instance.ShowLoadingScreen(show: false, "raidflow");\n\t}\n\n\tprivate void FinishQuest()',
                   '\t\tWindowManager.Instance.ShowLoadingScreen(show: false, "raidflow");\n\t\tif (_gameBoard != null)\n\t\t{\n\t\t\t_gameBoard.CheckForActions();\n\t\t}\n\t}\n\n\tprivate void FinishQuest()',
                   "P64 raids process pending board actions after loading")
    # P65 (shell only): a raid keeps its AI even if an Arena opponent was found before leaving that screen.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "PreFightScreen.cs",
                   "\t\t\tif (pVPRaidFlow != null)\n\t\t\t{\n\t\t\t\tactiveQuest = RaidManager.Instance.activeRaid;",
                   "\t\t\tif (pVPRaidFlow != null)\n\t\t\t{\n\t\t\t\tTftfNet.Disconnect();\n\t\t\t\tactiveQuest = RaidManager.Instance.activeRaid;",
                   "P65 raids leave any Arena session before combat")
    # P66 (shell only): foreign profiles may supply numeric stats without display registry metadata.
    # Raid team selection parses bpi and class counts and must receive those supplied values.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "UserProfile.cs",
                   "\t\tif (AllStats.ContainsKey(id))\n\t\t{\n\t\t\treturn AllStats[id].Item2;\n\t\t}\n\t\treturn string.Empty;",
                   "\t\tif (AllStats.ContainsKey(id))\n\t\t{\n\t\t\treturn AllStats[id].Item2;\n\t\t}\n\t\tif (_sparxData != null && _sparxData.gameIntStats.ContainsKey(id))\n\t\t{\n\t\t\treturn _sparxData.gameIntStats[id].ToString(System.Globalization.CultureInfo.InvariantCulture);\n\t\t}\n\t\treturn string.Empty;",
                   "P66 foreign profiles retain supplied numeric stats")
    # P67: remote profile stats retain their wire type when display metadata is absent.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(fp, "EB/Sparx/UserProfile.cs",
                   '\t\t\t\t\t\ttext4 = statObject.DataType;\n\t\t\t\t\t}\n\t\t\t\t\tswitch (text4)',
                   '\t\t\t\t\t\ttext4 = statObject.DataType;\n\t\t\t\t\t}\n\t\t\t\t\telse if (item.Value is Hashtable)\n\t\t\t\t\t{\n\t\t\t\t\t\ttext4 = "json";\n\t\t\t\t\t}\n\t\t\t\t\telse if (item.Value is string)\n\t\t\t\t\t{\n\t\t\t\t\t\ttext4 = "string";\n\t\t\t\t\t}\n\t\t\t\t\tswitch (text4)',
                   "P67 preserve unregistered remote profile stat types")
    # P50 (shell only, dev): tftf/fullmana.txt keeps player 0's special meter full (see TftfFightState.FullMana)
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "PlayerController.cs", "\tprotected override void Update()\n\t{\n",
                   "\tprotected override void Update()\n\t{\n\t\tif (TftfFightState.FullMana && Id == 0 && Attributes != null)\n\t\t{\n\t\t\tAttributes.NormalizedMana = 1f;\n\t\t}\n",
                   "P50 dev switch: full special meter")
    # P47 (shell only): the prefab loader adds a widget's components one by one, so UIStretch.Awake runs before the UITexture/UISprite
    # exists and never finds it; the stretch then scales the transform instead of sizing the widget (the loading screen's background
    # became 770 times too tall: coloured streaks). Look the widget up again in Start.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(fp, "UIStretch.cs", "\t\tmRoot = NGUITools.FindInParents<UIRoot>(base.gameObject);\n",
                   "\t\tmRoot = NGUITools.FindInParents<UIRoot>(base.gameObject);\n\t\tmWidget = GetComponent<UIWidget>();\n\t\tmSprite = GetComponent<UISprite>();\n\t\tmVectorArt = GetComponent<UIVectorArt>();\n\t\tmPanel = GetComponent<UIPanel>();\n",
                   "P47 UIStretch finds its widget again in Start")
        # P55: the hip contact shadow draws as an opaque dark card between the legs; it is still created (LateUpdate uses it), never shown
        replace_in(main, "ContactShadow.cs", "_HipShadowRenderer.enabled = enable;", "_HipShadowRenderer.enabled = false;",
                   "P55 hip contact shadow hidden")
        replace_in(main, "ContactShadow.cs", "_HipShadowRenderer.material = _HipShadowMaterial;\n",
                   "_HipShadowRenderer.material = _HipShadowMaterial;\n\t\t_HipShadowRenderer.enabled = false;\n", "P55 hip contact shadow hidden")
        # P56: never show the server tag label (top left); a stale server copy on the phone can still send "prod"
        replace_in(main, "ServerTag.cs", "SafeSetActive(Tuning.Instance != null && Tuning.Instance.DisplayServerTag);",
                   "SafeSetActive(false);", "P56 server tag hidden")
        # P57: the server gives every player a random nickname; the game's own name popup only opened while the name was empty,
        # so the profile's name button opens it to rename. Only that button: the Arena, raid and alliance screens call
        # NamePopup.Show as a "has a name" gate and must keep passing straight through.
        replace_in(main, "NamePopup.cs", "\tpublic static bool HasSetName()\n",
                   "\tpublic static bool Renaming;\n\n\tpublic static bool HasSetName()\n", "P57 name popup rename flag")
        replace_in(main, "NamePopup.cs", "\t\tif (!HasSetName())\n", "\t\tif (!HasSetName() || Renaming)\n", "P57 name popup renames a set name")
        replace_in(main, "NamePopup.cs", "\tpublic void CloseNamePopup(bool nameSuccessfullySet)\n\t{\n",
                   "\tpublic void CloseNamePopup(bool nameSuccessfullySet)\n\t{\n\t\tRenaming = false;\n", "P57 name popup clears the rename flag")
        replace_in(main, "PlayerProfilePopup.cs", "\t\tNamePopup.Show(SafeAction.Wrap(this, delegate(bool nameSet)\n",
                   "\t\tNamePopup.Renaming = true;\n\t\tNamePopup.Show(SafeAction.Wrap(this, delegate(bool nameSet)\n",
                   "P57 profile name button renames")
        replace_in(main, "PlayerProfilePopupPresentation.cs", "_selectNameButton.SafeSetActive(!_model.HasNameBeenSet());",
                   "_selectNameButton.SafeSetActive(NamePopup.HasSetName() && Hub.Instance.LoginManager.LocalUser.Id == _model.GetId());",
                   "P57 profile shows the rename button for the local player")
    # P60 (shell only): complete the string tables from the 9.2.0 APK and translate the project's story text (TftfLanguages)
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(fp, "EB/Localizer.cs", "TextAsset[] array2 = Assets.LoadAll<TextAsset>(\"Languages/\" + sparxLanguageCode);",
                   "TftfLanguages.LoadFallbacks(sparxLanguageCode);\n\t\t\tTextAsset[] array2 = Assets.LoadAll<TextAsset>(\"Languages/\" + sparxLanguageCode);", "P60a language fallbacks")
        replace_in(fp, "EB/Dot.cs", "return localization2;", "return TftfLanguages.Story(localization2);", "P60b story titles")
        replace_in(fp, "EB/Sparx/LocalizationManager.cs", "\t\t\tif (!isCacheKey(localization))\n\t\t\t{\n\t\t\t\treturn localization;\n\t\t\t}", "\t\t\tif (!isCacheKey(localization))\n\t\t\t{\n\t\t\t\treturn TftfLanguages.Story(localization);\n\t\t\t}", "P60b2 LocalizationManager.L story titles")
        replace_in(main, "AbilityItem.cs", "\t\t\t\t_nameLabel.text = _name;", "\t\t\t\t_nameLabel.text = string.IsNullOrEmpty(_name) ? string.Empty : Localizer.GetString(_name);", "P60e AbilityItem localize ability title")
        replace_in(main, "AbilityItem.cs", "\t\t\t\t_descriptionLabel.text = _description;", "\t\t\t\t_descriptionLabel.text = string.IsNullOrEmpty(_description) ? string.Empty : Localizer.GetString(_description);", "P60f AbilityItem localize ability description")
        replace_in(main, "NodeBuffItem.cs", "\t\t_buffTitle.text = _statModAppearance.AbilityTitleID;", "\t\t_buffTitle.text = string.IsNullOrEmpty(_statModAppearance.AbilityTitleID) ? string.Empty : Localizer.GetString(_statModAppearance.AbilityTitleID);", "P60g NodeBuffItem localize tower buff title")
        replace_in(main, "GachaBotOverlay.cs", "\t\tabilityName.text = ((appearance == null || appearance.AbilityTitleID == null) ? string.Empty : appearance.AbilityTitleID);", "\t\tabilityName.text = ((appearance == null || string.IsNullOrEmpty(appearance.AbilityTitleID)) ? string.Empty : Localizer.GetString(appearance.AbilityTitleID));", "P60h GachaBotOverlay localize ability title")
        replace_in(main, "CustomRedeemerDisplays/HeroRedeemerDisplay.cs", "\t\t\t\tstring abilityName = ((appearance == null || appearance.AbilityTitleID == null) ? string.Empty : appearance.AbilityTitleID);", "\t\t\t\tstring abilityName = ((appearance == null || string.IsNullOrEmpty(appearance.AbilityTitleID)) ? string.Empty : Localizer.GetString(appearance.AbilityTitleID));", "P60j HeroRedeemerDisplay localize awakened ability title")
        replace_in(main, "SkillUpItem.cs", "\t\t\t\t_triggerLabel.text = statModAppearance.SimpleStringID;", "\t\t\t\t_triggerLabel.text = string.IsNullOrEmpty(statModAppearance.SimpleStringID) ? string.Empty : Localizer.GetString(statModAppearance.SimpleStringID);", "P60k SkillUpItem localize locked signature description")
        replace_in(main, "SkillUpItem.cs", "\t\t\t\t_triggerLabel.text = BCGHelper.GetStatModifierActivationTypeString(statMod.UITrigger);", "\t\t\t\t_triggerLabel.text = Localizer.GetString(BCGHelper.GetStatModifierActivationTypeString(statMod.UITrigger));", "P60l SkillUpItem localize unlocked signature trigger")
        replace_in(main, "StatModifiersInfoPanel.cs", "\t\tforeach (string category in _categories.Keys)", "\t\tList<string> orderedCategories = new List<string>(_categories.Keys);\n\t\tList<string> nonSpecial = new List<string>();\n\t\tList<string> spAny = new List<string>();\n\t\tList<string> sp1 = new List<string>();\n\t\tList<string> sp2 = new List<string>();\n\t\tList<string> sp3 = new List<string>();\n\t\tfor (int cIdx = 0; cIdx < orderedCategories.Count; cIdx++)\n\t\t{\n\t\t\tstring cat = orderedCategories[cIdx];\n\t\t\tstring lower = (cat ?? string.Empty).ToLowerInvariant();\n\t\t\tif (lower.StartsWith(\"onspecial1\")) sp1.Add(cat);\n\t\t\telse if (lower.StartsWith(\"onspecial2\")) sp2.Add(cat);\n\t\t\telse if (lower.StartsWith(\"onspecial3\")) sp3.Add(cat);\n\t\t\telse if (lower.StartsWith(\"onspecial\")) spAny.Add(cat);\n\t\t\telse nonSpecial.Add(cat);\n\t\t}\n\t\torderedCategories.Clear();\n\t\torderedCategories.AddRange(nonSpecial);\n\t\torderedCategories.AddRange(spAny);\n\t\torderedCategories.AddRange(sp1);\n\t\torderedCategories.AddRange(sp2);\n\t\torderedCategories.AddRange(sp3);\n\t\tforeach (string category in orderedCategories)", "P60i StatModifiersInfoPanel sort Special 1/2/3 categories last")
        replace_in(main, "DialoguePresentation.cs", "string text = entry.line;", "string text = TftfLanguages.Story(entry.line);", "P60c story dialogue")
        replace_in(main, "DialoguePresentation.cs", "text = _textFormatter(entry.line);", "text = _textFormatter(text);", "P60d formatted story dialogue")
    # P61 (shell only): the player can wake before Fabric, leaving its cached event manager null: UI sounds were dropped silently
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "FabricAudioPlayer.cs", "if ((bool)EventManagerInstance && !string.IsNullOrEmpty(clipName))",
                   "if (EventManagerInstance == null) { FabricManagerInstance = FabricManager.Instance; EventManagerInstance = EventManager.Instance; }\n\t\tif ((bool)EventManagerInstance && !string.IsNullOrEmpty(clipName))", "P61 UI sound event manager")
    # P63 (shell only): with tftf/bot.on, log what projectiles are made of (TftfBot.DiagSpawn)
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "ProjectileMoveEvent.cs", "OnSpawnInstance(gameObject);",
                   "OnSpawnInstance(gameObject);\n\t\tTftfBot.DiagSpawn(\"projectile\", PrefabName, gameObject);", "P63 projectile diagnostics")
        replace_in(main, "PropsController.cs", "GetProp(propName)?.SetActive(active, client);",
                   "GetProp(propName)?.SetActive(active, client);\n\t\tif (active) TftfBot.DiagSpawn(\"prop\", propName, GetProp(propName)?.Instance);", "P63 prop diagnostics")
        replace_in(main, "ParticleMoveEvent.cs", "_particle = ((!(gameObject != null)) ? null : gameObject.GetComponent<ParticleSystem>());",
                   "_particle = ((!(gameObject != null)) ? null : gameObject.GetComponent<ParticleSystem>());\n\t\tTftfBot.DiagSpawn(\"particle\", PrefabName, gameObject);", "P63 particle diagnostics")
        replace_in(main, "Projectile.cs", "LastHitResult = new HitResultData();",
                   "LastHitResult = new HitResultData();\n\t\tTftfBot.DiagFire(base.gameObject.name, _moveToPlayOnFire, _moveSet);", "P63 fire move diagnostics")
    # P62 (shell only): language detection runs before the language list exists, so every device fell back to English
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "GameLocalizationUtils.cs", "if (!selectionDisplayOrder.IsNullOrEmpty())",
                   "if (selectionDisplayOrder == null) return lang != Language.Unknown;\n\t\tif (!selectionDisplayOrder.IsNullOrEmpty())", "P62 language detection")
    # P44 (shell only): the revival splash (big logo, "Unicron's Lair") between the Kabam screen and the title screen
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(main, "BootFlow.cs", "\t\tyield return Coroutines.Run(ReInitializeLoadingScreen());\n",
                   "\t\tyield return Coroutines.Run(ReInitializeLoadingScreen());\n\t\tyield return Coroutines.Run(TftfSplash.Show());\n",
                   "P44 revival splash after the Kabam screen")
    # P43 (shell only): the scene diagnostics log a dozen lines every 15 s; the shell logs them once, 20 s after start.
    if os.environ.get("TFTF_SHELL") == "1":
        replace_in(fp, "TftfDiag.cs", "_next = Time.realtimeSinceStartup + 15f;", "_next = Time.realtimeSinceStartup + 3600f;",
                   "P43 diagnostics logged once instead of every 15 s")
    # P29: GetRenderPath(kMain) answers Forward on non-Android or low-end Mali / Fast render_mode;
    # mid/high Android devices use native 9.2.0 resources.bundle shaders -> unlock real Deferred / ForwardWithRT + EBPostFX!
    replace_in(fp, "EB/Rendering/EBGBuffer.cs",
               "\t\tpublic static eRENDER_PATH GetRenderPath(eMRT_BUFFER buffer, bool nativeResolution, bool hasPostFX)\n\t\t{\n",
               "\t\tpublic static eRENDER_PATH GetRenderPath(eMRT_BUFFER buffer, bool nativeResolution, bool hasPostFX)\n\t\t{\n\t\t\tif (buffer == eMRT_BUFFER.kMain && (Application.platform != RuntimePlatform.Android || TftfGraphicsProfile.UseForwardMode))\n\t\t\t{\n\t\t\t\t_RenderPath[0] = eRENDER_PATH.Forward;\n\t\t\t\treturn eRENDER_PATH.Forward;\n\t\t\t}\n",
               "P29 EBGBuffer forward on non-Android or Fast mode, native Deferred/PostFX on mid/high Android")
    replace_in(fp, "EB/Rendering/EBGBuffer.cs",
               "\t\t\t\tif (EBSetup.HardwareSupports10BitRT())",
               "\t\t\t\tif (EBSetup.HardwareSupports10BitRT() && !TftfGraphicsProfile.Disable10BitRT)",
               "P29b EBGBuffer disable ARGB2101010 normal RT on low-end Mali GPUs")
    # P30: Dictionary<T,..>(EnumComparer<T>) throws TypeLoadException under Unity 2020 Mono: use the default comparer
    for root in (fp, main):
        replace_in(root, "EnumMap.cs", "new Dictionary<T, string>(kComparer);", "new Dictionary<T, string>();", "P30 EnumMap default comparer")
    # P31: EnumComparer<T> used an explicit-layout generic union struct, which Unity 2020 Mono cannot load
    for root in (fp, main):
        if (root / "EnumComparer.cs").exists():
            wr(root / "EnumComparer.cs", """using System.Collections.Generic;

public class EnumComparer<T> : IEqualityComparer<T> where T : struct
{
	public bool Equals(T x, T y)
	{
		return EqualityComparer<T>.Default.Equals(x, y);
	}

	public int GetHashCode(T x)
	{
		return x.GetHashCode();
	}
}
""")
            note("P31 EnumComparer rewritten without a generic union")
    # P32: the ripped QualitySettings carry skinWeights=0 (invalid) which breaks skinned meshes (flat 'poster' fighters)
    replace_in(main, "PerformanceManager.cs",
               "Application.targetFrameRate = 30;\n\t\tQualitySettings.vSyncCount = 2;",
               "Application.targetFrameRate = 60;\n\t\tQualitySettings.vSyncCount = 0;\n\t\tQualitySettings.skinWeights = SkinWeights.FourBones;\n\t\tQualitySettings.lodBias = 1f;",
               "P32 PerformanceManager forces four-bone skinning, a sane lodBias and 60 FPS")
    # P58: 60 FPS by default; a 'Capped' performance profile no longer drops gameplay back to 30 (cinematics still run at 30)
    replace_in(main, "PerformanceManager.cs",
               "\t\t\t\tQualitySettings.vSyncCount = 2;\n\t\t\t\tApplication.targetFrameRate = 30;\n\t\t\t\tbreak;",
               "\t\t\t\tQualitySettings.vSyncCount = 0;\n\t\t\t\tApplication.targetFrameRate = 60;\n\t\t\t\tbreak;",
               "P58 PerformanceManager Capped profile runs at 60 FPS")
    # P59: Unity 2020 refuses to nest an AnimatorOverrideController in another one, so an SP3 target never got the attacker's
    # hit reaction clip and drifted out of the shot on its own clip's root motion. Build on the base controller and keep the
    # fighter's existing overrides.
    replace_in(fp, "EB/Animation/Matinee/PlayMecanimAnimationEvent.cs",
               "animatorOverrideController.runtimeAnimatorController = MatineeGampeplayUtils.GetRuntimeAnimatorController(animator);",
               "AnimatorOverrideController currentOverride = animator.runtimeAnimatorController as AnimatorOverrideController;\n\t\tanimatorOverrideController.runtimeAnimatorController = (currentOverride != null) ? currentOverride.runtimeAnimatorController : MatineeGampeplayUtils.GetRuntimeAnimatorController(animator);",
               "P59a matinee clip swap uses the base controller")
    replace_in(fp, "EB/Animation/Matinee/PlayMecanimAnimationEvent.cs",
               "AnimationClipPair[] clips = animatorOverrideController.clips;",
               "AnimationClipPair[] clips = (currentOverride != null) ? currentOverride.clips : animatorOverrideController.clips;",
               "P59b matinee clip swap keeps the fighter's overrides")
    replace_in(fp, "EB/Animation/Matinee/PlayMecanimAnimationEvent.cs",
               "\t\tprivate AnimationClip GetAnimationClip(string origClipName, Animator animator)\n\t\t{\n\t\t\tMatineeAnimatorOverrideController component = animator.gameObject.GetComponent<MatineeAnimatorOverrideController>();",
               "\t\tprivate AnimationClip GetAnimationClip(string origClipName, Animator animator)\n\t\t{\n\t\t\tif (animator == null)\n\t\t\t{\n\t\t\t\treturn null;\n\t\t\t}\n\t\t\tMatineeAnimatorOverrideController component = animator.gameObject.GetComponent<MatineeAnimatorOverrideController>();",
               "P59c GetAnimationClip null-guards animator")
    replace_in(fp, "EB/Animation/Matinee/PlayMecanimAnimationEvent.cs",
               "\t\t\tAnimationClipPair[] clips = (animator.runtimeAnimatorController as AnimatorOverrideController).clips;\n\t\t\tfor (int i = 0; i < clips.Length; i++)\n\t\t\t{\n\t\t\t\tif (clips[i].originalClip.name.Equals(origClipName))",
               "\t\t\tAnimatorOverrideController aoc = animator.runtimeAnimatorController as AnimatorOverrideController;\n\t\t\tif (aoc == null)\n\t\t\t{\n\t\t\t\treturn null;\n\t\t\t}\n\t\t\tAnimationClipPair[] clips = aoc.clips;\n\t\t\tif (clips == null)\n\t\t\t{\n\t\t\t\treturn null;\n\t\t\t}\n\t\t\tfor (int i = 0; i < clips.Length; i++)\n\t\t\t{\n\t\t\t\tif (clips[i].originalClip != null && clips[i].originalClip.name.Equals(origClipName))",
               "P59d GetAnimationClip null-guards override controller and originalClip")
    replace_in(fp, "EB/Animation/Matinee/PlayMecanimAnimationEvent.cs",
               "!string.IsNullOrEmpty(ActiveAnimationData._overwriteAnimatorEntityFullId) && !(_animator == null))",
               "!string.IsNullOrEmpty(ActiveAnimationData._overwriteAnimatorEntityFullId) && !(_animator == null) && _newControllerOverrideAnimClip != null)",
               "P59e RestoreControllerAnimClipIfNeeded null-guards _newControllerOverrideAnimClip")
    replace_in(fp, "EB/Animation/Matinee/PlayMecanimAnimationEvent.cs",
               "\t\tpublic override void StartEvent(float t)\n\t\t{\n\t\t\tif (entity == null)",
               "\t\tpublic override void StartEvent(float t)\n\t\t{\n\t\t\tif (entity == null || _animator == null)",
               "P59f StartEvent null-guards _animator")
    # P12: enable real HasPostFX() & Deferred LightCamera on mid/high Android (using native 9.2.0 resources.bundle shaders); keep Forward on Windows/iOS/low-end Mali
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs",
               "_renderPath = EBGBuffer.GetRenderPath(EBGBuffer.eMRT_BUFFER.kMain, nativeResolution, HasPostFX());",
               "_renderPath = EBGBuffer.GetRenderPath(EBGBuffer.eMRT_BUFFER.kMain, nativeResolution, (Application.platform == RuntimePlatform.Android && !TftfGraphicsProfile.UseForwardMode) ? HasPostFX() : false);\n\t\t\tUnityEngine.Debug.Log(\"[EDC] renderPath=\" + _renderPath + \" hasPostFX=\" + HasPostFX() + \" forwardMode=\" + TftfGraphicsProfile.UseForwardMode);", "P12 EBDeferredCamera native PostFX/Deferred on mid/high Android")
    # P12g: On scene reload, fully destroy G-Buffer RTs + reset PostFX Bloom RTs and deactivate old LightCamera immediately to prevent Mali GLES3 second-fight whiteout.
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs",
               "\t\t\tSceneLoadAction = delegate\n\t\t\t{\n\t\t\t\tif (base.isActiveAndEnabled)\n\t\t\t\t{\n\t\t\t\t\tTearDown();\n\t\t\t\t\tSetup();\n\t\t\t\t\tMarkShadowsDirty();\n\t\t\t\t}\n\t\t\t};",
               "\t\t\tSceneLoadAction = delegate\n\t\t\t{\n\t\t\t\tif (base.isActiveAndEnabled)\n\t\t\t\t{\n\t\t\t\t\tTearDown(destroyRTs: true);\n\t\t\t\t\tSetup(forcePostFXReset: true);\n\t\t\t\t\tMarkShadowsDirty();\n\t\t\t\t}\n\t\t\t};",
               "P12g EBDeferredCamera destroy RTs and reset PostFX on scene transition")
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs",
               "\t\t\t_LightCamera = null;\n\t\t\tDestroyGameObject(_LightGO);\n\t\t\t_LightGO = null;",
               "\t\t\t_LightCamera = null;\n\t\t\tif (_LightGO != null) { Camera lc = _LightGO.GetComponent<Camera>(); if (lc != null) lc.enabled = false; _LightGO.SetActive(false); }\n\t\t\tDestroyGameObject(_LightGO);\n\t\t\t_LightGO = null;",
               "P12h EBDeferredCamera disable old LightCamera before deferred Destroy")
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs",
               "_LightGO = new GameObject(\"LightCamera\", typeof(Camera));",
               "_LightGO = new GameObject(\"LightCamera\", typeof(Camera));\n\t\t\t\t_LightGO.GetComponent<Camera>().renderingPath = UnityEngine.RenderingPath.Forward;",
               "P12b LightCamera explicit Forward rendering path (avoid VertexLit)")
    replace_in(fp, "EB/Rendering/EBPostFXDepth.cs",
               "_DepthCamera = gameObject.GetComponent<Camera>();",
               "_DepthCamera = gameObject.GetComponent<Camera>();\n\t\t\t\t\t_DepthCamera.renderingPath = UnityEngine.RenderingPath.Forward;",
               "P12c PostFXDepth camera explicit Forward rendering path")
    replace_in(fp, "EB/Rendering/EBPostFXParticleLowRes.cs",
               "_ParticleLowResCamera = gameObject.GetComponent<Camera>();",
               "_ParticleLowResCamera = gameObject.GetComponent<Camera>();\n\t\t\t_ParticleLowResCamera.renderingPath = UnityEngine.RenderingPath.Forward;",
               "P12d PostFXParticleLowRes camera explicit Forward rendering path")
    replace_in(fp, "EB/Rendering/EBPostFXWarp.cs",
               "_WarpCamera = gameObject.GetComponent<Camera>();",
               "_WarpCamera = gameObject.GetComponent<Camera>();\n\t\t\t_WarpCamera.renderingPath = UnityEngine.RenderingPath.Forward;",
               "P12e PostFXWarp camera explicit Forward rendering path")
    replace_in(fp, "EB/Rendering/EBPostFXWarp.cs",
               "RenderTextureFormat[] array = new RenderTextureFormat[3]\n\t\t\t{\n\t\t\t\tRenderTextureFormat.RGHalf,\n\t\t\t\tRenderTextureFormat.RGFloat,\n\t\t\t\tRenderTextureFormat.ARGB32\n\t\t\t};",
               "RenderTextureFormat[] array = new RenderTextureFormat[1]\n\t\t\t{\n\t\t\t\tRenderTextureFormat.ARGB32\n\t\t\t};",
               "P12e2 PostFXWarp clamp warp RT to ARGB32 (avoid HDR overbright UV blowup)")
    replace_in(fp, "EB/Rendering/EBPostFXWarp.cs",
               "_WarpCamera.cullingMask = (1 << LayerMask.NameToLayer(_WarpLayerName)) | (1 << LayerMask.NameToLayer(_WarpAndTransparentFXLayerName)) | (1 << LayerMask.NameToLayer(_WarpAndParticlesLowResLayerName));",
               "_WarpCamera.cullingMask = (1 << LayerMask.NameToLayer(_WarpLayerName)) | (1 << LayerMask.NameToLayer(_WarpAndParticlesLowResLayerName));",
               "P12e3 PostFXWarp exclude WarpAndTransparentFX (keep HDR emissive lightning/lasers from self-erasing)")
    replace_in(fp, "EB/Rendering/EBShadowMap.cs",
               "ShadowCamera = gameObject.GetComponent<Camera>();",
               "ShadowCamera = gameObject.GetComponent<Camera>();\n\t\t\t\tShadowCamera.renderingPath = UnityEngine.RenderingPath.Forward;",
               "P12f ShadowCamera explicit Forward rendering path")
    replace_in(fp, "EB/Rendering/EBDeferredCamera.cs",
               "\t\t\tEBPlanarReflectionManager.Instance.Render(GetComponent<Camera>());",
               "\t\t\ttry { EBPlanarReflectionManager.Instance.Render(GetComponent<Camera>()); } catch (System.Exception) { }",
               "P13 planar reflection render guarded")
    # P14: a missing UIScreenCapture shader must not throw out of the window-stack callbacks
    for root in (fp, main):
        replace_in(root, "EB/Rendering/EBUIScreenCapture.cs",
                   "_SCBlitMaterial = new Material(shader);",
                   "if (shader != null) { _SCBlitMaterial = new Material(shader); }",
                   "P14 EBUIScreenCapture tolerates a missing shader")
        replace_in(root, "EB/Rendering/EBUIScreenCapture.cs",
                   "\tpublic bool Capture(ref UITextureRef uiTexture, UIScreenCaptureParams captureParams, Camera[] camerasToInclude = null)\n\t{\n",
                   "\tpublic bool Capture(ref UITextureRef uiTexture, UIScreenCaptureParams captureParams, Camera[] camerasToInclude = null)\n\t{\n\t\tSetup();\n\t\tif (_SCBlitMaterial == null)\n\t\t{\n\t\t\treturn false;\n\t\t}\n",
                   "P14 EBUIScreenCapture.Capture returns false without a material")
        # P70: the menu backdrop is a blurred capture from a camera made at runtime. Its rendering path resolved to
        # VertexLit (like every camera P27 does not reach), which skips the forward passes: the base terrain behind
        # every menu came out black. Copying from the game camera does not carry the path over, so set it here.
        replace_in(root, "EB/Rendering/EBUIScreenCapture.cs",
                   "_CaptureCamera.LiteCopyFrom(_DeferredCamera, (eCAMERA_COPY)7);",
                   "_CaptureCamera.LiteCopyFrom(_DeferredCamera, (eCAMERA_COPY)7);\n\t\t\t\t_CaptureCamera.renderingPath = UnityEngine.RenderingPath.Forward;",
                   "P70 menu backdrop capture camera renders Forward")
        replace_in(root, "UIScreenBackground.cs",
                   "EBUIScreenCapture.Instance.Capture(ref _ScreenShotUITextureRef, _ScreenCaptureParams);",
                   "try { EBUIScreenCapture.Instance.Capture(ref _ScreenShotUITextureRef, _ScreenCaptureParams); } catch (System.Exception ex) { UnityEngine.Debug.LogWarning(\"[TFTF] ScreenCapture guarded: \" + ex.Message); }",
                   "P14b UIScreenBackground.CaptureScreenShot guarded against capture failures")
    # P15: Unity-2020 port noise (stub shaders etc.) must not turn every logged exception into the critical-error popup
    replace_in(fp, "EB/BugReport.cs", r"if \((!_sent && )?type == LogType\.Exception\)",
               "if (false && type == LogType.Exception)",
               "P15 exceptions no longer trigger the bug-report critical popup", regex=True)
    # P16: tolerate a null callback in InventoryAPI._Sync
    replace_in(fp, "EB/Sparx/InventoryAPI.cs", "\t\t\t\t\tcallback(result.id, null, result.hashtable);",
               "\t\t\t\t\tif (callback != null) callback(result.id, null, result.hashtable);", "P16 InventoryAPI callback null-check")
    # P17: log what AssetBundleManager actually hands back (bundle null? asset null? names)
    replace_in(fp, "EB/AssetBundleManager.cs",
               "\t\t\tAssetBundleRequest asyncOp = info.bundle.LoadAssetAsync(name, typeof(T));\n\t\t\tyield return asyncOp;\n\t\t\tT asset = (T)asyncOp.asset;\n",
               "\t\t\tif (info.bundle == null) { UnityEngine.Debug.LogError(\"[ABM] bundle null for \" + path + \" (info.isLoaded=\" + info.isLoaded + \")\"); cb(\"Bundle unavailable: \" + path, default(T)); yield break; }\n"
               "\t\t\tAssetBundleRequest asyncOp = info.bundle.LoadAssetAsync(name, typeof(T));\n\t\t\tyield return asyncOp;\n\t\t\tT asset = (T)asyncOp.asset;\n"
               "\t\t\tif (asset == null) { string[] names = info.bundle.GetAllAssetNames(); UnityEngine.Debug.LogError(\"[ABM] asset null: path=\" + path + \" name=\" + name + \" type=\" + typeof(T).Name + \" bundleAssets=\" + names.Length + \" first=\" + (names.Length > 0 ? names[0] : \"-\")); }\n"
               "\t\t\telse { UnityEngine.Debug.Log(\"[ABM] loaded \" + path + \" -> \" + asset.GetType().Name); }\n",
               "P17 AssetBundleManager load diagnostics")
    # P18: ILSpy lost the body of the requested-bundle match in ODRManager.OpenWad (same flags as the else-if branch beside it)
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               r"if \(!string\.Equals\(assetBundleName, requestedBundle, StringComparison\.OrdinalIgnoreCase\)\)\s*\{\s*\}",
               "if (string.Equals(assetBundleName, requestedBundle, StringComparison.OrdinalIgnoreCase))\n"
               "\t\t\t\t\t\t{\n\t\t\t\t\t\t\tzipEntryOpenArchiveOptions |= ODRManager.OpenArchiveOptions.LoadInline;\n"
               "\t\t\t\t\t\t\tzipEntryOpenArchiveOptions |= ODRManager.OpenArchiveOptions.LoadAssetBundles;\n"
               "\t\t\t\t\t\t\tbreak;\n\t\t\t\t\t\t}",
               "P18 ODRManager.OpenWad requested-bundle flags restored", regex=True)
    # P19: ILSpy split iterator-closure captures into dead copies (val/flag/text) in Assets.DoLoadAsync: restore the originals
    F = "EB/Assets.cs"
    for old, new in (
        ("\t\t\t\tT val;\n\t\t\t\tif (ODRManager.Instance == null)\n\t\t\t\t{\n\t\t\t\t\tbool flag;\n",
         "\t\t\t\tif (ODRManager.Instance == null)\n\t\t\t\t{\n"),
        ("\t\t\t\t\t\tval = resourceObj;\n\t\t\t\t\t\tflag = true;\n", "\t\t\t\t\t\tobj = resourceObj;\n\t\t\t\t\t\tcheckedResources = true;\n"),
        ("\t\t\t\t\tstring text;\n\t\t\t\t\tyield return AssetBundleManager.Instance.LoadAsync(path, delegate(string err, T val2)\n\t\t\t\t\t{\n\t\t\t\t\t\tval = val2;\n\t\t\t\t\t\ttext = err;\n",
         "\t\t\t\t\tyield return AssetBundleManager.Instance.LoadAsync(path, delegate(string err, T val2)\n\t\t\t\t\t{\n\t\t\t\t\t\tobj = val2;\n\t\t\t\t\t\terrFromAssetBundleManager = err;\n"),
        ("\t\t\t\t\t\tyield return LoadFromResources(path, delegate(T resourceObj)\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tval = resourceObj;\n",
         "\t\t\t\t\t\tyield return LoadFromResources(path, delegate(T resourceObj)\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tobj = resourceObj;\n"),
    ):
        replace_in(fp, F, old, new, "P19 Assets.DoLoadAsync closure captures restored")
    replace_in(fp, F,
               "\t\t\t\t\tyield return AssetBundleManager.Instance.LoadAsync(path, delegate(T val2)\n"
               "\t\t\t\t\t{\n\t\t\t\t\t\tval = val2;\n",
               "\t\t\t\t\tyield return AssetBundleManager.Instance.LoadAsync(path, delegate(T val2)\n"
               "\t\t\t\t\t{\n\t\t\t\t\t\tobj = val2;\n",
               "P19 Assets.DoLoadAsync one-argument asset callback restored")
    # P20: bound the wait on the asset cleanup task (a stuck Resources.UnloadUnusedAssets froze every load behind it)
    replace_in(fp, "EB/Assets.cs",
               "\t\t\tT obj = (T)null;\n\t\t\twhile (_cleanupTask != null && !_cleanupTask.isDone)\n\t\t\t{\n\t\t\t\tyield return null;\n\t\t\t}\n",
               "\t\t\tT obj = (T)null;\n\t\t\tfloat cleanupWaitStart = UnityEngine.Time.realtimeSinceStartup;\n"
               "\t\t\twhile (_cleanupTask != null && !_cleanupTask.isDone && UnityEngine.Time.realtimeSinceStartup - cleanupWaitStart < 5f)\n\t\t\t{\n\t\t\t\tyield return null;\n\t\t\t}\n",
               "P20 Assets.DoLoadAsync cleanup wait bounded")
    # P21: library callbacks must always release the wait, even when the load returned null
    replace_in(main, "Quests/Presentation/GameboardBuilder.cs",
               r"if \(lib != null\)(\s*\{\s*_(?:Theme|Common|Building)Library = lib;)", r"if (true)\1",
               "P21 GameboardBuilder library callbacks always set the loaded flag", regex=True)
    # P22: DoLoadMultiAsync lost its per-iteration capture
    replace_in(fp, "EB/Assets.cs",
               "\t\t\tT[] array = default(T[]);\n\t\t\tint num = default(int);\n\t\t\tfor (int i = 0; i < paths.Length; i++)\n\t\t\t{\n\t\t\t\tyield return LoadAsync(paths[i], delegate(T asset)\n\t\t\t\t{\n\t\t\t\t\tarray[num] = asset;\n",
               "\t\t\tfor (int i = 0; i < paths.Length; i++)\n\t\t\t{\n\t\t\t\tint num = i;\n\t\t\t\tyield return LoadAsync(paths[i], delegate(T asset)\n\t\t\t\t{\n\t\t\t\t\tobjectList[num] = asset;\n",
               "P22 Assets.DoLoadMultiAsync per-iteration capture restored")
    # P23: alliance-quest config alias
    replace_in(main, "Quests/Presentation/GameboardBuilder.cs", "Config config2 = default(Config);", "Config config2 = config;",
               "P23 GameboardBuilder config alias")
    # P25: players without lvlB resources must not NRE the badge counters
    replace_in(main, "TutorialManagerHelper.cs",
               "if (Hub.Instance.ResourcesManager.GetResource(typeName).Amount > 0 && !IsTutorialComplete(text)",
               "if (Hub.Instance.ResourcesManager.GetResource(typeName) != null && Hub.Instance.ResourcesManager.GetResource(typeName).Amount > 0 && !IsTutorialComplete(text)",
               "P25 GetPendingBuildingUnlockTutorial null-safe")
    # ILSpy loses the synthetic string-switch value in this error callback. The
    # default branch should not match a named error case; initialize its value
    # to the non-matching default so the recovered source compiles.
    replace_in(main, "AllianceMembersState.cs",
               "int num;\n", "int num = 0;\n",
               "S29 AllianceMembersState recovered string switch initialized")
    # P26: honouring hold=true pins preloaded libraries and stalls the preload manager here; keep the previous behaviour
    replace_in(fp, "EB/AssetManager.cs", "bool hold2 = hold;", "bool hold2 = false;", "P26 AssetManager hold pinning disabled")
    # P51: Path.Combine joins pack paths with '\' on Windows, but WAD and pack entries are '/'-keyed ("Missing asset bundle
    # file: x_odr\x.assetbundle"). Route PackDriver's joins through a '/' join (no-op on Android; Windows file APIs accept '/').
    p = fp / "EB/FileSystem/PackDriver.cs"
    if p.exists() and "PackPath(" not in rd(p):
        t = rd(p).replace("Path.Combine(", "PackPath(")
        t = t.replace("internal class PackDriver : Driver\n\t{\n",
                      "internal class PackDriver : Driver\n\t{\n"
                      "\t\tstatic string PackPath(string a, string b) => Path.Combine(a, b).Replace('\\\\', '/');\n\n", 1)
        wr(p, t); note("P51 PackDriver joins pack paths with '/' (Windows)")
    # P52: the story map and base cameras and the fight controls (ActionButton tap/hold zones, SwipeDetection) only read
    # touches: their Simulate/LateUpdate never call the mouse variants, so a mouse cannot move on the map or attack.
    # Route them through the shell's TftfInput, which is a pass-through on phones and turns the left mouse button into
    # one finger on a PC. Shell only: TftfInput ships with the launcher sources.
    if os.environ.get("TFTF_SHELL") == "1":
        for rel in ("Quests/Presentation/QuestCameraController.cs", "Quests/Presentation/GameboardCameraController.cs",
                    "Quests/Presentation/BaseCameraController.cs", "ActionButton.cs", "SwipeDetection.cs"):
            p = main / rel
            if not p.exists():
                continue
            t, n = re.subn(r"(?<![\w.])Input\.(touchCount|GetTouch)\b", r"TftfInput.\1", rd(p))
            if n:
                wr(p, t); note("P52 %s touches via TftfInput (mouse on PC)" % p.stem)
    if os.environ.get("TFTF_SHELL") == "1":
        online_pvp(main)
    p = fp / "EB/FileSystem/ZipDriver.cs"   # P7 (same fix as 2.0.2): SharpZipLib asks for OEM code page 850/437
    if p.exists():
        t = rd(p)
        if "AsciiCodePageProvider" not in t:
            t = t.replace("\tpublic class ZipDriver : Driver\n\t{",
                "\tinternal sealed class AsciiCodePageProvider : System.Text.EncodingProvider\n\t{\n"
                "\t\tpublic override System.Text.Encoding GetEncoding(int codepage) { return codepage == 850 || codepage == 437 ? System.Text.Encoding.ASCII : null; }\n"
                "\t\tpublic override System.Text.Encoding GetEncoding(string name) { return null; }\n\t}\n\n\tpublic class ZipDriver : Driver\n\t{", 1)
            t = t.replace("\t\tpublic ZipDriver()\n\t\t{\n", "\t\tpublic ZipDriver()\n\t\t{\n\t\t\tSystem.Text.Encoding.RegisterProvider(new AsciiCodePageProvider());\n", 1)
            wr(p, t); note("P7 ZipDriver code-page 850/437 provider (APK zip reads)")
    p = fp / "EB/Sparx/GachaManager.cs"
    if p.exists():
        t = rd(p)
        t2 = re.sub(r"default:\s*\{\s*int num;\s*if \(num == 1\)\s*\{\s*result = GetBox\(data\);\s*break;\s*\}\s*(Debug\.LogError\([^;]*\);)\s*break;\s*\}",
                    r'case "box":\n\t\t\t\t\tresult = GetBox(data);\n\t\t\t\t\tbreak;\n\t\t\t\tdefault:\n\t\t\t\t\t\1\n\t\t\t\t\tbreak;', t)
        if t2 != t: wr(p, t2); note("S16 ILSpy string-switch lost case (GachaManager 'box')")
    stub = fp / "EB/Replication/Unity2020NetworkEnums.cs"
    stub.parent.mkdir(parents=True, exist_ok=True)
    wr(stub, """namespace EB.Replication
{
\tpublic enum NetworkStateSynchronization { Off = 0, ReliableDeltaCompressed = 1, Unreliable = 2 }
\tpublic enum RPCMode { Server = 0, Others = 1, OthersBuffered = 2, All = 3, AllBuffered = 4 }
}
""")
    note("S6 stub legacy-networking enums (removed in 2018.2)")
    # S7 ISocialPlatform/ILocalUser gained Authenticate(Action<bool,string>) after Unity 5
    p = fp / "GooglePlayGames/PlayGamesPlatform.cs"
    if p.exists():
        t = rd(p)
        if "Action<bool, string> callback" not in t:
            t = re.sub(r"(?m)^(\t+)public void Authenticate\(ILocalUser (\w+), Action<bool> callback\)",
                       lambda m: (f"{m[1]}public void Authenticate(ILocalUser {m[2]}, Action<bool, string> callback)\n{m[1]}{{\n"
                                  f"{m[1]}\tAuthenticate({m[2]}, (Action<bool>)(ok => callback?.Invoke(ok, ok ? null : \"authentication failed\")));\n{m[1]}}}\n\n"
                                  f"{m[1]}public void Authenticate(ILocalUser {m[2]}, Action<bool> callback)"), t, count=1)
            t = re.sub(r"(?m)^(\t+)public void Authenticate\(Action<bool> callback\)",
                       lambda m: (f"{m[1]}public void Authenticate(Action<bool, string> callback)\n{m[1]}{{\n"
                                  f"{m[1]}\tAuthenticate((Action<bool>)(ok => callback?.Invoke(ok, ok ? null : \"authentication failed\")));\n{m[1]}}}\n\n"
                                  f"{m[1]}public void Authenticate(Action<bool> callback)"), t, count=1)
            wr(p, t); note("S7 Authenticate(Action<bool,string>) overload")
    p = fp / "GooglePlayGames/PlayGamesLocalUser.cs"
    if p.exists():
        t = rd(p)
        if "Action<bool, string> callback" not in t:
            t = re.sub(r"(?m)^(\t+)public void Authenticate\(Action<bool> callback\)",
                       lambda m: (f"{m[1]}public void Authenticate(Action<bool, string> callback)\n{m[1]}{{\n"
                                  f"{m[1]}\tmPlatform.Authenticate(callback);\n{m[1]}}}\n\n"
                                  f"{m[1]}public void Authenticate(Action<bool> callback)"), t, count=1)
            wr(p, t); note("S7 Authenticate(Action<bool,string>) overload (local user)")


def online_pvp(main):
    """P54 (shell only): online Arena fights (mono310/launcher/ONLINE_PVP.md). Inserts calls into TftfNetGlue (copied into
    Assembly-CSharp from launcher/shell/TftfMain by assemble_project.py) and TftfNet (shell, first pass). Every insertion is
    anchored on one line (a signature or a single statement)."""
    guard = lambda call: "\t\tif (%s)\n\t\t{\n\t\t\treturn;\n\t\t}\n" % call

    def after(rel, line, add, cls, first_only=False):
        p = main / rel
        if not p.exists():
            return
        t = rd(p)
        n = t.count(line)
        if n == 0 or (n > 1 and not first_only):
            print("  P54 anchor not found once in %s: %r" % (rel, line.strip()))
            return
        i = t.index(line) + len(line)
        wr(p, t[:i] + add + t[i:]); note(cls)

    def method_start(rel, signature, add, cls):
        after(rel, "\t" + signature + "\n\t{\n", add, cls)

    # Simulation: tick gate and inputs, the fight's clock, input handling every tick, end-of-tick authority, pacing
    sim = "Simulation.cs"
    method_start(sim, "private void FixedUpdate()", guard("!TftfNetGlue.BeginTick(_playerInput)"), "P54 Simulation tick gate")
    after(sim, "\t\tDeltaTime = UnityEngine.Time.fixedDeltaTime;\n",
          "\t\tif (TftfNet.LockstepActive)\n\t\t{\n\t\t\tTime = TftfNet.SimTime;\n\t\t}\n", "P54 Simulation fight clock")
    p = main / sim
    if p.exists():
        t = rd(p)
        start = t.find("\tprivate void FixedUpdate()")
        upd = t.find("\tprivate void Update()")
        cond = "\t\tif (frameCount != _currentFrame)\n"
        call = "\t\t\tUpdateUserInput();\n"
        i = t.find(cond, start)
        j = t.find(call, i)
        if 0 <= start < i < j < upd:
            # online: the inputs are simulated every tick, not once per rendered frame (frame rates differ between phones)
            t = t[:i] + "\t\tif (frameCount != _currentFrame || TftfNet.LockstepActive)\n" + t[i + len(cond):]
            j = t.find(call, i)
            t = t[:j] + "\t\t\tif (frameCount != _currentFrame)\n\t\t\t{\n\t\t\t\tUpdateUserInput();\n\t\t\t}\n" + t[j + len(call):]
            upd = t.find("\tprivate void Update()")
            k = t.rfind("\t}\n", 0, upd)
            t = t[:k] + "\t\tTftfNetGlue.EndTick(_playerController);\n" + t[k:]
            wr(p, t); note("P54 Simulation inputs every tick, end-of-tick authority")
        else:
            print("  P54 Simulation.FixedUpdate input block not found")
    method_start(sim, "private void Update()", "\t\tTftfNetGlue.Gate(_paused, _timeScale);\n", "P54 Simulation pacing")
    method_start(sim, "private void OnDestroy()", "\t\tTftfNetGlue.FightEnded();\n", "P54 Simulation fight end")
    after(sim, "\t\t_swipeDetection = swipeDetection;\n", "\t\tTftfNetGlue.FightStarted();\n", "P54 Simulation fight start")
    # PlayerInput: the local player's inputs go into the lockstep
    for sig, code in (("OnReceiveAttackInput()", "'a'"), ("OnReleaseAttackInput()", "'A'"), ("OnReceiveBlockInput()", "'b'"),
                      ("OnReleaseBlockInput()", "'B'"), ("OnReceiveSpecialInput()", "'s'"),
                      ("OnDetectSwipe(SwipeDirection direction)", "(char)(48 + (int)direction)")):
        method_start("PlayerInput.cs", "public void " + sig, guard("TftfNetGlue.Capture(this, %s)" % code), "P54 PlayerInput capture")
    # no AI on either fighter of an online fight; the opponent's fighter takes inputs
    method_start("BattleArbiter.cs", "public void EnableAI(int id, bool enable)", "\t\tenable = TftfNetGlue.FilterAI(enable);\n", "P54 no AI online")
    replace_in(main, "BattleArbiterInitState.cs", "enemyInput.SafeEnabled(GameplayDebugUtils.DisableAI);",
               "enemyInput.SafeEnabled(GameplayDebugUtils.DisableAI || TftfNetGlue.OnlineFightPending);", "P54 opponent input online")
    # only the host knocks out
    replace_in(main, "PlayerController.cs", "\t\t\tif (Attributes.NormalizedHealth <= 0f && knockoutIfDead)\n",
               "\t\t\tif (Attributes.NormalizedHealth <= 0f && knockoutIfDead && !TftfNetGlue.HoldKnockout(this))\n", "P54 guest waits for the host's knock-out")
    # both players' bots are exchanged before the fight
    method_start("PVPUtil.cs", "public static void GenerateFightData(string scene, EB.Action<FightData, string> resultHandler)",
                 guard("TftfNetGlue.InterceptFightData(scene, resultHandler)"), "P54 online fight data")
    after("PVPScreen.cs", "\tprotected override void CacheReferences()\n\t{\n", "\t\tTftfNetGlue.MarkArena(this);\n", "P54 Arena screen marked")
    # the fight's random rolls come from streams seeded alike on both phones
    replace_in(main, "PlayerAttributes.cs", "Random.value", "TftfNet.RandomValue((Owner != null) ? Owner.Id : 0)", "P54 fighter rolls")
    for rel in ("StatModifierController.cs", "GetRandom_BuffValue.cs", "CreateArea_BuffEffect.cs"):
        replace_in(main, rel, "Random.value", "TftfNet.RandomValue(-1)", "P54 buff rolls")

def vr(fp, main):
    """P53 (TFTF_VR=1 shell only): the game draws into the launcher's virtual screen (TftfVr), not the headset's
    display. Its screen size reads, touch reads and blits to the backbuffer go through TftfScreen and TftfInput,
    which pass through unchanged outside VR."""
    for root in (fp, main):
        for p in root.rglob("*.cs"):
            t0 = t = rd(p)
            t = re.sub(r"(?<![\w.])(?:UnityEngine\.)?Screen\.(width|height)\b", r"TftfScreen.\1", t)
            t = re.sub(r"(?<![\w.])(?:UnityEngine\.)?Input\.(touchCount|GetTouch|touches)\b", r"TftfInput.\1", t)
            if t != t0:
                wr(p, t); note("P53 screen size / touches via TftfScreen / TftfInput (VR)")
    # The deferred camera's final composite (EBPostFXManager.PostRender -> EBImage) targets the backbuffer.
    p = fp / "EB/Rendering/EBImage.cs"
    if p.exists():
        t = rd(p)
        t2 = t.replace("\t\t\tRenderTexture.active = null;", "\t\t\tRenderTexture.active = TftfScreen.Target;")
        t2 = t2.replace("Graphics.Blit(src, dst, material, pass);", "Graphics.Blit(src, dst ?? TftfScreen.Target, material, pass);")
        if t2 != t:
            wr(p, t2); note("P53 EBImage backbuffer blits into the VR screen")
    # The stereo arena follows the fight camera and the point it frames; the controller buttons press the HUD zones.
    replace_in(main, "CameraController.cs",
               "\t\t\tbase.transform.rotation = rotation;\n\t\t}\n\t\tif (_shakePivot != null)",
               "\t\t\tbase.transform.rotation = rotation;\n\t\t}\n\t\tTftfFightState.ReportCamera(Camera, _target);\n\t\tif (_shakePivot != null)",
               "P53 CameraController reports the fight camera (VR)")
    replace_in(main, "ActionButton.cs",
               "\t\tbool pressed = _pressed;\n\t\tbool flag = false;\n\t\tint num = 0;\n",
               "\t\tbool pressed = _pressed;\n\t\tbool flag = false;\n\t\tint num = 0;\n"
               "\t\tTftfFightState.ReportButton(base.gameObject.name, UICamera.mainCamera.WorldToScreenPoint(_bounds.center));\n",
               "P53 ActionButton reports its zone (VR)")
    # The stereo base follows the home base's camera and the point it looks at.
    replace_in(main, "Quests/Presentation/BaseCameraController.cs",
               "\t\t\t\t_TransitionTimer += UnityEngine.Time.deltaTime;\n",
               "\t\t\t\tTftfFightState.ReportBase(_currentCamera, _LookAtTarget);\n\t\t\t\t_TransitionTimer += UnityEngine.Time.deltaTime;\n",
               "P53 BaseCameraController reports the base camera (VR)")

REPAIRS = Path(__file__).resolve().parent / "repairs.json"  # accumulated compiler-log-driven repairs

def collect(log: Path):
    """Parse a Unity compile log; append line-preserving repair records to repairs.json."""
    import json
    recs = json.loads(REPAIRS.read_text()) if REPAIRS.exists() else []
    seen = {(r["file"], r["line"], r["kind"], r.get("var")) for r in recs}
    pat = re.compile(r"^(Assets/[^()]+\.cs)\((\d+),\d+\): error (CS\d+): (.*)$")
    added = 0
    for ln in log.read_text(errors="replace").splitlines():
        m = pat.match(ln)
        if not m: continue
        f, line, code, msg = m[1], int(m[2]), m[3], m[4]
        rec = None
        if code == "CS0165":
            v = re.search(r"'(\w+)'", msg)
            rec = {"kind": "unassigned-local", "var": v[1]}
        elif code == "CS0843":
            rec = {"kind": "struct-this"}
        elif code == "CS0304":
            rec = {"kind": "new-constraint"}
        if rec:
            rec.update(file=f, line=line)
            key = (f, line, rec["kind"], rec.get("var"))
            if key not in seen:
                seen.add(key); recs.append(rec); added += 1
    REPAIRS.write_text(json.dumps(recs, indent=1))
    print(f"collected {added} new log-driven repairs ({len(recs)} total)")

def log_driven(proj: Path):
    import json
    if not REPAIRS.exists(): return
    recs = json.loads(REPAIRS.read_text())
    by_file = {}
    for r in recs: by_file.setdefault(r["file"], []).append(r)
    for f, rs in by_file.items():
        p = proj / f
        if not p.exists(): continue
        lines = rd(p).split("\n")
        for r in rs:
            i = r["line"] - 1
            if r["kind"] == "unassigned-local":
                # nearest preceding declaration 'T name;' -> 'T name = default;'
                for j in range(i, max(i - 80, -1), -1):
                    m = re.match(r"^(\s*)([\w.<>\[\]?]+) " + re.escape(r["var"]) + r";\s*$", lines[j])
                    if m:
                        lines[j] = f"{m[1]}{m[2]} {r['var']} = default;"
                        note("L1 unassigned local -> '= default' (ILSpy lost string-switch map; SEMANTIC RISK)")
                        break
            elif r["kind"] == "struct-this":
                # ctors of the struct containing/at this line: add ': this()'
                for j in range(len(lines)):
                    if re.match(r"^\s*public \w+\([^)]*\)\s*$", lines[j]) and not lines[j].rstrip().endswith("this()") \
                       and j + 1 < len(lines) and lines[j + 1].strip() == "{" and abs(j - i) < 12:
                        lines[j] = lines[j].rstrip() + " : this()"
                        note("L2 struct ctor ': this()' for auto-properties")
            elif r["kind"] == "new-constraint":
                for j in range(i, max(i - 12, -1), -1):
                    if re.search(r"where T : [\w.<>, ]+$", lines[j]) and "new()" not in lines[j]:
                        lines[j] = lines[j].rstrip() + ", new()"
                        note("L3 add new() constraint")
                        break
        wr(p, "\n".join(lines))

def third_party(assets: Path):
    """Repairs for the ILSpy output of the bundled third-party assemblies (Fabric, Facebook, NBidi)."""
    sc = assets / "Scripts"
    # Unity 5 WWW.audioClip property -> GetAudioClip()
    replace_in(sc, "Fabric.Core/Fabric/AudioComponent.cs", "www.audioClip;", "www.GetAudioClip(false, false);",
               "T1 WWW.audioClip -> GetAudioClip")
    # Profiler moved to UnityEngine.Profiling; usedHeapSize is a uint property there too
    replace_in(sc, "Fabric.Core/Fabric/FabricManager.cs", r"(?<![\w.])Profiler\.usedHeapSize",
               "(uint)UnityEngine.Profiling.Profiler.usedHeapSize", "T2 Profiler namespace", regex=True)
    # setter-only properties whose backing field was lost by the decompiler
    replace_in(sc, "Facebook.Unity/Facebook.Unity/MethodCall.cs",
               "\t\tprotected FacebookBase FacebookImpl\n\t\t{\n\t\t\t[CompilerGenerated]\n\t\t\tset\n\t\t\t{\n\t\t\t\t_003CFacebookImpl_003Ek__BackingField = value;\n\t\t\t}\n\t\t}",
               "\t\tprotected FacebookBase FacebookImpl { get; set; }", "T3 MethodCall.FacebookImpl auto-property")
    replace_in(sc, "Facebook.Unity/Facebook.Unity/MethodCall.cs",
               "\t\tprotected MethodArguments Parameters\n\t\t{\n\t\t\t[CompilerGenerated]\n\t\t\tset\n\t\t\t{\n\t\t\t\t_003CParameters_003Ek__BackingField = value;\n\t\t\t}\n\t\t}",
               "\t\tprotected MethodArguments Parameters { get; set; }", "T4 MethodCall.Parameters auto-property")


def apply(assets: Path):
    fp = assets / "Plugins/Assembly-CSharp-firstpass"
    main = assets / "Scripts/Assembly-CSharp"
    generic(fp); generic(main)
    third_party(assets)
    specific(fp, main)
    # Guard Android-only AndroidBenchmark JNI in BenchmarkManager.Connect so jnistub does not stub out State = Connected on Windows.
    replace_in(fp, "EB/Sparx/BenchmarkManager.cs",
               "\t\t\tif (_enableProcesses)\n\t\t\t{\n\t\t\t\tAndroidJavaClass androidJavaClass = new AndroidJavaClass(\"com.explodingbarrel.android.AndroidBenchmark\");",
               "#if UNITY_ANDROID && !UNITY_EDITOR\n\t\t\tif (_enableProcesses)\n\t\t\t{\n\t\t\t\tAndroidJavaClass androidJavaClass = new AndroidJavaClass(\"com.explodingbarrel.android.AndroidBenchmark\");",
               "P_WIN1a BenchmarkManager AndroidBenchmark guard open")
    replace_in(fp, "EB/Sparx/BenchmarkManager.cs",
               "\t\t\t\t\t_api.ReportProcesses(hashtable2);\n\t\t\t\t}\n\t\t\t}\n\t\t\tbase.State = SubSystemState.Connected;",
               "\t\t\t\t\t_api.ReportProcesses(hashtable2);\n\t\t\t\t}\n\t\t\t}\n#endif\n\t\t\tbase.State = SubSystemState.Connected;",
               "P_WIN1b BenchmarkManager AndroidBenchmark guard close")
    # Case-insensitive MatineeActorTrack path matching so SP3 vehicle/weapon transform tracks bind reliably.
    replace_in(fp, "EB/Animation/Matinee/MatineeActorTrack.cs",
               "\t\t\t\tif (text.Equals(objectParents))",
               "\t\t\t\tif (text.Equals(objectParents, StringComparison.OrdinalIgnoreCase))",
               "P_SP3 MatineeActorTrack case-insensitive FixupEntity")
    # P_SP3b: Retry unresolved MatineeActorTrack bindings after all tracks initialize, so tracks
    # ordered before Actor0_locator (e.g. Blackout reusing Grindor's SP3: track_4 _01, track_5 _00,
    # track_6 Actor0_locator) bind cleanly once Actor0_locator has been captured and aliased.
    replace_in(fp, "EB/Animation/Matinee/MatineeContainer.cs",
               "\t\t\tif (trackList[0].sortingIndex != -1)",
               "\t\t\tfor (int r = 0; r < trackList.Count; r++)\n"
               "\t\t\t{\n"
               "\t\t\t\tMatineeActorTrack actorTrack = trackList[r] as MatineeActorTrack;\n"
               "\t\t\t\tif (actorTrack != null && actorTrack.entity == null)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tactorTrack.FixupEntity();\n"
               "\t\t\t\t}\n"
               "\t\t\t}\n"
               "\t\t\tif (trackList[0].sortingIndex != -1)",
               "P_SP3b MatineeContainer retry unbound MatineeActorTrack after Actor0_locator init")
    # P_FACTION_ICONS: Support Sharkticon (U+E99E) and Mercenary (U+E99F) faction glyphs on CharacterDetailScreen.
    replace_in(main, "CharacterDetailScreen.cs",
               "\t\t\t_factionIcon.text = BCGHelper.GetFactionClassSpriteName(_heroData.Faction, _heroData.Generation);",
               "\t\t\tstring _bidLow = (_heroData.blueprintId ?? string.Empty).ToLower();\n"
               "\t\t\tif (_bidLow.Contains(\"sharkticon\"))\n"
               "\t\t\t{\n"
               "\t\t\t\t_factionIcon.text = \"\\ue99e\";\n"
               "\t\t\t}\n"
               "\t\t\telse if (_bidLow.StartsWith(\"dirge_\") || _bidLow.StartsWith(\"ramjet_\") || _bidLow.StartsWith(\"soundblaster_\") || _bidLow.StartsWith(\"thrust_\") || _bidLow.StartsWith(\"bugbite_\"))\n"
               "\t\t\t{\n"
               "\t\t\t\t_factionIcon.text = \"\\ue99f\";\n"
               "\t\t\t}\n"
               "\t\t\telse\n"
               "\t\t\t{\n"
               "\t\t\t\t_factionIcon.text = BCGHelper.GetFactionClassSpriteName(_heroData.Faction, _heroData.Generation);\n"
               "\t\t\t}",
               "P_FACTION_ICONS Sharkticon and Mercenary PUA icons in CharacterDetailScreen")
    replace_in(main, "BCGHelper.cs",
               "\tinternal static string GetFactionClassSpriteName(TransformersFaction faction, string generation)",
               "\tinternal static string GetFactionClassSpriteName(HeroData heroData)\n"
               "\t{\n"
               "\t\tif (heroData == null)\n"
               "\t\t{\n"
               "\t\t\treturn string.Empty;\n"
               "\t\t}\n"
               "\t\tstring text = (heroData.blueprintId ?? string.Empty).ToLower();\n"
               "\t\tif (text.Contains(\"sharkticon\"))\n"
               "\t\t{\n"
               "\t\t\treturn \"\\ue99e\";\n"
               "\t\t}\n"
               "\t\tif (text.StartsWith(\"dirge_\") || text.StartsWith(\"ramjet_\") || text.StartsWith(\"soundblaster_\") || text.StartsWith(\"thrust_\") || text.StartsWith(\"bugbite_\"))\n"
               "\t\t{\n"
               "\t\t\treturn \"\\ue99f\";\n"
               "\t\t}\n"
               "\t\treturn GetFactionClassSpriteName(heroData.Faction, heroData.Generation);\n"
               "\t}\n\n"
               "\tinternal static string GetFactionClassSpriteName(TransformersFaction faction, string generation)",
               "P_FACTION_ICONS_2 add BCGHelper.GetFactionClassSpriteName(HeroData) overload")
    replace_in(main, "HeroStatsWidget.cs",
               "\t\t\t\tstring factionClassSpriteName = BCGHelper.GetFactionClassSpriteName(_data.Faction, _data.Generation);",
               "\t\t\t\tstring factionClassSpriteName = BCGHelper.GetFactionClassSpriteName(_data);",
               "P_FACTION_ICONS_3 use HeroData faction icon in HeroStatsWidget")
    replace_in(main, "RatingWidget.cs",
               "\t\tFactionLabel.SafeSetText(BCGHelper.GetFactionClassSpriteName(data.Faction, data.Generation));",
               "\t\tFactionLabel.SafeSetText(BCGHelper.GetFactionClassSpriteName(data));",
               "P_FACTION_ICONS_4 use HeroData faction icon in RatingWidget")
    replace_in(main, "FeaturedHeroFullDisplay.cs",
               "\t\t_factionIcon.SafeSetText(BCGHelper.GetFactionClassSpriteName(featuredData.Faction, featuredData.Generation));\n\t\t_largeFactionIcon.SafeSetText(BCGHelper.GetFactionClassSpriteName(featuredData.Faction, featuredData.Generation));",
               "\t\t_factionIcon.SafeSetText(BCGHelper.GetFactionClassSpriteName(featuredData));\n\t\t_largeFactionIcon.SafeSetText(BCGHelper.GetFactionClassSpriteName(featuredData));",
               "P_FACTION_ICONS_5 use HeroData faction icon in FeaturedHeroFullDisplay")
    replace_in(main, "FeaturedHeroWidget.cs",
               "\t\t\t_factionIcon.SafeSetText(BCGHelper.GetFactionClassSpriteName(_featuredHeroData.Faction, _featuredHeroData.Generation));",
               "\t\t\t_factionIcon.SafeSetText(BCGHelper.GetFactionClassSpriteName(_featuredHeroData));",
               "P_FACTION_ICONS_6 use HeroData faction icon in FeaturedHeroWidget")
    replace_in(main, "DialoguePresentation.cs",
               "\t\t\t\tdialogueAssetSet.botFaction.SafeSetText(BCGHelper.GetFactionClassSpriteName(heroData.Faction, heroData.Generation));",
               "\t\t\t\tdialogueAssetSet.botFaction.SafeSetText(BCGHelper.GetFactionClassSpriteName(heroData));",
               "P_FACTION_ICONS_7 use HeroData faction icon in DialoguePresentation")
    # P_AWAY_SENDOFF:
    # 1) 9.2.0 buildings.assetbundle has multiple Animation children under AwayTeam (FX_away, base_spaceship, anim_root);
    #    select the Animation that actually holds "qb_away_team_liftoff_unity" instead of the first child Animation.
    # 2) AwayTeamPopup close runs CheckAwayTeamState(false) on the very next frame,
    #    often before the async /objectives/refresh response updates ObjectivesModel.Instance.Active.
    #    Re-check via coroutine at 0.35s and 1.0s so the ship liftoff animation plays reliably.
    replace_in(main, "BaseBuilding.cs",
               "\t\t_AwayTeamAnimation = base.gameObject.GetComponentInChildren<Animation>();",
               "\t\tAnimation[] awayAnims = base.gameObject.GetComponentsInChildren<Animation>(includeInactive: true);\n"
               "\t\t_AwayTeamAnimation = null;\n"
               "\t\tfor (int a = 0; a < awayAnims.Length; a++)\n"
               "\t\t{\n"
               "\t\t\tif (awayAnims[a] != null && (awayAnims[a].GetClip(\"qb_away_team_liftoff_unity\") != null || awayAnims[a].gameObject.name == \"anim_root\"))\n"
               "\t\t\t{\n"
               "\t\t\t\t_AwayTeamAnimation = awayAnims[a];\n"
               "\t\t\t\tif (_AwayTeamAnimation.GetClip(\"qb_away_team_liftoff_unity\") != null)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tbreak;\n"
               "\t\t\t\t}\n"
               "\t\t\t}\n"
               "\t\t}\n"
               "\t\tif (_AwayTeamAnimation == null)\n"
               "\t\t{\n"
               "\t\t\t_AwayTeamAnimation = base.gameObject.GetComponentInChildren<Animation>();\n"
               "\t\t}\n"
               "\t\tif (_AwayTeamAnimation != null && _AwayTeamAnimation.GetClip(\"qb_away_team_liftoff_unity\") == null)\n"
               "\t\t{\n"
               "\t\t\tAnimationClip[] allClips = Resources.FindObjectsOfTypeAll<AnimationClip>();\n"
               "\t\t\tAnimationClip liftClip = null;\n"
               "\t\t\tAnimationClip landClip = null;\n"
               "\t\t\tfor (int c = 0; c < allClips.Length; c++)\n"
               "\t\t\t{\n"
               "\t\t\t\tif (allClips[c] == null)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tcontinue;\n"
               "\t\t\t\t}\n"
               "\t\t\t\tif (allClips[c].name == \"qb_away_team_liftoff_unity\")\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tliftClip = allClips[c];\n"
               "\t\t\t\t}\n"
               "\t\t\t\telse if (allClips[c].name == \"qb_away_team_landing_unity\")\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tlandClip = allClips[c];\n"
               "\t\t\t\t}\n"
               "\t\t\t}\n"
               "\t\t\tif (liftClip != null)\n"
               "\t\t\t{\n"
               "\t\t\t\t_AwayTeamAnimation.AddClip(liftClip, liftClip.name);\n"
               "\t\t\t\tif (_AwayTeamAnimation.clip == null)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\t_AwayTeamAnimation.clip = liftClip;\n"
               "\t\t\t\t}\n"
               "\t\t\t}\n"
               "\t\t\tif (landClip != null)\n"
               "\t\t\t{\n"
               "\t\t\t\t_AwayTeamAnimation.AddClip(landClip, landClip.name);\n"
               "\t\t\t}\n"
               "\t\t}",
               "P_AWAY_SENDOFF_0 select anim_root and attach liftoff/landing clips for Lv2/Lv3 away buildings")
    replace_in(main, "BaseBuilding.cs",
               "\t\t\t\tCoroutines.NextFrame(SafeAction.Wrap(this, delegate\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tBadgeManager.Instance.RefreshBadges();\n"
               "\t\t\t\t\tSetBadgeCount();\n"
               "\t\t\t\t\tCheckAwayTeamState(before: false);\n"
               "\t\t\t\t}));",
               "\t\t\t\tCoroutines.NextFrame(SafeAction.Wrap(this, delegate\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tBadgeManager.Instance.RefreshBadges();\n"
               "\t\t\t\t\tSetBadgeCount();\n"
               "\t\t\t\t\tCheckAwayTeamState(before: false);\n"
               "\t\t\t\t\tif (gameObject.activeInHierarchy)\n"
               "\t\t\t\t\t{\n"
               "\t\t\t\t\t\tStartCoroutine(RecheckAwayTeamStateDelayed());\n"
               "\t\t\t\t\t}\n"
               "\t\t\t\t}));",
               "P_AWAY_SENDOFF_1 recheck AwayTeamState after async objectives refresh")
    replace_in(main, "BaseBuilding.cs",
               "\tprivate void CheckAwayTeamState(bool before)",
               "\tprivate IEnumerator RecheckAwayTeamStateDelayed()\n"
               "\t{\n"
               "\t\tfloat[] delays = new float[2] { 0.35f, 0.65f };\n"
               "\t\tfor (int d = 0; d < delays.Length; d++)\n"
               "\t\t{\n"
               "\t\t\tyield return new WaitForSeconds(delays[d]);\n"
               "\t\t\tif (_AwayTeamState == eAWAY_TEAM_STATE.SendOff || _AwayTeamState == eAWAY_TEAM_STATE.Away)\n"
               "\t\t\t{\n"
               "\t\t\t\tyield break;\n"
               "\t\t\t}\n"
               "\t\t\tBadgeManager.Instance.RefreshBadges();\n"
               "\t\t\tSetBadgeCount();\n"
               "\t\t\tCheckAwayTeamState(before: false);\n"
               "\t\t}\n"
               "\t}\n\n"
               "\tprivate void CheckAwayTeamState(bool before)",
               "P_AWAY_SENDOFF_2 add RecheckAwayTeamStateDelayed coroutine")
    # KMC-FE: auto-dismiss SplashScreenOverlay ("Play Now") once spinner clears for faster debug launches
    replace_in(main, "SplashScreenOverlay.cs",
               "\tprivate bool spinnerUp;\n",
               "\tprivate bool spinnerUp;\n\n\tprivate bool _autoDismissed;\n",
               "KMC3a SplashScreenOverlay auto-dismiss flag")
    replace_in(main, "SplashScreenOverlay.cs",
               "\t\t\tcenterAnchor.SafeSetActive(!spinnerUp);\n\t\t\tbottomAnchor.SafeSetActive(!spinnerUp);\n\t\t}",
               "\t\t\tcenterAnchor.SafeSetActive(!spinnerUp);\n\t\t\tbottomAnchor.SafeSetActive(!spinnerUp);\n\t\t\tif (!spinnerUp && !_autoDismissed)\n\t\t\t{\n\t\t\t\t_autoDismissed = true;\n\t\t\t\tOnDismiss(null);\n\t\t\t}\n\t\t}",
               "KMC3b SplashScreenOverlay auto-dismiss on ready")
    # Unlock LOD 2100 (9.2.0 PBR dual-light/clearcoat), 8-bit Deferred, GPU particles, destruction, aniso on mid/high GPUs;
    # keep LOD 1500 & disable heavy GPU FX in Forward/low-end Mali mode.
    replace_in(main, "PerformanceInfo.cs",
               "\t\t\tlod = 1500;\n\t\t\thdrLighting = eLIGHTING.Default;\n\t\t\thiddenLayers = 0;\n\t\t\tdestruction = eDEFAULT.Default;\n\t\t\tgpuParticles = eDEFAULT.Default;\n\t\t\tanisotropic = eDEFAULT.ForceOff;",
               "\t\t\tbool lowEndFwd = TftfGraphicsProfile.UseForwardMode;\n\t\t\tlod = lowEndFwd ? 1500 : 2100;\n\t\t\thdrLighting = eLIGHTING.Prefer8Bit;\n\t\t\thiddenLayers = 0;\n\t\t\tdestruction = lowEndFwd ? eDEFAULT.ForceOff : eDEFAULT.ForceOn;\n\t\t\tgpuParticles = lowEndFwd ? eDEFAULT.ForceOff : eDEFAULT.ForceOn;\n\t\t\tanisotropic = lowEndFwd ? eDEFAULT.ForceOff : eDEFAULT.ForceOn;",
               "P_GFX1a PerformanceInfo LOD 2100/1500 + GPU FX gated by TftfGraphicsProfile")
    replace_in(main, "PerformanceInfo.cs",
               "\t\t\tEnvironments[(int)value].hdrLighting = (eLIGHTING)Dot.Integer(\"hdrl\", obj2, 0);",
               "\t\t\tEnvironments[(int)value].hdrLighting = eLIGHTING.Prefer8Bit;",
               "P_GFX1f PerformanceInfo JSON hdrLighting Prefer8Bit (no NaN, no 4x 10-bit blowout)")
    replace_in(main, "PerformanceInfo.cs",
               "\t\t\tEnvironments[(int)value].destruction = (eDEFAULT)Dot.Integer(\"dstr\", obj2, 0);\n\t\t\tEnvironments[(int)value].gpuParticles = (eDEFAULT)Dot.Integer(\"gpup\", obj2, 0);",
               "\t\t\tEnvironments[(int)value].destruction = TftfGraphicsProfile.UseForwardMode ? eDEFAULT.ForceOff : (eDEFAULT)Dot.Integer(\"dstr\", obj2, 2);\n\t\t\tEnvironments[(int)value].gpuParticles = TftfGraphicsProfile.UseForwardMode ? eDEFAULT.ForceOff : (eDEFAULT)Dot.Integer(\"gpup\", obj2, 2);",
               "P_GFX1b PerformanceInfo JSON fallback destruction + gpuParticles gated by TftfGraphicsProfile")
    replace_in(fp, "EBRBSimulation.cs",
               "\t\t\t\t_RBIntegratorCameraGOs[i].GetComponent<Camera>().enabled = false;",
               "\t\t\t\t_RBIntegratorCameraGOs[i].GetComponent<Camera>().enabled = false;\n\t\t\t\t_RBIntegratorCameraGOs[i].GetComponent<Camera>().renderingPath = RenderingPath.Forward;",
               "P_GFX4a EBRBSimulation Integrator Camera Forward renderingPath")
    replace_in(fp, "EBRBSimulation.cs",
               "\t\t\tgameObject.GetComponent<Camera>().enabled = false;\n\t\t\tgameObject.GetComponent<Camera>().orthographic = true;",
               "\t\t\tgameObject.GetComponent<Camera>().enabled = false;\n\t\t\tgameObject.GetComponent<Camera>().renderingPath = RenderingPath.Forward;\n\t\t\tgameObject.GetComponent<Camera>().orthographic = true;",
               "P_GFX4c EBRBSimulation F Integrator Camera Forward renderingPath")
    replace_in(fp, "EBRBSimulation.cs",
               "\t\t\tif (_RBInitShader == null)",
               "\t\t\tShader _rbI = ShaderFallback.Find(\"Hidden/EB/RBInit\"); if (_rbI != null) _RBInitShader = _rbI;\n\t\t\tShader _rbG = ShaderFallback.Find(\"Hidden/EB/RBIntegrator\"); if (_rbG != null) _RBIntegratorShader = _rbG;\n\t\t\tShader _rbC = ShaderFallback.Find(\"Hidden/EB/RBCollisionReaction\"); if (_rbC != null) _RBCollisionReactionShader = _rbC;\n\t\t\tif (_RBInitShader != null && (_RBInitMaterial == null || _RBInitMaterial.shader != _RBInitShader)) { _RBInitMaterial = new Material(_RBInitShader); _RBInitMaterial.hideFlags = HideFlags.NotEditable; }\n\t\t\tif (_RBIntegratorShader != null && (_RBIntegratorMaterial == null || _RBIntegratorMaterial.shader != _RBIntegratorShader)) { _RBIntegratorMaterial = new Material(_RBIntegratorShader); _RBIntegratorMaterial.hideFlags = HideFlags.NotEditable; }\n\t\t\tif (_RBCollisionReactionShader != null && (_RBCollisionReactionMaterial == null || _RBCollisionReactionMaterial.shader != _RBCollisionReactionShader)) { _RBCollisionReactionMaterial = new Material(_RBCollisionReactionShader); _RBCollisionReactionMaterial.hideFlags = HideFlags.NotEditable; }\n\t\t\tif (_RBInitShader == null)",
               "P_GFX4d EBRBSimulation refresh native 9.2.0 RB shaders in Init")
    replace_in(fp, "EBRBSimulation.cs",
               "\t\t\tActiveCollider = 0;\n\t\t\tif (EBRBBoundary.IsInitialized)",
               "\t\t\tActiveCollider = 0;\n\t\t\tDebug.Log(\"[EBRB] reset colliders=\" + Colliders.Count + \" chunks=\" + _NumDestructableChunks + \" init=\" + (_RBInitShader != null ? _RBInitShader.name + \"/\" + _RBInitShader.GetInstanceID() : \"null\") + \" boundary=\" + EBRBBoundary.IsInitialized);\n\t\t\tif (EBRBBoundary.IsInitialized)",
               "P_GFX4e EBRBSimulation reset diagnostic log")
    replace_in(fp, "EBRBBoundary.cs",
               "\t\t\t_RBBoundaryCameraGO.GetComponent<Camera>().enabled = false;",
               "\t\t\t_RBBoundaryCameraGO.GetComponent<Camera>().enabled = false;\n\t\t\t_RBBoundaryCameraGO.GetComponent<Camera>().renderingPath = RenderingPath.Forward;",
               "P_GFX4f EBRBBoundary Camera Forward renderingPath")
    # Skill dispatcher hooks (UnitySkillBridge -> TftfSkillDispatcher)
    replace_in(main, "PlayerController.cs",
               "\t\tif (!HasActionFlag(ActionFlags.Invulnerable) && !Attributes.Stunned)\n\t\t{\n\t\t\tif ((hitData.AttackType & AttackType.Melee) != 0 && Attributes.EvadeMelee)",
               "\t\tif (!HasActionFlag(ActionFlags.Invulnerable) && !Attributes.Stunned)\n\t\t{\n\t\t\tbool skillEvade;\n\t\t\tif (UnitySkillBridge.CheckEvade(this, hitData, out skillEvade))\n\t\t\t{\n\t\t\t\tif (skillEvade)\n\t\t\t\t{\n\t\t\t\t\tstring evState = ((hitData.AttackType & AttackType.Ranged) != 0) ? \"EvadeRanged\" : \"EvadeMelee\";\n\t\t\t\t\tif (SwitchState(evState)) { result.Flags |= HitResultFlags.Invulnerable | HitResultFlags.Evaded; return; }\n\t\t\t\t}\n\t\t\t}\n\t\t\telse if ((hitData.AttackType & AttackType.Melee) != 0 && Attributes.EvadeMelee)",
               "P_SKILL1a PlayerController CheckEvade hook")
    replace_in(main, "PlayerController.cs",
               "\t\tresult.Damage = ApplyPreDamage(result);\n\t\tif (result.Damage > 0f)\n\t\t{\n\t\t\tApplyDamage(result.Damage, knockoutIfDead: false);\n\t\t}\n\t\tresult.IsDeathBlow = hitData.DeathBlow && IsHealthDepleted;\n\t\tbool flag5 = !IsDead && Attributes.Unstoppable;",
               "\t\tresult.Damage = ApplyPreDamage(result);\n\t\tUnitySkillBridge.OnHitConnected(instigator, this, hitData, result, flag, flag2);\n\t\tif (result.Damage > 0f)\n\t\t{\n\t\t\tif (!ApplyDamage(result.Damage, knockoutIfDead: false)) { result.Damage = 0f; }\n\t\t}\n\t\tresult.IsDeathBlow = hitData.DeathBlow && IsHealthDepleted;\n\t\tbool flag5 = !IsDead && (Attributes.Unstoppable || UnitySkillBridge.IsUnstoppable(this));",
               "P_SKILL1b PlayerController OnHitConnected + IsUnstoppable hook")
    replace_in(main, "PlayerController.cs",
               "\tpublic void Simulate(float deltaTime)\n\t{\n\t\tif (IsInCinematic)",
               "\tpublic void Simulate(float deltaTime)\n\t{\n\t\tUnitySkillBridge.OnTick(this);\n\t\tif (IsInCinematic)",
               "P_SKILL1c PlayerController Simulate OnTick hook")
    replace_in(main, "BattleArbiterIntroState.cs",
               "\t\tfor (int i = 0; i < 2; i++)\n\t\t{\n\t\t\tPlayerController fighter = base.StateMachine.GetFighter(i);\n\t\t\tfighter.StatModifierController.ApplyStatModifiers(\"onIntroStart\");\n\t\t}",
               "\t\tfor (int i = 0; i < 2; i++)\n\t\t{\n\t\t\tPlayerController fighter = base.StateMachine.GetFighter(i);\n\t\t\tfighter.StatModifierController.ApplyStatModifiers(\"onIntroStart\");\n\t\t}\n\t\tUnitySkillBridge.OnFightStart();",
               "P_SKILL2 BattleArbiterIntroState OnFightStart hook")
    replace_in(main, "PlayerSpecialAttackState.cs",
               "\t\tbase.StateMachine.UseSpecial(SpecialLevel);",
               "\t\tbase.StateMachine.UseSpecial(SpecialLevel);\n\t\tUnitySkillBridge.OnSpecialState(base.StateMachine, SpecialLevel, true);",
               "P_SKILL3a PlayerSpecialAttackState OnEnter hook")
    replace_in(main, "PlayerSpecialAttackState.cs",
               "\tpublic override void OnExit()\n\t{\n\t\tbase.OnExit();",
               "\tpublic override void OnExit()\n\t{\n\t\tUnitySkillBridge.OnSpecialState(base.StateMachine, SpecialLevel, false);\n\t\tbase.OnExit();",
               "P_SKILL3b PlayerSpecialAttackState OnExit hook")
    replace_in(main, "PlayerCinematicSpecialAttackState.cs",
               "\t\tbase.StateMachine.StatModifierController.ApplyStatModifiers(\"onSpecial3Activate\");",
               "\t\tbase.StateMachine.StatModifierController.ApplyStatModifiers(\"onSpecial3Activate\");\n\t\tUnitySkillBridge.OnSpecialState(base.StateMachine, 3, true);",
               "P_SKILL4a PlayerCinematicSpecialAttackState OnEnter hook")
    replace_in(main, "PlayerCinematicSpecialAttackState.cs",
               "\t\tbase.StateMachine.StatModifierController.ApplyStatModifiers(\"onSpecial3Expiry\");",
               "\t\tbase.StateMachine.StatModifierController.ApplyStatModifiers(\"onSpecial3Expiry\");\n\t\tUnitySkillBridge.OnSpecialState(base.StateMachine, 3, false);",
               "P_SKILL4b PlayerCinematicSpecialAttackState OnExit hook")
    replace_in(main, "PlayerDashState.cs",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);\n\t\tUnitySkillBridge.OnAttackStart(base.StateMachine, 2);",
               "P_SKILL5a PlayerDashState OnEnter hook")
    replace_in(main, "PlayerDashState.cs",
               "\tpublic override void OnExit()\n\t{\n\t\tbase.OnExit();",
               "\tpublic override void OnExit()\n\t{\n\t\tUnitySkillBridge.OnAttackEnded(base.StateMachine, 2);\n\t\tbase.OnExit();",
               "P_SKILL5b PlayerDashState OnExit hook")
    replace_in(main, "PlayerController.cs",
               "\t\tflag2 = !flag && attributes.RollForCriticalHit(hitData.AttackLevel, Attributes.CritRateResist);",
               "\t\tfloat critBonus = UnitySkillBridge.GetCritChanceBonus(instigator, hitData);\n\t\tfloat critScale = (float)TuningGameplay.Instance.CritRatingConstant_A;\n\t\tflag2 = !flag && (critBonus >= 1.0f || attributes.RollForCriticalHit(hitData.AttackLevel, Attributes.CritRateResist - critBonus * critScale));",
               "P_SKILL1d PlayerController GetCritChanceBonus hook")
    replace_in(main, "PlayerController.cs",
               "\t\t\tAttributes.ApplyDamage(amount);\n\t\t\tif (Attributes.NormalizedHealth <= 0f && knockoutIfDead && !TftfNetGlue.HoldKnockout(this))",
               "\t\t\tamount = UnitySkillBridge.FilterDamage(this, amount);\n\t\t\tif (amount <= 0f) { return false; }\n\t\t\tAttributes.ApplyDamage(amount);\n\t\t\tTftfAutotest.ClampInvincibleHealth(this, amount);\n\t\t\tif (Attributes.NormalizedHealth <= 0f && knockoutIfDead && !TftfNetGlue.HoldKnockout(this))",
               "P_SKILL1e PlayerController FilterDamage + ClampInvincibleHealth hook")
    for _none_tok in ("0", "HitResultFlags.None"):
        replace_in(main, "PlayerController.cs",
                   f"\t\tif ((result.Flags & HitResultFlags.Projectile) != {_none_tok} && Attributes.ReflectProjectileModifier > 0f)\n\t\t{{\n\t\t\tresult.Flags |= HitResultFlags.Invulnerable | HitResultFlags.Reflected;\n\t\t\treturn;\n\t\t}}",
                   "\t\tif ((hitData.AttackType & AttackType.Ranged) != 0 && UnitySkillBridge.CheckRangedPierce(this, hitData))\n\t\t{\n\t\t\tresult.Flags |= HitResultFlags.Invulnerable | HitResultFlags.Avoided;\n\t\t\treturn;\n\t\t}\n\t\tfloat skillReflectMod;\n\t\tbool skillReflect = UnitySkillBridge.CheckReflectProj(this, out skillReflectMod);\n\t\tif ((result.Flags & HitResultFlags.Projectile) != 0 && (Attributes.ReflectProjectileModifier > 0f || (skillReflect && skillReflectMod > 0f)))\n\t\t{\n\t\t\tresult.Flags |= HitResultFlags.Invulnerable | HitResultFlags.Reflected;\n\t\t\treturn;\n\t\t}",
                   "P_SKILL1f PlayerController CheckRangedPierce + CheckReflectProj hook")
    replace_in(main, "PlayerController.cs",
               "\t\tif (attributes.Unblockable)\n\t\t{\n\t\t\tflag3 = true;\n\t\t}",
               "\t\tbool skillUnblockable;\n\t\tif (attributes.Unblockable || (UnitySkillBridge.CheckUnblockable(instigator, hitData, out skillUnblockable) && skillUnblockable))\n\t\t{\n\t\t\tflag3 = true;\n\t\t}",
               "P_SKILL1g PlayerController CheckUnblockable hook")
    replace_in(main, "PlayerController.cs",
               "\t\tBuffTriggerParams triggerParams = new BuffTriggerParams(result);",
               "\t\tUnitySkillBridge.OnHitBegin(instigator, this, hitData, flag);\n\t\tBuffTriggerParams triggerParams = new BuffTriggerParams(result);",
               "P_SKILL1j PlayerController ReceiveHit OnHitBegin hook")
    replace_in(main, "PlayerController.cs",
               "\t\tif (!flag4)\n\t\t{\n\t\t\tif (flag)\n\t\t\t{\n\t\t\t\tinstigator.StatModifierController.ApplyStatModifiers(\"onBlocked\", triggerParams);",
               "\t\tUnitySkillBridge.SetLastHitBlocked(instigator, flag);\n\t\tif (!flag4)\n\t\t{\n\t\t\tif (flag)\n\t\t\t{\n\t\t\t\tinstigator.StatModifierController.ApplyStatModifiers(\"onBlocked\", triggerParams);",
               "P_SKILL1j2 PlayerController ReceiveHit SetLastHitBlocked hook")
    replace_in(main, "PlayerController.cs",
               "\t\t\tfloat attackerManaGain = attributes.GetAttackerManaGain(hitData.AttackLevel, hitData.Mana, flag);\n\t\t\tif (attackerManaGain > 0f)\n\t\t\t{\n\t\t\t\tinstigator.ApplyManaGain(attackerManaGain);\n\t\t\t}\n\t\t}\n\t\tfloat defenderManaGain = Attributes.GetDefenderManaGain(hitData.AttackLevel, hitData.Mana, flag);\n\t\tif (defenderManaGain > 0f)\n\t\t{\n\t\t\tApplyManaGain(defenderManaGain);\n\t\t}",
               "\t\t\tfloat attackerManaGain = attributes.GetAttackerManaGain(hitData.AttackLevel, hitData.Mana, flag) * UnitySkillBridge.GetPowerGainRateMult(instigator);\n\t\t\tif (attackerManaGain > 0f)\n\t\t\t{\n\t\t\t\tinstigator.ApplyManaGain(attackerManaGain);\n\t\t\t}\n\t\t}\n\t\tfloat defenderManaGain = Attributes.GetDefenderManaGain(hitData.AttackLevel, hitData.Mana, flag) * UnitySkillBridge.GetPowerGainRateMult(this, true);\n\t\tif (defenderManaGain > 0f)\n\t\t{\n\t\t\tApplyManaGain(defenderManaGain);\n\t\t}",
               "P_SKILL1h PlayerController GetPowerGainRateMult hook")
    replace_in(main, "PlayerController.cs",
               "\t\t\t\tStatModifierController.ApplyStatModifiers(\"onAttackEnded\", new BuffTriggerParams(value));",
               "\t\t\t\tStatModifierController.ApplyStatModifiers(\"onAttackEnded\", new BuffTriggerParams(value));\n\t\t\t\tUnitySkillBridge.OnAttackEnded(this, value);",
               "P_SKILL1i PlayerController ReportCachedHitResults OnAttackEnded hook")
    replace_in(main, "PlayerController.cs",
               "\t\t\tfor (int l = 0; l < TuningGameplay.Instance.GlobalStatMods.Length; l++)\n\t\t\t{\n\t\t\t\tstring key4 = TuningGameplay.Instance.GlobalStatMods[l];\n\t\t\t\tTFormStatModsUtil.RegisterStatModifier(StatModifierController, key4);\n\t\t\t}",
               "\t\t\tfor (int l = 0; l < TuningGameplay.Instance.GlobalStatMods.Length; l++)\n\t\t\t{\n\t\t\t\tstring key4 = TuningGameplay.Instance.GlobalStatMods[l];\n\t\t\t\tTFormStatModsUtil.RegisterStatModifier(StatModifierController, key4);\n\t\t\t}\n\t\t\tUnitySkillBridge.RegisterBotNativeStatMods(this);",
               "P_SKILL1k PlayerController RegisterBotNativeStatMods hook")
    replace_in(main, "StatModifierController.cs",
               "\t\t\t\tbuffResult = target.ApplyBuff(_buffsController, statModifier, updateAttributes, useOverrideDuration, overrideDuration);",
               "\t\t\t\tif (statModifier.Modifier == null || UnitySkillBridge.CheckBuffGate(target.GetComponent<PlayerController>(), statModifier.Modifier.ID))\n\t\t\t\t{\n\t\t\t\t\tbuffResult = target.ApplyBuff(_buffsController, statModifier, updateAttributes, useOverrideDuration, overrideDuration);\n\t\t\t\t\tif (buffResult == BuffResult.Success && statModifier.Modifier != null)\n\t\t\t\t\t{\n\t\t\t\t\t\tUnitySkillBridge.OnBuffApplied(target.GetComponent<PlayerController>(), statModifier.Modifier.ID);\n\t\t\t\t\t}\n\t\t\t\t}",
               "P_SKILL6 StatModifierController CheckBuffGate + OnBuffApplied hook")
    for _rng_expr in ("Random.value", "TftfNet.RandomValue(-1)"):
        replace_in(main, "StatModifierController.cs",
                   f"\t\troll = {_rng_expr};\n\t\treturn roll < chance;",
                   f"\t\troll = {_rng_expr};\n\t\tbool skillRollRes;\n\t\tbool res = UnitySkillBridge.CheckTestRoll(statModifier, roll, chance, out skillRollRes) ? skillRollRes : (roll < chance);\n\t\tUnitySkillBridge.NotifyTestRollPost(statModifier, roll, chance, res);\n\t\treturn res;",
                   "P_SKILL6b StatModifierController CheckTestRoll + NotifyTestRollPost hook")
    replace_in(main, "HudUtil.cs",
               "\tpublic static int GetBuffId(Buff buff)\n\t{\n\t\treturn (buff == null) ? (-1) : GetBuffId(buff.BuffType, buff.ModType, IsTowerBuff(buff));\n\t}",
               "\tpublic static int GetBuffId(Buff buff)\n\t{\n\t\tif (buff == null) return -1;\n\t\tstring k = ((buff.BuffType == \"passive\" || buff.BuffType == \"buff\" || buff.BuffType == \"debuff\") && !string.IsNullOrEmpty(buff.AppearanceID)) ? buff.AppearanceID : buff.BuffType;\n\t\treturn GetBuffId(k, buff.ModType, IsTowerBuff(buff));\n\t}",
               "P_SKILL6c HudUtil separate passive/buff/debuff icons by AppearanceID")
    replace_in(fp, "EB/Sparx/Hub.cs",
               "\t\t\t\t\tDebug.Log(\"[SparxHub] System {0} is not connected\", subsystem.Name);",
               "\t\t\t\t\t// Silenced per-frame boot logcat spam",
               "P_BOOT1 Hub.cs silence SubSystemConnecting log spam")
    replace_in(main, "PlayerAttributes.cs",
               "\t\t\t\tfloat num5 = _attributes.HPMax;",
               "\t\t\t\tfloat num5 = _attributes.HPMax * TftfMuseumHacks.GetKarmaSixEnemyHpMultiplier(owner);",
               "P_HACK1 PlayerAttributes Karma Six enemy HP multiplier")
    replace_in(main, "PlayerAttributes.cs",
               "\t\tfloat num = Mathf.Clamp01((float)level / (float)NumSpecials);\n\t\treturn _mana != null && level >= 1 && level <= NumSpecials && NormalizedMana >= num;\n\t}\n\n\tpublic bool UseSpecial(int level)\n\t{\n\t\tif (CanUseSpecial(level))\n\t\t{\n\t\t\t_mana.NormalizedAmount -= (float)level / (float)NumSpecials;\n\t\t\treturn true;\n\t\t}\n\t\treturn false;\n\t}",
               "\t\tfloat num = Mathf.Clamp01((float)level / (float)NumSpecials);\n\t\treturn _mana != null && level >= 1 && level <= NumSpecials && NormalizedMana + 0.0005f >= num;\n\t}\n\n\tpublic bool UseSpecial(int level)\n\t{\n\t\tif (CanUseSpecial(level))\n\t\t{\n\t\t\tfloat nextNorm = Mathf.Max(0f, _mana.NormalizedAmount - (float)level / (float)NumSpecials);\n\t\t\tfloat bars = nextNorm * (float)NumSpecials;\n\t\t\tfloat nearest = Mathf.Round(bars);\n\t\t\tif (Mathf.Abs(bars - nearest) < 0.002f) nextNorm = nearest / (float)NumSpecials;\n\t\t\t_mana.NormalizedAmount = nextNorm;\n\t\t\treturn true;\n\t\t}\n\t\treturn false;\n\t}",
               "P_HACK4 PlayerAttributes float precision snap for selective SP1/SP2 mana deduction")
    replace_in(main, "Buff.cs",
               "\tpublic bool IsIndefinite => _originalDuration < 0f;",
               "\tpublic bool IsIndefinite => _originalDuration < 0f || _duration < 0f;",
               "P_SKILL6d Buff.IsIndefinite honors negative overrideDuration (-1f)")
    replace_in(main, "QuestModeButtonData.cs",
               "\t\tif (summary.id.Contains(\"braw\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.braw);\n\t\t}\n\t\telse if (summary.id.Contains(\"tact\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.tact);\n\t\t}\n\t\telse if (summary.id.Contains(\"scou\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.scou);\n\t\t}\n\t\telse if (summary.id.Contains(\"demo\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.demo);\n\t\t}\n\t\telse if (summary.id.Contains(\"warr\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.warr);\n\t\t}\n\t\telse if (summary.id.Contains(\"tech\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.tech);\n\t\t}",
               "\t\tif (summary.id.Contains(\"braw\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.braw);\n\t\t}\n\t\tif (summary.id.Contains(\"warr\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.warr);\n\t\t}\n\t\tif (summary.id.Contains(\"scou\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.scou);\n\t\t}\n\t\tif (summary.id.Contains(\"tech\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.tech);\n\t\t}\n\t\tif (summary.id.Contains(\"demo\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.demo);\n\t\t}\n\t\tif (summary.id.Contains(\"tact\"))\n\t\t{\n\t\t\tlist.Add(CharacterMetaData.Class.tact);\n\t\t}",
               "P_DAILY1 QuestModeButtonData.GetClassFromQuest supports dual-class & Sunday 6-class icons")
    replace_in(main, "HudSpecialMeter.cs",
               "\t\t\t\t\t\tuIEventListener.onPress = OnSpecialButtonPressed;",
               "\t\t\t\t\t\tuIEventListener.onPress = OnSpecialButtonPressed;\n\t\t\t\t\t\tuIEventListener.onDrag = OnSpecialButtonDragged;",
               "P_HACK2a HudSpecialMeter wire onDrag for instant swipe SP")
    replace_in(main, "HudSpecialMeter.cs",
               "\tprivate void OnSpecialButtonPressed(GameObject sender, bool pressed)\n\t{\n\t\tif (pressed)\n\t\t{\n\t\t\tif (OnSpecialButtonClicked != null)\n\t\t\t{\n\t\t\t\tOnSpecialButtonClicked();\n\t\t\t}\n\t\t\treturn;",
               "\tprivate void OnSpecialButtonDragged(GameObject sender, Vector2 delta)\n\t{\n\t\tTftfMuseumHacks.HandleSpecialButtonDrag(delta);\n\t}\n\n\tprivate void OnSpecialButtonPressed(GameObject sender, bool pressed)\n\t{\n\t\tif (TftfMuseumHacks.HandleSpecialButtonPress(pressed, () => { if (OnSpecialButtonClicked != null) OnSpecialButtonClicked(); })) return;\n\t\tif (pressed)\n\t\t{\n\t\t\tif (OnSpecialButtonClicked != null)\n\t\t\t{\n\t\t\t\tOnSpecialButtonClicked();\n\t\t\t}\n\t\t\treturn;",
               "P_HACK2 HudSpecialMeter selective special swipe gesture")
    replace_in(main, "SwipeDetection.cs",
               "\t\t\tFingerPositions fingerPositionsByFingerId = GetFingerPositionsByFingerId(fingerId);\n\t\t\tCircularBuffer<PressPosition> queue = fingerPositionsByFingerId._queue;",
               "\t\t\tFingerPositions fingerPositionsByFingerId = GetFingerPositionsByFingerId(fingerId);\n\t\t\tCircularBuffer<PressPosition> queue = fingerPositionsByFingerId._queue;\n\t\t\tif (TftfMuseumHacks.IsSpecialSwipeTouch(fingerId))\n\t\t\t{\n\t\t\t\tfingerPositionsByFingerId._swiped = true;\n\t\t\t\tqueue.Reset();\n\t\t\t\tcontinue;\n\t\t\t}",
               "P_HACK2b SwipeDetection ignore finger owned by SP button swipe")
    replace_in(main, "ActionButton.cs",
               "\t\t\tVector3 position = touch.position;\n\t\t\tVector3 point = UICamera.mainCamera.ScreenToWorldPoint(position);",
               "\t\t\tif (TftfMuseumHacks.IsSpecialSwipeTouch(touch.fingerId))\n\t\t\t{\n\t\t\t\tcontinue;\n\t\t\t}\n\t\t\tVector3 position = touch.position;\n\t\t\tVector3 point = UICamera.mainCamera.ScreenToWorldPoint(position);",
               "P_HACK2c ActionButton ignore finger owned by SP button swipe")
    replace_in(main, "Simulation.cs",
               "\t\t\tif (_aiController[k] != null && _aiController[k].enabled)\n\t\t\t{\n\t\t\t\t_aiController[k].Simulate(DeltaTime);\n\t\t\t}",
               "\t\t\tif (_aiController[k] != null && _aiController[k].enabled && !(k == 1 && TftfMuseumHacks.ShouldFreezeEnemyAi()))\n\t\t\t{\n\t\t\t\t_aiController[k].Simulate(DeltaTime);\n\t\t\t}",
               "P_HACK5 Simulation freeze enemy AI gate")
    replace_in(main, "PlayerController.cs",
               "\tpublic int GetHighestAvailableSpecialAttack()\n\t{\n\t\treturn (Attributes != null) ? Attributes.HighestAvailableSpecial() : 0;\n\t}",
               "\tpublic int GetHighestAvailableSpecialAttack()\n\t{\n\t\tint h = (Attributes != null) ? Attributes.HighestAvailableSpecial() : 0;\n\t\treturn TftfMuseumHacks.ResolveSpecialLevel(this, h);\n\t}",
               "P_HACK3 PlayerController selective special level override")
    replace_in(main, "PlayerBlockState.cs",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);\n\t\tUnitySkillBridge.OnBlockState(base.StateMachine, true);",
               "P_SKILL7a PlayerBlockState OnEnter hook")
    replace_in(main, "PlayerBlockState.cs",
               "\tpublic override void OnExit()\n\t{\n\t\tbase.OnExit();",
               "\tpublic override void OnExit()\n\t{\n\t\tUnitySkillBridge.OnBlockState(base.StateMachine, false);\n\t\tbase.OnExit();",
               "P_SKILL7b PlayerBlockState OnExit hook")
    replace_in(main, "PlayerDodgeState.cs",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);\n\t\tUnitySkillBridge.OnDodgeEnter(base.StateMachine, false);",
               "P_SKILL7c PlayerDodgeState OnEnter hook")
    replace_in(main, "PlayerSidestepState.cs",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);\n\t\tUnitySkillBridge.OnDodgeEnter(base.StateMachine, true);",
               "P_SKILL7d PlayerSidestepState OnEnter hook")
    replace_in(main, "PlayerHitReactState.cs",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);",
               "\tpublic override void OnEnter(object initArgs)\n\t{\n\t\tbase.OnEnter(initArgs);\n\t\tUnitySkillBridge.OnHitReactEnter(base.StateMachine);",
               "P_SKILL7e PlayerHitReactState OnEnter hook")
    replace_in(main, "PlayerHitReactState.cs",
               "\tpublic override void OnExit()\n\t{\n\t\tbase.OnExit();",
               "\tpublic override void OnExit()\n\t{\n\t\tUnitySkillBridge.OnHitReactExit(base.StateMachine);\n\t\tbase.OnExit();",
               "P_SKILL7f PlayerHitReactState OnExit hook")
    replace_in(main, "PlayerAttackState.cs",
               "\t\tbase.OnEnter(initArgs);\n\t}",
               "\t\tbase.OnEnter(initArgs);\n\t\tUnitySkillBridge.OnAttackStart(base.StateMachine, (_attackLevel == AttackLevel.Medium) ? 2 : 1);\n\t}",
               "P_SKILL7g PlayerAttackState OnEnter hook")
    replace_in(main, "PlayerNewHeavyAttackState.cs",
               "\t\tbase.OnEnter(initArgs);\n\t}",
               "\t\tbase.OnEnter(initArgs);\n\t\tUnitySkillBridge.OnAttackStart(base.StateMachine, 4);\n\t}",
               "P_SKILL7h PlayerNewHeavyAttackState OnEnter hook")
    replace_in(main, "Projectile.cs",
               "\t\t\t_speed = attributes.GetProjectileSpeed(_speed);",
               "\t\t\t_speed = attributes.GetProjectileSpeed(_speed) * UnitySkillBridge.GetProjectileSpeedMult(owner, hitData);",
               "P_SKILL8 Projectile GetProjectileSpeedMult hook")
    replace_in(main, "HudFloatingText.cs",
               "\t\t\t_transform.localPosition = position2;\n\t\t}\n\t\telse\n\t\t{\n\t\t\t_transform.localPosition = new Vector3(float.MaxValue, float.MaxValue);\n\t\t}",
               "\t\t\tif (_label != null && !_label.isRendering) _label.isRendering = true;\n\t\t\t_transform.localPosition = position2;\n\t\t}\n\t\telse\n\t\t{\n\t\t\tif (_label != null) _label.isRendering = false;\n\t\t\tif (_glow != null) _glow.isRendering = false;\n\t\t}",
               "P_GFX5 HudFloatingText avoid float.MaxValue NGUI abnormal mesh bounds")
    replace_in(main, "BaseGachaBuilding.cs",
               "\tprivate Vector3 _gachaCrystalPlacement = new Vector3(10.68f, 25f, -8.69f);",
               "\tprivate Vector3 _gachaCrystalPlacement = new Vector3(0f, 25f, 0f);",
               "P_GFX5b BaseGachaBuilding center floating crystal on tower")
    replace_in(fp, "EBRBParticleSimulation.cs",
               "\t\t\t\t_ParticleIntegratorCameraGOs[j].GetComponent<Camera>().enabled = false;",
               "\t\t\t\t_ParticleIntegratorCameraGOs[j].GetComponent<Camera>().enabled = false;\n\t\t\t\t_ParticleIntegratorCameraGOs[j].GetComponent<Camera>().renderingPath = RenderingPath.Forward;",
               "P_GFX4b EBRBParticleSimulation Integrator Camera Forward renderingPath")
    replace_in(main, "PerformanceInfo.cs",
               "\t\t\tshadowQuality = eSHADOW_QUALITY.Med;",
               "\t\t\tshadowQuality = eSHADOW_QUALITY.High;",
               "P_GFX1c PerformanceInfo shadowQuality High")
    replace_in(main, "PerformanceInfo.cs",
               "\t\t\tdamageQuality = eDAMAGE_QUALITY.Off;",
               "\t\t\tdamageQuality = eDAMAGE_QUALITY.On;",
               "P_GFX1d PerformanceInfo CharacterDamage On")
    replace_in(main, "PerformanceInfo.cs",
               "\t\t\taudioQuality = eAUDIO_QUALITY.Med;",
               "\t\t\taudioQuality = eAUDIO_QUALITY.High;",
               "P_GFX1e PerformanceInfo audio High")
    replace_in(main, "CharacterDamageManager.cs",
               "\t\tif (!_ManagerConfig.Enabled || !SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGB32))",
               "\t\tif (!_ManagerConfig.Enabled || damageConfig == null || !SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGB32))",
               "P_GFX2 CharacterDamageManager null guard")
    replace_in(main, "CharacterDamage.cs",
               "\tprivate bool _Disabled;\n",
               "\tprivate bool _Disabled;\n\n\tprivate int _smokeTier;\n\n\tprivate EB.MoveEditor.MoveInfo _activeSmokeMove;\n",
               "P_GFX3a CharacterDamage smoke FX fields")
    # Smoke FX hooks anchor on the method signatures only; the game's own method bodies stay untouched and untracked.
    replace_in(main, "CharacterDamage.cs",
               r"(\tpublic void OnDisable\(\)\n\t\{\n)",
               "\tprivate void ClearSmokeFx()\n\t{\n\t\tif (_activeSmokeMove != null && _PlayerController != null && _PlayerController.MoveSequencer != null)\n\t\t{\n\t\t\t_PlayerController.MoveSequencer.ExitMove(_activeSmokeMove._name);\n\t\t}\n\t\t_activeSmokeMove = null;\n\t\t_smokeTier = 0;\n\t}\n\n\tprivate void UpdateSmokeFx(float hp)\n\t{\n\t\tint tier = (hp <= 0f) ? 0 : (hp < 0.15f ? 3 : (hp < 0.35f ? 2 : (hp < 0.60f ? 1 : 0)));\n\t\tif (tier == _smokeTier) return;\n\t\tClearSmokeFx();\n\t\tif (tier == 0 || _PlayerController == null || _PlayerController.MoveSequencer == null) return;\n\t\tstring mvName = (tier == 3) ? \"move_core_damage_high\" : ((tier == 2) ? \"move_core_damage_mid\" : \"move_core_damage_low\");\n\t\tTextAsset ta = TftfResources.Load<TextAsset>(\"movedata92/\" + mvName);\n\t\tif (ta == null) return;\n\t\tEB.MoveEditor.MoveInfo mi = new EB.MoveEditor.MoveInfo(mvName, string.Empty, ta);\n\t\tmi.DeserializeFromTextAsset();\n\t\tmi.SetupPools();\n\t\tmi.InitOwner(_PlayerController.gameObject);\n\t\t_PlayerController.MoveSequencer.EnterMove(mi);\n\t\t_activeSmokeMove = mi;\n\t\t_smokeTier = tier;\n\t}\n\n\\1\t\tClearSmokeFx();\n",
               "P_GFX3b CharacterDamage smoke FX methods", regex=True)
    replace_in(main, "CharacterDamage.cs",
               r"(\tpublic void Update\(\)\n\t\{\n)",
               "\\1\t\tif (_PlayerController != null) UpdateSmokeFx(_PlayerController.Attributes.NormalizedHealth);\n",
               "P_GFX3c CharacterDamage update smoke FX", regex=True)
    # Native C# 120 FPS target frame rate and 60Hz offline combat simulation (preserves 30Hz P2P lockstep).
    replace_in(main, "PerformanceManager.cs",
               "Application.targetFrameRate = 60;",
               "Application.targetFrameRate = 120;",
               "P_FPS1a PerformanceManager 120 FPS")
    replace_in(fp, "EB/Sparx/PerformanceManager.cs",
               "Application.targetFrameRate = 60;",
               "Application.targetFrameRate = 120;",
               "P_FPS1b Sparx PerformanceManager 120 FPS")
    # Single-line anchors only (no decompiled blocks): each statement of the cinematic frame-rate setup is replaced on its own.
    replace_in(main, "TFormMatineeContainer.cs",
               "\t\tApplication.targetFrameRate = 30;",
               "\t\tApplication.targetFrameRate = 120;",
               "P_FPS1c TFormMatineeContainer 120 FPS")
    replace_in(main, "TFormMatineeContainer.cs",
               "\t\tQualitySettings.vSyncCount = 2;",
               "\t\tQualitySettings.vSyncCount = 0;",
               "P_FPS1c TFormMatineeContainer vSync off")
    replace_in(main, "TFormMatineeContainer.cs",
               "\t\tUnityEngine.Time.fixedDeltaTime = 1f / 30f;",
               "\t\tUnityEngine.Time.fixedDeltaTime = TftfNet.LockstepActive ? (1f / 30f) : (1f / 60f);",
               "P_FPS1c TFormMatineeContainer 60Hz offline sim")
    replace_in(fp, "EB/Animation/Matinee/MatineeContainer.cs",
               "\t\t\tApplication.targetFrameRate = 30;",
               "\t\t\tApplication.targetFrameRate = 120;",
               "P_FPS1d MatineeContainer 120 FPS")
    replace_in(fp, "EB/Animation/Matinee/MatineeContainer.cs",
               "\t\t\tQualitySettings.vSyncCount = 2;",
               "\t\t\tQualitySettings.vSyncCount = 0;",
               "P_FPS1d MatineeContainer vSync off")
    replace_in(main, "Simulation.cs",
               "\t\tfloat fixedDeltaTime = timeScale * (1f / 30f);",
               "\t\tfloat fixedDeltaTime = timeScale * (TftfNet.LockstepActive ? (1f / 30f) : (1f / 60f));",
               "P_FPS1e Simulation 60Hz offline combat")
    # Fix NGUI UIInput dropping Android TouchScreenKeyboard text on the Done frame in Unity 2020.3 (fixes CJK/IME input).
    replace_in(fp, "UIInput.cs",
               "\t\t\tstring text2 = ((!mKeyboard.done && mKeyboard.active) ? mKeyboard.text : mCached);",
               "\t\t\tstring text2 = ((!mKeyboard.wasCanceled && (mKeyboard.active || mKeyboard.done)) ? mKeyboard.text : mCached);",
               "P_IME1a UIInput read TouchScreenKeyboard on Done")
    replace_in(fp, "UIInput.cs",
               "\t\t\t\tif (!mKeyboard.done && mKeyboard.active && (!string.IsNullOrEmpty(text2) || mTextEmpty))",
               "\t\t\t\tif (!mKeyboard.wasCanceled && (mKeyboard.active || mKeyboard.done) && (!string.IsNullOrEmpty(text2) || mTextEmpty))",
               "P_IME1b UIInput commit TouchScreenKeyboard on Done")
    # Resolve 9.2.0 / Netflix 3.0.1 projectile fire/explode alias moves via owner prefab name + proj_movemap.txt,
    # and also heal renamed MoveSet entries whose stale 3.1.0 PathID still points to an old TextAsset
    # (e.g. Star Saber Heavy renamed to move_heavy_jetfire_shoot while keeping move_heavy_plane_donut's PathID).
    replace_in(main, "EB/MoveEditor/MoveSet.cs",
               r"(?P<ind>\t+)public void LoadMove\(MoveInfo moveInfo\)\n(?P<ind2>\t+)\{\n",
               r'\g<ind>public void LoadMove(MoveInfo moveInfo)\n\g<ind2>{\n\g<ind2>\tif (moveInfo != null && !string.IsNullOrEmpty(moveInfo._name))\n\g<ind2>\t{\n\g<ind2>\t\tUnityEngine.TextAsset _donor = TftfResources.ResolveDonorMove(base.gameObject.name, moveInfo._name);\n\g<ind2>\t\tif (_donor != null)\n\g<ind2>\t\t{\n\g<ind2>\t\t\tmoveInfo._asset = _donor;\n\g<ind2>\t\t}\n\g<ind2>\t}\n',
               "P_PROJ1 MoveSet always prefer 9.2.0/overlay donor moves over stale 3.1.0 moves", regex=True)
    # Museum Edition read-only AssetBundle overlay hooks (no-op in Progression Edition).
    replace_in(fp, "EB/Localizer.cs",
               "\t\tpublic static string GetString(string id)\n\t\t{\n\t\t\tGetString(id, out var value);\n\t\t\treturn value;\n\t\t}",
               "\t\tpublic static string GetString(string id)\n\t\t{\n\t\t\tstring customLoc = TftfMuseumOverlay.TryLocalize(id);\n\t\t\tif (customLoc != null) return customLoc;\n\t\t\tGetString(id, out var value);\n\t\t\treturn value;\n\t\t}",
               "P_MUSEUM_LOC Localizer custom special attack names")
    replace_in(fp, "UIDrawCall.cs",
               "\t\t\tmDynamicMat.SetTexture(\"_ClipTex\", clipTexture);\n\t\t\treturn;",
               "\t\t\tmDynamicMat.SetTexture(\"_ClipTex\", clipTexture);\n\t\t\tSetClippingLegacy(drawCallClipRange, clipSoftness);\n\t\t\treturn;",
               "P_NGUI_CLIP UIDrawCall set SoftClip uniforms on TextureMask panels")
    replace_in(fp, "UIDrawCall.cs",
               "\t\tmDynamicMat.SetVector(\"_ClipSharpness\", vector);",
               "\t\tmDynamicMat.SetVector(\"_ClipSharpness\", vector);\n\t\tSetClipping(0, cr, soft, 0f);",
               "P_NGUI_CLIP2 UIDrawCall mirror ClipRange0 in SetClippingLegacy")
    replace_in(main, "TutorialManagerHelper.cs",
               "\tpublic static bool IsTutorialComplete(string tutorialID)\n\t{\n",
               "\tpublic static bool IsTutorialComplete(string tutorialID)\n\t{\n\t\tif (TftfMuseumOverlay.IsActive) return true;\n",
               "P_MUSEUM_NOTUT skip all tutorials and unlock popups in Museum Edition")
    replace_in(main, "HeroesScreen.cs",
               "\t\t\theroPortrait.isGlowing = heroData != null && heroData.isValid && !HasSeenHero(heroData.blueprintId);",
               "\t\t\tbool isUnowned = TftfRosterHelper.IsUnowned(heroData);\n\t\t\theroPortrait.isGlowing = !isUnowned && !TftfMuseumOverlay.IsActive && heroData != null && heroData.isValid && !HasSeenHero(heroData.blueprintId);",
               "P_MUSEUM_NOGLOW suppress green unseen card glow in Museum Edition and unowned bots")
    replace_in(main, "HeroesScreen.cs",
               "\t\t\t_entities = BCGHelper.GetHeroes();",
               "\t\t\t_entities = TftfRosterHelper.AppendUnownedBots(BCGHelper.GetHeroes());",
               "P_UNOWNED_BOTS1 append unowned bots as grayscale silhouettes")
    replace_in(main, "HeroesScreen.cs",
               "\tprivate List<HeroData> GetSortedHeroes(BCGHelper.SortFilterParams sortFilterParams)\n\t{\n\t\tList<HeroData> list = BCGFilterAndSort.SortAndFilterHeroes(_entities, new BCGFilterAndSort.Config(sortFilterParams));",
               "\tprivate List<HeroData> GetSortedHeroes(BCGHelper.SortFilterParams sortFilterParams)\n\t{\n\t\treturn TftfRosterHelper.SortAndFilterWithUnowned(_entities, sortFilterParams, Tuning.Instance.PushEvolveReadyBotsUp && (_filterOptionsPanel == null || _filterOptionsPanel.isDefaultSortState));\n\t}\n\tprivate List<HeroData> _UnusedGetSortedHeroes(BCGHelper.SortFilterParams sortFilterParams)\n\t{\n\t\tList<HeroData> list = BCGFilterAndSort.SortAndFilterHeroes(_entities, new BCGFilterAndSort.Config(sortFilterParams));",
               "P_UNOWNED_BOTS1b sort owned above unowned silhouettes")
    replace_in(main, "HeroesScreen.cs",
               "\t\t\t\tif (heroPortrait != null && heroPortrait.isRendering && heroPortrait.data != null && heroPortrait.data is HeroData heroData && !HasSeenHero(heroData.blueprintId) && heroData != _featuredHeroStub && heroData != _getMoreHeroesStub && CreateTextAnim(_newHeroTextAnimPrefab, heroPortrait, \"ID_UI_COMMON_NEW\", onComplete))",
               "\t\t\t\tif (heroPortrait != null && heroPortrait.isRendering && heroPortrait.data != null && heroPortrait.data is HeroData heroData && !TftfRosterHelper.IsUnowned(heroData) && !HasSeenHero(heroData.blueprintId) && heroData != _featuredHeroStub && heroData != _getMoreHeroesStub && CreateTextAnim(_newHeroTextAnimPrefab, heroPortrait, \"ID_UI_COMMON_NEW\", onComplete))",
               "P_UNOWNED_BOTS2 skip NEW anim for unowned bots")
    replace_in(main, "HeroesScreen.cs",
               "\t\t\theroPortrait.SetEnabledItems(27);",
               "\t\t\theroPortrait.SetEnabledItems(27);\n\t\t\theroPortrait.SetUnownedGrayscale(TftfRosterHelper.IsUnowned(heroData));",
               "P_UNOWNED_BOTS3 apply grayscale on portrait init")
    replace_in(main, "HeroesScreen.cs",
               "\t\t\theroPortrait.isRendering = false;",
               "\t\t\theroPortrait.isRendering = false;\n\t\t\theroPortrait.SetUnownedGrayscale(false);",
               "P_UNOWNED_BOTS4 clear grayscale on portrait release")
    replace_in(main, "HeroesScreen.cs",
               "\t\t\tList<HeroData> sortedHeroes = GetSortedHeroes(_grid.GetSortFilterParams());\n\t\t\tbool flag = !BCGHelper.GetActiveTeamsForHero(heroData.blueprintId).IsNullOrEmpty();",
               "\t\t\tif (TftfRosterHelper.IsUnowned(heroData)) { CharacterDetailScreen.Show(Id.Null, heroData, null, null, null); return; }\n\t\t\tList<HeroData> sortedHeroes = GetSortedHeroes(_grid.GetSortFilterParams());\n\t\t\tbool flag = !BCGHelper.GetActiveTeamsForHero(heroData.blueprintId).IsNullOrEmpty();",
               "P_UNOWNED_BOTS5 open CharacterDetailScreen on unowned bot click")
    replace_in(main, "HeroPortrait.cs",
               "\tprivate void ToggleBlueprintMode(bool enable)",
               "\tpublic void SetUnownedGrayscale(bool enable)\n\t{\n\t\tif (_portraitTexture != null)\n\t\t{\n\t\t\tif (enable)\n\t\t\t{\n\t\t\t\tMaterial mat = TftfRosterHelper.GetGrayscaleMaterial();\n\t\t\t\tif (mat != null) _portraitTexture.material = mat;\n\t\t\t\t_portraitTexture.color = new Color(0.72f, 0.72f, 0.72f, 1f);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\t_portraitTexture.material = null;\n\t\t\t\t_portraitTexture.color = Color.white;\n\t\t\t}\n\t\t}\n\t\tif (_frame != null)\n\t\t{\n\t\t\tif (enable)\n\t\t\t{\n\t\t\t\t_frame.spriteName = rarityFrameSpritePrefix + \"1\";\n\t\t\t\t_frame.color = new Color(0.55f, 0.55f, 0.55f, 1f);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\tif (_heroData != null && _heroData.blueprint != null) SetRarityFrame(_heroData.blueprint.Rarity);\n\t\t\t\t_frame.color = Color.white;\n\t\t\t}\n\t\t}\n\t\tif (_existingOverlays != null)\n\t\t{\n\t\t\tfor (int i = 0; i < _existingOverlays.Count; i++)\n\t\t\t{\n\t\t\t\tHeroPortraitOverlay ov = _existingOverlays[i];\n\t\t\t\tif (ov != null && !ov.name.StartsWith(\"BotName\", StringComparison.OrdinalIgnoreCase)) ov.gameObject.SetActive(!enable);\n\t\t\t}\n\t\t}\n\t}\n\n\tprivate void ToggleBlueprintMode(bool enable)",
               "P_UNOWNED_BOTS6 HeroPortrait SetUnownedGrayscale")
    replace_in(main, "CustomRedeemerMappings/ResourceRedeemerMapping.cs",
               'private static HashSet<string> _resourceDisplayWhitelist = new HashSet<string> { "xp", "sc", "hc", "pve-energy", "pvp-cur", "ap", "rt", "mdl", "rc", "sp" };',
               'private static HashSet<string> _resourceDisplayWhitelist = new HashSet<string> { "xp", "sc", "hc", "pve-energy", "pvp-cur", "ap", "rt", "mdl", "rc", "sp", "generic_bot_chip" };',
               "P_BOT_CHIP1 whitelist generic_bot_chip resource display")
    replace_in(main, "GameResourceUtils.cs",
               '\t\tcase "sp":\n\t\t\treturn "\\ue982";\n\t\tdefault:',
               '\t\tcase "sp":\n\t\t\treturn "\\ue982";\n\t\tcase "generic_bot_chip":\n\t\t\treturn "redeemers/generic_bot_chip";\n\t\tdefault:',
               "P_BOT_CHIP2 map generic_bot_chip sprite path")
    replace_in(main, "GameResourceUtils.cs",
               '\t\tcase "sp":\n\t\t\treturn "ID_UI_MASTERIES_PT";\n\t\tdefault:',
               '\t\tcase "sp":\n\t\t\treturn "ID_UI_MASTERIES_PT";\n\t\tcase "generic_bot_chip":\n\t\t\treturn "机器人货币";\n\t\tdefault:',
               "P_BOT_CHIP3 generic_bot_chip localized name")
    replace_in(main, "GameResourceUtils.cs",
               '\t\tcase "sp":\n\t\t\treturn "ID_UI_INFOTIP_MASTERIES";\n\t\tdefault:',
               '\t\tcase "sp":\n\t\t\treturn "ID_UI_INFOTIP_MASTERIES";\n\t\tcase "generic_bot_chip":\n\t\t\treturn "开启重复机器人水晶获得，可用于兑换精选机器人。";\n\t\tdefault:',
               "P_BOT_CHIP4 generic_bot_chip localized description")
    replace_in(fp, "TexturePoolManager.cs",
               "\tprivate IEnumerator ProcessNextTexture(TextureInfo info)\n\t{\n\t\tstring url = GetUrl(info.textureName);",
               "\tprivate IEnumerator ProcessNextTexture(TextureInfo info)\n\t{\n\t\tif (!string.IsNullOrEmpty(info.textureName))\n\t\t{\n\t\t\tstring resPath = info.textureName.Replace(\"redeemers/redeemers/\", \"redeemers/\");\n\t\t\tif (resPath.EndsWith(\".png\", StringComparison.OrdinalIgnoreCase) || resPath.EndsWith(\".jpg\", StringComparison.OrdinalIgnoreCase)) resPath = resPath.Substring(0, resPath.Length - 4);\n\t\t\tif (resPath.EndsWith(\"_HD\", StringComparison.OrdinalIgnoreCase) || resPath.EndsWith(\"_SD\", StringComparison.OrdinalIgnoreCase)) resPath = resPath.Substring(0, resPath.Length - 3);\n\t\t\tTexture2D bundledTex = Resources.Load<Texture2D>(resPath);\n\t\t\tif (bundledTex == null && (resPath.EndsWith(\"_LRG\", StringComparison.OrdinalIgnoreCase) || resPath.EndsWith(\"_SML\", StringComparison.OrdinalIgnoreCase))) bundledTex = Resources.Load<Texture2D>(resPath.Substring(0, resPath.Length - 4));\n\t\t\tif (bundledTex != null) { info.SetTexture(bundledTex, bundledTex.width * bundledTex.height * 4); info.DoCallbacks(); _concurrentRequests--; yield break; }\n\t\t}\n\t\tstring url = GetUrl(info.textureName);",
               "P_BOT_CHIP5 TexturePoolManager load bundled Resources textures")
    replace_in(fp, "EB/Version.cs",
               "\t\t\t\ttext = Dot.String(server, _apiEndPoints, string.Empty);",
               "\t\t\t\ttext = Dot.String(server, _apiEndPoints, string.Empty);\n\t\t\t\tif (!string.IsNullOrEmpty(text)) text = text.Replace(\":8080\", \":\" + TftfServer.Port);",
               "P_PORT_ISO rewrite baked :8080 endpoint to TftfServer.Port")
    replace_in(main, "HeroPortrait.cs",
               "\t\t\t_infoButtonContainer.SafeSetActive(_sizingConfig != null && _sizingConfig.showInfoButton && (onClickCallback != null || onInfoButtonClickCallback != null));",
               "\t\t\t_infoButtonContainer.SafeSetActive(false);",
               "P_HERO_NO_INFO1 hide info icon on hero portrait card")
    replace_in(main, "HeroPortrait.cs",
               "\t\t\t_infoButtonContainer.SafeSetActive(_sizingConfig != null && _sizingConfig.showInfoButton && (onClickCallback != null || onInfoButtonClickCallback != null) && !flag2);",
               "\t\t\t_infoButtonContainer.SafeSetActive(false);",
               "P_HERO_NO_INFO2 hide info icon on hero portrait card refresh")
    replace_in(main, "SelectQuestTile.cs",
               "\tprivate void LoadTexture(string texturePath, bool addSuffix)\n\t{\n\t\tReleaseTexture();",
               "\tprivate void LoadTexture(string texturePath, bool addSuffix)\n\t{\n\t\tif (TftfMuseumOverlay.IsActive && _questSummary != null)\n\t\t{\n\t\t\tstring mIcon = TftfMuseumOverlay.TryGetQuestTileIcon(_questSummary.sid);\n\t\t\tif (!string.IsNullOrEmpty(mIcon)) { texturePath = mIcon; addSuffix = false; }\n\t\t}\n\t\tReleaseTexture();",
               "P_MUSEUM_QUEST_ICON map Museum quest tile portraits by quest id")
    replace_in(main, "SelectQuestTile.cs",
               "\t\t\t_title.text = Localizer.Format(\"ID_UI_ACTS_QUEST_FORMAT\", _questIndex, _questSummary.friendlyName);",
               "\t\t\t_title.text = Localizer.Format(\"ID_UI_ACTS_QUEST_FORMAT\", _questIndex, TftfMuseumOverlay.LocalizeStoryTitle(_questSummary.friendlyName));",
               "P_STORY_TITLE_ZH1 localize built-in story quest titles in Chinese")
    replace_in(main, "ChapterPanel.cs",
               "\t\t\t\t_name.text = _chapterData.friendlyName;",
               "\t\t\t\t_name.text = TftfMuseumOverlay.LocalizeStoryTitle(_chapterData.friendlyName);",
               "P_STORY_TITLE_ZH2 localize built-in chapter titles in Chinese")
    replace_in(main, "QuestResultsScreenPresentation.cs",
               "\t\t\t_questNameLabel.text = _config.currentQuest.friendlyName.ToUpper();",
               "\t\t\t_questNameLabel.text = TftfMuseumOverlay.LocalizeStoryTitle(_config.currentQuest.friendlyName).ToUpper();",
               "P_STORY_TITLE_ZH3 localize built-in quest results title in Chinese")
    replace_in(main, "QuestSelectPanelBase.cs",
               "\tprotected virtual void OnMainTextureLoadComplete()\n\t{\n\t\t_loadingSpinner.SafeSetActive(enabled: false);\n\t\t_texture.FadeIn(_textureFadeDuration);\n\t}",
               "\tprotected virtual void OnMainTextureLoadComplete()\n\t{\n\t\t_loadingSpinner.SafeSetActive(enabled: false);\n\t\tTftfMuseumOverlay.FitPosterAspect(_texture);\n\t\t_texture.FadeIn(_textureFadeDuration);\n\t}",
               "P_QUEST_POSTER_FIT center-crop landscape posters in vertical Act cards")
    replace_in(main, "CharacterDetailScreen.cs",
               "\t\t\t\tresult = _normalHeightCameraPosition;\n\t\t\t\tresult.z = _normalHeightCameraPosition.z * actorSize.y / _characterHeightAverage;\n\t\t\t\tresult.y = baseBounds.center.y + actorSize.y / 2f * _characterHeightOffset;",
               "\t\t\t\tresult = _normalHeightCameraPosition;\n\t\t\t\tfloat realH = Mathf.Max(actorSize.y, baseBounds.size.y * 0.82f);\n\t\t\t\tresult.z = _normalHeightCameraPosition.z * (realH / _characterHeightAverage);\n\t\t\t\tresult.y = baseBounds.center.y + realH / 2f * _characterHeightOffset;",
               "P_DETAIL_CAM CharacterDetailScreen real bounds camera framing")
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               "\t\t\t\t\t\tassetBundle = AssetBundle.LoadFromFile(wadFilePath, 0u, zipEntry.Offset);",
               "\t\t\t\t\t\tassetBundle = TftfMuseumOverlay.TryLoadExistingEntry(entryFileName) ?? AssetBundle.LoadFromFile(wadFilePath, 0u, zipEntry.Offset);",
               "P_MUSEUM_ODR1 ODRManager overlay inline AssetBundleData")
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               "\t\t\t\t\tassetBundle2 = AssetBundle.LoadFromFile(wadFilePath, 0u, zipEntryOffset);",
               "\t\t\t\t\tassetBundle2 = TftfMuseumOverlay.TryLoadExistingEntry(entryFileName) ?? AssetBundle.LoadFromFile(wadFilePath, 0u, zipEntryOffset);",
               "P_MUSEUM_ODR2 ODRManager overlay manifest AssetBundle")
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               "\t\t\tstring httpPathForMountedRawFile = GetHttpPathForMountedRawFile(relativeFilePath);",
               "\t\t\tstring museumRaw = TftfMuseumOverlay.TryResolveRawFile(relativeFilePath);\n\t\t\tif (!string.IsNullOrEmpty(museumRaw)) { alreadyCached = true; return museumRaw; }\n\t\t\tstring httpPathForMountedRawFile = GetHttpPathForMountedRawFile(relativeFilePath);",
               "P_MUSEUM_ODR_RAW ODRManager overlay raw portraits")
    replace_in(fp, "EB/AssetBundleManager.cs",
               "\t\tprivate AssetBundleInfo FindBundleInfo(string path)\n\t\t{\n\t\t\tpath = PathName(path);\n\t\t\tAssetBundleInfo value = null;\n\t\t\t_pathToAssetBundleInfo.TryGetValue(path, out value);\n\t\t\treturn value;\n\t\t}",
               "\t\tprivate AssetBundleInfo TryLoadMuseumOverlayInfo(string path)\n\t\t{\n\t\t\tstring bid;\n\t\t\tAssetBundle ab = TftfMuseumOverlay.TryLoadByAssetPath(path, out bid);\n\t\t\tif (ab == null || string.IsNullOrEmpty(bid)) return null;\n\t\t\tAssetBundleInfo info;\n\t\t\tif (!_bundles.TryGetValue(bid, out info))\n\t\t\t{\n\t\t\t\tinfo = new AssetBundleInfo { id = bid, bundle = ab };\n\t\t\t\tforeach (string an in ab.GetAllAssetNames())\n\t\t\t\t{\n\t\t\t\t\tstring norm = PathName(an);\n\t\t\t\t\tinfo.paths[norm] = an;\n\t\t\t\t\t_pathToAssetBundleInfo[norm] = info;\n\t\t\t\t\tstring stripped = an.StartsWith(\"assets/\", StringComparison.OrdinalIgnoreCase) ? an.Substring(7) : an;\n\t\t\t\t\tint dot = stripped.LastIndexOf('.');\n\t\t\t\t\tstring noExt = dot > 0 ? stripped.Substring(0, dot) : stripped;\n\t\t\t\t\tstring norm2 = PathName(noExt);\n\t\t\t\t\tinfo.paths[norm2] = an;\n\t\t\t\t\t_pathToAssetBundleInfo[norm2] = info;\n\t\t\t\t\tstring fstem = Path.GetFileNameWithoutExtension(an);\n\t\t\t\t\tif (!string.IsNullOrEmpty(fstem))\n\t\t\t\t\t{\n\t\t\t\t\t\tstring flat = PathName(\"bundles/characters/merged/\" + fstem);\n\t\t\t\t\t\tinfo.paths[flat] = an;\n\t\t\t\t\t\t_pathToAssetBundleInfo[flat] = info;\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t\t_bundles[bid] = info;\n\t\t\t}\n\t\t\tif (!info.paths.Contains(path))\n\t\t\t{\n\t\t\t\tstring reqStem = Path.GetFileNameWithoutExtension(path);\n\t\t\t\tstring fallback = null;\n\t\t\t\tforeach (string an in ab.GetAllAssetNames())\n\t\t\t\t{\n\t\t\t\t\tif (fallback == null && an.EndsWith(\".prefab\", StringComparison.OrdinalIgnoreCase)) fallback = an;\n\t\t\t\t\tif (string.Equals(Path.GetFileNameWithoutExtension(an), reqStem, StringComparison.OrdinalIgnoreCase)) { fallback = an; break; }\n\t\t\t\t}\n\t\t\t\tif (fallback != null) info.paths[path] = fallback;\n\t\t\t}\n\t\t\tif (!_pathToAssetBundleInfo.ContainsKey(path)) _pathToAssetBundleInfo[path] = info;\n\t\t\treturn info;\n\t\t}\n\n\t\tprivate AssetBundleInfo FindBundleInfo(string path)\n\t\t{\n\t\t\tpath = PathName(path);\n\t\t\tAssetBundleInfo value = null;\n\t\t\t_pathToAssetBundleInfo.TryGetValue(path, out value);\n\t\t\tif (value == null && TftfMuseumOverlay.HasBundles) value = TryLoadMuseumOverlayInfo(path);\n\t\t\treturn value;\n\t\t}",
               "P_MUSEUM_ABM AssetBundleManager overlay exclusive bots")
    # P_CUSTOM_ARENA: Museum Edition Custom Arena ("custom_arena") two-step team picker & local AI mode
    replace_in(main, "PVPFlow.cs",
               "\tpublic override IEnumerator Exit(bool exitAll = false)\n\t{\n\t\tPrintLog(\"PVPFlow.Exit\");\n\t\tWindowManager.Instance.WindowCloseNotification -= WindowClosed;",
               "\tpublic override IEnumerator Exit(bool exitAll = false)\n\t{\n\t\tPrintLog(\"PVPFlow.Exit\");\n\t\tTftfCustomArena.Reset();\n\t\tWindowManager.Instance.WindowCloseNotification -= WindowClosed;",
               "P_CUSTOM_ARENA_1 reset custom arena state on PVPFlow.Exit")
    replace_in(main, "PVPFlow.cs",
               "\t\t\tCurrentArenaID = arena.Id;\n\t\t\tCurrentArenaReqTeamSize = arena.TeamSize;\n\t\t\tAdvanceFlowState();",
               "\t\t\tCurrentArenaID = arena.Id;\n\t\t\tCurrentArenaReqTeamSize = arena.TeamSize;\n\t\t\tTftfArenaOnline.IsCustomArenaMode = TftfCustomArena.IsCustomArena(arena.Id);\n\t\t\tTftfCustomArena.IsPickingOpponents = false;\n\t\t\tTftfCustomArena.PendingPlayerTeam = null;\n\t\t\tAdvanceFlowState();",
               "P_CUSTOM_ARENA_2 set IsCustomArenaMode on SelectArena")
    replace_in(main, "PVPFlow.cs",
               "\tpublic void ReEnterFromUI()\n\t{\n\t\tCurrentArenaID = string.Empty;",
               "\tpublic void ReEnterFromUI()\n\t{\n\t\tTftfCustomArena.Reset();\n\t\tCurrentArenaID = string.Empty;",
               "P_CUSTOM_ARENA_3 reset custom arena state on ReEnterFromUI")
    replace_in(main, "PVPFlow.cs",
               "\t\tif (eventById != null)\n\t\t{\n\t\t\tTeamData activeTeam = BCGHelper.GetActiveTeam(CurrentArenaID);\n\t\t\tresult = ((activeTeam == null) ? PVPFlowState.TeamSelect : PVPFlowState.Match);\n\t\t}",
               "\t\tif (eventById != null)\n\t\t{\n\t\t\tif (TftfCustomArena.IsCustomArena(CurrentArenaID))\n\t\t\t{\n\t\t\t\tPVPMatchData cur = PVPManager.Instance.CurrentMatchData;\n\t\t\t\tbool hasActiveCustom = cur != null && cur.PVPID == CurrentArenaID && (cur.State & ePVPState.ACTIVE_STATES) == cur.State;\n\t\t\t\treturn hasActiveCustom ? PVPFlowState.Match : PVPFlowState.TeamSelect;\n\t\t\t}\n\t\t\tTeamData activeTeam = BCGHelper.GetActiveTeam(CurrentArenaID);\n\t\t\tresult = ((activeTeam == null) ? PVPFlowState.TeamSelect : PVPFlowState.Match);\n\t\t}",
               "P_CUSTOM_ARENA_4 enter TeamSelect when custom_arena has no active match")
    replace_in(main, "PVPFlow.cs",
               "\t\t\t\t\tPrintLog(\"CurrentArenaID({0}).\", CurrentArenaID);\n\t\t\t\t\tonTeamSelected.SafeInvoke(closingData.Team);\n\t\t\t\t}\n\t\t\t}\n\t\t});\n\t}\n\n\tprivate void TeamSelected(TeamData team)\n\t{\n\t\tPrintLog(\"TeamSelected\");\n\t\tFindMatch(team, FoundMatch);\n\t}",
               "\t\t\t\t\tPrintLog(\"CurrentArenaID({0}).\", CurrentArenaID);\n\t\t\t\t\tonTeamSelected.SafeInvoke(closingData.Team);\n\t\t\t\t}\n\t\t\t}\n\t\t\telse if (TftfCustomArena.IsCustomArena(CurrentArenaID))\n\t\t\t{\n\t\t\t\tTftfCustomArena.IsPickingOpponents = false;\n\t\t\t\tTftfCustomArena.PendingPlayerTeam = null;\n\t\t\t}\n\t\t});\n\t}\n\n\tprivate void TeamSelected(TeamData team)\n\t{\n\t\tPrintLog(\"TeamSelected\");\n\t\tif (TftfCustomArena.IsCustomArena(CurrentArenaID))\n\t\t{\n\t\t\tif (!TftfCustomArena.IsPickingOpponents)\n\t\t\t{\n\t\t\t\tTftfCustomArena.PendingPlayerTeam = team;\n\t\t\t\tTftfCustomArena.IsPickingOpponents = true;\n\t\t\t\tOpenTeamSelectScreen(TeamSelected);\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tTftfCustomArena.IsPickingOpponents = false;\n\t\t\tif (team != null)\n\t\t\t{\n\t\t\t\tTftfCustomArena.PostCustomOpponents(team.GetHeroIDs());\n\t\t\t}\n\t\t\tTeamData playerTeam = TftfCustomArena.PendingPlayerTeam ?? team;\n\t\t\tTftfCustomArena.PendingPlayerTeam = null;\n\t\t\tFindMatch(playerTeam, FoundMatch);\n\t\t\treturn;\n\t\t}\n\t\tFindMatch(team, FoundMatch);\n\t}",
               "P_CUSTOM_ARENA_5 two-step player + opponent team picker")
    replace_in(main, "PVPFlow.cs",
               "\t\tif (BCGHelper.GetActiveTeam(CurrentArenaID) != null)\n\t\t{\n\t\t\tteamData = null;\n\t\t}",
               "\t\tif (BCGHelper.GetActiveTeam(CurrentArenaID) != null && !TftfCustomArena.IsCustomArena(CurrentArenaID))\n\t\t{\n\t\t\tteamData = null;\n\t\t}",
               "P_CUSTOM_ARENA_6 preserve newly picked player team on custom_arena FindArenaOpponent")
    replace_in(main, "EditTeamCallbacks.cs",
               "\tpublic void OnDone(EB.Action onCancel)\n\t{\n\t\tSystem.Action<EB.Action> done = OnDone;",
               "\tpublic void OnDone(EB.Action onCancel)\n\t{\n\t\tif (TftfCustomArena.IsPickingOpponents)\n\t\t{\n\t\t\tOnTeamSaveComplete();\n\t\t\treturn;\n\t\t}\n\t\tSystem.Action<EB.Action> done = OnDone;",
               "P_CUSTOM_ARENA_7 skip SetSavedTeam when picking custom arena opponents")
    replace_in(main, "EditTeamModel.cs",
               "\tpublic bool CheckForExclusivity(HeroData data)\n\t{\n\t\treturn QuestUtils.CheckForQuestCategoryExclusivity(QuestSummary, data);\n\t}\n\n\tpublic bool CheckForExclusivity(HeroData data, out string blockedByReason)\n\t{\n\t\tblockedByReason = string.Empty;\n\t\tif (QuestSummary != null)\n\t\t{\n\t\t\tList<string> blockedBy;\n\t\t\tbool flag = QuestUtils.CheckForQuestCategoryExclusivity(QuestSummary.category, data, out blockedBy);\n\t\t\tif (flag && !blockedBy.IsNullOrEmpty())\n\t\t\t{\n\t\t\t\tblockedByReason = blockedBy[0];\n\t\t\t}\n\t\t\treturn flag;\n\t\t}\n\t\treturn false;\n\t}\n\n\tpublic bool CheckForPVPStamina(HeroData data)\n\t{\n\t\treturn IsPVP() && data.userHero.Stamina < 1;\n\t}",
               "\tpublic bool CheckForExclusivity(HeroData data)\n\t{\n\t\tif (TftfCustomArena.IsPickingOpponents)\n\t\t{\n\t\t\treturn false;\n\t\t}\n\t\treturn QuestUtils.CheckForQuestCategoryExclusivity(QuestSummary, data);\n\t}\n\n\tpublic bool CheckForExclusivity(HeroData data, out string blockedByReason)\n\t{\n\t\tblockedByReason = string.Empty;\n\t\tif (TftfCustomArena.IsPickingOpponents)\n\t\t{\n\t\t\treturn false;\n\t\t}\n\t\tif (QuestSummary != null)\n\t\t{\n\t\t\tList<string> blockedBy;\n\t\t\tbool flag = QuestUtils.CheckForQuestCategoryExclusivity(QuestSummary.category, data, out blockedBy);\n\t\t\tif (flag && !blockedBy.IsNullOrEmpty())\n\t\t\t{\n\t\t\t\tblockedByReason = blockedBy[0];\n\t\t\t}\n\t\t\treturn flag;\n\t\t}\n\t\treturn false;\n\t}\n\n\tpublic bool CheckForPVPStamina(HeroData data)\n\t{\n\t\tif (TftfCustomArena.IsPickingOpponents || TftfArenaOnline.IsCustomArenaMode)\n\t\t{\n\t\t\treturn false;\n\t\t}\n\t\treturn IsPVP() && data.userHero.Stamina < 1;\n\t}",
               "P_CUSTOM_ARENA_8 allow mirrors and disable stamina lockout in custom arena")
    replace_in(main, "EditTeamScreenPresentation.cs",
               "\t\tif (_titleLabel != null)\n\t\t{\n\t\t\t_titleLabel.text = ((_config.ActiveSlots <= 1) ? \"ID_UI_TEAM_SELECT_SELECT_HERO\" : \"ID_UI_TEAM_SELECT_EDIT_TEAM\");\n\t\t}",
               "\t\tif (_titleLabel != null)\n\t\t{\n\t\t\t_titleLabel.text = (TftfCustomArena.IsPickingOpponents ? (TftfMuseumOverlay.IsChinese() ? \"选择敌方阵容 (3人)\" : \"SELECT OPPONENT SQUAD (3 BOTS)\") : ((_config.ActiveSlots <= 1) ? \"ID_UI_TEAM_SELECT_SELECT_HERO\" : \"ID_UI_TEAM_SELECT_EDIT_TEAM\"));\n\t\t}",
               "P_CUSTOM_ARENA_9 show localized opponent picker title in Step 2")
    replace_in(main, "EditTeamModel.cs",
               "\t\t_team = new TeamData(parameters.team);",
               "\t\t_team = (TftfCustomArena.IsPickingOpponents ? new TeamData(string.Empty) : new TeamData(parameters.team));",
               "P_CUSTOM_ARENA_10 force empty team slots in Step 2 opponent picker")
    replace_in(main, "PVPFlow.cs",
               "\t\tparameters.TeamID = $\"PVP{maxTeamSize.ToString()}\";",
               "\t\tparameters.TeamID = (TftfCustomArena.IsPickingOpponents ? \"PVP_CUSTOM_OPP\" : $\"PVP{maxTeamSize.ToString()}\");",
               "P_CUSTOM_ARENA_11 use isolated TeamID for Step 2 opponent picker")
    replace_in(main, "PVPMatchupPointsItem.cs",
               "\t\tif (hero != null && hero.PVPPointsBoosts != null)\n\t\t{\n\t\t\t_multiplier = hero.PVPPointsBoosts.Modifier;\n\t\t}",
               "\t\tif (hero != null && hero.PVPPointsBoosts != null)\n\t\t{\n\t\t\t_multiplier = hero.PVPPointsBoosts.Modifier;\n\t\t}\n\t\tif (_multiplier <= 0f)\n\t\t{\n\t\t\t_multiplier = 1f;\n\t\t}",
               "P_PVP_POINTS_DIV0 guard zero PVPPointsBoosts multiplier against int.MinValue overflow")
    replace_in(main, "CharacterDetailScreen.cs",
               "\t\t\t\t\tif (!heroes.IsNullOrEmpty() && heroes.Count >= 15)",
               "\t\t\t\t\tif (!heroes.IsNullOrEmpty() && heroes.Count >= 10)",
               "P_FORGE_UNLOCK_10a lower hero forge unlock threshold to 10 bots in CharacterDetailScreen")
    replace_in(main, "HeroActionPopup.cs",
               "\t\t\t\t\tif (!heroes.IsNullOrEmpty() && heroes.Count >= 15)",
               "\t\t\t\t\tif (!heroes.IsNullOrEmpty() && heroes.Count >= 10)",
               "P_FORGE_UNLOCK_10b lower hero forge unlock threshold to 10 bots in HeroActionPopup")
    replace_in(main, "UpgradeScreenData.cs",
               "\t\t\t\t\tif (!heroes.IsNullOrEmpty() && heroes.Count >= 15)",
               "\t\t\t\t\tif (!heroes.IsNullOrEmpty() && heroes.Count >= 10)",
               "P_FORGE_UNLOCK_10c lower hero forge unlock threshold to 10 bots in UpgradeScreenData")
    replace_in(main, "HeroData.cs",
               "\t\t\t\tint num2 = (int)((float)mBlueprint.MaxForgeLevel + num);\n\t\t\t\tresult = mUserHero.ForgedLevel == num2;",
               "\t\t\t\tint baseMax = ((mUserHero.MaxForgeLevel > 0) ? mUserHero.MaxForgeLevel : mBlueprint.MaxForgeLevel);\n\t\t\t\tint hardMax = (mBlueprint.Rarity >= 3) ? UnityEngine.Mathf.Max(100, (int)((float)baseMax + num)) : UnityEngine.Mathf.Max(49, (int)((float)baseMax + num));\n\t\t\t\tresult = hardMax > 0 && mUserHero.ForgedLevel >= hardMax;",
               "P_FORGE_MAX_FIX use 100/49 hard forge cap so 75/75 stays open for same-bot breakthrough")
    replace_in(main, "UpgradeScreenData.cs",
               "\t\t\tresult = d.userHero.MaxForgeLevel >= 0;",
               "\t\t\tresult = d.userHero.MaxForgeLevel >= 100;",
               "P_FORGE_SOFT_CAP_FIX treat mfl=75 as soft cap and mfl>=100 as unlocked")
    replace_in(main, "UpgradeScreenData.cs",
               "\t\treturn (int)((float)blueprint.NextForgeRank * Mathf.Pow((float)level / (float)(blueprint.MaxForgeLevel - 1), blueprint.ForgeGrowthRate));",
               "\t\tif (blueprint == null || blueprint.MaxForgeLevel <= 1 || blueprint.NextForgeRank <= 0) return (_heroData != null && _heroData.userHero != null && _heroData.userHero.MaxForgeXP > 0) ? _heroData.userHero.MaxForgeXP : 100;\n\t\tint req = (int)((float)blueprint.NextForgeRank * Mathf.Pow((float)level / (float)(blueprint.MaxForgeLevel - 1), blueprint.ForgeGrowthRate));\n\t\treturn (req > 0) ? req : 100;",
               "P_FORGE_XP_GUARD prevent zero/NaN forge XP infinite loop")
    replace_in(main, "UpgradeScreenData.cs",
               "\t\t\t\t\tint num4 = heroBase.CalculateForgeXPValue(value.Level, value.SigLvl, sameClassBonus, sameCharacterBonus);\n\t\t\t\t\tnum2 = num4 + num3;",
               "\t\t\t\t\tint num4 = heroBase.CalculateForgeXPValue(value.Level, value.SigLvl, sameClassBonus, sameCharacterBonus);\n\t\t\t\t\tif (num4 <= 0 && tFBCGBlueprintBase != null)\n\t\t\t\t\t{\n\t\t\t\t\t\tbool isShark = enumerator.Current.StartsWith(\"sharkticon_\", StringComparison.OrdinalIgnoreCase);\n\t\t\t\t\t\tint star = tFBCGBlueprintBase.Rarity;\n\t\t\t\t\t\tint rk = Mathf.Max(1, value.Rank);\n\t\t\t\t\t\tfloat lv = Mathf.Max(0, value.Level - 1);\n\t\t\t\t\t\tfloat[] bTbl; float[] sTbl;\n\t\t\t\t\t\tif (isShark) { if (star == 2) { bTbl = new float[] { 168f, 283f, 739f }; sTbl = new float[] { 18f, 42f, 76f }; } else if (star == 3) { bTbl = new float[] { 1144f, 1350f, 2415f, 4683f }; sTbl = new float[] { 24f, 100f, 140f, 240f }; } else { bTbl = new float[] { 6880f, 7834f, 10144f, 15884f, 29768f }; sTbl = new float[] { 160f, 200f, 340f, 580f, 1504f }; } }\n\t\t\t\t\t\telse { if (star <= 1) { bTbl = new float[] { 15f, 67f }; sTbl = new float[] { 5f, 7.5f }; } else if (star == 2) { bTbl = new float[] { 159f, 262f, 699f }; sTbl = new float[] { 9f, 21f, 38f }; } else if (star == 3) { bTbl = new float[] { 1132f, 1300f, 2343f, 4563f }; sTbl = new float[] { 12f, 50f, 70f, 120f }; } else { bTbl = new float[] { 6800f, 7734f, 9974f, 15594f, 29016f }; sTbl = new float[] { 80f, 100f, 170f, 290f, 752f }; } }\n\t\t\t\t\t\tint idx = Mathf.Clamp(rk - 1, 0, bTbl.Length - 1);\n\t\t\t\t\t\tfloat fBonus = flag2 ? 1.2f : (flag ? 1.1f : 1.0f);\n\t\t\t\t\t\tint sigPer = (star == 2) ? 31 : ((star == 3) ? 220 : ((star >= 4) ? 1100 : 0));\n\t\t\t\t\t\tif (isShark) sigPer *= 2;\n\t\t\t\t\t\tnum4 = Mathf.Max(1, Mathf.CeilToInt(sigPer * Mathf.Max(0, value.SigLvl) + (bTbl[idx] + sTbl[idx] * lv) * fBonus));\n\t\t\t\t\t}\n\t\t\t\t\tnum2 = num4 + num3;",
               "P_FORGE_XP_PREVIEW match server forgeLevelExp formula when blueprint returns 0")
    replace_in(main, "BCGManagerBase.cs",
               "\t\t\telse\n\t\t\t{\n\t\t\t\tList<RedeemerItem> obj = Dot.List(\"redeemers\", result, new List<RedeemerItem>());\n\t\t\t\tcallback(err, obj);\n\t\t\t}",
               "\t\t\telse\n\t\t\t{\n\t\t\t\tif (result != null && (result.ContainsKey(\"updates\") || result.ContainsKey(\"deletes\"))) UpdateUserData(result);\n\t\t\t\tList<RedeemerItem> obj = Dot.List(\"redeemers\", result, new List<RedeemerItem>());\n\t\t\t\tcallback(err, obj);\n\t\t\t}",
               "P_FORGE_SYNC_UPDATE apply updates/deletes immediately before SellHero callback so celebration animation plays")
    replace_in(main, "UpgradeScreenPresentation.cs",
               "\t\t\tif (oldActor.userHero.ForgedLevel != actor.userHero.ForgedLevel)",
               "\t\t\tif (oldActor.userHero.ForgedLevel != actor.userHero.ForgedLevel || oldActor.userHero.MaxForgeLevel != actor.userHero.MaxForgeLevel)",
               "P_FORGE_UNLOCK100_ANIM play PlayerForge celebration animation on MaxForgeLevel 75->100 unlock")
    replace_in(main, "PlayerNewHeavyAttackState.cs",
               "\tpublic override void OnExit()\n\t{\n\t\tbase.OnExit();",
               "\tpublic override void OnExit()\n\t{\n\t\tUnitySkillBridge.OnAttackEnded(base.StateMachine, 4);\n\t\tbase.OnExit();",
               "P_HEAVY_END_HOOK notify UnitySkillBridge.OnAttackEnded(4) on heavy attack exit")
    replace_in(main, "PlayerDashState.cs",
               "\t\tUnitySkillBridge.OnAttackStart(base.StateMachine, 2);",
               "\t\tUnitySkillBridge.OnAttackStart(base.StateMachine, 2, true);",
               "P_DASH_START_FLAG pass explicit isDash=true from PlayerDashState.OnEnter")
    replace_in(main, "SimpleScreen.cs",
               "\t\tfloat num = 1f;\n\t\tif (_primaryImageTexture != null)\n\t\t{\n\t\t\tnum = (float)(Screen.width * _primaryImageTexture.height) / (float)(Screen.height * _primaryImageTexture.width);\n\t\t\t_primaryImageTexture.width = (int)((float)_primaryImageTexture.width * num);\n\t\t\t_primaryImageTexture.height = (int)((float)_primaryImageTexture.height * num);\n\t\t}",
               "\t\tif (_primaryImageTexture != null)\n\t\t{\n\t\t\tTransform parent = _primaryImageTexture.transform.parent;\n\t\t\tif (parent != null && parent.Find(\"WidescreenBlackBacking\") == null)\n\t\t\t{\n\t\t\t\tGameObject bgGo = new GameObject(\"WidescreenBlackBacking\");\n\t\t\t\tbgGo.layer = _primaryImageTexture.gameObject.layer;\n\t\t\t\tbgGo.transform.SetParent(parent, worldPositionStays: false);\n\t\t\t\tbgGo.transform.localPosition = Vector3.zero;\n\t\t\t\tbgGo.transform.localScale = Vector3.one;\n\t\t\t\tUITexture bgTex = bgGo.AddComponent<UITexture>();\n\t\t\t\tTexture2D blackTex = Resources.Load<Texture2D>(\"loading/black_backing\");\n\t\t\t\tif (blackTex == null) { blackTex = new Texture2D(1, 1, TextureFormat.RGBA32, false); blackTex.SetPixel(0, 0, Color.black); blackTex.Apply(); }\n\t\t\t\tShader uiSh = Shader.Find(\"EBG/UI/BlendColored\");\n\t\t\t\tif (uiSh != null) bgTex.shader = uiSh;\n\t\t\t\tbgTex.mainTexture = blackTex;\n\t\t\t\tbgTex.color = Color.white;\n\t\t\t\tbgTex.keepAspectRatio = UIWidget.AspectRatioSource.Free;\n\t\t\t\tbgTex.depth = _primaryImageTexture.depth - 1;\n\t\t\t\tbgTex.width = 8192;\n\t\t\t\tbgTex.height = 4096;\n\t\t\t}\n\t\t\tUIRoot root = NGUITools.FindInParents<UIRoot>(_primaryImageTexture.gameObject);\n\t\t\tint uiH = (root != null && root.activeHeight > 0) ? root.activeHeight : 720;\n\t\t\tfloat scrAspect = (Screen.height > 0) ? ((float)Screen.width / (float)Screen.height) : (16f / 9f);\n\t\t\tconst float targetAspect = 16f / 9f;\n\t\t\t_primaryImageTexture.keepAspectRatio = UIWidget.AspectRatioSource.Free;\n\t\t\tif (scrAspect >= targetAspect)\n\t\t\t{\n\t\t\t\t_primaryImageTexture.height = uiH;\n\t\t\t\t_primaryImageTexture.width = Mathf.RoundToInt((float)uiH * targetAspect);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\tint uiW = Mathf.RoundToInt((float)uiH * scrAspect);\n\t\t\t\t_primaryImageTexture.width = uiW;\n\t\t\t\t_primaryImageTexture.height = Mathf.RoundToInt((float)uiW / targetAspect);\n\t\t\t}\n\t\t}",
               "P_WIDESCREEN_TITLE_BG restore 16:9 aspect for 9.2.0 POT title_background with black widescreen backing")
    replace_in(main, "EB/UI/Loading/LoadingPresentation.cs",
               "\t\t\t_loadingLabel = Util.FindComponentUnder<UILabel>(base.gameObject, \"LoadingLabel\");\n\t\t\tif (_loadingLabel != null && _loadingLabel.gameObject != null)\n\t\t\t{\n\t\t\t\t_loadingLabel.gameObject.SetActive(Localizer.HasString(_loadingLabel.localizationId));\n\t\t\t}\n\t\t}",
               "\t\t\t_loadingLabel = Util.FindComponentUnder<UILabel>(base.gameObject, \"LoadingLabel\");\n\t\t\tif (_loadingLabel != null && _loadingLabel.gameObject != null)\n\t\t\t{\n\t\t\t\t_loadingLabel.gameObject.SetActive(Localizer.HasString(_loadingLabel.localizationId));\n\t\t\t}\n\t\t\tApplyWidescreenLoadingVisuals();\n\t\t}\n\n\t\tprivate void ApplyWidescreenLoadingVisuals()\n\t\t{\n\t\t\tUITexture[] textures = base.gameObject.GetComponentsInChildren<UITexture>(includeInactive: true);\n\t\t\tUITexture bgTex = null;\n\t\t\tint minDepth = 0;\n\t\t\tfor (int i = 0; i < textures.Length; i++)\n\t\t\t{\n\t\t\t\tUITexture t = textures[i];\n\t\t\t\tif (t == null) continue;\n\t\t\t\tif (bgTex == null || t.depth < minDepth)\n\t\t\t\t{\n\t\t\t\t\tminDepth = t.depth;\n\t\t\t\t\tbgTex = t;\n\t\t\t\t}\n\t\t\t}\n\t\t\tTransform host = (bgTex != null && bgTex.transform.parent != null) ? bgTex.transform.parent : base.transform;\n\t\t\tint layer = (bgTex != null) ? bgTex.gameObject.layer : base.gameObject.layer;\n\t\t\tif (host.Find(\"WidescreenBlackBacking\") == null)\n\t\t\t{\n\t\t\t\tGameObject blkGo = new GameObject(\"WidescreenBlackBacking\");\n\t\t\t\tblkGo.layer = layer;\n\t\t\t\tblkGo.transform.SetParent(host, worldPositionStays: false);\n\t\t\t\tblkGo.transform.localPosition = Vector3.zero;\n\t\t\t\tblkGo.transform.localScale = Vector3.one;\n\t\t\t\tUITexture blk = blkGo.AddComponent<UITexture>();\n\t\t\t\tTexture2D blackTex = Resources.Load<Texture2D>(\"loading/black_backing\");\n\t\t\t\tif (blackTex == null) { blackTex = new Texture2D(1, 1, TextureFormat.RGBA32, false); blackTex.SetPixel(0, 0, Color.black); blackTex.Apply(); }\n\t\t\t\tShader uiSh = Shader.Find(\"EBG/UI/BlendColored\");\n\t\t\t\tif (uiSh != null) blk.shader = uiSh;\n\t\t\t\tblk.mainTexture = blackTex;\n\t\t\t\tblk.color = Color.white;\n\t\t\t\tblk.keepAspectRatio = UIWidget.AspectRatioSource.Free;\n\t\t\t\tUIRoot bRoot = NGUITools.FindInParents<UIRoot>(base.gameObject);\n\t\t\t\tint bUiH = (bRoot != null && bRoot.activeHeight > 0) ? bRoot.activeHeight : 1536;\n\t\t\t\tfloat bAspect = (Screen.height > 0) ? ((float)Screen.width / (float)Screen.height) : 2.5f;\n\t\t\t\tblk.depth = minDepth - 2;\n\t\t\t\tblk.width = Mathf.Max(8192, Mathf.CeilToInt((float)bUiH * bAspect * 1.5f));\n\t\t\t\tblk.height = Mathf.Max(4096, Mathf.CeilToInt((float)bUiH * 1.5f));\n\t\t\t}\n\t\t\tTexture2D rosterTex = Resources.Load<Texture2D>(\"loading/bot_roster\");\n\t\t\tif (rosterTex != null && host.Find(\"LoadingBotRoster\") == null)\n\t\t\t{\n\t\t\t\tUIRoot root = NGUITools.FindInParents<UIRoot>(base.gameObject);\n\t\t\t\tint uiH = (root != null && root.activeHeight > 0) ? root.activeHeight : 720;\n\t\t\t\tint size = Mathf.RoundToInt((float)uiH * 0.78f);\n\t\t\t\tGameObject rGo = new GameObject(\"LoadingBotRoster\");\n\t\t\t\trGo.layer = layer;\n\t\t\t\trGo.transform.SetParent(host, worldPositionStays: false);\n\t\t\t\trGo.transform.localPosition = new Vector3(0f, (float)uiH * 0.05f, 0f);\n\t\t\t\trGo.transform.localScale = Vector3.one;\n\t\t\t\tUITexture rTex = rGo.AddComponent<UITexture>();\n\t\t\t\tShader rSh = Shader.Find(\"EBG/UI/BlendColored\");\n\t\t\t\tif (rSh != null) rTex.shader = rSh;\n\t\t\t\trTex.mainTexture = rosterTex;\n\t\t\t\trTex.keepAspectRatio = UIWidget.AspectRatioSource.Free;\n\t\t\t\trTex.depth = minDepth + 1;\n\t\t\t\trTex.width = size;\n\t\t\t\trTex.height = size;\n\t\t\t}\n\t\t}",
               "P_WIDESCREEN_LOADING_ROSTER add full-screen black backing and 9.2.0 hex bot_roster overlay on loading screen")
    replace_in(main, "EB/UI/Loading/FuseLoadingScreen.cs",
               "\t\t\t\tfor (int num = array.Length; i < num; i++)\n\t\t\t\t{\n\t\t\t\t\tarray[i].color = LoadingScreenConfig.BeforePresentationReadyColor;\n\t\t\t\t}\n\t\t\t}\n\t\t}",
               "\t\t\t\tfor (int num = array.Length; i < num; i++)\n\t\t\t\t{\n\t\t\t\t\tarray[i].color = Color.black;\n\t\t\t\t\tarray[i].width = 8192;\n\t\t\t\t\tarray[i].height = 4096;\n\t\t\t\t}\n\t\t\t}\n\t\t}",
               "P_WIDESCREEN_FUSE_LOADING_BACKING expand BeforePresentationReady to full black widescreen")
    replace_in(main, "CharacterFilterSortPanelSplit.cs",
               "\tpublic bool IsTooltipButtonEnabled()\n\t{\n\t\treturn _tooltipButton.SafeIsActive();\n\t}\n\n\tpublic void SetTooltipButtonEnabled(bool enabled)\n\t{\n\t\t_tooltipButton.SafeSetEnabled(enabled);\n\t}",
               "\tpublic bool IsTooltipButtonEnabled()\n\t{\n\t\treturn _tooltipButton != null && _tooltipButton.SafeIsActive();\n\t}\n\n\tpublic void SetTooltipButtonEnabled(bool enabled)\n\t{\n\t\tif (_tooltipButton != null)\n\t\t{\n\t\t\t_tooltipButton.SafeSetEnabled(enabled);\n\t\t}\n\t}",
               "P_FILTER_SORT_BTN_NULL_GUARD guard _tooltipButton enable helpers")
    replace_in(main, "CharacterFilterSortPanelSplit.cs",
               "\tprivate void Show()\n\t{\n\t\tFilterSortToolTip.FilterSortToolTipConfig filterSortToolTipConfig = new FilterSortToolTip.FilterSortToolTipConfig();",
               "\tprivate void Show()\n\t{\n\t\tif (_tooltipButton == null)\n\t\t{\n\t\t\t_tooltipButton = GetComponentInChildren<TFormInputHandler>(includeInactive: true);\n\t\t}\n\t\tif (_tooltipButton == null)\n\t\t{\n\t\t\treturn;\n\t\t}\n\t\tFilterSortToolTip.FilterSortToolTipConfig filterSortToolTipConfig = new FilterSortToolTip.FilterSortToolTipConfig();",
               "P_FILTER_SORT_SHOW_NULL_GUARD guard _tooltipButton in Show")
    replace_in(main, "CharacterFilterSortPanelSplit.cs",
               "\tprivate void InternalConfigure()\n\t{\n\t\tif (_config == null)\n\t\t{\n\t\t\treturn;\n\t\t}\n\t\t_tooltipButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, delegate",
               "\tprivate void InternalConfigure()\n\t{\n\t\tif (_config == null)\n\t\t{\n\t\t\treturn;\n\t\t}\n\t\tif (_tooltipButton == null)\n\t\t{\n\t\t\t_tooltipButton = GetComponentInChildren<TFormInputHandler>(includeInactive: true);\n\t\t}\n\t\tif (_tooltipButton == null)\n\t\t{\n\t\t\tisReady = true;\n\t\t\treturn;\n\t\t}\n\t\t_tooltipButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, delegate",
               "P_FILTER_SORT_INIT_NULL_GUARD guard _tooltipButton in InternalConfigure")
    replace_in(main, "PlayerAttributes.cs",
               "\t\telse if (blocked)\n\t\t{\n\t\t\tdamage *= 1f - BlockProficiency;\n\t\t}",
               "\t\telse if (blocked)\n\t\t{\n\t\t\tfloat effBp = ((BlockProficiency > 0.001f) ? BlockProficiency : 0.5f);\n\t\t\tdamage *= 1f - effBp;\n\t\t}",
               "P_BLOCK_FALLBACK_50 enforce official 50% block reduction when BlockProficiency is unconfigured")
    replace_in(main, "Damage_BuffEffect.cs",
               "\t\tfloat num = BuffUtils.CalculateTickPercentage(buff, tickInterval);\n\t\tfloat damage = Mathf.Abs(buff.Amount * num);",
               "\t\tfloat num = BuffUtils.CalculateTickPercentage(buff, tickInterval);\n\t\tfloat damage = Mathf.Abs(buff.Amount * num);\n\t\tif (buff.ModSource == null && Mathf.Abs(buff.OriginalModifier) > 50f && buff.Applicant != null)\n\t\t{\n\t\t\tPlayerController applicantPlayer = buff.Applicant.GetComponent<PlayerController>();\n\t\t\tif (applicantPlayer != null && applicantPlayer.Attributes != null && applicantPlayer.Attributes.Attack > 0f && applicantPlayer.Attributes.Attack < 2200f)\n\t\t\t{\n\t\t\t\tdamage *= Mathf.Clamp(applicantPlayer.Attributes.Attack / 2500f, 0.02f, 1f);\n\t\t\t}\n\t\t}",
               "P_DOT_ATTACK_SCALE scale flat 5-star-calibrated DOT modifiers by attacker Attack in progression")
    replace_in(main, "Heal_BuffEffect.cs",
               "\t\tfloat num = BuffUtils.CalculateTickPercentage(buff, tickInterval);\n\t\tfloat num2 = Mathf.Abs(buff.Amount * num);",
               "\t\tfloat num = BuffUtils.CalculateTickPercentage(buff, tickInterval);\n\t\tfloat num2 = Mathf.Abs(buff.Amount * num);\n\t\tif (buff.ModSource == null && Mathf.Abs(buff.OriginalModifier) > 50f && _player.Attributes != null && _player.Attributes.MaxHealth > 0f && _player.Attributes.MaxHealth < 30000f)\n\t\t{\n\t\t\tnum2 *= Mathf.Clamp(_player.Attributes.MaxHealth / 35000f, 0.02f, 1f);\n\t\t}",
               "P_HEAL_HP_SCALE scale flat 5-star-calibrated Heal modifiers by target MaxHealth in progression")
    replace_in(main, "HeroConsumablesPopupPresentation.cs",
               "\t\t\t\t\tif (animateHealth)\n\t\t\t\t\t{\n\t\t\t\t\t\tnumAnimations++;\n\t\t\t\t\t\theroPortrait.GetOverlay<HealthBarWidget>().ShowHealth(activeTeam.GetHP(num));\n\t\t\t\t\t}",
               "\t\t\t\t\tif (animateHealth)\n\t\t\t\t\t{\n\t\t\t\t\t\theroPortrait.GetOverlay<HealthBarWidget>().ShowHealth(activeTeam.GetHP(num));\n\t\t\t\t\t}",
               "P_CONSUMABLE_POPUP_ANIM_FIX avoid leaked numAnimations counter on synchronous ShowHealth")
    replace_in(main, "EB/UI/Loading/TransformersLoadingPresentation.cs",
               "\t\t\tyield return base.Start();\n\t\t\tUIUtils.WaitForPresentation(this);",
               "\t\t\tyield return base.Start();\n\t\t\tif (_spinner != null)\n\t\t\t{\n\t\t\t\tUIAnchor anc = _spinner.GetComponent<UIAnchor>();\n\t\t\t\tif (anc == null)\n\t\t\t\t{\n\t\t\t\t\tanc = _spinner.AddComponent<UIAnchor>();\n\t\t\t\t}\n\t\t\t\tanc.side = UIAnchor.Side.BottomRight;\n\t\t\t\tanc.relativeOffset = Vector2.zero;\n\t\t\t\tanc.pixelOffset = new Vector2(-72f, 72f);\n\t\t\t\tanc.runOnlyOnce = false;\n\t\t\t\t_spinner.transform.localScale = new Vector3(0.65f, 0.65f, 1f);\n\t\t\t}\n\t\t\tUIUtils.WaitForPresentation(this);",
               "P_LOADING_SPINNER_BR anchor loading spinner to bottom-right matching 9.2.0")
    replace_in(main, "HudScreen.cs",
               "\t\tpublic CharacterMetaData.Class ModClass;\n\t}",
               "\t\tpublic CharacterMetaData.Class ModClass;\n\n\t\tpublic int ClassAdvantage;\n\t}",
               "P_HUD_CLASS_ADV_1 add ClassAdvantage field to HudScreen.FighterInitData")
    # P_HUD_DOUBLE_TAP_HIDE: Double-tap top-left player portrait in combat to toggle clean-screenshot HUD mode.
    # Keeps touch controls and player's own special meter visible while hiding health bars/portraits/timers/buffs,
    # and automatically hides the special meter during any SP1/SP2/SP3 (restoring it right after the special ends).
    replace_in(main, "HudScreen.cs",
               r"(?P<ind>\t+)private HudTimer _debugTimer;\n",
               r'\g<ind>private HudTimer _debugTimer;\n\n\g<ind>private bool _tftfHudHidden;\n\n\g<ind>private bool _tftfSpecialMeterHidden;\n\n\g<ind>private float _tftfLastPortraitTapTime = -10f;\n\n\g<ind>private float _tftfLastTouchFrameTime = -10f;\n\n\g<ind>private static bool IsTopLeftPortraitArea(Vector3 pos)\n\g<ind>{\n\g<ind>\tint sw = Screen.width;\n\g<ind>\tint sh = Screen.height;\n\g<ind>\tif (sw <= 0 || sh <= 0) return false;\n\g<ind>\tfloat nx = pos.x / (float)sw;\n\g<ind>\tfloat ny = pos.y / (float)sh;\n\g<ind>\treturn nx <= 0.30f && ny >= 0.65f;\n\g<ind>}\n\n\g<ind>private static bool IsAnyFighterInSpecial()\n\g<ind>{\n\g<ind>\tif (!BattleArbiter.IsInitialized || BattleArbiter.Instance == null) return false;\n\g<ind>\tfor (int i = 0; i < 2; i++)\n\g<ind>\t{\n\g<ind>\t\tPlayerController f = BattleArbiter.Instance.GetFighter(i);\n\g<ind>\t\tif (f != null && f.IsSpecialAttacking) return true;\n\g<ind>\t}\n\g<ind>\treturn false;\n\g<ind>}\n\n\g<ind>private void ApplyTftfHudVisibility(bool hide, bool hidePlayerSpecial)\n\g<ind>{\n\g<ind>\tbool show = !hide;\n\g<ind>\tif (_pauseButton != null) _pauseButton.gameObject.SetActive(show);\n\g<ind>\tif (_timer != null) _timer.gameObject.SetActive(show && _settings != null && _settings.Time > 0);\n\g<ind>\tif (_autoFightButton != null) _autoFightButton.gameObject.SetActive(show && _settings != null && _settings.EnableAutoFightButton);\n\g<ind>\tif (_announcer != null) _announcer.gameObject.SetActive(show);\n\g<ind>\tif (_floatingTextController != null) _floatingTextController.gameObject.SetActive(show);\n\g<ind>\tif (BuffWidgetsContainer != null) BuffWidgetsContainer.SetActive(show);\n\g<ind>\tif (_enemyModInfo != null) _enemyModInfo.gameObject.SetActive(show && _settings != null && _settings.EnemyModData.Class != CharacterMetaData.Class.none);\n\g<ind>\tfor (int i = 0; i < 2; i++)\n\g<ind>\t{\n\g<ind>\t\tif (_playerInfo != null && i < _playerInfo.Length && _playerInfo[i] != null) _playerInfo[i].gameObject.SetActive(show);\n\g<ind>\t\tif (_healthBars != null && i < _healthBars.Length && _healthBars[i] != null) _healthBars[i].gameObject.SetActive(show);\n\g<ind>\t\tif (_streakCounters != null && i < _streakCounters.Length && _streakCounters[i] != null) _streakCounters[i].gameObject.SetActive(show);\n\g<ind>\t\tif (_buffGrids != null && i < _buffGrids.Length && _buffGrids[i] != null) _buffGrids[i].gameObject.SetActive(show);\n\g<ind>\t\tif (_calloutControllers != null && i < _calloutControllers.Length && _calloutControllers[i] != null) _calloutControllers[i].gameObject.SetActive(show);\n\g<ind>\t\tif (_specialMeters != null && i < _specialMeters.Length && _specialMeters[i] != null)\n\g<ind>\t\t{\n\g<ind>\t\t\tbool showMeter = (i == 0) ? (!hide || !hidePlayerSpecial) : show;\n\g<ind>\t\t\t_specialMeters[i].gameObject.SetActive(showMeter);\n\g<ind>\t\t}\n\g<ind>\t}\n\g<ind>}\n\n\g<ind>private void Update()\n\g<ind>{\n\g<ind>\tif (_settings == null) return;\n\g<ind>\tif (_tftfHudHidden)\n\g<ind>\t{\n\g<ind>\t\tbool inSpecial = IsAnyFighterInSpecial();\n\g<ind>\t\tif (inSpecial != _tftfSpecialMeterHidden)\n\g<ind>\t\t{\n\g<ind>\t\t\t_tftfSpecialMeterHidden = inSpecial;\n\g<ind>\t\t\tif (_specialMeters != null && _specialMeters.Length > 0 && _specialMeters[0] != null)\n\g<ind>\t\t\t{\n\g<ind>\t\t\t\t_specialMeters[0].gameObject.SetActive(!inSpecial);\n\g<ind>\t\t\t}\n\g<ind>\t\t}\n\g<ind>\t\tif (_streakCounters != null)\n\g<ind>\t\t{\n\g<ind>\t\t\tfor (int i = 0; i < _streakCounters.Length; i++)\n\g<ind>\t\t\t{\n\g<ind>\t\t\t\tif (_streakCounters[i] != null && _streakCounters[i].gameObject.activeSelf) _streakCounters[i].gameObject.SetActive(false);\n\g<ind>\t\t\t}\n\g<ind>\t\t}\n\g<ind>\t}\n\g<ind>\tif (!Input.GetMouseButtonDown(0)) return;\n\g<ind>\tif (!IsTopLeftPortraitArea(Input.mousePosition)) return;\n\g<ind>\tfloat now = UnityEngine.Time.realtimeSinceStartup;\n\g<ind>\tif (now - _tftfLastTouchFrameTime < 0.05f) return;\n\g<ind>\t_tftfLastTouchFrameTime = now;\n\g<ind>\tfloat delta = now - _tftfLastPortraitTapTime;\n\g<ind>\tif (_tftfLastPortraitTapTime > 0f && delta >= 0.08f && delta <= 0.75f)\n\g<ind>\t{\n\g<ind>\t\t_tftfHudHidden = !_tftfHudHidden;\n\g<ind>\t\t_tftfLastPortraitTapTime = -10f;\n\g<ind>\t\t_tftfSpecialMeterHidden = _tftfHudHidden && IsAnyFighterInSpecial();\n\g<ind>\t\tApplyTftfHudVisibility(_tftfHudHidden, _tftfSpecialMeterHidden);\n\g<ind>\t}\n\g<ind>\telse\n\g<ind>\t{\n\g<ind>\t\t_tftfLastPortraitTapTime = now;\n\g<ind>\t}\n\g<ind>}\n',
               "P_HUD_DOUBLE_TAP_HIDE_1 add Update polling for top-left portrait double-tap HUD toggle", regex=True)
    replace_in(main, "HudScreen.cs",
               r"(?P<ind>\t+)SetVisible\(show: true\);\n",
               r'\g<ind>_tftfHudHidden = false;\n\g<ind>_tftfSpecialMeterHidden = false;\n\g<ind>_tftfLastPortraitTapTime = -10f;\n\g<ind>_tftfLastTouchFrameTime = -10f;\n\g<ind>ApplyTftfHudVisibility(false, false);\n\g<ind>SetVisible(show: true);\n',
               "P_HUD_DOUBLE_TAP_HIDE_2 reset HUD hidden state on WindowEnter", regex=True)
    replace_in(main, "HudScreen.cs",
               r"(?P<ind>\t+)private void FullScreenPressDownLeft\(\)\n(?P<ind2>\t+)\{\n",
               r'\g<ind>private void FullScreenPressDownLeft()\n\g<ind2>{\n\g<ind2>\tif (IsTopLeftPortraitArea(Input.mousePosition)) return;\n',
               "P_HUD_DOUBLE_TAP_HIDE_3 absorb top-left portrait tap so it does not trigger block", regex=True)
    # P_RAID_MUSEUM_ONLY: Keep Raid mode locked/hidden in Progression Edition until PvP is ready.
    replace_in(main, "PVPRaidFlow.cs",
               r"(?P<ind>\t+)public static bool IsUnlocked\(bool checkTutorial = true\)\n(?P<ind2>\t+)\{\n",
               r'\g<ind>public static bool IsUnlocked(bool checkTutorial = true)\n\g<ind2>{\n\g<ind2>\tif (!TftfMuseumOverlay.IsActive) return false;\n',
               "P_RAID_MUSEUM_ONLY disable raid entry points in Progression Edition", regex=True)
    # P_MUSEUM_TOWERS_UNLOCK: Unlock TOWERS (Modules) and RELICS tabs in Museum Edition regardless of player level.
    replace_in(main, "HeroesScreen.cs",
               r"(?P<ind>\t+)private bool IsStillLocked\(\)\n(?P<ind2>\t+)\{\n",
               r'\g<ind>private bool IsStillLocked()\n\g<ind2>{\n\g<ind2>\tif (TftfMuseumOverlay.IsActive) return false;\n',
               "P_MUSEUM_TOWERS_UNLOCK unlock Modules and Relics tabs in Museum Edition", regex=True)
    # P_AUTO_FIGHT_ENABLE: Enable Auto-Fight button in both Museum and Progression editions without online AI config gates.
    replace_in(main, "AutoFightManager.cs",
               r"(?P<ind>\t+)public static bool HasLevelRequirement\(\)\n(?P<ind2>\t+)\{\n(?P<ind3>\t+)return [^\n]+;\n(?P<ind4>\t+)\}",
               r'\g<ind>public static bool HasLevelRequirement()\n\g<ind2>{\n\g<ind3>return true;\n\g<ind4>}',
               "P_AUTO_FIGHT_ENABLE_1 bypass AutoFightManager level requirement", regex=True)
    replace_in(main, "AutoFightManager.cs",
               r"(?P<ind>\t+)public static bool AutoFightIsEnabled\(\)\n(?P<ind2>\t+)\{\n(?P<ind3>\t+)return [^\n]+;\n(?P<ind4>\t+)\}",
               r'\g<ind>public static bool AutoFightIsEnabled()\n\g<ind2>{\n\g<ind3>return true;\n\g<ind4>}',
               "P_AUTO_FIGHT_ENABLE_2 enable AutoFightManager globally", regex=True)
    replace_in(main, "AutoFightManager.cs",
               r"(?P<ind>\t+)public static bool AutoFightIsEnabledForModes\(List<string> modes\)\n(?P<ind2>\t+)\{\n(?P<ind3>\t+)return [^\n]+;\n(?P<ind4>\t+)\}",
               r'\g<ind>public static bool AutoFightIsEnabledForModes(List<string> modes)\n\g<ind2>{\n\g<ind3>return true;\n\g<ind4>}',
               "P_AUTO_FIGHT_ENABLE_3 enable AutoFightManager for all quest and raid modes", regex=True)
    replace_in(main, "FightFlow.cs",
               r"(?P<ind>\t+)private bool EnableAutoFight\(\)\n(?P<ind2>\t+)\{\n",
               r'\g<ind>private bool EnableAutoFight()\n\g<ind2>{\n\g<ind2>\treturn true;\n',
               "P_AUTO_FIGHT_ENABLE_4 enable auto-fight button in all FightFlow combat types", regex=True)
    replace_in(main, "BattleArbiterInitState.cs",
               "\t\t\thudFighterData[i6].Rating = _fightData.Fighters[i6].Attributes.HeroRating;",
               "\t\t\tFighterData oppFighter = _fightData.Fighters[1 - i6];\n\t\t\thudFighterData[i6].Rating = GameUtil.CalculateModifiedHeroRating(_fightData.Fighters[i6].Blueprint, oppFighter.Blueprint, _fightData.Fighters[i6].Attributes, oppFighter.Attributes);\n\t\t\tif (_fightData.Fighters[i6].Blueprint != null && oppFighter.Blueprint != null)\n\t\t\t{\n\t\t\t\tif (_fightData.Fighters[i6].Blueprint.IsIdealContender(oppFighter.Blueprint.HeroClass))\n\t\t\t\t{\n\t\t\t\t\thudFighterData[i6].ClassAdvantage = 1;\n\t\t\t\t}\n\t\t\t\telse if (oppFighter.Blueprint.IsIdealContender(_fightData.Fighters[i6].Blueprint.HeroClass))\n\t\t\t\t{\n\t\t\t\t\thudFighterData[i6].ClassAdvantage = -1;\n\t\t\t\t}\n\t\t\t}",
               "P_HUD_CLASS_ADV_2 pass class-modified PI and ClassAdvantage to combat HUD")
    replace_in(main, "HudPlayerInfo.cs",
               "\t\t\tUILabel uILabel6 = Util.FindComponent<UILabel>(alignUIElements.gameObject, \"ClassIcon\");\n"
               "\t\t\tif (uILabel6 != null)\n"
               "\t\t\t{\n"
               "\t\t\t\tif (TuningClassColors.Instance != null)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tTuningClassColors.ColorSet colorSet = TuningClassColors.Instance.Get(fighterData.Class);\n"
               "\t\t\t\t\tif (colorSet != null)\n"
               "\t\t\t\t\t{\n"
               "\t\t\t\t\t\tuILabel6.color = colorSet.iconColor;\n"
               "\t\t\t\t\t}\n"
               "\t\t\t\t}\n"
               "\t\t\t\tuILabel6.text = BCGHelper.GetHeroClassSpriteName(fighterData.Class);\n"
               "\t\t\t\tuILabel6.MarkAsChanged();\n"
               "\t\t\t}",
               "\t\t\tUILabel uILabel6 = Util.FindComponent<UILabel>(alignUIElements.gameObject, \"ClassIcon\");\n"
               "\t\t\tif (uILabel6 != null)\n"
               "\t\t\t{\n"
               "\t\t\t\tColor clsColor = Color.white;\n"
               "\t\t\t\tif (TuningClassColors.Instance != null)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tTuningClassColors.ColorSet colorSet = TuningClassColors.Instance.Get(fighterData.Class);\n"
               "\t\t\t\t\tif (colorSet != null)\n"
               "\t\t\t\t\t{\n"
               "\t\t\t\t\t\tclsColor = colorSet.iconColor;\n"
               "\t\t\t\t\t}\n"
               "\t\t\t\t}\n"
               "\t\t\t\tstring clsGlyph = BCGHelper.GetHeroClassSpriteName(fighterData.Class);\n"
               "\t\t\t\tif (fighterData.ClassAdvantage != 0)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tuILabel6.supportEncoding = true;\n"
               "\t\t\t\t\tuILabel6.overflowMethod = UILabel.Overflow.ResizeFreely;\n"
               "\t\t\t\t\tuILabel6.color = Color.white;\n"
               "\t\t\t\t\tstring advHex = ((fighterData.ClassAdvantage > 0) ? \"28E838\" : \"F02828\");\n"
               "\t\t\t\t\tstring advGlyph = ((fighterData.ClassAdvantage > 0) ? \"\\ue128\" : \"\\ue126\");\n"
               "\t\t\t\t\tuILabel6.text = \"[\" + NGUIText.EncodeColor(clsColor) + \"]\" + clsGlyph + \"[-][\" + advHex + \"]\" + advGlyph + \"[-]\";\n"
               "\t\t\t\t}\n"
               "\t\t\t\telse\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tuILabel6.color = clsColor;\n"
               "\t\t\t\t\tuILabel6.text = clsGlyph;\n"
               "\t\t\t\t}\n"
               "\t\t\t\tuILabel6.MarkAsChanged();\n"
               "\t\t\t}",
               "P_HUD_CLASS_ADV_3 keep PI white and render official green/red advantage arrow right of class icon")
    replace_in(main, "Quests/Presentation/BossCard.cs",
               r"(?P<ind>\t+)Color iconColor = TuningClassColors\.Instance\.Get\(blueprint\.HeroClass\)\.iconColor;\n(?P=ind)string text = empty;\n(?P=ind)empty = text \+ \"\[\" \+ NGUIText\.EncodeColor\(iconColor\) \+ \"\]\" \+ heroClassSpriteName;",
               r'\g<ind>Color iconColor = TuningClassColors.Instance.Get(blueprint.HeroClass).iconColor;\n\g<ind>if (Application.platform == RuntimePlatform.Android)\n\g<ind>{\n\g<ind>\ticonColor = new Color(Mathf.GammaToLinearSpace(iconColor.r), Mathf.GammaToLinearSpace(iconColor.g), Mathf.GammaToLinearSpace(iconColor.b), iconColor.a);\n\g<ind>}\n\g<ind>string text = empty;\n\g<ind>empty = text + "[" + NGUIText.EncodeColor(iconColor) + "]" + heroClassSpriteName;',
               "P_MAP_CLASS_COLOR_1 convert BossCard class icon vertex color to linear under Android EBPostFX", regex=True)
    # P_BOSSCARD_ASYNC_PI: Refresh _heroInfoLabel & background size inside GetHeroBaseAttributes callback
    # so cache misses (e.g. Karma 6 board entry before UpdateBCG cache) never stay stuck at PI = 0.
    replace_in(main, "Quests/Presentation/BossCard.cs",
               '\t\t\tempty = empty + "\\n[" + NGUIText.EncodeColor(Color.white) + "]";\n'
               '\t\t\tint nodeRating = 0;\n'
               '\t\t\tif (HidePI)\n'
               '\t\t\t{\n'
               '\t\t\t\tempty += Localizer.Format("ID_UI_COMMON_HIDDEN_VALUE");\n'
               '\t\t\t}\n'
               '\t\t\telse\n'
               '\t\t\t{\n'
               '\t\t\t\tif (_inUserBase)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\tHeroData hero = BCGHelper.GetHero(_mapTile.boss.character);\n'
               '\t\t\t\t\tif (hero != null)\n'
               '\t\t\t\t\t{\n'
               '\t\t\t\t\t\tnodeRating += hero.heroRating;\n'
               '\t\t\t\t\t}\n'
               '\t\t\t\t\tHeroData heroData = null;\n'
               '\t\t\t\t\tif (_tower != null)\n'
               '\t\t\t\t\t{\n'
               '\t\t\t\t\t\theroData = BCGHelper.GetHero(_tower.character);\n'
               '\t\t\t\t\t\tif (heroData != null)\n'
               '\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\tnodeRating += heroData.heroRating;\n'
               '\t\t\t\t\t\t}\n'
               '\t\t\t\t\t}\n'
               '\t\t\t\t}\n'
               '\t\t\t\telse\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\tList<BCGHeroRankLevel> list = new List<BCGHeroRankLevel>();\n'
               '\t\t\t\t\tBCGHeroRankLevel item = new BCGHeroRankLevel(_boss.character, _boss.rank, _boss.level, _boss.sigLvl);\n'
               '\t\t\t\t\tlist.Add(item);\n'
               '\t\t\t\t\tif (_tower != null)\n'
               '\t\t\t\t\t{\n'
               '\t\t\t\t\t\tBCGHeroRankLevel item2 = new BCGHeroRankLevel(_tower.character, _tower.rank, _tower.level, _tower.sigLvl);\n'
               '\t\t\t\t\t\tlist.Add(item2);\n'
               '\t\t\t\t\t}\n'
               '\t\t\t\t\tBCGManager.Instance.GetHeroBaseAttributes(list, SafeAction.Wrap(this, delegate(string serverError, List<BCGHeroDetails> results)\n'
               '\t\t\t\t\t{\n'
               '\t\t\t\t\t\tfor (int j = 0; j < results.Count; j++)\n'
               '\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\tBCGHeroDetails bCGHeroDetails = results[j];\n'
               '\t\t\t\t\t\t\tif (bCGHeroDetails != null)\n'
               '\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\tBCGAttributeData attributeData = bCGHeroDetails.AttributeData;\n'
               '\t\t\t\t\t\t\t\tBCGAttributeData bCGAttributeData = null;\n'
               '\t\t\t\t\t\t\t\tBCGAttributeData bCGAttributeData2 = null;\n'
               '\t\t\t\t\t\t\t\tBCGBlueprintBase blueprint2 = BCGHelper.GetBlueprint(bCGHeroDetails.Blueprint);\n'
               '\t\t\t\t\t\t\t\tif (blueprint2.IsHero())\n'
               '\t\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\t\tList<EB.Sparx.Buff> buffs = QuestUtils.ConsolidateBuffs(_mapTile, _boss);\n'
               '\t\t\t\t\t\t\t\t\tbCGAttributeData = BCGManager.Instance.ApplyOpponentBuffs(buffs, _boss.character, attributeData, attributeData);\n'
               '\t\t\t\t\t\t\t\t\tbCGAttributeData2 = BCGManager.Instance.ApplyOpponentSynergyBonuses(_boss.synergyBonuses, _boss.character, bCGAttributeData, attributeData);\n'
               '\t\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\t\telse if (blueprint2.IsTower() && _tower != null)\n'
               '\t\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\t\tbCGAttributeData = BCGManager.Instance.ApplyOpponentBuffs(_tower.GetActiveBuffs(), _tower.character, attributeData, attributeData);\n'
               '\t\t\t\t\t\t\t\t\tbCGAttributeData2 = BCGManager.Instance.ApplyOpponentSynergyBonuses(_tower.synergyBonuses, _tower.character, bCGAttributeData, attributeData);\n'
               '\t\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\t\tif (bCGAttributeData2 != null)\n'
               '\t\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\t\tnodeRating += bCGAttributeData2.HeroRating;\n'
               '\t\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\t\telse if (bCGAttributeData != null)\n'
               '\t\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\t\tnodeRating += bCGAttributeData.HeroRating;\n'
               '\t\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\t\telse\n'
               '\t\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\t\tnodeRating += attributeData.HeroRating;\n'
               '\t\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t}\n'
               '\t\t\t\t\t}));\n'
               '\t\t\t\t}\n'
               '\t\t\t\tempty += Localizer.FormatInteger(nodeRating);\n'
               '\t\t\t}\n'
               '\t\t\tif (!HideClass)\n'
               '\t\t\t{\n'
               '\t\t\t\tstring heroClassSpriteName = BCGHelper.GetHeroClassSpriteName(blueprint.HeroClass);\n'
               '\t\t\t\tColor iconColor = TuningClassColors.Instance.Get(blueprint.HeroClass).iconColor;\n'
               '\t\t\t\tif (Application.platform == RuntimePlatform.Android)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\ticonColor = new Color(Mathf.GammaToLinearSpace(iconColor.r), Mathf.GammaToLinearSpace(iconColor.g), Mathf.GammaToLinearSpace(iconColor.b), iconColor.a);\n'
               '\t\t\t\t}\n'
               '\t\t\t\tstring text = empty;\n'
               '\t\t\t\tempty = text + "[" + NGUIText.EncodeColor(iconColor) + "]" + heroClassSpriteName;\n'
               '\t\t\t}\n'
               '\t\t\t_heroInfoLabel.text = empty;\n'
               '\t\t\tif (nodeRating < 1000 && blueprint.Rarity < 4)\n'
               '\t\t\t{\n'
               '\t\t\t\t_infoBGSmall.SafeSetActive(enabled: true);\n'
               '\t\t\t\t_infoBGMedium.SafeSetActive(enabled: false);\n'
               '\t\t\t\t_infoBGLarge.SafeSetActive(enabled: false);\n'
               '\t\t\t\tSetSelectedSize(eSELECTED_SIZE.Small);\n'
               '\t\t\t}\n'
               '\t\t\telse if (nodeRating < 10000 && blueprint.Rarity < 5)\n'
               '\t\t\t{\n'
               '\t\t\t\t_infoBGSmall.SafeSetActive(enabled: false);\n'
               '\t\t\t\t_infoBGMedium.SafeSetActive(enabled: true);\n'
               '\t\t\t\t_infoBGLarge.SafeSetActive(enabled: false);\n'
               '\t\t\t\tSetSelectedSize(eSELECTED_SIZE.Medium);\n'
               '\t\t\t}\n'
               '\t\t\telse\n'
               '\t\t\t{\n'
               '\t\t\t\t_infoBGSmall.SafeSetActive(enabled: false);\n'
               '\t\t\t\t_infoBGMedium.SafeSetActive(enabled: false);\n'
               '\t\t\t\t_infoBGLarge.SafeSetActive(enabled: true);\n'
               '\t\t\t\tSetSelectedSize(eSELECTED_SIZE.Large);\n'
               '\t\t\t}\n'
               '\t\t\tSetBuffState();',
               '\t\t\tempty = empty + "\\n[" + NGUIText.EncodeColor(Color.white) + "]";\n'
               '\t\t\tstring baseHeader = empty;\n'
               '\t\t\tstring classSuffix = string.Empty;\n'
               '\t\t\tif (!HideClass)\n'
               '\t\t\t{\n'
               '\t\t\t\tstring heroClassSpriteName = BCGHelper.GetHeroClassSpriteName(blueprint.HeroClass);\n'
               '\t\t\t\tColor iconColor = TuningClassColors.Instance.Get(blueprint.HeroClass).iconColor;\n'
               '\t\t\t\tif (Application.platform == RuntimePlatform.Android)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\ticonColor = new Color(Mathf.GammaToLinearSpace(iconColor.r), Mathf.GammaToLinearSpace(iconColor.g), Mathf.GammaToLinearSpace(iconColor.b), iconColor.a);\n'
               '\t\t\t\t}\n'
               '\t\t\t\tclassSuffix = "[" + NGUIText.EncodeColor(iconColor) + "]" + heroClassSpriteName;\n'
               '\t\t\t}\n'
               '\t\t\tSystem.Action<int> applyNodeRating = delegate(int ratingVal)\n'
               '\t\t\t{\n'
               '\t\t\t\tif (_heroInfoLabel != null)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\t_heroInfoLabel.text = baseHeader + (HidePI ? Localizer.Format("ID_UI_COMMON_HIDDEN_VALUE") : Localizer.FormatInteger(ratingVal)) + classSuffix;\n'
               '\t\t\t\t}\n'
               '\t\t\t\tif (ratingVal < 1000 && blueprint.Rarity < 4)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\t_infoBGSmall.SafeSetActive(enabled: true);\n'
               '\t\t\t\t\t_infoBGMedium.SafeSetActive(enabled: false);\n'
               '\t\t\t\t\t_infoBGLarge.SafeSetActive(enabled: false);\n'
               '\t\t\t\t\tSetSelectedSize(eSELECTED_SIZE.Small);\n'
               '\t\t\t\t}\n'
               '\t\t\t\telse if (ratingVal < 10000 && blueprint.Rarity < 5)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\t_infoBGSmall.SafeSetActive(enabled: false);\n'
               '\t\t\t\t\t_infoBGMedium.SafeSetActive(enabled: true);\n'
               '\t\t\t\t\t_infoBGLarge.SafeSetActive(enabled: false);\n'
               '\t\t\t\t\tSetSelectedSize(eSELECTED_SIZE.Medium);\n'
               '\t\t\t\t}\n'
               '\t\t\t\telse\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\t_infoBGSmall.SafeSetActive(enabled: false);\n'
               '\t\t\t\t\t_infoBGMedium.SafeSetActive(enabled: false);\n'
               '\t\t\t\t\t_infoBGLarge.SafeSetActive(enabled: true);\n'
               '\t\t\t\t\tSetSelectedSize(eSELECTED_SIZE.Large);\n'
               '\t\t\t\t}\n'
               '\t\t\t};\n'
               '\t\t\tint nodeRating = 0;\n'
               '\t\t\tif (HidePI)\n'
               '\t\t\t{\n'
               '\t\t\t\tapplyNodeRating(0);\n'
               '\t\t\t}\n'
               '\t\t\telse if (_inUserBase)\n'
               '\t\t\t{\n'
               '\t\t\t\tHeroData hero = BCGHelper.GetHero(_mapTile.boss.character);\n'
               '\t\t\t\tif (hero != null)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\tnodeRating += hero.heroRating;\n'
               '\t\t\t\t}\n'
               '\t\t\t\tHeroData heroData = null;\n'
               '\t\t\t\tif (_tower != null)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\theroData = BCGHelper.GetHero(_tower.character);\n'
               '\t\t\t\t\tif (heroData != null)\n'
               '\t\t\t\t\t{\n'
               '\t\t\t\t\t\tnodeRating += heroData.heroRating;\n'
               '\t\t\t\t\t}\n'
               '\t\t\t\t}\n'
               '\t\t\t\tapplyNodeRating(nodeRating);\n'
               '\t\t\t}\n'
               '\t\t\telse\n'
               '\t\t\t{\n'
               '\t\t\t\tbool resolvedSync = false;\n'
               '\t\t\t\tList<BCGHeroRankLevel> list = new List<BCGHeroRankLevel>();\n'
               '\t\t\t\tBCGHeroRankLevel item = new BCGHeroRankLevel(_boss.character, _boss.rank, _boss.level, _boss.sigLvl);\n'
               '\t\t\t\tlist.Add(item);\n'
               '\t\t\t\tif (_tower != null)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\tBCGHeroRankLevel item2 = new BCGHeroRankLevel(_tower.character, _tower.rank, _tower.level, _tower.sigLvl);\n'
               '\t\t\t\t\tlist.Add(item2);\n'
               '\t\t\t\t}\n'
               '\t\t\t\tBCGManager.Instance.GetHeroBaseAttributes(list, SafeAction.Wrap(this, delegate(string serverError, List<BCGHeroDetails> results)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\tif (results == null)\n'
               '\t\t\t\t\t{\n'
               '\t\t\t\t\t\treturn;\n'
               '\t\t\t\t\t}\n'
               '\t\t\t\t\tint asyncRating = 0;\n'
               '\t\t\t\t\tfor (int j = 0; j < results.Count; j++)\n'
               '\t\t\t\t\t{\n'
               '\t\t\t\t\t\tBCGHeroDetails bCGHeroDetails = results[j];\n'
               '\t\t\t\t\t\tif (bCGHeroDetails != null)\n'
               '\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\tBCGAttributeData attributeData = bCGHeroDetails.AttributeData;\n'
               '\t\t\t\t\t\t\tBCGAttributeData bCGAttributeData = null;\n'
               '\t\t\t\t\t\t\tBCGAttributeData bCGAttributeData2 = null;\n'
               '\t\t\t\t\t\t\tBCGBlueprintBase blueprint2 = BCGHelper.GetBlueprint(bCGHeroDetails.Blueprint);\n'
               '\t\t\t\t\t\t\tif (blueprint2.IsHero())\n'
               '\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\tList<EB.Sparx.Buff> buffs = QuestUtils.ConsolidateBuffs(_mapTile, _boss);\n'
               '\t\t\t\t\t\t\t\tbCGAttributeData = BCGManager.Instance.ApplyOpponentBuffs(buffs, _boss.character, attributeData, attributeData);\n'
               '\t\t\t\t\t\t\t\tbCGAttributeData2 = BCGManager.Instance.ApplyOpponentSynergyBonuses(_boss.synergyBonuses, _boss.character, bCGAttributeData, attributeData);\n'
               '\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\telse if (blueprint2.IsTower() && _tower != null)\n'
               '\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\tbCGAttributeData = BCGManager.Instance.ApplyOpponentBuffs(_tower.GetActiveBuffs(), _tower.character, attributeData, attributeData);\n'
               '\t\t\t\t\t\t\t\tbCGAttributeData2 = BCGManager.Instance.ApplyOpponentSynergyBonuses(_tower.synergyBonuses, _tower.character, bCGAttributeData, attributeData);\n'
               '\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\tif (bCGAttributeData2 != null)\n'
               '\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\tasyncRating += bCGAttributeData2.HeroRating;\n'
               '\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\telse if (bCGAttributeData != null)\n'
               '\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\tasyncRating += bCGAttributeData.HeroRating;\n'
               '\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t\telse\n'
               '\t\t\t\t\t\t\t{\n'
               '\t\t\t\t\t\t\t\tasyncRating += attributeData.HeroRating;\n'
               '\t\t\t\t\t\t\t}\n'
               '\t\t\t\t\t\t}\n'
               '\t\t\t\t\t}\n'
               '\t\t\t\t\tresolvedSync = true;\n'
               '\t\t\t\t\tnodeRating = asyncRating;\n'
               '\t\t\t\t\tapplyNodeRating(nodeRating);\n'
               '\t\t\t\t}));\n'
               '\t\t\t\tif (!resolvedSync)\n'
               '\t\t\t\t{\n'
               '\t\t\t\t\tapplyNodeRating(0);\n'
               '\t\t\t\t}\n'
               '\t\t\t}\n'
               '\t\t\tSetBuffState();',
               "P_BOSSCARD_ASYNC_PI refresh BossCard PI label and BG size inside async GetHeroBaseAttributes callback")
    replace_in(main, "Quests/Presentation/QuestGateController.cs",
               r"(?P<ind>\t+)Color iconColor = TuningClassColors\.Instance\.Get\(_class\)\.iconColor;\n(?P=ind)_classIcon\.text = \"\[\" \+ NGUIText\.EncodeColor\(iconColor\) \+ \"\]\" \+ heroClassSpriteName;",
               r'\g<ind>Color iconColor = TuningClassColors.Instance.Get(_class).iconColor;\n\g<ind>if (Application.platform == RuntimePlatform.Android)\n\g<ind>{\n\g<ind>\ticonColor = new Color(Mathf.GammaToLinearSpace(iconColor.r), Mathf.GammaToLinearSpace(iconColor.g), Mathf.GammaToLinearSpace(iconColor.b), iconColor.a);\n\g<ind>}\n\g<ind>_classIcon.text = "[" + NGUIText.EncodeColor(iconColor) + "]" + heroClassSpriteName;',
               "P_MAP_CLASS_COLOR_2 convert QuestGateController class icon vertex color to linear under Android EBPostFX", regex=True)
    # P_NAME_CN_MIN2: Allow 2-char Chinese commander nicknames on NamePopup.
    replace_in(main, "NamePopup.cs",
               "\t\tminCharacterCount = 3;\n\t\tmaxCharacterCount = 15;",
               "\t\tminCharacterCount = 2;\n\t\tmaxCharacterCount = 15;",
               "P_NAME_CN_MIN2 allow 2-character Chinese nicknames")
    # P_QUEST_RESULTS_GOLD_GUARD: Only show base gold-ready CTA when live gold balance > 0.
    replace_in(main, "QuestResultsScreenPresentation.cs",
               "\t\tbool goldReady = false;\n\t\tActiveQuest userbase = QuestsManager.Instance.userBase;\n\t\tif (userbase != null)\n",
               "\t\tbool goldReady = false;\n\t\tActiveQuest userbase = QuestsManager.Instance.userBase;\n\t\tif (userbase != null && Hub.Instance.ResourcesManager != null && Hub.Instance.ResourcesManager.GetAmount(\"gold\") > 0)\n",
               "P_QUEST_RESULTS_GOLD_GUARD require gold balance > 0 before showing gold-ready CTA")
    # P_ODR_FAST_OPENWAD: Avoid per-entry yield return null across 500+ non-matching entries in the 557MB unified WAD when loading a specific requested AssetBundle.
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               "\t\t\tstring wadFilePath2 = wadFilePath;\n\t\t\tforeach (ZipEntry zipEntry in zipFile)\n\t\t\t{\n\t\t\t\tOpenArchiveOptions zipEntryOpenArchiveOptions = openArchiveOptions;\n\t\t\t\tif (iterativeYield)\n\t\t\t\t{\n\t\t\t\t\tyield return null;\n\t\t\t\t}\n\t\t\t\tif (zipEntry == null)\n\t\t\t\t{\n\t\t\t\t\tEB.Debug.LogError(\"[ODRManager] OpenWad: ZipFile has an entry that is not a ZipEntry\");\n\t\t\t\t\tcontinue;\n\t\t\t\t}\n\t\t\t\tstring entryFileName = zipEntry.Name;\n\t\t\t\tif (!zipEntry.IsFile)\n\t\t\t\t{\n\t\t\t\t\tcontinue;\n\t\t\t\t}\n\t\t\t\tstring assetBundleName = FormatAssetBundleName(entryFileName);\n\t\t\t\tif (requestedAssetBundles != null)\n\t\t\t\t{\n\t\t\t\t\tforeach (string requestedBundle in requestedAssetBundles)\n\t\t\t\t\t{\n\t\t\t\t\t\tif (string.Equals(assetBundleName, requestedBundle, StringComparison.OrdinalIgnoreCase))\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tzipEntryOpenArchiveOptions |= ODRManager.OpenArchiveOptions.LoadInline;\n\t\t\t\t\t\t\tzipEntryOpenArchiveOptions |= ODRManager.OpenArchiveOptions.LoadAssetBundles;\n\t\t\t\t\t\t\tbreak;\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t\telse if (_requestedAssetBundles.ContainsKey(assetBundleName))\n\t\t\t\t{\n\t\t\t\t\tzipEntryOpenArchiveOptions |= OpenArchiveOptions.LoadInline;\n\t\t\t\t\tzipEntryOpenArchiveOptions |= OpenArchiveOptions.LoadAssetBundles;\n\t\t\t\t}",
               "\t\t\tstring wadFilePath2 = wadFilePath;\n\t\t\tbool filterToRequested = requestedAssetBundles != null && requestedAssetBundles.Length > 0 && (openArchiveOptions & (OpenArchiveOptions.Extract | OpenArchiveOptions.LoadTocs | OpenArchiveOptions.RawFiles)) == OpenArchiveOptions.None;\n\t\t\tint matchedRequestedCount = 0;\n\t\t\tforeach (ZipEntry zipEntry in zipFile)\n\t\t\t{\n\t\t\t\tOpenArchiveOptions zipEntryOpenArchiveOptions = openArchiveOptions;\n\t\t\t\tif (zipEntry == null)\n\t\t\t\t{\n\t\t\t\t\tEB.Debug.LogError(\"[ODRManager] OpenWad: ZipFile has an entry that is not a ZipEntry\");\n\t\t\t\t\tcontinue;\n\t\t\t\t}\n\t\t\t\tstring entryFileName = zipEntry.Name;\n\t\t\t\tif (!zipEntry.IsFile)\n\t\t\t\t{\n\t\t\t\t\tcontinue;\n\t\t\t\t}\n\t\t\t\tstring assetBundleName = FormatAssetBundleName(entryFileName);\n\t\t\t\tbool matchedRequested = false;\n\t\t\t\tif (requestedAssetBundles != null)\n\t\t\t\t{\n\t\t\t\t\tforeach (string requestedBundle in requestedAssetBundles)\n\t\t\t\t\t{\n\t\t\t\t\t\tif (string.Equals(assetBundleName, requestedBundle, StringComparison.OrdinalIgnoreCase))\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tzipEntryOpenArchiveOptions |= ODRManager.OpenArchiveOptions.LoadInline;\n\t\t\t\t\t\t\tzipEntryOpenArchiveOptions |= ODRManager.OpenArchiveOptions.LoadAssetBundles;\n\t\t\t\t\t\t\tmatchedRequested = true;\n\t\t\t\t\t\t\tmatchedRequestedCount++;\n\t\t\t\t\t\t\tbreak;\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t\tif (filterToRequested && !matchedRequested)\n\t\t\t\t\t{\n\t\t\t\t\t\tcontinue;\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t\telse if (_requestedAssetBundles.ContainsKey(assetBundleName))\n\t\t\t\t{\n\t\t\t\t\tzipEntryOpenArchiveOptions |= OpenArchiveOptions.LoadInline;\n\t\t\t\t\tzipEntryOpenArchiveOptions |= OpenArchiveOptions.LoadAssetBundles;\n\t\t\t\t}\n\t\t\t\tif (iterativeYield)\n\t\t\t\t{\n\t\t\t\t\tyield return null;\n\t\t\t\t}",
               "P_ODR_FAST_OPENWAD skip non-matching zip entries without per-frame yield")
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               "\t\t\t\t\tOpenArchiveOptions options = (OpenArchiveOptions)6;\n\t\t\t\t\tyield return StartCoroutine(OpenWad(wadManifest.DownloadedFile, options, new string[1] { assetBundleName }));",
               "\t\t\t\t\tOpenArchiveOptions options = (OpenArchiveOptions)6;\n\t\t\t\t\tList<string> reqList = new List<string>();\n\t\t\t\t\treqList.Add(assetBundleName);\n\t\t\t\t\tif (_odrManifest != null)\n\t\t\t\t\t{\n\t\t\t\t\t\tstring[] deps = _odrManifest.GetFlattenedAssetBundleDependencies(assetBundleName, addSelf: true);\n\t\t\t\t\t\tif (deps != null && deps.Length > 0)\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tfor (int di = 0; di < deps.Length; di++)\n\t\t\t\t\t\t\t{\n\t\t\t\t\t\t\t\tstring fn = FormatAssetBundleName(deps[di]);\n\t\t\t\t\t\t\t\tif (!reqList.Contains(fn)) reqList.Add(fn);\n\t\t\t\t\t\t\t}\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t\tstring[] coreShared = new string[] { \"character_anim_procedural\", \"character_mergecharacters_procedural\", \"character_fx_procedural\", \"character_audio_procedural\", \"character_matinee_procedural\", \"assets_common\", \"common\" };\n\t\t\t\t\tfor (int ci = 0; ci < coreShared.Length; ci++)\n\t\t\t\t\t{\n\t\t\t\t\t\tif (!ValidateLoadedAssetBundle(coreShared[ci]) && !reqList.Contains(coreShared[ci]))\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\treqList.Add(coreShared[ci]);\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t\tyield return StartCoroutine(OpenWad(wadManifest.DownloadedFile, options, reqList.ToArray(), iterativeYield: false));",
               "P_ODR_FAST_OPENWAD_CALL load assetBundleName with flattened ODR dependencies and core shared procedural bundles in single pass")
    # P_ASSETS_MISSING_CACHE: Short-circuit repeated async misses (e.g. fonts/chinesesimplified/notosanssc-light) to avoid 22+ redundant loads & LogError stack traces on startup.
    replace_in(fp, "EB/Assets.cs",
               "\t\tprivate static IEnumerator LoadFromResources<T>(string path, Action<T> callback) where T : UnityEngine.Object\n\t\t{\n\t\t\tT obj = (T)null;\n\t\t\tTftfRequest load = TftfResources.LoadAsync<T>(path);\n\t\t\tyield return load;\n\t\t\tif (load != null)\n\t\t\t{\n\t\t\t\tobj = (T)load.asset;\n\t\t\t}\n\t\t\tif (obj == null)\n\t\t\t{\n\t\t\t\tDebug.LogError(\"EB.Assets.DoLoadAsync: failed to get Asset: \" + path + \" from AssetBundleManager or Resources - you probably need to build data\");\n\t\t\t}\n\t\t\tcallback(obj);\n\t\t}",
               "\t\tprivate static readonly HashSet<string> _missingResourcePaths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);\n\n\t\tprivate static IEnumerator LoadFromResources<T>(string path, Action<T> callback) where T : UnityEngine.Object\n\t\t{\n\t\t\tstring cacheKey = string.IsNullOrEmpty(path) ? null : (typeof(T).FullName + \"|\" + path);\n\t\t\tif (cacheKey != null && _missingResourcePaths.Contains(cacheKey))\n\t\t\t{\n\t\t\t\tcallback((T)null);\n\t\t\t\tyield break;\n\t\t\t}\n\t\t\tT obj = (T)null;\n\t\t\tTftfRequest load = TftfResources.LoadAsync<T>(path);\n\t\t\tyield return load;\n\t\t\tif (load != null)\n\t\t\t{\n\t\t\t\tobj = (T)load.asset;\n\t\t\t}\n\t\t\tif (obj == null)\n\t\t\t{\n\t\t\t\tif (cacheKey != null)\n\t\t\t\t{\n\t\t\t\t\t_missingResourcePaths.Add(cacheKey);\n\t\t\t\t}\n\t\t\t\tDebug.LogError(\"EB.Assets.DoLoadAsync: failed to get Asset: \" + path + \" from AssetBundleManager or Resources - you probably need to build data\");\n\t\t\t}\n\t\t\tcallback(obj);\n\t\t}",
               "P_ASSETS_MISSING_CACHE short-circuit repeated missing Resources.LoadAsync lookups (typed key)")
    # P_PROGRESSION_DISABLE_RAID_AND_AVX: Keep Raid & Alliance Mission (AvX) cards visible in Progression Edition, but visually disabled (disabledAlpha) and non-enterable.
    replace_in(main, "AvXModeButtonData.cs",
               "\tpublic bool Enabled => !IsInAlliance() || (IsInAlliance() && EventCount > 0);",
               "\tpublic bool Enabled => TftfMuseumOverlay.IsActive && (!IsInAlliance() || (IsInAlliance() && EventCount > 0));",
               "P_PROGRESSION_DISABLE_AVX_BUTTON_UI mark AvX card disabled (disabledAlpha) in Progression")
    replace_in(main, "FightLandingModel.cs",
               "\tpublic void OnRaidsClicked(FightModeSelectButton.IFightModeButtonData questSet, GameObject button)\n\t{\n\t\tif (!StartPendingTutorial(\"RaidsTutorial\"))",
               "\tpublic void OnRaidsClicked(FightModeSelectButton.IFightModeButtonData questSet, GameObject button)\n\t{\n\t\tif (!TftfMuseumOverlay.IsActive)\n\t\t{\n\t\t\tShowTooltip(\"ID_UI_PVPRAID_RAIDS_DISABLED\", (!(button != null)) ? null : button.transform);\n\t\t\treturn;\n\t\t}\n\t\tif (!StartPendingTutorial(\"RaidsTutorial\"))",
               "P_PROGRESSION_DISABLE_RAID_CLICK block OnRaidsClicked in Progression")
    replace_in(main, "FightLandingModel.cs",
               "\tpublic void OnAvESecondaryClicked(FightModeSelectButton.IFightModeButtonData questSet, GameObject button)\n\t{\n\t\tProcessQuestModeClick(questSet);\n\t}",
               "\tpublic void OnAvESecondaryClicked(FightModeSelectButton.IFightModeButtonData questSet, GameObject button)\n\t{\n\t\tif (!TftfMuseumOverlay.IsActive)\n\t\t{\n\t\t\tShowTooltip(\"ID_UI_ALLIANCES_AVE_FEATURE_DISABLED\", (!(button != null)) ? null : button.transform);\n\t\t\treturn;\n\t\t}\n\t\tProcessQuestModeClick(questSet);\n\t}",
               "P_PROGRESSION_DISABLE_AVX_SECONDARY block OnAvESecondaryClicked in Progression")
    replace_in(main, "FightLandingModel.cs",
               "\tprivate void ProcessAvxModeClick(FightModeSelectButton.IFightModeButtonData questSet, GameObject button)\n\t{\n\t\tif (AllianceUtil.GetCurrentAlliance() == null)",
               "\tprivate void ProcessAvxModeClick(FightModeSelectButton.IFightModeButtonData questSet, GameObject button)\n\t{\n\t\tif (!TftfMuseumOverlay.IsActive)\n\t\t{\n\t\t\tShowTooltip(\"ID_UI_ALLIANCES_AVE_FEATURE_DISABLED\", (!(button != null)) ? null : button.transform);\n\t\t\treturn;\n\t\t}\n\t\tif (AllianceUtil.GetCurrentAlliance() == null)",
               "P_PROGRESSION_DISABLE_AVX_CLICK block ProcessAvxModeClick in Progression")
    replace_in(main, "PVPRaidFlow.cs",
               "\tpublic static bool IsEnabled()\n\t{\n\t\treturn RaidManager.Instance.defaultConfig.Enabled;\n\t}",
               "\tpublic static bool IsEnabled()\n\t{\n\t\tif (!TftfMuseumOverlay.IsActive) return false;\n\t\treturn RaidManager.Instance.defaultConfig.Enabled;\n\t}",
               "P_PROGRESSION_DISABLE_RAID_ENABLED force PVPRaidFlow.IsEnabled false in Progression")
    replace_in(main, "QuestUtils.cs",
               "\tpublic static bool IsAveEnabled()\n\t{\n\t\tif (Quests.QuestsManager.Instance.SafeIsConnected()",
               "\tpublic static bool IsAveEnabled()\n\t{\n\t\tif (!TftfMuseumOverlay.IsActive) return false;\n\t\tif (Quests.QuestsManager.Instance.SafeIsConnected()",
               "P_PROGRESSION_DISABLE_AVE_ENABLED force QuestUtils.IsAveEnabled false in Progression")
    # P_SPECIAL_QUEST_AUTO_EXPAND: When Special Missions (Event/StoryEvent) has only 1 event card, auto-expand directly to its quest tiles on entry.
    replace_in(main, "QuestSelectPresentation.cs",
               "\t\t\t\tif (questSelectPanelBase2 != null && questSelectPanelBase2.ProcessInitialFocus(_model.initialQuestSetGroupTag, _model.initialQuestSetName, onReady))\n\t\t\t\t{\n\t\t\t\t\ttargetPanel = questSelectPanelBase2;\n\t\t\t\t\treturn;\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t\tif (_table != null)",
               "\t\t\t\tif (questSelectPanelBase2 != null && questSelectPanelBase2.ProcessInitialFocus(_model.initialQuestSetGroupTag, _model.initialQuestSetName, onReady))\n\t\t\t\t{\n\t\t\t\t\ttargetPanel = questSelectPanelBase2;\n\t\t\t\t\treturn;\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t\tif ((_model.category == \"Event\" || _model.category == \"StoryEvent\") && _panelItems != null && _panelItems.Count == 1 && _panelItems[0] != null)\n\t\t{\n\t\t\ttargetPanel = _panelItems[0];\n\t\t\ttargetPanel.ForceToQuest(SafeAction.Wrap(this, action));\n\t\t\treturn;\n\t\t}\n\t\tif (_table != null)",
               "P_SPECIAL_QUEST_AUTO_EXPAND auto-expand single Special Mission panel directly to quest tiles")
    # P_GACHA_SPECIAL_TAB: Keep Special tab visible when empty, fix ilspycmd-broken switch in OnTabClicked, and add UiAnimation blocker before sync invoke.
    replace_in(main, "EB/UI/Gacha/GachaPurchasePresentation.cs",
               "\t\t\t\t_hideTabOnEmpty.Add(GachaTab.SPECIAL, Tuning.Instance.HideSpecialIfEmpty);",
               "\t\t\t\t_hideTabOnEmpty.Add(GachaTab.SPECIAL, value: false);",
               "P_GACHA_SPECIAL_KEEP_VISIBLE never hide Special tab when empty")
    replace_in(main, "EB/UI/Gacha/GachaPurchasePresentation.cs",
               "\t\t\tswitch (tabId)\n\t\t\t{\n\t\t\tdefault:\n\t\t\t{\n\t\t\t\tint num = default;\n\t\t\t\tif (num == 1)\n\t\t\t\t{\n\t\t\t\t\t_currentTab = GachaTab.SPECIAL;\n\t\t\t\t}\n\t\t\t\telse\n\t\t\t\t{\n\t\t\t\t\t_currentTab = GachaTab.CRYSTAL;\n\t\t\t\t}\n\t\t\t\tbreak;\n\t\t\t}\n\t\t\tcase \"shards\":\n\t\t\t\t_currentTab = GachaTab.SHARDS;\n\t\t\t\tbreak;\n\t\t\t}",
               "\t\t\tswitch (tabId)\n\t\t\t{\n\t\t\tcase \"special\":\n\t\t\t\t_currentTab = GachaTab.SPECIAL;\n\t\t\t\tbreak;\n\t\t\tcase \"shards\":\n\t\t\t\t_currentTab = GachaTab.SHARDS;\n\t\t\t\tbreak;\n\t\t\tdefault:\n\t\t\t\t_currentTab = GachaTab.CRYSTAL;\n\t\t\t\tbreak;\n\t\t\t}\n\t\t\tif (_focusedGachaItem != null)\n\t\t\t{\n\t\t\t\t_focusedGachaItem.Collapse(null);\n\t\t\t}\n\t\t\tBusyBlockerManager.Instance.AddBlocker(FuseBlockerFlag.UiAnimation);",
               "P_GACHA_SPECIAL_TAB fix broken special tab switch and add blocker before sync invoke")
    replace_in(main, "EB/UI/Gacha/GachaPurchasePresentation.cs",
               "\t\t\tif (_focusedGachaItem != null)\n\t\t\t{\n\t\t\t\t_focusedGachaItem.Collapse(null);\n\t\t\t}\n\t\t\tBusyBlockerManager.Instance.AddBlocker(FuseBlockerFlag.UiAnimation);\n\t\t}\n\n\t\tprivate void OnGachaItemOpen",
               "\t\t}\n\n\t\tprivate void OnGachaItemOpen",
               "P_GACHA_SPECIAL_TAB_TAIL remove trailing AddBlocker after sync action")
    # P_GACHA_SPECIAL_OWNED_ONLY: Special tab only displays owned/claimable complete crystals, never bot-shop currency offerings or shard-style cost labels.
    replace_in(main, "EB/UI/Gacha/GachaPurchaseModel.cs",
               "\t\tpublic List<GameStoreItem> GetGameStoreItems(GachaBox box)\n\t\t{\n\t\t\tList<GameStoreItem> itemsForCategory = Hub.Instance.GameStoreManager.GetItemsForCategory(ModelConfig.GameStoreGachaCategory);\n\t\t\treturn GetGachaStoreItems(box, itemsForCategory);\n\t\t}",
               "\t\tpublic List<GameStoreItem> GetGameStoreItems(GachaBox box)\n\t\t{\n\t\t\tif (box != null && GetTabForBox(box) == GachaPurchasePresentation.GachaTab.SPECIAL)\n\t\t\t{\n\t\t\t\treturn new List<GameStoreItem>();\n\t\t\t}\n\t\t\tList<GameStoreItem> itemsForCategory = Hub.Instance.GameStoreManager.GetItemsForCategory(ModelConfig.GameStoreGachaCategory);\n\t\t\treturn GetGachaStoreItems(box, itemsForCategory);\n\t\t}",
               "P_GACHA_SPECIAL_OWNED_ONLY hide unowned bot-shop items from Special tab")
    replace_in(main, "EB/UI/Gacha/TFormGachaPurchaseItem.cs",
               "\t\tprivate void SetupEnergonCost()\n\t\t{\n\t\t\tif ((_config.tab != GachaPurchasePresentation.GachaTab.CRYSTAL && _config.tab != GachaPurchasePresentation.GachaTab.SPECIAL) || !(shardContainer != null) || shardContainer.activeSelf || _config.gachaGameStoreItems.IsNullOrEmpty())",
               "\t\tprivate void SetupEnergonCost()\n\t\t{\n\t\t\tif (_config.tab != GachaPurchasePresentation.GachaTab.CRYSTAL || !(shardContainer != null) || shardContainer.activeSelf || _config.gachaGameStoreItems.IsNullOrEmpty())",
               "P_GACHA_SPECIAL_OWNED_ONLY_UI omit shard-style currency cost label on Special tab")
    # P_BOT_SHOP: Repurpose the unused "shld" (Shields) store tab into the daily-rotating Bot Crystals shop ("机器人").
    replace_in(main, "EB/UI/StoreScreen/ShieldTabData.cs",
               r"(?P<ind>\t+)public override string ctaLabel => \"ID_UI_SHIELD_CTA_TITLE\";\n\n(?P=ind)public override string ctaButtonLabel => \"ID_UI_SHIELD_CTA_BUTTON\";\n\n(?P=ind)public override string emptyCategoryLabel => Localizer\.Format\(\"ID_UI_STORE_EMPTY_CATEGORY\", Localizer\.GetString\(\"ID_UI_SHLD_TITLE\"\)\);\n\n(?P=ind)public override bool isLocked => !PVPRaidFlow\.IsUnlocked\(\);",
               r'\g<ind>public override string ctaLabel => string.Empty;\n\n\g<ind>public override string ctaButtonLabel => string.Empty;\n\n\g<ind>public override string emptyCategoryLabel => "暂无轮换商品";\n\n\g<ind>public override bool isLocked => false;',
               "P_BOT_SHOP_1 unlock shld store tab for rotating bot crystals shop", regex=True)
    replace_in(main, "EB/UI/StoreScreen/ShieldTabData.cs",
               r"(?P<ind>\t+)public override void OnCTAClicked\(\)\n(?P=ind)\{\n(?P=ind)\tWindowManager\.WindowInitInfo windowInitInfo = new WindowManager\.WindowInitInfo\(\);\n(?P=ind)\tTransformersInventoryScreenPresentation\.InitParameters initParameters = new TransformersInventoryScreenPresentation\.InitParameters\(\);\n(?P=ind)\tinitParameters\.InitialTab = \"ITEMS\";\n(?P=ind)\twindowInitInfo\.data = initParameters;\n(?P=ind)\tWindowManager\.Instance\.Open\(FuseWindowLayer\.Screen, \"InventoryScreen\", windowInitInfo\);\n(?P=ind)\}",
               r'\g<ind>public override void OnCTAClicked()\n\g<ind>{\n\g<ind>\tFlowManager.Instance.PushFlow(new GachaFlow("store"));\n\g<ind>}',
               "P_BOT_SHOP_2 route shld tab CTA to Crystal Vault", regex=True)
    replace_in(main, "CustomStoreScreenPresentation.cs",
               "\t\tdefault:\n\t\t{\n\t\t\tint num;\n\t\t\tif (num == 1)",
               "\t\tdefault:\n\t\t{\n\t\t\tint num = 0;\n\t\t\tif (num == 1)",
               "P_BOT_SHOP_3b initialize unassigned ILSpy local num in CustomStoreScreenPresentation")
    replace_in(main, "CustomStoreScreenPresentation.cs",
               "\t\tfor (int num = 0; num < _tformTabsContainer.Tabs.Length; num++)\n\t\t{\n",
               "\t\tfor (int num = 0; num < _tformTabsContainer.Tabs.Length; num++)\n\t\t{\n\t\t\tif (_tformTabsContainer.Tabs[num].tabId == \"shld\")\n\t\t\t{\n\t\t\t\tUILabel[] shldLabels = _tformTabsContainer.Tabs[num].GetComponentsInChildren<UILabel>(includeInactive: true);\n\t\t\t\tfor (int sl = 0; sl < shldLabels.Length; sl++)\n\t\t\t\t{\n\t\t\t\t\tif (shldLabels[sl] != null && shldLabels[sl].gameObject.name.IndexOf(\"Badge\", System.StringComparison.OrdinalIgnoreCase) < 0 && shldLabels[sl].gameObject.name.IndexOf(\"Count\", System.StringComparison.OrdinalIgnoreCase) < 0)\n\t\t\t\t\t{\n\t\t\t\t\t\tshldLabels[sl].text = \"机器人\";\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n",
               "P_BOT_SHOP_3 rename shld store tab label to 机器人")
    # P_SHOWCASE: Bot moveset showcase mode in CharacterDetailScreen (see docs/BOT_SHOWCASE_DESIGN.md)
    replace_in(main, "CharacterDetailScreen.cs",
               "\t\tSetupActiveBoostGrid();\n\t\tStartCoroutine(AlignWindowElements(",
               "\t\tSetupActiveBoostGrid();\n\t\tTftfBotShowcase.OnWindowEnter(this, _heroData, _actorLoader, _loadingSpinner);\n\t\tStartCoroutine(AlignWindowElements(",
               "P_SHOWCASE_1 attach TftfBotShowcase on CharacterDetailScreen.WindowEnter")
    replace_in(main, "CharacterDetailScreen.cs",
               "\tprivate void refreshData(HeroData newHero)\n\t{\n",
               "\tprivate void refreshData(HeroData newHero)\n\t{\n\t\tTftfBotShowcase.OnCharacterSwitching(this);\n",
               "P_SHOWCASE_2 release fight model when switching characters in showcase")
    replace_in(main, "CharacterDetailScreen.cs",
               r"\t\t\t\t\t\t\tif \(_swapingActor\)\n\t\t\t\t\t\t\t\{\n\t\t\t\t\t\t\t\t_swapingActor = false;\n\t\t\t\t\t\t\t\tStartCoroutine\(TweenCamera\((?:base\.)?_actorLoader\.relPosition\.transform, GetNewCameraPosition\(\)\)\);\n\t\t\t\t\t\t\t\}\n\t\t\t\t\t\t\telse\n\t\t\t\t\t\t\t\{\n\t\t\t\t\t\t\t\t(?:base\.)?_actorLoader\.relPosition\.transform\.position = GetNewCameraPosition\(\);\n\t\t\t\t\t\t\t\}",
               "\t\t\t\t\t\t\tVector3 showcaseCamPos = GetNewCameraPosition();\n\t\t\t\t\t\t\tif (_swapingActor)\n\t\t\t\t\t\t\t{\n\t\t\t\t\t\t\t\t_swapingActor = false;\n\t\t\t\t\t\t\t\tif (!TftfBotShowcase.IsActiveFor(this))\n\t\t\t\t\t\t\t\t{\n\t\t\t\t\t\t\t\t\tStartCoroutine(TweenCamera(base._actorLoader.relPosition.transform, showcaseCamPos));\n\t\t\t\t\t\t\t\t}\n\t\t\t\t\t\t\t}\n\t\t\t\t\t\t\telse if (!TftfBotShowcase.IsActiveFor(this))\n\t\t\t\t\t\t\t{\n\t\t\t\t\t\t\t\tbase._actorLoader.relPosition.transform.position = showcaseCamPos;\n\t\t\t\t\t\t\t}\n\t\t\t\t\t\t\tTftfBotShowcase.OnCharacterLoaded(this, _heroData, base._actorLoader, _character, _loadingSpinner, showcaseCamPos);",
               "P_SHOWCASE_3 notify TftfBotShowcase when character loads", regex=True)
    replace_in(main, "CharacterDetailScreen.cs",
               "\tpublic override void OnBackClicked()\n\t{\n",
               "\tpublic override void OnBackClicked()\n\t{\n\t\tif (TftfBotShowcase.HandleBack(this))\n\t\t{\n\t\t\treturn;\n\t\t}\n",
               "P_SHOWCASE_4 intercept back button to exit showcase mode first")
    replace_in(main, "CharacterDetailScreen.cs",
               "\tpublic override void WindowExit()\n\t{\n",
               "\tpublic override void WindowExit()\n\t{\n\t\tTftfBotShowcase.Cleanup(this);\n",
               "P_SHOWCASE_5 cleanup showcase fight model on WindowExit")
    replace_in(main, "CharacterDetailScreen.cs",
               "\tprivate void UnuseCharacter()\n\t{\n",
               "\tprivate void UnuseCharacter()\n\t{\n\t\tTftfBotShowcase.Cleanup(this);\n",
               "P_SHOWCASE_6 cleanup showcase fight model on UnuseCharacter")
    replace_in(main, "CharacterDetailScreen.cs",
               "\tprivate IEnumerator AutoRotateCharacter()\n\t{\n\t\twhile (_character != null)\n\t\t{\n",
               "\tprivate IEnumerator AutoRotateCharacter()\n\t{\n\t\twhile (_character != null)\n\t\t{\n\t\t\tif (TftfBotShowcase.IsRotationLocked(this))\n\t\t\t{\n\t\t\t\tyield return 1;\n\t\t\t\tcontinue;\n\t\t\t}\n",
               "P_SHOWCASE_7 pause auto-rotate while showcase mode is active")
    replace_in(main, "CharacterDetailScreen.cs",
               "\tprivate void OnDragCharacterRotator(GameObject go, Vector2 delta)\n\t{\n",
               "\tprivate void OnDragCharacterRotator(GameObject go, Vector2 delta)\n\t{\n\t\tif (TftfBotShowcase.HandleDragRotate(this, delta, CharacterRotatorSpeedFactor))\n\t\t{\n\t\t\t_manualDraggingCharacter = true;\n\t\t\treturn;\n\t\t}\n",
               "P_SHOWCASE_8 redirect drag rotation to showcase fight model")
    replace_in(main, "EB/MoveEditor/MoveSequencer.cs",
               r"(?m)^(?P<ind>\t+)public bool ShowDebug \{ get; set; \}$",
               r'\g<ind>public bool ShowDebug { get; set; }\n\n\g<ind>public bool ShowcaseMode;\n\n\g<ind>private static bool IsShowcaseAllowedEvent(MoveEvent ev)\n\g<ind>{\n\g<ind>\tif (ev == null) return false;\n\g<ind>\tswitch (ev.GetType().Name)\n\g<ind>\t{\n\g<ind>\tcase "PropMoveEvent":\n\g<ind>\tcase "PropInstanceMoveEvent":\n\g<ind>\tcase "PropScaleMoveEvent":\n\g<ind>\tcase "PlayPropAnimatorStateMoveEvent":\n\g<ind>\tcase "PlayLegacyAnimationMoveEvent":\n\g<ind>\tcase "ResetPropsMoveEvent":\n\g<ind>\tcase "PlayerVisibilityMoveEvent":\n\g<ind>\tcase "FadeContactShadowMoveEvent":\n\g<ind>\tcase "ParticleMoveEvent":\n\g<ind>\tcase "RBParticleMoveEvent":\n\g<ind>\tcase "TrailMoveEvent":\n\g<ind>\tcase "LightMoveEvent":\n\g<ind>\tcase "PrefabMoveEvent":\n\g<ind>\tcase "CharacterAudioMoveEvent":\n\g<ind>\tcase "PlayAudioMoveEvent":\n\g<ind>\tcase "ProjectileAudioMoveEvent":\n\g<ind>\tcase "TransformMoveEvent":\n\g<ind>\tcase "ProjectileMoveEvent":\n\g<ind>\tcase "GrenadeMoveEvent":\n\g<ind>\t\treturn true;\n\g<ind>\tdefault:\n\g<ind>\t\treturn false;\n\g<ind>\t}\n\g<ind>}',
               "P_SHOWCASE_9a add ShowcaseMode and visual/audio event whitelist to MoveSequencer", regex=True)
    replace_in(main, "EB/MoveEditor/MoveSequencer.cs",
               r"(?m)^(?P<ind>\t+)MoveEvent moveEvent = move\.Events\[i\];$",
               r"\g<ind>MoveEvent moveEvent = move.Events[i];\n\g<ind>if (ShowcaseMode && !IsShowcaseAllowedEvent(moveEvent))\n\g<ind>{\n\g<ind>\tcontinue;\n\g<ind>}",
               "P_SHOWCASE_9b skip non-showcase MoveEvents in MoveSequencer.EnterMove", regex=True)
    replace_in(main, "EB/MoveEditor/MoveSequencer.cs",
               r"(?m)^(?P<ind>\t+)MoveEvent moveEvent = value\.MoveEvent;\n(?P<ind2>\t+)switch \(ShouldStartEvent\(",
               r"\g<ind>MoveEvent moveEvent = value.MoveEvent;\n\g<ind>if (ShowcaseMode && !IsShowcaseAllowedEvent(moveEvent))\n\g<ind>{\n\g<ind>\tkActiveMoveEventPool.Recycle(value);\n\g<ind>\tqueuedEvents.Remove(linkedListNode);\n\g<ind>\tlinkedListNode = next;\n\g<ind>\tcontinue;\n\g<ind>}\n\g<ind2>switch (ShouldStartEvent(",
               "P_SHOWCASE_9c skip non-showcase MoveEvents in MoveSequencer.UpdateQueuedEvents", regex=True)
    replace_in(main, "TransformMoveEvent.cs",
               "\tprivate PlayerController _player;\n",
               "\tprivate PlayerController _player;\n\n\tprivate PropsController _propsController;\n",
               "P_SHOWCASE_10a add _propsController fallback field to TransformMoveEvent")
    replace_in(main, "TransformMoveEvent.cs",
               "\t\t\tif (_player == null)\n\t\t\t{\n\t\t\t\t_player = owner.transform.root.GetComponent<PlayerController>();\n\t\t\t}",
               "\t\t\tif (_player == null)\n\t\t\t{\n\t\t\t\t_player = owner.transform.root.GetComponent<PlayerController>();\n\t\t\t}\n\t\t\t_propsController = owner.GetComponent<PropsController>();\n\t\t\tif (_propsController == null)\n\t\t\t{\n\t\t\t\t_propsController = owner.transform.root.GetComponent<PropsController>();\n\t\t\t}",
               "P_SHOWCASE_10b cache PropsController in TransformMoveEvent.SetupOwner")
    replace_in(main, "TransformMoveEvent.cs",
               "\tpublic override void SetEnabled(bool enable, SequencerMode mode)\n\t{\n\t\tif (_player != null)\n\t\t{\n\t\t\t_player.Transform(enable, State);\n\t\t}\n\t}",
               "\tpublic override void SetEnabled(bool enable, SequencerMode mode)\n\t{\n\t\tif (_player != null && _player.enabled)\n\t\t{\n\t\t\t_player.Transform(enable, State);\n\t\t}\n\t\telse if (_propsController != null)\n\t\t{\n\t\t\t_propsController.SetActive(\"transformed\", enable, this);\n\t\t\t_propsController.SetActive(\"character_model\", !enable, this);\n\t\t}\n\t}",
               "P_SHOWCASE_10c fallback to PropsController vehicle swap in showcase mode")
    replace_in(main, "ProjectileMoveEvent.cs",
               "\t\tif (Player != null)\n\t\t{\n\t\t\tPlayer.AddIntStat(PlayerController.PlayerStatsConstants.HitEventsSkipped[HitData.AttackLevel]);\n\t\t}",
               "\t\tif (Player != null && Player.enabled)\n\t\t{\n\t\t\tPlayer.AddIntStat(PlayerController.PlayerStatsConstants.HitEventsSkipped[HitData.AttackLevel]);\n\t\t}",
               "P_SHOWCASE_11a guard disabled PlayerController in ProjectileMoveEvent.OnEnterMove")
    replace_in(main, "ProjectileMoveEvent.cs",
               "\t\t\tHitData hitData = HitData.Copy();\n\t\t\tFireProjectile(hitData, inputFrame, gameObject.transform.eulerAngles.x);\n\t\t\tif (Player != null)\n\t\t\t{\n\t\t\t\tPlayer.RemovePlayerFlag(PlayerController.PlayerFlags.AttackStartup);\n\t\t\t\tPlayer.UpdatePlayerFlagsForLastHit(hitData);\n\t\t\t\tPlayer.AddIntStat(PlayerController.PlayerStatsConstants.HitEventsSkipped[hitData.AttackLevel], -1);\n\t\t\t}",
               "\t\t\tHitData hitData = HitData.Copy();\n\t\t\tbool isShowcaseFire = (target != null && target.ShowcaseMode) || Player == null || !Player.enabled;\n\t\t\tif (isShowcaseFire)\n\t\t\t{\n\t\t\t\tif (_projectile != null)\n\t\t\t\t{\n\t\t\t\t\t_projectile.Fire(ID, Speed, null, hitData, DetectionInfo, inputFrame, (!OverrideForwardVector) ? 0f : gameObject.transform.eulerAngles.x, OverrideFireMove, OverrideExplodeMove);\n\t\t\t\t\tif (Duration > 0f) { _instance = null; _projectile = null; }\n\t\t\t\t}\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\tFireProjectile(hitData, inputFrame, gameObject.transform.eulerAngles.x);\n\t\t\t\tPlayer.RemovePlayerFlag(PlayerController.PlayerFlags.AttackStartup);\n\t\t\t\tPlayer.UpdatePlayerFlagsForLastHit(hitData);\n\t\t\t\tPlayer.AddIntStat(PlayerController.PlayerStatsConstants.HitEventsSkipped[hitData.AttackLevel], -1);\n\t\t\t}",
               "P_SHOWCASE_11b fire ownerless showcase projectile without touching combat PlayerController")
    replace_in(main, "Projectile.cs",
               "\tprivate bool _flagForRecycle;\n",
               "\tprivate bool _flagForRecycle;\n\n\tprivate bool _showcaseMode;\n\n\tprivate float _showcaseElapsed;\n\n\tprivate Vector3 _showcaseStartPos;\n",
               "P_SHOWCASE_12a add showcase flight state fields to Projectile")
    replace_in(main, "Projectile.cs",
               "\t\t_pitch = pitch;\n\t\t_spawnTimeStamp = Simulation.Instance.Time;",
               "\t\t_pitch = pitch;\n\t\t_showcaseMode = (owner == null);\n\t\t_showcaseElapsed = 0f;\n\t\t_showcaseStartPos = transform.position;\n\t\t_spawnTimeStamp = ((Simulation.Instance != null) ? Simulation.Instance.Time : UnityEngine.Time.time);",
               "P_SHOWCASE_12b guard Simulation.Instance and init showcase flight in Projectile.Fire")
    replace_in(main, "Projectile.cs",
               "\t\tBattleArbiter.Instance.RegisterProjectile(_owner.Id, this);\n\t\tIgnorePlayer = false;",
               "\t\tif (!_showcaseMode && _owner != null && BattleArbiter.Instance != null)\n\t\t{\n\t\t\tBattleArbiter.Instance.RegisterProjectile(_owner.Id, this);\n\t\t}\n\t\telse if (_showcaseMode && _moveSequencer != null)\n\t\t{\n\t\t\t_moveSequencer.ShowcaseMode = true;\n\t\t}\n\t\tIgnorePlayer = _showcaseMode;",
               "P_SHOWCASE_12c skip BattleArbiter registration for showcase projectiles")
    replace_in(main, "Projectile.cs",
               "\t\tif (_owner != null)\n\t\t{\n\t\t\tBattleArbiter.Instance.DisarmProjectile(_owner.Id, this);\n\t\t}",
               "\t\tif (_owner != null && BattleArbiter.Instance != null)\n\t\t{\n\t\t\tBattleArbiter.Instance.DisarmProjectile(_owner.Id, this);\n\t\t}",
               "P_SHOWCASE_12d guard BattleArbiter.Instance in Projectile.Explode")
    replace_in(main, "Projectile.cs",
               r"\tprivate void Recycle\(\)\n\t\{\n\t\t_spawnTimeStamp = 0f;\n\t\tIgnorePlayer = true;\n\t\tBattleArbiter\.Instance\.UnregisterProjectile\(this\);\n\t\tObjectPool pool = ObjectPoolManager\.Instance\.GetPool\(_name\);\n\t\tpool\.Recycle\((?:base\.)?gameObject\);\n\t\t(?:base\.)?gameObject\.SetActive\(value: false\);\n\t\}",
               "\tprivate void Recycle()\n\t{\n\t\t_spawnTimeStamp = 0f;\n\t\t_showcaseMode = false;\n\t\tIgnorePlayer = true;\n\t\tif (BattleArbiter.Instance != null)\n\t\t{\n\t\t\tBattleArbiter.Instance.UnregisterProjectile(this);\n\t\t}\n\t\tObjectPool pool = ((ObjectPoolManager.Instance != null) ? ObjectPoolManager.Instance.GetPool(_name) : null);\n\t\tif (pool != null)\n\t\t{\n\t\t\tpool.Recycle(gameObject);\n\t\t}\n\t\tgameObject.SetActive(value: false);\n\t}\n\n\tprivate void Update()\n\t{\n\t\tif (!_showcaseMode)\n\t\t{\n\t\t\treturn;\n\t\t}\n\t\tfloat dt = UnityEngine.Time.deltaTime * TftfBotShowcase.GlobalSpeedScale;\n\t\tif (dt <= 0f)\n\t\t{\n\t\t\treturn;\n\t\t}\n\t\t_showcaseElapsed += dt;\n\t\tif (_flagForRecycle)\n\t\t{\n\t\t\tif (_moveSequencer == null || !_moveSequencer.IsActive())\n\t\t\t{\n\t\t\t\tRecycle();\n\t\t\t}\n\t\t\treturn;\n\t\t}\n\t\tUpdatePosition(dt);\n\t\tif (_showcaseElapsed >= 1.35f || Vector3.SqrMagnitude(transform.position - _showcaseStartPos) >= 1225f)\n\t\t{\n\t\t\tExplode();\n\t\t}\n\t}",
               "P_SHOWCASE_12e safe Recycle and straight-line showcase Update for Projectile", regex=True)
    replace_in(main, "Projectile.cs",
               "\t\t_flagForRecycle = false;\n\t}",
               "\t\t_flagForRecycle = false;\n\t\t_showcaseMode = false;\n\t\t_showcaseElapsed = 0f;\n\t}",
               "P_SHOWCASE_12f reset showcase state on Projectile.OnDisable")
    # P_QUEST_MAP_TITLE: Show localized quest name in top-right of QuestboardHud
    replace_in(main, "QuestboardHud.cs",
               "\tprivate void Refresh()\n\t{\n",
               "\tprivate void Refresh()\n\t{\n\t\tTftfQuestTitleHud.Show(this, _config);\n",
               "P_QUEST_MAP_TITLE_1 display quest title on QuestboardHud.Refresh")
    replace_in(main, "QuestboardHud.cs",
               "\tpublic override void WindowExit()\n\t{\n",
               "\tpublic override void WindowExit()\n\t{\n\t\tTftfQuestTitleHud.Hide(this);\n",
               "P_QUEST_MAP_TITLE_2 hide quest title on QuestboardHud.WindowExit")
    # P_PERFECT_VICTORY: Show golden "完美" / "PERFECT" on flawless win (HitsReceived == 0)
    replace_in(main, "FightResultsPopupPresentation.cs",
               "\t\tif (_model.FightResults.IsWin)\n\t\t{\n\t\t\tResultsMessage.text = Localizer.GetString(\"ID_UI_FIGHTRESULTS_WINMESSAGE\");\n\t\t\tResultsMessage.gradientBottom = WinTitleColor;\n\t\t}",
               "\t\tif (_model.FightResults.IsWin)\n\t\t{\n\t\t\tif (_model.FightResults.HitsReceived == 0 && _model.FightResults.SuccessfulHits > 0)\n\t\t\t{\n\t\t\t\tstring lang = EB.Localizer.Current.ToString();\n\t\t\t\tResultsMessage.text = ((lang.IndexOf(\"Chinese\", System.StringComparison.OrdinalIgnoreCase) >= 0) ? \"完美\" : \"PERFECT\");\n\t\t\t\tResultsMessage.gradientBottom = new Color(1f, 0.82f, 0.16f);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\tResultsMessage.text = Localizer.GetString(\"ID_UI_FIGHTRESULTS_WINMESSAGE\");\n\t\t\t\tResultsMessage.gradientBottom = WinTitleColor;\n\t\t\t}\n\t\t}",
               "P_PERFECT_VICTORY show golden PERFECT banner on flawless win")
    # P_FAST_DEFEAT: Fix 3s ServerCommunication blocker leak on quit/instant defeat and speed up KO/defeat outro
    replace_in(main, "FightFlow.cs",
               "\t\tbool showBlocker = true;\n"
               "\t\tbool blockerReady = false;\n"
               "\t\tEB.Action action = delegate\n"
               "\t\t{\n"
               "\t\t\tif (blockerReady)\n"
               "\t\t\t{\n"
               "\t\t\t\tBusyBlockerManager.Instance.RemoveBlocker(FuseBlockerFlag.ServerCommunication);\n"
               "\t\t\t}\n"
               "\t\t\tshowBlocker = false;\n"
               "\t\t\tcompleted.SafeInvoke();\n"
               "\t\t};\n"
               "\t\tBusyBlockerManager.Instance.AddBlocker(FuseBlockerFlag.ServerCommunication, delegate\n"
               "\t\t{\n"
               "\t\t\tblockerReady = true;\n"
               "\t\t\tif (!showBlocker)\n"
               "\t\t\t{\n"
               "\t\t\t\tBusyBlockerManager.Instance.RemoveBlocker(FuseBlockerFlag.ServerCommunication);\n"
               "\t\t\t}\n"
               "\t\t});",
               "\t\tEB.Action action = delegate\n"
               "\t\t{\n"
               "\t\t\tBusyBlockerManager.Instance.RemoveBlocker(FuseBlockerFlag.ServerCommunication);\n"
               "\t\t\tcompleted.SafeInvoke();\n"
               "\t\t};\n"
               "\t\tBusyBlockerManager.Instance.AddBlocker(FuseBlockerFlag.ServerCommunication);",
               "P_FAST_DEFEAT_1 always clear ServerCommunication blocker on fight resolve")
    replace_in(main, "BattleArbiterWaitForKnockoutState.cs",
               "\t\tbool dead = false;\n"
               "\t\twhile (!dead)\n"
               "\t\t{\n"
               "\t\t\tif (base.StateMachine != null)\n"
               "\t\t\t{\n"
               "\t\t\t\t_timeSinceLastHit += UnityEngine.Time.deltaTime;\n"
               "\t\t\t\tif (_timeSinceLastHit >= 2f)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tfor (int i = 0; i < 2; i++)\n"
               "\t\t\t\t\t{\n"
               "\t\t\t\t\t\tPlayerController fighter = base.StateMachine.GetFighter(i);\n"
               "\t\t\t\t\t\tif (fighter != null && fighter.IsHealthDepleted && !fighter.IsDead)\n"
               "\t\t\t\t\t\t{\n"
               "\t\t\t\t\t\t\tfighter.SwitchState(\"Dead\");\n"
               "\t\t\t\t\t\t}\n"
               "\t\t\t\t\t}\n"
               "\t\t\t\t}\n"
               "\t\t\t\tfor (int j = 0; j < 2; j++)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tPlayerController fighter2 = base.StateMachine.GetFighter(j);\n"
               "\t\t\t\t\tif (fighter2 != null && fighter2.IsDead)\n"
               "\t\t\t\t\t{\n"
               "\t\t\t\t\t\tdead = true;\n"
               "\t\t\t\t\t\tbreak;\n"
               "\t\t\t\t\t}\n"
               "\t\t\t\t}\n"
               "\t\t\t}\n"
               "\t\t\tyield return null;\n"
               "\t\t}\n"
               "\t\tyield return new WaitForSeconds(1.25f);\n"
               "\t\twhile (!_knockoutOverlayClosed)\n"
               "\t\t{\n"
               "\t\t\tyield return null;\n"
               "\t\t}",
               "\t\tbool isWin = base.StateMachine != null && base.StateMachine.FightResultData != null && base.StateMachine.FightResultData.IsWin;\n"
               "\t\tfloat autoTimeout = (isWin ? 2f : 0.8f);\n"
               "\t\tfloat delayAfterDeath = (isWin ? 1.25f : 0.35f);\n"
               "\t\tbool dead = false;\n"
               "\t\twhile (!dead)\n"
               "\t\t{\n"
               "\t\t\tif (base.StateMachine != null)\n"
               "\t\t\t{\n"
               "\t\t\t\t_timeSinceLastHit += UnityEngine.Time.deltaTime;\n"
               "\t\t\t\tif (_timeSinceLastHit >= autoTimeout)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tfor (int i = 0; i < 2; i++)\n"
               "\t\t\t\t\t{\n"
               "\t\t\t\t\t\tPlayerController fighter = base.StateMachine.GetFighter(i);\n"
               "\t\t\t\t\t\tif (fighter != null && fighter.IsHealthDepleted && !fighter.IsDead)\n"
               "\t\t\t\t\t\t{\n"
               "\t\t\t\t\t\t\tfighter.SwitchState(\"Dead\");\n"
               "\t\t\t\t\t\t}\n"
               "\t\t\t\t\t}\n"
               "\t\t\t\t}\n"
               "\t\t\t\tfor (int j = 0; j < 2; j++)\n"
               "\t\t\t\t{\n"
               "\t\t\t\t\tPlayerController fighter2 = base.StateMachine.GetFighter(j);\n"
               "\t\t\t\t\tif (fighter2 != null && fighter2.IsDead)\n"
               "\t\t\t\t\t{\n"
               "\t\t\t\t\t\tdead = true;\n"
               "\t\t\t\t\t\tbreak;\n"
               "\t\t\t\t\t}\n"
               "\t\t\t\t}\n"
               "\t\t\t}\n"
               "\t\t\tyield return null;\n"
               "\t\t}\n"
               "\t\tyield return new WaitForSeconds(delayAfterDeath);\n"
               "\t\tif (!isWin)\n"
               "\t\t{\n"
               "\t\t\tif (base.StateMachine != null && base.StateMachine.HudScreen != null)\n"
               "\t\t\t{\n"
               "\t\t\t\tbase.StateMachine.HudScreen.StopOverlay(HudOverlaysController.OverlayName.KnockoutLoss);\n"
               "\t\t\t}\n"
               "\t\t\t_knockoutOverlayClosed = true;\n"
               "\t\t}\n"
               "\t\twhile (!_knockoutOverlayClosed)\n"
               "\t\t{\n"
               "\t\t\tyield return null;\n"
               "\t\t}",
               "P_FAST_DEFEAT_2 shorten KO timeout/delay and skip lingering loss overlay")
    replace_in(main, "BattleArbiterOutroState.cs",
               "\t\tif (base.StateMachine.FightData.OnFightComplete != null)\n\t\t{\n\t\t\tBusyBlockerManager.Instance.AddBlocker(FuseBlockerFlag.ServerCommunication);",
               "\t\tif (base.StateMachine.FightData.OnFightComplete != null && !base.StateMachine.FightResultsResolved)\n\t\t{\n\t\t\tBusyBlockerManager.Instance.AddBlocker(FuseBlockerFlag.ServerCommunication);",
               "P_FAST_DEFEAT_3 skip ServerCommunication blocker when fight already resolved")
    # P_DIALOGUE_ALIAS + P_ODR_SYNC_EXTRACT: Fix nemesis_p/scorponok_bw dialogue bust aliases and
    # synchronously extract small raw ODR images (<=4MB) atomically so Texture2D.LoadImage never reads
    # a half-written PNG (which caused Unity's 8x8 red '?' error texture on first encounter).
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               r"(?P<ind>\t+)string museumRaw = TftfMuseumOverlay\.TryResolveRawFile\(relativeFilePath\);",
               r'\g<ind>if (!string.IsNullOrEmpty(relativeFilePath))\n\g<ind>{\n\g<ind>\tif (relativeFilePath.IndexOf("dialogue/nemesis_p", StringComparison.OrdinalIgnoreCase) >= 0) relativeFilePath = relativeFilePath.Replace("nemesis_p", "nemesis_gs");\n\g<ind>\telse if (relativeFilePath.IndexOf("dialogue/scorponok_bw", StringComparison.OrdinalIgnoreCase) >= 0) relativeFilePath = relativeFilePath.Replace("scorponok_bw", "scorpo_bw");\n\g<ind>}\n\g<ind>string museumRaw = TftfMuseumOverlay.TryResolveRawFile(relativeFilePath);',
               "P_DIALOGUE_ALIAS map nemesis_p and scorponok_bw dialogue portraits to 9.2.0 WAD names", regex=True)
    replace_in(fp, "EB/Sparx/ODRManager.cs",
               r"(?P<ind>\t+)if \(!fileInfo\.Exists \|\| fileInfo\.Length != rawData\.Size\)\n(?P<ind2>\t+)\{\n(?P<body1>[^\n]*\n)(?P<ind3>\t+)(?:base\.)?StartCoroutine\((?:this\.)?OpenWad\((?P<wad>[A-Za-z_]\w*)\.DownloadedFile,",
               r'\g<ind>if (!fileInfo.Exists || fileInfo.Length != rawData.Size)\n\g<ind2>{\n\g<ind2>\tbool syncOk = false;\n\g<ind2>\tif (rawData.Offset > 0 && rawData.Size > 0 && rawData.Size <= 4194304 && File.Exists(\g<wad>.DownloadedFile))\n\g<ind2>\t{\n\g<ind2>\t\ttry\n\g<ind2>\t\t{\n\g<ind2>\t\t\tstring dir = Path.GetDirectoryName(result);\n\g<ind2>\t\t\tif (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir)) Directory.CreateDirectory(dir);\n\g<ind2>\t\t\tstring tmp = result + ".tmp";\n\g<ind2>\t\t\tbyte[] buf = new byte[rawData.Size];\n\g<ind2>\t\t\tusing (FileStream fs = new FileStream(\g<wad>.DownloadedFile, FileMode.Open, FileAccess.Read, FileShare.Read))\n\g<ind2>\t\t\t{\n\g<ind2>\t\t\t\tfs.Seek((long)rawData.Offset, SeekOrigin.Begin);\n\g<ind2>\t\t\t\tint got = 0;\n\g<ind2>\t\t\t\twhile (got < buf.Length) { int n = fs.Read(buf, got, buf.Length - got); if (n <= 0) break; got += n; }\n\g<ind2>\t\t\t\tif (got == buf.Length)\n\g<ind2>\t\t\t\t{\n\g<ind2>\t\t\t\t\tFile.WriteAllBytes(tmp, buf);\n\g<ind2>\t\t\t\t\tif (File.Exists(result)) File.Delete(result);\n\g<ind2>\t\t\t\t\tFile.Move(tmp, result);\n\g<ind2>\t\t\t\t\tsyncOk = true;\n\g<ind2>\t\t\t\t}\n\g<ind2>\t\t\t}\n\g<ind2>\t\t}\n\g<ind2>\t\tcatch { }\n\g<ind2>\t}\n\g<ind2>\tif (syncOk) { alreadyCached = true; return result; }\n\g<body1>\g<ind3>StartCoroutine(OpenWad(\g<wad>.DownloadedFile,',
               "P_ODR_SYNC_EXTRACT atomically extract small raw ODR images before TexturePoolManager reads", regex=True)
    # P_DUAL_MODE_HOOKS: Redirect animator state, HasRangedHeavy, and MoveSequencer.EnterMove for
    # dual-mode bots (Blitzwing Tank/Jet, Nautica Phase Ram/Quantum Cannon).
    replace_in(main, "PlayerController.cs",
               r"(?P<ind>\t+)public void PlayAnimatorState\(int hash, float normalizedTime = -1f\)\n(?P<ind2>\t+)\{\n(?P<body1>[\s\S]*?)hash = TryGetOverrideAnimHash\(hash\);",
               r"\g<ind>public void PlayAnimatorState(int hash, float normalizedTime = -1f)\n\g<ind2>{\n\g<body1>hash = TryGetOverrideAnimHash(hash);\n\g<ind2>\thash = UnitySkillBridge.ResolveAnimHash(this, hash);",
               "P_DUAL_MODE_ANIM redirect PlayAnimatorState hash via UnitySkillBridge", regex=True)
    replace_in(main, "GameplayUtils.cs",
               r"(?P<ind>\t+)public static bool HasRangedHeavy\(PlayerController playerController\)\n(?P<ind2>\t+)\{\n",
               r"\g<ind>public static bool HasRangedHeavy(PlayerController playerController)\n\g<ind2>{\n\g<ind2>\tif (UnitySkillBridge.TryResolveHasRangedHeavy(playerController, out var _hrhOverride))\n\g<ind2>\t{\n\g<ind2>\t\treturn _hrhOverride;\n\g<ind2>\t}\n",
               "P_DUAL_MODE_RANGED_HEAVY allow skill-driven HasRangedHeavy override", regex=True)
    replace_in(main, "EB/MoveEditor/MoveSequencer.cs",
               r"(?P<ind>\t+)public void EnterMove\(MoveInfo move, float startTimeOffset = 0f, bool queueAllEvents = true\)\n(?P<ind2>\t+)\{\n(?P<ind3>\t+)if \(move == null\)\n(?P<ind4>\t+)\{\n(?P<ind5>\t+)Debug\.LogWarning\(\"MoveSequencer\.EnterMove\(\) - move is null\"\);\n(?P<ind6>\t+)return;\n(?P<ind7>\t+)\}\n",
               r'\g<ind>public void EnterMove(MoveInfo move, float startTimeOffset = 0f, bool queueAllEvents = true)\n\g<ind2>{\n\g<ind3>if (move == null)\n\g<ind4>{\n\g<ind5>Debug.LogWarning("MoveSequencer.EnterMove() - move is null");\n\g<ind6>return;\n\g<ind7>}\n\g<ind3>string _swapMoveName = UnitySkillBridge.ResolveEnterMoveName(this, move._name);\n\g<ind3>if (!string.IsNullOrEmpty(_swapMoveName))\n\g<ind3>{\n\g<ind3>\tif (GetMoveFromMoveSet(_swapMoveName, out var _swapMove) && _swapMove != null)\n\g<ind3>\t{\n\g<ind3>\t\tmove = _swapMove;\n\g<ind3>\t}\n\g<ind3>\telse if (_moveSet != null)\n\g<ind3>\t{\n\g<ind3>\t\tUnityEngine.TextAsset _donorTa = TftfResources.ResolveDonorMove(base.gameObject.name, _swapMoveName);\n\g<ind3>\t\tif (_donorTa != null)\n\g<ind3>\t\t{\n\g<ind3>\t\t\tMoveInfo _dynMove = new MoveInfo(_swapMoveName, string.Empty, _donorTa);\n\g<ind3>\t\t\t_moveSet._moves.Add(_dynMove);\n\g<ind3>\t\t\t_moveSet.LoadMoves(force: true);\n\g<ind3>\t\t\tif (GetMoveFromMoveSet(_swapMoveName, out _swapMove) && _swapMove != null) move = _swapMove;\n\g<ind3>\t\t}\n\g<ind3>\t}\n\g<ind3>}\n',
               "P_DUAL_MODE_ENTER_MOVE swap MoveInfo on EnterMove via UnitySkillBridge", regex=True)
    # P_BLITZWING_PROPS: Triple-changer dual-prop redirection ("transformed" <-> "transformed_2")
    replace_in(main, "PropsController.cs",
               "\tpublic void SetActive(string propName, bool active, object client)\n\t{\n",
               "\tpublic void SetActive(string propName, bool active, object client)\n\t{\n\t\tif (UnitySkillBridge.HandlePropsSetActive(this, propName, active, client)) return;\n",
               "P_BLITZWING_PROPS_1 redirect Blitzwing transformed prop SetActive to transformed_2 in Jet mode")
    replace_in(main, "PropsController.cs",
               "\tpublic void PlayAnimatorState(string propName, string stateName)\n\t{\n",
               "\tpublic void PlayAnimatorState(string propName, string stateName)\n\t{\n\t\tpropName = UnitySkillBridge.ResolvePropsAnimPropName(this, propName);\n",
               "P_BLITZWING_PROPS_2 redirect Blitzwing transformed PlayAnimatorState to transformed_2 in Jet mode")
    replace_in(main, "PropsController.cs",
               "\tpublic void SetScale(string propName, float factor)\n\t{\n",
               "\tpublic void SetScale(string propName, float factor)\n\t{\n\t\tUnitySkillBridge.HandlePropsSetScale(this, propName, factor);\n\t\tif (propName == \"transformed\") GetProp(\"transformed_2\")?.SetScale(factor);\n",
               "P_BLITZWING_PROPS_3 mirror Blitzwing transformed SetScale onto transformed_2")
    # P_TRIPLE_SHOWCASE: Universal triple-changer frontend alternating transform
    # (Tap 1 -> transformed, Tap 2 -> robot, Tap 3 -> transformed_2, Tap 4 -> robot)
    replace_in(main, "PropsController.cs",
               "\t[SerializeField]\n\tprivate PropDict _props = new PropDict();\n\n\tpublic void Reset(PropInitFlags initFlags)\n\t{\n\t\tDictionary<string, PropData>.Enumerator enumerator = _props.GetEnumerator();\n\t\twhile (enumerator.MoveNext())\n\t\t{\n\t\t\tPropData value = enumerator.Current.Value;\n\t\t\tvalue.Reset(initFlags);\n\t\t}\n\t}",
               "\t[SerializeField]\n\tprivate PropDict _props = new PropDict();\n\n\tprivate int _tripleShowcaseToggle;\n\tprivate bool _tripleShowcaseLifted;\n\tprivate Vector3 _tripleShowcaseBasePos;\n\n\tpublic void Reset(PropInitFlags initFlags)\n\t{\n\t\tDictionary<string, PropData>.Enumerator enumerator = _props.GetEnumerator();\n\t\twhile (enumerator.MoveNext())\n\t\t{\n\t\t\tPropData value = enumerator.Current.Value;\n\t\t\tvalue.Reset(initFlags);\n\t\t}\n\t\tif (initFlags == PropInitFlags.FrontendTransformed)\n\t\t{\n\t\t\tPropData t2 = GetProp(\"transformed_2\");\n\t\t\tif (t2 != null)\n\t\t\t{\n\t\t\t\tif (_tripleShowcaseToggle == 1)\n\t\t\t\t{\n\t\t\t\t\tGetProp(\"transformed\")?.SetActive(active: false, this);\n\t\t\t\t\tt2.SetActive(active: true, this);\n\t\t\t\t\tif (!_tripleShowcaseLifted)\n\t\t\t\t\t{\n\t\t\t\t\t\t_tripleShowcaseBasePos = base.transform.localPosition;\n\t\t\t\t\t\t_tripleShowcaseLifted = true;\n\t\t\t\t\t}\n\t\t\t\t\tfloat liftY = 3.75f;\n\t\t\t\t\tif (t2.Instance != null)\n\t\t\t\t\t{\n\t\t\t\t\t\tRenderer[] rs = t2.Instance.GetComponentsInChildren<Renderer>();\n\t\t\t\t\t\tif (rs != null && rs.Length > 0)\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tBounds b = rs[0].bounds;\n\t\t\t\t\t\t\tfor (int ri = 1; ri < rs.Length; ri++) b.Encapsulate(rs[ri].bounds);\n\t\t\t\t\t\t\tfloat localCenterY = base.transform.InverseTransformPoint(b.center).y;\n\t\t\t\t\t\t\tliftY = Mathf.Clamp(3.75f - localCenterY, 3.2f, 4.5f);\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t\tTweenPosition.Begin(base.gameObject, 0.35f, _tripleShowcaseBasePos + Vector3.up * liftY);\n\t\t\t\t}\n\t\t\t\telse\n\t\t\t\t{\n\t\t\t\t\tt2.SetActive(active: false, this);\n\t\t\t\t\tif (_tripleShowcaseLifted)\n\t\t\t\t\t{\n\t\t\t\t\t\t_tripleShowcaseLifted = false;\n\t\t\t\t\t\tTweenPosition.Begin(base.gameObject, 0.35f, _tripleShowcaseBasePos);\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t\t_tripleShowcaseToggle ^= 1;\n\t\t\t}\n\t\t}\n\t\telse if (initFlags == PropInitFlags.Frontend && _tripleShowcaseLifted)\n\t\t{\n\t\t\t_tripleShowcaseLifted = false;\n\t\t\tTweenPosition.Begin(base.gameObject, 0.35f, _tripleShowcaseBasePos);\n\t\t}\n\t}",
               "P_TRIPLE_SHOWCASE_1 alternate transformed and transformed_2 in frontend showcase")
    replace_in(main, "PropsController.cs",
               "\tpublic void DeInit()\n\t{\n",
               "\tpublic void DeInit()\n\t{\n\t\t_tripleShowcaseToggle = 0;\n\t\t_tripleShowcaseLifted = false;\n",
               "P_TRIPLE_SHOWCASE_2 reset triple showcase toggle on DeInit")
    replace_in(main, "UIPlayerController.cs",
               "\t\t\tif (TransformedHeightOverride > 0f)\n\t\t\t{\n\t\t\t\tTweenPosition.Begin(base.gameObject, 0.5f, Vector3.zero);\n\t\t\t}\n\t\t\tPlayAnimation(AnimStates.TransformExit);",
               "\t\t\tif (TransformedHeightOverride > 0f)\n\t\t\t{\n\t\t\t\tTweenPosition.Begin(base.gameObject, 0.5f, Vector3.zero);\n\t\t\t}\n\t\t\tif (_animator == null || !_animator.HasState(0, AnimStates.TransformExit))\n\t\t\t{\n\t\t\t\tToggleTransformProps(0);\n\t\t\t\t_onTransformComplete.SafeInvoke();\n\t\t\t\t_onTransformComplete = null;\n\t\t\t\tbreak;\n\t\t\t}\n\t\t\tPlayAnimation(AnimStates.TransformExit);",
               "P_UI_TRANSFORM_GUARD_1 release BusyBlocker when TransformExit state missing")
    replace_in(main, "UIPlayerController.cs",
               "\t\t\tif (TransformedHeightOverride > 0f)\n\t\t\t{\n\t\t\t\tTweenPosition.Begin(base.gameObject, 0.5f, Vector3.up * TransformedHeightOverride);\n\t\t\t}\n\t\t\tPlayAnimation(AnimStates.TransformEnter);",
               "\t\t\tif (TransformedHeightOverride > 0f)\n\t\t\t{\n\t\t\t\tTweenPosition.Begin(base.gameObject, 0.5f, Vector3.up * TransformedHeightOverride);\n\t\t\t}\n\t\t\tif (_animator == null || !_animator.HasState(0, AnimStates.TransformEnter))\n\t\t\t{\n\t\t\t\tToggleTransformProps(1);\n\t\t\t\t_onTransformComplete.SafeInvoke();\n\t\t\t\t_onTransformComplete = null;\n\t\t\t\tbreak;\n\t\t\t}\n\t\t\tPlayAnimation(AnimStates.TransformEnter);",
               "P_UI_TRANSFORM_GUARD_2 release BusyBlocker when TransformEnter state missing")
    # P_MASTERY_POINTS_SPENT_FIX: 3.1.0 MasteryUtil.GetTreePointsSpent computed `num` but returned hardcoded 0
    replace_in(main, "MasteryUtil.cs",
               r"(?P<ind>\t+)public static int GetTreePointsSpent\(SkillTree st\)\n(?P<body1>[\s\S]*?num \+= item\.Quantity;\n[\s\S]*?)return 0;",
               r"\g<ind>public static int GetTreePointsSpent(SkillTree st)\n\g<body1>return num;",
               "P_MASTERY_POINTS_SPENT_FIX return accumulated SP in MasteryUtil.GetTreePointsSpent", regex=True)
    # P_MASTERY_GRID_CENTER: center mastery tree horizontally & vertically in wide viewports
    replace_in(main, "MasteriesGrid.cs",
               "\t\tif (_scrollView != null)\n\t\t{\n\t\t\t_scrollView.ResetPosition();",
               "\t\tif (_scrollView != null)\n\t\t{\n\t\t\t_scrollView.contentPivot = UIWidget.Pivot.Center;\n\t\t\t_scrollView.ResetPosition();",
               "P_MASTERY_GRID_CENTER center mastery tree on wide screens")
    # P_RUNTIME_KITBASH: apply Server/data/runtime_kitbash.json donor projectiles/moves/clips in combat init
    replace_in(main, "BattleArbiterInitState.cs",
               "\t\t\t\tyield return base.StateMachine.StartCoroutine(InitCharacter(_fightData.Fighters[i], i, towerData));\n\t\t\t\tBenchmarkManager.GlobalLoadTimer.AddLabel(\"InitCharacter.\" + i, _fightData.Fighters[i].Blueprint.FriendlyName);",
               "\t\t\t\tyield return base.StateMachine.StartCoroutine(InitCharacter(_fightData.Fighters[i], i, towerData));\n\t\t\t\tyield return base.StateMachine.StartCoroutine(TftfRuntimeKitbash.ApplyCoroutine(base.StateMachine.GetFighter(i) != null ? base.StateMachine.GetFighter(i).gameObject : null, _fightData.Fighters[i].Blueprint != null ? _fightData.Fighters[i].Blueprint.ModelID : null));\n\t\t\t\tBenchmarkManager.GlobalLoadTimer.AddLabel(\"InitCharacter.\" + i, _fightData.Fighters[i].Blueprint.FriendlyName);",
               "P_RUNTIME_KITBASH apply runtime kitbash swaps after InitCharacter")
    # P_SP3_RUNTIME_COMPILER: apply Server/data/sp3_scripts/<bot>.json curves/hits/680-FX before SP3 PreInitializeMatinee
    replace_in(main, "BattleArbiterInitState.cs",
               "\t\t\t\t\tTFormMatineeStage stage = BattleArbiterCinematicSpecialState.InitStage(fighter, OldObjectPoolManager.Instance.Use<GameObject>(BattleArbiter.MatineeObjectPoolCategory[fighter.Id], fighter.References.SpecialStagePrefab.name));",
               "\t\t\t\t\tTFormMatineeStage stage = BattleArbiterCinematicSpecialState.InitStage(fighter, OldObjectPoolManager.Instance.Use<GameObject>(BattleArbiter.MatineeObjectPoolCategory[fighter.Id], fighter.References.SpecialStagePrefab.name));\n\t\t\t\t\tyield return base.StateMachine.StartCoroutine(TftfSp3RuntimeCompiler.ApplyCoroutine(stage, _fightData.Fighters[i2].Blueprint != null ? _fightData.Fighters[i2].Blueprint.ModelID : null));",
               "P_SP3_RUNTIME_COMPILER inject SP3 director script before PreInitializeMatinee")
    # P_MIRROR_BEAM_FIX: Restore exact world position/rotation after detaching from negative-scaled
    # enemy bones (Reference.localScale = (-1,1,1)) and conjugate _startChildRotation by Sx in
    # AttachTransform.UpdateAttachment so mirrored bones (already conjugated by Sx) do not get
    # un-mirrored by trailing ReflectRotation (fixes Waspinator S1, Jetfire S2, Kickback S1 P1 beams).
    replace_in(main, "PrefabMoveEvent.cs",
               "\t\t\t\tif (!editMode)\n\t\t\t\t{\n\t\t\t\t\t_instance.transform.parent = null;\n\t\t\t\t\t_instance.transform.localScale = localScale;",
               "\t\t\t\tif (!editMode)\n\t\t\t\t{\n\t\t\t\t\t_instance.transform.parent = null;\n\t\t\t\t\t_instance.transform.localScale = localScale;\n\t\t\t\t\t_instance.transform.position = position;\n\t\t\t\t\t_instance.transform.rotation = rotation;",
               "P_MIRROR_BEAM_FIX preserve exact rotation after detaching from mirrored bone")
    replace_in(main, "EB/Gameplay/AttachTransform.cs",
               "\t\t\t\tVector3 eulerAngles = (_attachment.rotation * _startChildRotation).eulerAngles;\n\t\t\t\teulerAngles.x = (((_lockRotation & LockFlags.X) != 0) ? _startChildWorldAngles.x : eulerAngles.x);\n\t\t\t\teulerAngles.y = (((_lockRotation & LockFlags.Y) != 0) ? _startChildWorldAngles.y : eulerAngles.y);\n\t\t\t\teulerAngles.z = (((_lockRotation & LockFlags.Z) != 0) ? _startChildWorldAngles.z : eulerAngles.z);\n\t\t\t\tbase.transform.eulerAngles = eulerAngles;\n\t\t\t\tif (_flipped)\n\t\t\t\t{",
               "\t\t\t\tbool mirroredBone = _flipped && _reflectionPlane == GameplayUtils.ReflectionPlane.YZ && _attachment.lossyScale.x < 0f;\n\t\t\t\tQuaternion childRot = (mirroredBone ? new Quaternion(_startChildRotation.x, 0f - _startChildRotation.y, 0f - _startChildRotation.z, _startChildRotation.w) : _startChildRotation);\n\t\t\t\tVector3 eulerAngles = (_attachment.rotation * childRot).eulerAngles;\n\t\t\t\teulerAngles.x = (((_lockRotation & LockFlags.X) != 0) ? _startChildWorldAngles.x : eulerAngles.x);\n\t\t\t\teulerAngles.y = (((_lockRotation & LockFlags.Y) != 0) ? _startChildWorldAngles.y : eulerAngles.y);\n\t\t\t\teulerAngles.z = (((_lockRotation & LockFlags.Z) != 0) ? _startChildWorldAngles.z : eulerAngles.z);\n\t\t\t\tbase.transform.eulerAngles = eulerAngles;\n\t\t\t\tif (_flipped && !mirroredBone)\n\t\t\t\t{",
               "P_MIRROR_BEAM_FIX2 conjugate local offset for negative-scaled mirrored bones in AttachTransform")
    # P_GOLD_PAUSE_LEAK: Prevent stale _delayingBreak from freezing top-bar currency updates after BossCard gold collect.
    replace_in(main, "CyclingResource.cs",
               "\t\t\t_currentlyCyclingDisplay = ValidateDisplaySet(_screensDisplayItems[newSet]);\n\t\t\tlastScreen = newSet;\n\t\t\tPauseCoroutine();",
               "\t\t\t_currentlyCyclingDisplay = ValidateDisplaySet(_screensDisplayItems[newSet]);\n\t\t\tlastScreen = newSet;\n\t\t\t_delayingBreak = false;\n\t\t\tPauseCoroutine();",
               "P_GOLD_PAUSE_LEAK1 reset _delayingBreak on screen display set change")
    replace_in(main, "CyclingResource.cs",
               "\t\t\tif (_breakAnim)\n\t\t\t{\n\t\t\t\twhile (_delayingBreak)\n\t\t\t\t{\n\t\t\t\t\tyield return null;\n\t\t\t\t}\n\t\t\t\t_breakAnim = false;\n\t\t\t\tbreak;\n\t\t\t}",
               "\t\t\tif (_breakAnim)\n\t\t\t{\n\t\t\t\tfloat delayTimeout = 5f;\n\t\t\t\twhile (_delayingBreak && delayTimeout > 0f)\n\t\t\t\t{\n\t\t\t\t\tdelayTimeout -= UnityEngine.Time.unscaledDeltaTime;\n\t\t\t\t\tyield return null;\n\t\t\t\t}\n\t\t\t\t_delayingBreak = false;\n\t\t\t\t_breakAnim = false;\n\t\t\t\tbreak;\n\t\t\t}",
               "P_GOLD_PAUSE_LEAK2 add 5s safety timeout to _delayingBreak wait loop")
    replace_in(main, "Quests/Presentation/BossCard.cs",
               "\t\t\tif (screenParent == null)\n\t\t\t{\n\t\t\t\tyield break;\n\t\t\t}\n\t\t\tCamera hudCamera = Util.FindComponentUpwards<Camera>(screenParent);\n\t\t\tGameObject stash = Util.GetObjectExactMatch(screenParent, \"CyclingSoftCurrencies\");\n\t\t\tGameObject icon = Util.GetObjectExactMatch(stash, \"ResourceLabel\");\n\t\t\tif (hudCamera == null || icon == null)\n\t\t\t{\n\t\t\t\tyield break;\n\t\t\t}",
               "\t\t\tif (screenParent == null)\n\t\t\t{\n\t\t\t\tif (TransformersMenuBar.Instance != null)\n\t\t\t\t{\n\t\t\t\t\tTransformersMenuBar.Instance.PauseResumeResourceDisplay(TransformersMenuBar.ResourceDisplayType.Currency, pause: false);\n\t\t\t\t}\n\t\t\t\tyield break;\n\t\t\t}\n\t\t\tCamera hudCamera = Util.FindComponentUpwards<Camera>(screenParent);\n\t\t\tGameObject stash = Util.GetObjectExactMatch(screenParent, \"CyclingSoftCurrencies\");\n\t\t\tGameObject icon = Util.GetObjectExactMatch(stash, \"ResourceLabel\");\n\t\t\tif (hudCamera == null || icon == null)\n\t\t\t{\n\t\t\t\tif (TransformersMenuBar.Instance != null)\n\t\t\t\t{\n\t\t\t\t\tTransformersMenuBar.Instance.PauseResumeResourceDisplay(TransformersMenuBar.ResourceDisplayType.Currency, pause: false);\n\t\t\t\t}\n\t\t\t\tyield break;\n\t\t\t}",
               "P_GOLD_PAUSE_LEAK3 resume top-bar currency display on BossCard.CollectGold early exit")
    # P_GACHA_EXPAND_DEADLOCK: Prevent free-only crystals (0 store items) or missing store-item callbacks
    # from hanging WaitForStoreItems forever and leaking FuseBlockerFlag.UiAnimation.
    replace_in(main, "EB/UI/Gacha/TFormGachaPurchaseItem.cs",
               "\t\tprivate void SetupStoreItems()\n\t\t{\n\t\t\tif (_storeItemsInitialized)\n\t\t\t{\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tint storeItemsReady = 0;",
               "\t\tprivate void SetupStoreItems()\n\t\t{\n\t\t\tif (_storeItemsInitialized)\n\t\t\t{\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tif (_config.gachaGameStoreItems == null || _config.gachaGameStoreItems.Count == 0)\n\t\t\t{\n\t\t\t\t_storeItemsInitialized = true;\n\t\t\t\tif (storeItemAligner != null)\n\t\t\t\t{\n\t\t\t\t\tstoreItemAligner.Reposition();\n\t\t\t\t}\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tint storeItemsReady = 0;",
               "P_GACHA_EXPAND_DEADLOCK1 mark store items initialized when crystal has 0 store items")
    replace_in(main, "EB/UI/Gacha/TFormGachaPurchaseItem.cs",
               "\t\t\t\t\t\t\tstoreItemAligner.alignedObjects.Add(alignedObject);\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t}",
               "\t\t\t\t\t\t\tstoreItemAligner.alignedObjects.Add(alignedObject);\n\t\t\t\t\t\t}\n\t\t\t\t\t\telse\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\tonRefresh.SafeInvoke();\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t\telse\n\t\t\t\t\t{\n\t\t\t\t\t\tonRefresh.SafeInvoke();\n\t\t\t\t\t}\n\t\t\t\t}",
               "P_GACHA_EXPAND_DEADLOCK2 count missing store item prefabs as ready")
    replace_in(main, "EB/UI/Gacha/TFormGachaPurchaseItem.cs",
               "\t\t\t\t\t_featuredPrizes.Add(defaultRedeemerDisplay);\n\t\t\t\t\taction.SafeInvoke();\n\t\t\t\t}\n\t\t\t}",
               "\t\t\t\t\t_featuredPrizes.Add(defaultRedeemerDisplay);\n\t\t\t\t\taction.SafeInvoke();\n\t\t\t\t}\n\t\t\t\telse\n\t\t\t\t{\n\t\t\t\t\taction.SafeInvoke();\n\t\t\t\t}\n\t\t\t}\n\t\t\tif (_config.box.BoxFeaturedPrizes.Count == 0)\n\t\t\t{\n\t\t\t\t_initingItems = false;\n\t\t\t\t_initDoneCallback.SafeInvoke();\n\t\t\t}",
               "P_GACHA_EXPAND_DEADLOCK3 finish featured items setup on empty or fallback prize display")
    replace_in(main, "EB/UI/Gacha/TFormGachaPurchaseItem.cs",
               "\t\tprivate IEnumerator WaitForStoreItems(Action onFinished)\n\t\t{\n\t\t\twhile (!_storeItemsInitialized)\n\t\t\t{\n\t\t\t\tyield return null;\n\t\t\t}\n\t\t\tbannerAligner.Reposition();\n\t\t\t_showItemsTransition.Play(null);\n\t\t\t_expandEndTransition.Play(onFinished);\n\t\t}",
               "\t\tprivate IEnumerator WaitForStoreItems(Action onFinished)\n\t\t{\n\t\t\tfloat waitTimeout = 2f;\n\t\t\twhile (!_storeItemsInitialized && waitTimeout > 0f)\n\t\t\t{\n\t\t\t\twaitTimeout -= UnityEngine.Time.unscaledDeltaTime;\n\t\t\t\tyield return null;\n\t\t\t}\n\t\t\tif (bannerAligner != null)\n\t\t\t{\n\t\t\t\tbannerAligner.Reposition();\n\t\t\t}\n\t\t\tif (_showItemsTransition != null)\n\t\t\t{\n\t\t\t\t_showItemsTransition.Play(null);\n\t\t\t}\n\t\t\tif (_expandEndTransition != null)\n\t\t\t{\n\t\t\t\t_expandEndTransition.Play(onFinished);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\tonFinished.SafeInvoke();\n\t\t\t}\n\t\t}",
               "P_GACHA_EXPAND_DEADLOCK4 add 2s safety timeout and null guards to WaitForStoreItems")
    replace_in(main, "EB/UI/Gacha/TFormGachaStoreItem.cs",
               "\t\t\tif (_config.storeItem == null)\n\t\t\t{\n\t\t\t\tDebug.LogError(\"no store item\");\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tif (_pricing == null)\n\t\t\t{\n\t\t\t\tDebug.LogError(\"Invalid pricing\");\n\t\t\t}\n\t\t\tif (_pricingButton == null)\n\t\t\t{\n\t\t\t\treturn;\n\t\t\t}",
               "\t\t\tif (_config.storeItem == null)\n\t\t\t{\n\t\t\t\tDebug.LogError(\"no store item\");\n\t\t\t\t_config.onRefresh.SafeInvoke();\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tif (_pricing == null)\n\t\t\t{\n\t\t\t\tDebug.LogError(\"Invalid pricing\");\n\t\t\t}\n\t\t\tif (_pricingButton == null)\n\t\t\t{\n\t\t\t\t_config.onRefresh.SafeInvoke();\n\t\t\t\treturn;\n\t\t\t}",
               "P_GACHA_EXPAND_DEADLOCK5 invoke onRefresh on TFormGachaStoreItem early exits")
    # P_SWEEP_BUTTON: Attach "扫荡 (N体力)" button above Begin Quest button on TeamSelectPresentation.
    replace_in(main, "TeamSelectPresentation.cs",
               "\tprivate void InitQuestNameLabel()\n\t{\n\t\t_timerContainer.SafeSetActive(enabled: false);",
               "\tprivate void InitQuestNameLabel()\n\t{\n\t\t_timerContainer.SafeSetActive(enabled: false);\n\t\tif (_beginQuestButton.Instance != null)\n\t\t{\n\t\t\tTftfSweepButton.Attach(this, _beginQuestButton.Instance, _model);\n\t\t}",
               "P_SWEEP_BUTTON attach sweep button above Begin Quest on TeamSelectPresentation")
    # P_QUEST_RESULTS_SWEEP_NULLSAFE: Allow opening native QuestResultsScreen from sweep when no Gameboard ActiveQuest exists.
    replace_in(main, "QuestResultsScreenModel.cs",
               "\tpublic List<RedeemerItem> GetWithHeldChestRewards()\n\t{\n\t\tActiveQuest activeQuest = GameboardManager.Instance.GetActiveQuest();\n\t\treturn activeQuest.withheldChests;\n\t}\n\n\tpublic List<WithHeldItem> GetWithheldChests()\n\t{\n\t\tActiveQuest activeQuest = GameboardManager.Instance.GetActiveQuest();\n\t\tList<WithHeldItem> list = new List<WithHeldItem>();\n\t\tforeach (Action action in activeQuest.actions)",
               "\tpublic List<RedeemerItem> GetWithHeldChestRewards()\n\t{\n\t\tActiveQuest activeQuest = (GameboardManager.Instance != null) ? GameboardManager.Instance.GetActiveQuest() : null;\n\t\treturn (activeQuest != null && activeQuest.withheldChests != null) ? activeQuest.withheldChests : new List<RedeemerItem>();\n\t}\n\n\tpublic List<WithHeldItem> GetWithheldChests()\n\t{\n\t\tActiveQuest activeQuest = (GameboardManager.Instance != null) ? GameboardManager.Instance.GetActiveQuest() : null;\n\t\tList<WithHeldItem> list = new List<WithHeldItem>();\n\t\tif (activeQuest == null || activeQuest.actions == null) return list;\n\t\tforeach (Action action in activeQuest.actions)",
               "P_QUEST_RESULTS_SWEEP_NULLSAFE1 null-guard GetActiveQuest in QuestResultsScreenModel chest getters")
    replace_in(main, "QuestResultsScreenModel.cs",
               "\tpublic Action GetResultByType(Action.Type type)\n\t{\n\t\tif (GameboardManager.Instance == null || GameboardManager.Instance.GetActiveQuest() == null)\n\t\t{\n\t\t\treturn null;\n\t\t}\n\t\tfor (int i = 0; i < _questActions.Count; i++)",
               "\tpublic Action GetResultByType(Action.Type type)\n\t{\n\t\tif (_questActions == null)\n\t\t{\n\t\t\treturn null;\n\t\t}\n\t\tfor (int i = 0; i < _questActions.Count; i++)",
               "P_QUEST_RESULTS_SWEEP_NULLSAFE2 allow GetResultByType without ActiveQuest for sweep results")
    # P_EVO_BLUEPRINT_LOC: Resolve spark/ore names & descriptions via Localizer.GetLocalization (handles zh-CN/zh-Hans).
    replace_in(main, "BCGEvoBlueprintBase.cs",
               "\t\t\tHashtable hashtable = Dot.Object(new string[2] { \"f\", \"friendly_name\" }, data, null);\n\t\t\tif (hashtable != null)\n\t\t\t{\n\t\t\t\tstring text = (string)hashtable[Localizer.GetLanguageCode(Localizer.Current)];\n\t\t\t\tif (string.IsNullOrEmpty(text))\n\t\t\t\t{\n\t\t\t\t\ttext = (string)hashtable[Localizer.GetLanguageCode(Language.English)];\n\t\t\t\t}\n\t\t\t\tFriendlyName = ((!string.IsNullOrEmpty(text)) ? text : string.Empty);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\tFriendlyName = Dot.String(new string[2] { \"f\", \"friendly_name\" }, data, string.Empty);\n\t\t\t}\n\t\t\tHashtable hashtable2 = Dot.Object(new string[2] { \"d\", \"description\" }, data, null);\n\t\t\tif (hashtable2 != null)\n\t\t\t{\n\t\t\t\tstring text2 = (string)hashtable2[Localizer.GetLanguageCode(Localizer.Current)];\n\t\t\t\tif (string.IsNullOrEmpty(text2))\n\t\t\t\t{\n\t\t\t\t\ttext2 = (string)hashtable2[Localizer.GetLanguageCode(Language.English)];\n\t\t\t\t}\n\t\t\t\tDescription = ((!string.IsNullOrEmpty(text2)) ? text2 : string.Empty);\n\t\t\t}",
               "\t\t\tHashtable hashtable = Dot.Object(new string[2] { \"f\", \"friendly_name\" }, data, null);\n\t\t\tif (hashtable != null)\n\t\t\t{\n\t\t\t\tstring text = Localizer.GetLocalization(hashtable);\n\t\t\t\tif (string.IsNullOrEmpty(text))\n\t\t\t\t{\n\t\t\t\t\ttext = (string)hashtable[Localizer.GetLanguageCode(Localizer.Current)];\n\t\t\t\t}\n\t\t\t\tif (string.IsNullOrEmpty(text))\n\t\t\t\t{\n\t\t\t\t\ttext = (string)hashtable[\"zh-CN\"];\n\t\t\t\t}\n\t\t\t\tif (string.IsNullOrEmpty(text))\n\t\t\t\t{\n\t\t\t\t\ttext = (string)hashtable[Localizer.GetLanguageCode(Language.English)];\n\t\t\t\t}\n\t\t\t\tFriendlyName = ((!string.IsNullOrEmpty(text)) ? text : string.Empty);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\tFriendlyName = Dot.String(new string[2] { \"f\", \"friendly_name\" }, data, string.Empty);\n\t\t\t}\n\t\t\tHashtable hashtable2 = Dot.Object(new string[2] { \"d\", \"description\" }, data, null);\n\t\t\tif (hashtable2 != null)\n\t\t\t{\n\t\t\t\tstring text2 = Localizer.GetLocalization(hashtable2);\n\t\t\t\tif (string.IsNullOrEmpty(text2))\n\t\t\t\t{\n\t\t\t\t\ttext2 = (string)hashtable2[Localizer.GetLanguageCode(Localizer.Current)];\n\t\t\t\t}\n\t\t\t\tif (string.IsNullOrEmpty(text2))\n\t\t\t\t{\n\t\t\t\t\ttext2 = (string)hashtable2[\"zh-CN\"];\n\t\t\t\t}\n\t\t\t\tif (string.IsNullOrEmpty(text2))\n\t\t\t\t{\n\t\t\t\t\ttext2 = (string)hashtable2[Localizer.GetLanguageCode(Language.English)];\n\t\t\t\t}\n\t\t\t\tDescription = ((!string.IsNullOrEmpty(text2)) ? text2 : string.Empty);\n\t\t\t}",
               "P_EVO_BLUEPRINT_LOC use Localizer.GetLocalization for spark/ore friendly_name & description")
    # P_HERO_ACTION_USE_ITEMS: Always show Use Items button on HeroActionPopup so Awakening & Signature programs can be used.
    replace_in(main, "HeroActionPopup.cs",
               "\t\t_upgradeButton.SafeSetActive(!_heroData.isMaxedOut);\n\t\tif (Tuning.Instance != null && !Tuning.Instance.ShowUseItemInActionPopup)\n\t\t{\n\t\t\t_useItemsButton.SafeSetActive(enabled: false);\n\t\t}\n\t\telse\n\t\t{\n\t\t\t_useItemsButton.SafeSetActive(_heroData.IsHero());\n\t\t\tif (FlowManager.Instance.FTEFlow != null)\n\t\t\t{\n\t\t\t\t_useItemsButton.Instance.SafeSetEnabled(enabled: false);\n\t\t\t}\n\t\t\telse\n\t\t\t{\n\t\t\t\t_useItemsButton.Instance.SafeSetEnabled(CanUseItems());\n\t\t\t}\n\t\t}",
               "\t\t_upgradeButton.SafeSetActive(!_heroData.isMaxedOut);\n\t\t_useItemsButton.SafeSetActive(_heroData.IsHero());\n\t\tif (FlowManager.Instance.FTEFlow != null)\n\t\t{\n\t\t\t_useItemsButton.Instance.SafeSetEnabled(enabled: false);\n\t\t}\n\t\telse\n\t\t{\n\t\t\t_useItemsButton.Instance.SafeSetEnabled(CanUseItems());\n\t\t}",
               "P_HERO_ACTION_USE_ITEMS always show Use Items button in HeroActionPopup")
    # P_BASIC_MESSAGE_LOC_BODY: Resolve BasicMessage body via Dot.Loc so system mails auto-localize body text.
    replace_in(fp, "EB/Sparx/BasicMessage.cs",
               "\t\t\t\tBody = Dot.String(\"body\", data, string.Empty);",
               "\t\t\t\tBody = Dot.Loc(\"body\", data, string.Empty);",
               "P_BASIC_MESSAGE_LOC_BODY localize BasicMessage body via Dot.Loc")
    # P_GRID_PENDING_REFRESH: Replay Grid.RefreshScrollView called before DynamicScrollView finishes Initialize (fixes empty ItemUseChampionSelect grid).
    replace_in(main, "Grid.cs",
               "\tprivate bool _ready;\n",
               "\tprivate bool _ready;\n\n\tprivate bool _pendingRefresh;\n\n\tprivate bool _pendingRefreshKeepPos;\n",
               "P_GRID_PENDING_REFRESH add pending refresh fields to Grid")
    replace_in(main, "Grid.cs",
               "\tprivate void onDynamicScrollReady()\n\t{\n\t\t_ready = true;\n\t\tif (_uiPanel != null)\n\t\t{\n\t\t\t_uiPanel.Refresh();\n\t\t}\n\t\tRefreshScroller();\n\t}",
               "\tprivate void onDynamicScrollReady()\n\t{\n\t\t_ready = true;\n\t\tif (_pendingRefresh)\n\t\t{\n\t\t\tbool keepPos = _pendingRefreshKeepPos;\n\t\t\t_pendingRefresh = false;\n\t\t\tRefreshScrollView(keepPos);\n\t\t\treturn;\n\t\t}\n\t\tif (_uiPanel != null)\n\t\t{\n\t\t\t_uiPanel.Refresh();\n\t\t}\n\t\tRefreshScroller();\n\t}",
               "P_GRID_PENDING_REFRESH replay pending refresh on DynamicScrollView ready")
    replace_in(main, "Grid.cs",
               "\tprivate void RefreshScrollView(bool keepPosition = true)\n\t{\n\t\tNGUITools.SetActive(_massiveScroller.gameObject, state: false);\n\t\t_dynamicScrollView.itemData = _itemList;\n\t\t_dynamicScrollView.RecreateScrollView(keepPosition);\n\t\tNGUITools.SetActive(_massiveScroller.gameObject, state: true);\n\t\tRefreshScroller();\n\t}",
               "\tprivate void RefreshScrollView(bool keepPosition = true)\n\t{\n\t\tif (!_ready)\n\t\t{\n\t\t\t_pendingRefresh = true;\n\t\t\t_pendingRefreshKeepPos = keepPosition;\n\t\t\treturn;\n\t\t}\n\t\tNGUITools.SetActive(_massiveScroller.gameObject, state: false);\n\t\t_dynamicScrollView.itemData = _itemList;\n\t\t_dynamicScrollView.RecreateScrollView(keepPosition);\n\t\tNGUITools.SetActive(_massiveScroller.gameObject, state: true);\n\t\tRefreshScroller();\n\t}",
               "P_GRID_PENDING_REFRESH defer RefreshScrollView until Grid is ready")
    # P_ITEM_USE_POPUP_INIT_RACE: Wait for all SCIs + Grid.isReady in ItemUseSelectPopupPresentation & ItemUseChooseChampionScreenPresentation, and populate remaining count label in ItemUseGridItem.
    replace_in(main, "ItemUseSelectPopupPresentation.cs",
               "\tpublic void Initialize(Action<GameObject> onClose, Action<GameStoreInventoryItem> OnAutoAccept, Action onComplete)\n\t{\n\t\tautoAcceptAction = OnAutoAccept;\n\t\tcloseAction = onClose;\n\t\tthis.InitializeSharedComponent(_closeButton.SharedComponent, SafeAction.Wrap(this, delegate\n\t\t{\n\t\t\tTformUIUtil.SetButtonOnClickEvent(_closeButton.Instance.gameObject, onClose);\n\t\t}));\n\t\tthis.InitializeSharedComponent(_gridSCI, SafeAction.Wrap(this, delegate\n\t\t{\n\t\t\t_grid = Util.FindComponent<Grid>(_gridSCI.instance);\n\t\t\t_grid.ItemPrefab = _itemPrefab;\n\t\t\t_grid.onSortFilterChanged = SafeAction.WrapFunction<IList, BCGHelper.SortFilterParams>(this, MemberGridItemSorterFilter, null);\n\t\t\t_grid.onItemInitialized = SafeAction.Wrap<IGridItem>(this, OnItemInitialized);\n\t\t\t_grid.onItemReleased = SafeAction.Wrap<IGridItem>(this, OnItemReleased);\n\t\t\t_grid.Initialize();\n\t\t\tCoroutines.NextFrame(delegate\n\t\t\t{\n\t\t\t\tonComplete.SafeInvoke();\n\t\t\t});\n\t\t}));\n\t}",
               "\tpublic void Initialize(Action<GameObject> onClose, Action<GameStoreInventoryItem> OnAutoAccept, Action onComplete)\n\t{\n\t\tautoAcceptAction = OnAutoAccept;\n\t\tcloseAction = onClose;\n\t\tList<UIDependency> list = new List<UIDependency>();\n\t\tif (_closeButton != null && _closeButton.SharedComponent != null)\n\t\t{\n\t\t\tlist.Add(_closeButton.SharedComponent);\n\t\t}\n\t\tif (_heroInfoContainer != null && _heroInfoContainer.SharedComponent != null)\n\t\t{\n\t\t\tlist.Add(_heroInfoContainer.SharedComponent);\n\t\t}\n\t\tif (_heroStatsContainer != null && _heroStatsContainer.SharedComponent != null)\n\t\t{\n\t\t\tlist.Add(_heroStatsContainer.SharedComponent);\n\t\t}\n\t\tif (_gridSCI != null)\n\t\t{\n\t\t\tlist.Add(_gridSCI);\n\t\t}\n\t\tthis.InitializeSharedComponent(_closeButton.SharedComponent, SafeAction.Wrap(this, delegate\n\t\t{\n\t\t\tTformUIUtil.SetButtonOnClickEvent(_closeButton.Instance.gameObject, onClose);\n\t\t}));\n\t\tthis.InitializeSharedComponent(_gridSCI, SafeAction.Wrap(this, delegate\n\t\t{\n\t\t\t_grid = Util.FindComponent<Grid>(_gridSCI.instance);\n\t\t\t_grid.ItemPrefab = _itemPrefab;\n\t\t\t_grid.onSortFilterChanged = SafeAction.WrapFunction<IList, BCGHelper.SortFilterParams>(this, MemberGridItemSorterFilter, null);\n\t\t\t_grid.onItemInitialized = SafeAction.Wrap<IGridItem>(this, OnItemInitialized);\n\t\t\t_grid.onItemReleased = SafeAction.Wrap<IGridItem>(this, OnItemReleased);\n\t\t\t_grid.Initialize();\n\t\t}));\n\t\tUIUtils.WaitForUIDependencies(delegate\n\t\t{\n\t\t\tCoroutines.Run(this, WaitForGridReady(onComplete));\n\t\t}, list);\n\t}\n\n\tprivate IEnumerator WaitForGridReady(Action onComplete)\n\t{\n\t\tfor (int i = 0; i < 60; i++)\n\t\t{\n\t\t\tif (_grid != null && _grid.isReady)\n\t\t\t{\n\t\t\t\tbreak;\n\t\t\t}\n\t\t\tyield return null;\n\t\t}\n\t\tonComplete.SafeInvoke();\n\t}",
               "P_ITEM_USE_POPUP_INIT_RACE wait for all SCIs and Grid.isReady in ItemUseSelectPopupPresentation")
    replace_in(main, "ItemUseChooseChampionScreenPresentation.cs",
               "\t\tlist.Add(_closeButtonSCI.SharedComponent);\n",
               "\t\tlist.Add(_closeButtonSCI.SharedComponent);\n\t\tif (_infoButtonSCI != null && _infoButtonSCI.SharedComponent != null)\n\t\t{\n\t\t\tlist.Add(_infoButtonSCI.SharedComponent);\n\t\t}\n",
               "P_ITEM_USE_POPUP_INIT_RACE add _infoButtonSCI dependency")
    replace_in(main, "ItemUseChooseChampionScreenPresentation.cs",
               "\t\tUIUtils.WaitForUIDependencies(delegate\n\t\t{\n\t\t\t_headerInfoAligner.SafeReposition();\n\t\t\tcb.SafeInvoke();\n\t\t}, list);\n\t}",
               "\t\tUIUtils.WaitForUIDependencies(delegate\n\t\t{\n\t\t\tCoroutines.Run(this, WaitForGridReady(cb));\n\t\t}, list);\n\t}\n\n\tprivate IEnumerator WaitForGridReady(EB.Action cb)\n\t{\n\t\tfor (int i = 0; i < 60; i++)\n\t\t{\n\t\t\tif (_grid != null && _grid.isReady)\n\t\t\t{\n\t\t\t\tbreak;\n\t\t\t}\n\t\t\tyield return null;\n\t\t}\n\t\t_headerInfoAligner.SafeReposition();\n\t\tcb.SafeInvoke();\n\t}",
               "P_ITEM_USE_POPUP_INIT_RACE wait for Grid.isReady in ItemUseChooseChampionScreenPresentation")
    replace_in(main, "ItemUseGridItem.cs",
               "\t\t_itemName.text = item.Title;\n\t\t_itemDescription.text = item.Description;\n\t\t_itemUsesRemaining.color = ((item.Quantity <= 0) ? _noItemCountColour : _itemHasCountColour);",
               "\t\t_itemName.text = item.Title;\n\t\t_itemDescription.text = item.Description;\n\t\t_itemUsesRemaining.text = Localizer.Format(\"ID_UI_INVENTORY_REMAINING\", item.Quantity.ToString());\n\t\t_itemUsesRemaining.color = ((item.Quantity <= 0) ? _noItemCountColour : _itemHasCountColour);",
               "P_ITEM_USE_POPUP_INIT_RACE populate _itemUsesRemaining.text in ItemUseGridItem")
    # P_LOCALIZER_BEFORE_LOGIN: Set Localizer.Current before Hub.Instance.Login() so fast local Go /account/data
    # responses (e.g. localized system mails) parse with the active language instead of defaulting to English.
    replace_in(main, "Setup.cs",
               "\t\tRegisterMotdTemplates();\n\t\tHub.Instance.Login();",
               "\t\tRegisterMotdTemplates();\n\t\tLanguage lang = ((Locale != Language.Unknown) ? Locale : EB.Version.GetDefaultLanguageFromLanguageCode());\n\t\tLocalizer.SetCurrentLanguage(lang);\n\t\tHub.Instance.Login();",
               "P_LOCALIZER_BEFORE_LOGIN_1 set Localizer language before Hub.Instance.Login")
    replace_in(main, "Setup.cs",
               "\t\tBenchmarkManager.GlobalLoadTimer.AddLabel(\"Setup\", \"StartSetup\");\n\t\tLanguage lang = ((Locale != Language.Unknown) ? Locale : EB.Version.GetDefaultLanguageFromLanguageCode());\n\t\tLocalizer.SetCurrentLanguage(lang);",
               "\t\tBenchmarkManager.GlobalLoadTimer.AddLabel(\"Setup\", \"StartSetup\");",
               "P_LOCALIZER_BEFORE_LOGIN_2 remove duplicate late SetCurrentLanguage")
    # P_SCI_HIGH_FPS_TIMEOUT: 3.1.0 CreatePresentationSCI capped nested PrefabDiff/SCI waiting at 30 frames
    # (1.0s at 30fps, but only 0.25s at 120fps!), causing heavy screens like UpgradeScreenPresentation and
    # ItemUse popups to exit early and hit NullReferenceException on still-loading SCIs. Raise cap to 300 frames.
    replace_in(fp, "EB/UIUtils.cs",
               "\t\t\t\tfor (int frame = 0; frame < 30; frame++)",
               "\t\t\t\tfor (int frame = 0; frame < 300; frame++)",
               "P_SCI_HIGH_FPS_TIMEOUT_1 raise presentationImpl wait cap to 300 frames")
    replace_in(fp, "EB/UIUtils.cs",
               "\t\t\tfor (int i = 0; i < 30; i++)",
               "\t\t\tfor (int i = 0; i < 300; i++)",
               "P_SCI_HIGH_FPS_TIMEOUT_2 raise nested PrefabDiff/SCI wait cap to 300 frames")
    # P_UPGRADE_READY_GUARD: Wait for filter/grid SCIs and null-guard PresentationReady so UpgradeActorScreen never hangs on NRE.
    replace_in(main, "UpgradeScreenPresentation.cs",
               "\tpublic virtual void PresentationReady(Window controller, Action onReady)\n\t{\n\t\t_safeWindowClosedNotif = SafeAction.Wrap<WindowManager.WindowInfo>(this, OnWindowClosed);\n\t\t_saturateMat = new Material(_unlockedShader);\n\t\t_desaturateMat = new Material(_lockedShader);\n\t\t_desaturateMat.SetFloat(\"_Saturation\", 0f);\n\t\t_forgeActionButton.Instance.SafeSetOnClickEvent(OnClickActionForge);\n\t\t_getMoreCTA.Instance.SafeSetOnClickEvent(OnGetMoreCTAClicked);\n\t\t_controller = controller;\n\t\t_nextActorButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnNextActorClicked));\n\t\t_previousActorButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnPreviousActorClicked));\n\t\t_actorRotator.onDrag = SafeAction.Wrap<GameObject, Vector2>(this, OnDragActorRotator);\n\t\t_actorRotator.onDragEnd = SafeAction.Wrap<GameObject>(this, OnDragActorRotatorEnd);\n\t\t_actorDetailsButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnClickedHero));\n\t\t_actorRotator.onClick = SafeAction.Wrap<GameObject>(this, OnActorClicked);\n\t\t_filterSortForge.Instance.onSortFilterParamsChanged = SafeAction.Wrap<BCGHelper.SortFilterParams>(this, OnSortFilterParamsChangedForge);\n\t\t_filterSortForge.Instance.Configure(_sortConfigForge);\n\t\t_filterSort.Instance.onSortFilterParamsChanged = SafeAction.Wrap<BCGHelper.SortFilterParams>(this, OnSortFilterParamsChanged);\n\t\t_filterSort.Instance.Configure(_sortConfig);\n\t\t_gridUpdating = true;\n\t\t_updatingScreen = false;\n\t\t_upgradeGrid.Instance.Initialize(onItemClicked: SafeAction.Wrap<IGridItem>(this, OnUpgradeItemClicked), itemPrefab: _upgradeItemPrefab, sortFilterMethod: SafeAction.WrapFunction<IList, BCGHelper.SortFilterParams>(this, OnGetUpgradeItems, null), initialSortFilterParams: _filterSort.Instance.SortFilterParams, onItemInitialized: SafeAction.Wrap<IGridItem>(this, OnInitializeUpgradeItem));\n\t\t_forgeGrid.Instance.Initialize(onItemClicked: SafeAction.Wrap<IGridItem>(this, OnForgeItemClicked), itemPrefab: _forgeItemPrefab, sortFilterMethod: SafeAction.WrapFunction<IList, BCGHelper.SortFilterParams>(this, OnGetForgeItems, null), initialSortFilterParams: _filterSortForge.Instance.SortFilterParams, onItemInitialized: SafeAction.Wrap<IGridItem>(this, OnInitializeForgeItem));\n\t\t_leftAligner.alphaInWidgets = true;\n\t\t_animatingUpgrade = false;\n\t\t_stashButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnStashClicked));\n\t\t_selectMaxIsoButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnSelectMaxISOClicked));\n\t\t_selectMaxIsoButton.Instance.SafeSetOnDisabledClickEvent(SafeAction.Wrap<GameObject>(this, OnSelectMaxISODisabledClicked));\n\t\t_getMoreIsoButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnClickMoreIso));\n\t\t_gotoQuestsButton.Instance.SafeSetFocus(focus: true);\n\t\t_gotoQuestsButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnClickGotoQuests));\n\t\tTFormTabsContainer tabManager = _tabManager;\n\t\tAction onReadyCallback = SafeAction.Wrap(this, delegate\n\t\t{\n\t\t\t_tabManager.SetSelectedTab(\"UPGRADE\", base.gameObject, callUpdate: false);\n\t\t\t_tabManager.OnTabClicked = SafeAction.Wrap<string>(this, OnClickedTab);\n\t\t});\n\t\ttabManager.Init(sendDisabledTabClickEvents: false, onReadyCallback);\n\t\tStartCoroutine(WaitOnGrid(onReady));\n\t}",
               "\tpublic virtual void PresentationReady(Window controller, Action onReady)\n\t{\n\t\tStartCoroutine(DoPresentationReady(controller, onReady));\n\t}\n\n\tprivate IEnumerator DoPresentationReady(Window controller, Action onReady)\n\t{\n\t\tfor (int w = 0; w < 120; w++)\n\t\t{\n\t\t\tbool f1 = _filterSortForge == null || _filterSortForge.Instance != null;\n\t\t\tbool f2 = _filterSort == null || _filterSort.Instance != null;\n\t\t\tbool g1 = _upgradeGrid == null || _upgradeGrid.Instance != null;\n\t\t\tbool g2 = _forgeGrid == null || _forgeGrid.Instance != null;\n\t\t\tif (f1 && f2 && g1 && g2) break;\n\t\t\tyield return null;\n\t\t}\n\t\tShader shUnlocked = (_unlockedShader != null) ? _unlockedShader : Shader.Find(\"EBG/UI/BlendColored\");\n\t\tShader shLocked = (_lockedShader != null) ? _lockedShader : shUnlocked;\n\t\t_safeWindowClosedNotif = SafeAction.Wrap<WindowManager.WindowInfo>(this, OnWindowClosed);\n\t\tif (shUnlocked != null) _saturateMat = new Material(shUnlocked);\n\t\tif (shLocked != null) { _desaturateMat = new Material(shLocked); _desaturateMat.SetFloat(\"_Saturation\", 0f); }\n\t\tif (_forgeActionButton != null) _forgeActionButton.Instance.SafeSetOnClickEvent(OnClickActionForge);\n\t\tif (_getMoreCTA != null) _getMoreCTA.Instance.SafeSetOnClickEvent(OnGetMoreCTAClicked);\n\t\t_controller = controller;\n\t\tif (_nextActorButton != null) _nextActorButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnNextActorClicked));\n\t\tif (_previousActorButton != null) _previousActorButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnPreviousActorClicked));\n\t\tif (_actorRotator != null) { _actorRotator.onDrag = SafeAction.Wrap<GameObject, Vector2>(this, OnDragActorRotator); _actorRotator.onDragEnd = SafeAction.Wrap<GameObject>(this, OnDragActorRotatorEnd); _actorRotator.onClick = SafeAction.Wrap<GameObject>(this, OnActorClicked); }\n\t\tif (_actorDetailsButton != null) _actorDetailsButton.SetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnClickedHero));\n\t\tif (_filterSortForge != null && _filterSortForge.Instance != null) { _filterSortForge.Instance.onSortFilterParamsChanged = SafeAction.Wrap<BCGHelper.SortFilterParams>(this, OnSortFilterParamsChangedForge); _filterSortForge.Instance.Configure(_sortConfigForge); } else EB.Debug.LogWarning(\"[UPGRADE_READY] _filterSortForge or Instance is null\");\n\t\tif (_filterSort != null && _filterSort.Instance != null) { _filterSort.Instance.onSortFilterParamsChanged = SafeAction.Wrap<BCGHelper.SortFilterParams>(this, OnSortFilterParamsChanged); _filterSort.Instance.Configure(_sortConfig); } else EB.Debug.LogWarning(\"[UPGRADE_READY] _filterSort or Instance is null\");\n\t\t_gridUpdating = true;\n\t\t_updatingScreen = false;\n\t\tif (_upgradeGrid != null && _upgradeGrid.Instance != null) { BCGHelper.SortFilterParams initUpgrade = ((_filterSort != null && _filterSort.Instance != null) ? _filterSort.Instance.SortFilterParams : default(BCGHelper.SortFilterParams)); _upgradeGrid.Instance.Initialize(onItemClicked: SafeAction.Wrap<IGridItem>(this, OnUpgradeItemClicked), itemPrefab: _upgradeItemPrefab, sortFilterMethod: SafeAction.WrapFunction<IList, BCGHelper.SortFilterParams>(this, OnGetUpgradeItems, null), initialSortFilterParams: initUpgrade, onItemInitialized: SafeAction.Wrap<IGridItem>(this, OnInitializeUpgradeItem)); } else EB.Debug.LogWarning(\"[UPGRADE_READY] _upgradeGrid or Instance is null\");\n\t\tif (_forgeGrid != null && _forgeGrid.Instance != null) { BCGHelper.SortFilterParams initForge = ((_filterSortForge != null && _filterSortForge.Instance != null) ? _filterSortForge.Instance.SortFilterParams : default(BCGHelper.SortFilterParams)); _forgeGrid.Instance.Initialize(onItemClicked: SafeAction.Wrap<IGridItem>(this, OnForgeItemClicked), itemPrefab: _forgeItemPrefab, sortFilterMethod: SafeAction.WrapFunction<IList, BCGHelper.SortFilterParams>(this, OnGetForgeItems, null), initialSortFilterParams: initForge, onItemInitialized: SafeAction.Wrap<IGridItem>(this, OnInitializeForgeItem)); } else EB.Debug.LogWarning(\"[UPGRADE_READY] _forgeGrid or Instance is null\");\n\t\tif (_leftAligner != null) _leftAligner.alphaInWidgets = true;\n\t\t_animatingUpgrade = false;\n\t\tif (_stashButton != null) _stashButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnStashClicked));\n\t\tif (_selectMaxIsoButton != null) { _selectMaxIsoButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnSelectMaxISOClicked)); _selectMaxIsoButton.Instance.SafeSetOnDisabledClickEvent(SafeAction.Wrap<GameObject>(this, OnSelectMaxISODisabledClicked)); }\n\t\tif (_getMoreIsoButton != null) _getMoreIsoButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnClickMoreIso));\n\t\tif (_gotoQuestsButton != null) { _gotoQuestsButton.Instance.SafeSetFocus(focus: true); _gotoQuestsButton.Instance.SafeSetOnClickEvent(SafeAction.Wrap<GameObject>(this, OnClickGotoQuests)); }\n\t\tTFormTabsContainer tabManager = _tabManager;\n\t\tif (tabManager != null) { Action onReadyCallback = SafeAction.Wrap(this, delegate { _tabManager.SetSelectedTab(\"UPGRADE\", base.gameObject, callUpdate: false); _tabManager.OnTabClicked = SafeAction.Wrap<string>(this, OnClickedTab); }); tabManager.Init(sendDisabledTabClickEvents: false, onReadyCallback); }\n\t\tStartCoroutine(WaitOnGrid(onReady));\n\t}",
               "P_UPGRADE_READY_GUARD wait for SCIs and null-guard UpgradeScreenPresentation.PresentationReady")
    # P_ITEM_USE_PORTRAIT_ACTIVE: Activate pooled HeroPortrait before SetEnabledItems(11) so its coroutine succeeds on first open.
    replace_in(main, "ItemUseChooseChampionScreenPresentation.cs",
               "\t\t\tHeroPortrait heroPortrait = gridItem as HeroPortrait;\n\t\t\theroPortrait.SetEnabledItems(11);",
               "\t\t\tHeroPortrait heroPortrait = gridItem as HeroPortrait;\n\t\t\tif (heroPortrait != null && !heroPortrait.gameObject.activeSelf)\n\t\t\t{\n\t\t\t\theroPortrait.gameObject.SetActive(value: true);\n\t\t\t}\n\t\t\theroPortrait.SetEnabledItems(11);",
               "P_ITEM_USE_PORTRAIT_ACTIVE activate pooled HeroPortrait before SetEnabledItems")
    # P_ITEM_USE_LAYER_REFRESH: Call base.WindowEnter before RefreshModelData and invalidate/refresh UIPanels on GUILayer so ItemUseChampionSelect renders on first open.
    replace_in(main, "ItemUseChooseChampionScreen.cs",
               "\t\tif (_model != null)\n\t\t{\n\t\t\t_model.RefreshModelData(parameters);\n\t\t}\n\t\telse\n\t\t{\n\t\t\tEB.Debug.LogError(\"Model missing from choose champion item screen\");\n\t\t\tCloseWindow();\n\t\t}\n\t\tbase.WindowEnter(isFirstEntry);\n\t}",
               "\t\tbase.WindowEnter(isFirstEntry);\n\t\tif (_model != null)\n\t\t{\n\t\t\tCoroutines.Run(this, RefreshAfterVisible(parameters));\n\t\t}\n\t\telse\n\t\t{\n\t\t\tEB.Debug.LogError(\"Model missing from choose champion item screen\");\n\t\t\tCloseWindow();\n\t\t}\n\t}\n\n\tprivate IEnumerator RefreshAfterVisible(Parameters parameters)\n\t{\n\t\tyield return null;\n\t\tint layer = ((Config != null) ? Config.GUILayer : 8);\n\t\tUtil.SetLayerRecursive(base.gameObject, layer);\n\t\tUIPanel[] panels = Util.FindAllComponents<UIPanel>(base.gameObject);\n\t\tfor (int i = 0; i < panels.Length; i++)\n\t\t{\n\t\t\tif (panels[i] != null)\n\t\t\t{\n\t\t\t\tpanels[i].Invalidate(includeChildren: true);\n\t\t\t\tpanels[i].Refresh();\n\t\t\t}\n\t\t}\n\t\tif (_model != null)\n\t\t{\n\t\t\t_model.RefreshModelData(parameters);\n\t\t}\n\t\tyield return null;\n\t\tyield return null;\n\t\tUtil.SetLayerRecursive(base.gameObject, layer);\n\t\tpanels = Util.FindAllComponents<UIPanel>(base.gameObject);\n\t\tfor (int j = 0; j < panels.Length; j++)\n\t\t{\n\t\t\tif (panels[j] != null)\n\t\t\t{\n\t\t\t\tpanels[j].Invalidate(includeChildren: true);\n\t\t\t\tpanels[j].Refresh();\n\t\t\t}\n\t\t}\n\t}",
               "P_ITEM_USE_LAYER_REFRESH refresh ItemUseChooseChampionScreen after base.WindowEnter on GUILayer")
    # P_PVP_OPP_NAME_LOC: Localize custom/offline arena opponent squad names when running in English.
    replace_in(main, "PVPOpponentContestantItem.cs",
               "\t\t_opponentNameLabel.TruncateWithEllipsis((!string.IsNullOrEmpty(_contestantName)) ? _contestantName : \"ID_UI_PVP_MATCHUP_EMPTY_PLAYER_NAME\");",
               "\t\tstring dispName = (!string.IsNullOrEmpty(_contestantName)) ? (TftfMuseumOverlay.TryLocalize(_contestantName) ?? _contestantName) : \"ID_UI_PVP_MATCHUP_EMPTY_PLAYER_NAME\";\n\t\t_opponentNameLabel.TruncateWithEllipsis(dispName);",
               "P_PVP_OPP_NAME_LOC localize custom/offline arena opponent squad names")
    # P_HERO_PORTRAIT_CLICK_LISTENER: Ensure HeroPortrait/Contents UIEventListener.onClick is bound when onClickCallback or isClickEnabled is set (fixes PVP lineup slots 0 & 2 having null onClick).
    replace_in(main, "HeroPortrait.cs",
               "\tpublic EB.Action<IGridItem> onClickCallback\n\t{\n\t\tget\n\t\t{\n\t\t\treturn _onClick;\n\t\t}\n\t\tset\n\t\t{\n\t\t\t_onClick = value;\n\t\t}\n\t}",
               "\tpublic EB.Action<IGridItem> onClickCallback\n\t{\n\t\tget\n\t\t{\n\t\t\treturn _onClick;\n\t\t}\n\t\tset\n\t\t{\n\t\t\t_onClick = value;\n\t\t\tif (value != null)\n\t\t\t{\n\t\t\t\tEnsureClickListener();\n\t\t\t}\n\t\t}\n\t}",
               "P_HERO_PORTRAIT_CLICK_LISTENER_1 bind Contents listener on onClickCallback set")
    replace_in(main, "HeroPortrait.cs",
               "\tpublic bool isClickEnabled\n\t{\n\t\tget\n\t\t{\n\t\t\treturn !_isClickDisabled;\n\t\t}\n\t\tset\n\t\t{\n\t\t\t_isClickDisabled = !value;\n\t\t\tRefreshClickState();\n\t\t}\n\t}",
               "\tpublic bool isClickEnabled\n\t{\n\t\tget\n\t\t{\n\t\t\treturn !_isClickDisabled;\n\t\t}\n\t\tset\n\t\t{\n\t\t\t_isClickDisabled = !value;\n\t\t\tif (value)\n\t\t\t{\n\t\t\t\tEnsureClickListener();\n\t\t\t}\n\t\t\tRefreshClickState();\n\t\t}\n\t}",
               "P_HERO_PORTRAIT_CLICK_LISTENER_2 bind Contents listener on isClickEnabled set")
    replace_in(main, "HeroPortrait.cs",
               "\tprivate void onGridItemClicked(GameObject go)\n\t{",
               "\tprivate void EnsureClickListener()\n\t{\n\t\tTransform contents = base.transform.Find(\"Contents\");\n\t\tif (contents != null)\n\t\t{\n\t\t\tUIEventListener cl = contents.GetComponent<UIEventListener>();\n\t\t\tif (cl != null && (_eventListener == null || (_eventListener != cl && cl.onClick == null)))\n\t\t\t{\n\t\t\t\t_eventListener = cl;\n\t\t\t}\n\t\t}\n\t\tif (_eventListener == null)\n\t\t{\n\t\t\t_eventListener = UIEventListener.Get(base.gameObject);\n\t\t}\n\t\tif (_eventListener != null)\n\t\t{\n\t\t\tif (_eventListener.onClick == null)\n\t\t\t{\n\t\t\t\t_eventListener.onClick = SafeAction.Wrap<GameObject>(this, onGridItemClicked);\n\t\t\t}\n\t\t\tif (_eventListener.onPress == null)\n\t\t\t{\n\t\t\t\t_eventListener.onPress = SafeAction.Wrap<GameObject, bool>(this, onGridItemPressed);\n\t\t\t}\n\t\t}\n\t}\n\n\tprivate void onGridItemClicked(GameObject go)\n\t{",
               "P_HERO_PORTRAIT_CLICK_LISTENER_3 add EnsureClickListener helper")
    # P_HUD_BUFF_ICON_FONT: Keep PUA icon labels locked to Tecnica_Bold with ResizeFreely so CJK font swap never blanks/distorts glyphs (e.g. U+E98F, Armor).
    replace_in(main, "HudBuffWidget.cs",
               "\tpublic void Init(int id, int gridId, BCGStatModifierAppearance appearance, bool isTower, bool clickable, bool refresh)\n\t{\n\t\tbase.gameObject.SetActive(value: true);\n\t\tId = id;\n\t\t_gridId = gridId;\n\t\tStartTime = GetStartTime(id, gridId);\n\t\tIsTower = isTower;\n\t\t_buffs.Clear();\n\t\tif (_buffIcon != null)\n\t\t{\n\t\t\t_buffIcon.color = appearance?.CalloutTextColor ?? Color.white;\n\t\t\t_buffIcon.text = ((appearance == null) ? string.Empty : appearance.IconTexture);\n\t\t\t_buffIcon.MarkAsChanged();\n\t\t}",
               "\tprivate static Font _iconFont;\n\n\tpublic static Font GetIconFont()\n\t{\n\t\tif (_iconFont != null)\n\t\t{\n\t\t\treturn _iconFont;\n\t\t}\n\t\tFont fallback = null;\n\t\tFont[] fonts = Resources.FindObjectsOfTypeAll<Font>();\n\t\tfor (int i = 0; i < fonts.Length; i++)\n\t\t{\n\t\t\tFont f = fonts[i];\n\t\t\tif (f == null) continue;\n\t\t\tif (string.Equals(f.name, \"Tecnica_Bold_116\", System.StringComparison.Ordinal)) { _iconFont = f; return _iconFont; }\n\t\t\tif (fallback == null && f.name.StartsWith(\"Tecnica_Bold\")) fallback = f;\n\t\t}\n\t\tif (fallback != null) _iconFont = fallback;\n\t\treturn _iconFont;\n\t}\n\n\tpublic static void ApplyIconFont(UILabel label)\n\t{\n\t\tif (label == null)\n\t\t{\n\t\t\treturn;\n\t\t}\n\t\tFont iconFont = GetIconFont();\n\t\tif (iconFont != null && label.trueTypeFont != iconFont)\n\t\t{\n\t\t\tlabel.trueTypeFont = iconFont;\n\t\t}\n\t\tlabel.overflowMethod = UILabel.Overflow.ResizeFreely;\n\t}\n\n\tpublic void Init(int id, int gridId, BCGStatModifierAppearance appearance, bool isTower, bool clickable, bool refresh)\n\t{\n\t\tbase.gameObject.SetActive(value: true);\n\t\tId = id;\n\t\t_gridId = gridId;\n\t\tStartTime = GetStartTime(id, gridId);\n\t\tIsTower = isTower;\n\t\t_buffs.Clear();\n\t\tif (_buffIcon != null)\n\t\t{\n\t\t\tApplyIconFont(_buffIcon);\n\t\t\t_buffIcon.color = appearance?.CalloutTextColor ?? Color.white;\n\t\t\t_buffIcon.text = ((appearance == null) ? string.Empty : appearance.IconTexture);\n\t\t\t_buffIcon.MarkAsChanged();\n\t\t}",
               "P_HUD_BUFF_ICON_FONT lock HudBuffWidget _buffIcon to Tecnica_Bold with ResizeFreely")
    replace_in(main, "AbilityItem.cs",
               "\t\t_iconLabel.text = statModAppearance.IconTexture;\n\t\tRefresh();",
               "\t\tHudBuffWidget.ApplyIconFont(_iconLabel);\n\t\t_iconLabel.text = statModAppearance.IconTexture;\n\t\tRefresh();",
               "P_ABILITY_ITEM_ICON_FONT lock AbilityItem _iconLabel to Tecnica_Bold")
    replace_in(main, "StatModifierItem.cs",
               "\t\t\tif (_iconLabel != null && !string.IsNullOrEmpty(_iconString))\n\t\t\t{\n\t\t\t\t_iconLabel.text = _iconString;\n\t\t\t\t_iconLabel.MarkAsChanged();\n\t\t\t}",
               "\t\t\tif (_iconLabel != null && !string.IsNullOrEmpty(_iconString))\n\t\t\t{\n\t\t\t\tHudBuffWidget.ApplyIconFont(_iconLabel);\n\t\t\t\t_iconLabel.text = _iconString;\n\t\t\t\t_iconLabel.MarkAsChanged();\n\t\t\t}",
               "P_STAT_MOD_ITEM_ICON_FONT lock StatModifierItem _iconLabel to Tecnica_Bold")
    replace_in(main, "NodeBuffItem.cs",
               "\t\t_buffTypeIcon.text = _statModAppearance.IconTexture;",
               "\t\tHudBuffWidget.ApplyIconFont(_buffTypeIcon);\n\t\t_buffTypeIcon.text = _statModAppearance.IconTexture;",
               "P_NODE_BUFF_ITEM_ICON_FONT lock NodeBuffItem _buffTypeIcon to Tecnica_Bold")
    # P_UILABEL_PUA_ICON_SETTER: Safely switch pure PUA icon UILabels via trueTypeFont setter (keeping material & atlas in sync) in SetText_Internal and OnStart.
    replace_in(fp, "UILabel.cs",
               "\tprivate void SetText_Internal(string txt)",
               "\tprivate static Font s_puaIconFont;\n\tprivate FontSelector mSavedPuaSelectorFont;\n\n\tprivate static bool IsPurePuaIconText(string s)\n\t{\n\t\tif (string.IsNullOrEmpty(s)) return false;\n\t\tint count = 0;\n\t\tfor (int i = 0; i < s.Length; i++)\n\t\t{\n\t\t\tchar c = s[i];\n\t\t\tif (c == ' ' || c == '\\t' || c == '\\r' || c == '\\n') continue;\n\t\t\tif (c < '\\uE000' || c > '\\uF8FF') return false;\n\t\t\tif (++count > 3) return false;\n\t\t}\n\t\treturn count > 0;\n\t}\n\n\tprivate static Font GetPuaIconFont()\n\t{\n\t\tif (s_puaIconFont != null) return s_puaIconFont;\n\t\tFont fallback = null;\n\t\tFont[] fonts = Resources.FindObjectsOfTypeAll<Font>();\n\t\tfor (int i = 0; i < fonts.Length; i++)\n\t\t{\n\t\t\tFont f = fonts[i];\n\t\t\tif (f == null) continue;\n\t\t\tif (string.Equals(f.name, \"Tecnica_Bold_116\", System.StringComparison.Ordinal)) { s_puaIconFont = f; return s_puaIconFont; }\n\t\t\tif (fallback == null && f.name.StartsWith(\"Tecnica_Bold\")) fallback = f;\n\t\t}\n\t\tif (fallback != null) s_puaIconFont = fallback;\n\t\treturn s_puaIconFont;\n\t}\n\n\tprivate void SyncPuaIconFont()\n\t{\n\t\tif (IsPurePuaIconText(mText))\n\t\t{\n\t\t\tFont puaFont = GetPuaIconFont();\n\t\t\tif (puaFont != null && mTrueTypeFont != puaFont)\n\t\t\t{\n\t\t\t\tif (mSelectorFont != null) mSavedPuaSelectorFont = mSelectorFont;\n\t\t\t\ttrueTypeFont = puaFont;\n\t\t\t}\n\t\t}\n\t\telse if (mSavedPuaSelectorFont != null)\n\t\t{\n\t\t\tFontSelector restore = mSavedPuaSelectorFont;\n\t\t\tmSavedPuaSelectorFont = null;\n\t\t\tselectorFont = restore;\n\t\t}\n\t}\n\n\tprivate void SetText_Internal(string txt)",
               "P_UILABEL_PUA_ICON_SETTER_1 add SyncPuaIconFont helper")
    replace_in(fp, "UILabel.cs",
               "\t\t\tif (mUsePrependedFormat && !string.IsNullOrEmpty(mPrependedFormat))\n\t\t\t{\n\t\t\t\tmText = mPrependedFormat + mText;\n\t\t\t}\n\t\t\tMarkAsChanged();\n\t\t\tProcessAndRequest();",
               "\t\t\tif (mUsePrependedFormat && !string.IsNullOrEmpty(mPrependedFormat))\n\t\t\t{\n\t\t\t\tmText = mPrependedFormat + mText;\n\t\t\t}\n\t\t\tSyncPuaIconFont();\n\t\t\tMarkAsChanged();\n\t\t\tProcessAndRequest();",
               "P_UILABEL_PUA_ICON_SETTER_2 call SyncPuaIconFont in SetText_Internal")
    replace_in(fp, "UILabel.cs",
               "\t\tif (CanLocalize(text))\n\t\t{\n\t\t\ttext = text;\n\t\t}\n\t\tUpdateLabelStyle();",
               "\t\tif (CanLocalize(text))\n\t\t{\n\t\t\ttext = text;\n\t\t}\n\t\tUpdateLabelStyle();\n\t\tSyncPuaIconFont();",
               "P_UILABEL_PUA_ICON_SETTER_3 call SyncPuaIconFont in OnStart after UpdateLabelStyle")
    replace_in(fp, "UILabel.cs",
               "\tpublic void UpdateLabelStyle()\n\t{\n\t\tif (UILabelStylesManager.Instance != null && !UILabelStylesManager.Instance.Apply(this, labelStyleName) && !string.IsNullOrEmpty(labelStyleName))\n\t\t{\n\t\t\tEB.Debug.LogWarning(\"UILabel > '{0}' > Could not find style called '{1}'\", UIUtils.GetFullName(base.gameObject), labelStyleName);\n\t\t}\n\t}",
               "\tpublic void UpdateLabelStyle()\n\t{\n\t\tif (UILabelStylesManager.Instance != null && !UILabelStylesManager.Instance.Apply(this, labelStyleName) && !string.IsNullOrEmpty(labelStyleName))\n\t\t{\n\t\t\tEB.Debug.LogWarning(\"UILabel > '{0}' > Could not find style called '{1}'\", UIUtils.GetFullName(base.gameObject), labelStyleName);\n\t\t}\n\t\tSyncPuaIconFont();\n\t}",
               "P_UILABEL_PUA_ICON_SETTER_4 call SyncPuaIconFont after UpdateLabelStyle")
    if os.environ.get("TFTF_VR") == "1":
        vr(fp, main)
    log_driven(assets.parent)
    for k, v in LOG.items():
        print(f"  {v:5d}  {k}")

if __name__ == "__main__":
    if sys.argv[1] == "--collect":
        collect(Path(sys.argv[2]))
    else:
        apply(Path(sys.argv[1]))
