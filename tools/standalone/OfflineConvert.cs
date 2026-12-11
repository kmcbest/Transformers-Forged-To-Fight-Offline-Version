using System;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using Tftf.Convert;
using Tftf.Odr;

namespace UnityEngine
{
    public static class Debug
    {
        public static void Log(object msg) { Console.WriteLine(msg); }
        public static void LogWarning(object msg) { Console.WriteLine("[WARN] " + msg); }
        public static void LogError(object msg) { Console.Error.WriteLine("[ERR] " + msg); }
    }
    public static class Application
    {
        public static string persistentDataPath = ".";
    }
}

class OfflineMain
{
    static readonly string[] NetflixMarkers = {
        "assets/chromia_gs_kabam_odr/toc.txt", "assets/assetpack/chromia_gs_kabam_odr/chromia_gs_kabam.assetbundle",
        "assets/deadend_gs_deluxe2015_odr/toc.txt", "assets/assetpack/deadend_gs_deluxe2015_odr/deadend_gs_deluxe2015.assetbundle",
        "assets/assetpack/characters/moves.assetbundle" };

    static int Main(string[] args)
    {
        if (args.Length < 5)
        {
            Console.Error.WriteLine("Usage: OfflineConvert.exe <outDir> <apk310> <apk92> <netflix301> <trees.bin>");
            return 2;
        }
        string root = args[0];
        string apk310 = args[1];
        string apk92 = args[2];
        string netflix301 = args[3];
        string treesPath = args[4];

        string tftfDir = Path.Combine(root, "tftf");
        string odrCacheDir = Path.Combine(root, "odr_cache");
        if (Directory.Exists(tftfDir)) Directory.Delete(tftfDir, true);
        if (Directory.Exists(odrCacheDir)) Directory.Delete(odrCacheDir, true);
        Directory.CreateDirectory(tftfDir);
        Directory.CreateDirectory(odrCacheDir);

        byte[] treesBin = File.ReadAllBytes(treesPath);
        var sw = System.Diagnostics.Stopwatch.StartNew();

        using (var z310 = new ZipArchive(File.OpenRead(apk310), ZipArchiveMode.Read))
        {
            if (z310.GetEntry("assets/bin/Data/globalgamemanagers") == null)
                throw new Exception("Invalid 3.1.0 APK");

            Console.WriteLine("[1/6] Copying 3.1.0 base assets...");
            string baseDir = Path.Combine(tftfDir, "base", "assets");
            int copied = 0;
            foreach (var e in z310.Entries)
            {
                if (e.Name.Length == 0 || !e.FullName.StartsWith("assets/", StringComparison.Ordinal) || e.FullName.StartsWith("assets/bin/", StringComparison.Ordinal))
                    continue;
                string target = Path.Combine(baseDir, e.FullName.Substring("assets/".Length).Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                using (var src = e.Open()) using (var dst = File.Create(target)) src.CopyTo(dst);
                copied++;
            }
            Console.WriteLine("      Copied " + copied + " base files (" + sw.Elapsed.TotalSeconds.ToString("F1") + "s)");

            Console.WriteLine("[2/6] Converting 3.1.0 player data + extracting native 9.2.0 shaders -> resources.bundle...");
            var stats = new ConvertStats();
            var bundle = PlayerDataConverter.Convert(new ZipDataSource(z310), TreeDb.Load(treesBin), stats, s => { }, apk92Path: apk92, unityVersion: "2020.3.31f1");
            File.WriteAllBytes(Path.Combine(tftfDir, "resources.bundle"), bundle);
            File.WriteAllText(Path.Combine(tftfDir, "shadermap.txt"), stats.ShaderMap);
            Console.WriteLine("      " + stats + " size=" + (bundle.Length / 1048576.0).ToString("F2") + " MB (" + sw.Elapsed.TotalSeconds.ToString("F1") + "s)");
        }

        using (var z92 = new ZipArchive(File.OpenRead(apk92), ZipArchiveMode.Read))
        {
            Console.WriteLine("[3/6] Extracting 9.2.0 moves92.bundle, characters/character_fx, lang92...");
            var moves = z92.GetEntry("assets/assetpack/characters/moves.assetbundle");
            if (moves == null) throw new Exception("Invalid 9.2.0 APK");
            using (var src = moves.Open()) using (var dst = File.Create(Path.Combine(tftfDir, "moves92.bundle"))) src.CopyTo(dst);
            ReplaceCharactersBundle(z92, Path.Combine(tftfDir, "base", "assets"));
            int tables = ExtractLang92(z92, tftfDir);
            Console.WriteLine("      Extracted " + tables + " language tables (" + sw.Elapsed.TotalSeconds.ToString("F1") + "s)");
        }

        string splitTmp = Path.Combine(root, "split_tmp");
        using (var netflix = SplitApkSet.Open(netflix301, splitTmp))
        {
            foreach (var m in NetflixMarkers)
                if (netflix.Find(m) == null) throw new Exception("Missing Netflix marker: " + m);

            Console.WriteLine("[4/6] Downgrading Netflix 3.0.1 moves301.bundle (Unity 2021.3 -> 2020.3)...");
            var nMoves = netflix.Find("assets/assetpack/characters/moves.assetbundle");
            using (var ms = new MemoryStream((int)nMoves.Length))
            {
                using (var src = nMoves.Open()) src.CopyTo(ms);
                byte[] downgraded = BundleRetarget.Downgrade(ms.ToArray());
                File.WriteAllBytes(Path.Combine(tftfDir, "moves301.bundle"), downgraded);
                Console.WriteLine("      moves301.bundle=" + (downgraded.Length / 1048576.0).ToString("F2") + " MB (" + sw.Elapsed.TotalSeconds.ToString("F1") + "s)");
            }

            Console.WriteLine("[4.5/6] Mapping 9.2.0 + 3.0.1 projectile move aliases...");
            byte[][] extraBundles = new[] {
                ReadEntryBytes(netflix.Find("assets/assetpack/chromia_gs_kabam_odr/chromia_gs_kabam.assetbundle")),
                ReadEntryBytes(netflix.Find("assets/assetpack/deadend_gs_deluxe2015_odr/deadend_gs_deluxe2015.assetbundle")),
            };
            int projCount = ProjectileMoveMapBuilder.Build(apk92, Path.Combine(tftfDir, "moves92.bundle"), Path.Combine(tftfDir, "moves301.bundle"), extraBundles, Path.Combine(tftfDir, "proj_movemap.txt"));
            Console.WriteLine("      Mapped " + projCount + " projectile alias moves (" + sw.Elapsed.TotalSeconds.ToString("F1") + "s)");

            Console.WriteLine("[5/6] Building ODR content package (9.2.0 + downgraded Netflix 3.0.1)...");
            string odrDir = Path.Combine(tftfDir, "odr");
            OdrWadBuilder.Build(apk92, odrDir, "http://127.0.0.1:8090", "822754",
                s => { if (s.StartsWith("done") || s.StartsWith("netflix") || s.StartsWith("wrote")) Console.WriteLine("      " + s); },
                writeZip: false, bundleTransform: null, netflix: netflix, netflixTransform: b => BundleRetarget.Downgrade(b));
        }
        if (Directory.Exists(splitTmp)) Directory.Delete(splitTmp, true);

        Console.WriteLine("[6/6] Moving toc.wad to Android cache hash & writing ready.txt (Version=9)...");
        // Android uses forward slash '/' in Path.Combine("/odr/wad/toc.zip", "toc.wad")
        string androidWadName = Sha1Hex("/odr/wad/toc.zip/toc.wad") + ".wad";
        string srcWad = Path.Combine(tftfDir, "odr", "toc.wad");
        string dstWad = Path.Combine(odrCacheDir, androidWadName);
        File.Move(srcWad, dstWad);
        File.WriteAllText(Path.Combine(tftfDir, "ready.txt"), "9");

        Console.WriteLine("ALL DONE in " + sw.Elapsed.TotalSeconds.ToString("F1") + "s! Android WAD cache file: " + androidWadName);
        return 0;
    }

    static byte[] ReadEntryBytes(ZipArchiveEntry e)
    {
        if (e == null) return null;
        var ms = new MemoryStream((int)Math.Max(e.Length, 16));
        using (var src = e.Open()) src.CopyTo(ms);
        return ms.ToArray();
    }

    static string Sha1Hex(string text)
    {
        using (var sha = SHA1.Create())
        {
            var h = sha.ComputeHash(Encoding.UTF8.GetBytes(text));
            var sb = new StringBuilder();
            foreach (var b in h) sb.Append(b.ToString("X2"));
            return sb.ToString();
        }
    }

    static void ReplaceCharactersBundle(ZipArchive z92, string baseDir)
    {
        var toc92 = z92.GetEntry("assets/characters/toc.txt");
        string tocPath = Path.Combine(baseDir, "characters", "toc.txt");
        JObj donorBundles;
        using (var r = new StreamReader(toc92.Open(), Encoding.UTF8))
            donorBundles = (JObj)((JObj)JsonLite.Parse(r.ReadToEnd()))["bundles"];
        var toc = (JObj)JsonLite.Parse(File.ReadAllText(tocPath));
        foreach (string name in new[] { "characters", "character_fx" })
        {
            var bundle = z92.GetEntry("assets/assetpack/characters/" + name + ".assetbundle");
            var rec92 = (JObj)donorBundles[name];
            var rec = (JObj)((JObj)toc["bundles"])[name];
            foreach (var k in new[] { "crc", "size", "hash", "ts", "paths", "deps" }) rec[k] = rec92[k];
            using (var src = bundle.Open()) using (var dst = File.Create(Path.Combine(baseDir, "characters", name + ".assetbundle"))) src.CopyTo(dst);
        }
        File.WriteAllText(tocPath, JsonLite.Write(toc, true) + "\n", new UTF8Encoding(false));
    }

    static readonly byte[] TableMark = Encoding.ASCII.GetBytes("\"strings\"");

    static int ExtractLang92(ZipArchive z92, string root)
    {
        string dir = Path.Combine(root, "lang92");
        Directory.CreateDirectory(dir);
        int written = 0;
        foreach (var e in z92.Entries)
        {
            if (!e.FullName.StartsWith("assets/bin/Data/", StringComparison.Ordinal) || e.Name.Length != 32 || e.Length > 4 * 1024 * 1024) continue;
            byte[] data;
            using (var s = e.Open()) { var ms = new MemoryStream((int)e.Length); s.CopyTo(ms); data = ms.ToArray(); }
            if (IndexOf(data, TableMark) < 0) continue;
            foreach (var t in ReadTextAssets(data))
            {
                int cut = t.Key.LastIndexOf('_');
                if (cut <= 0 || t.Value.IndexOf("\"strings\"", StringComparison.Ordinal) < 0) continue;
                string target = Path.Combine(dir, t.Key.Substring(cut + 1).ToLowerInvariant());
                Directory.CreateDirectory(target);
                File.WriteAllText(Path.Combine(target, t.Key.Substring(0, cut) + ".json"), t.Value, new UTF8Encoding(false));
                written++;
            }
        }
        return written;
    }

    static System.Collections.Generic.List<System.Collections.Generic.KeyValuePair<string, string>> ReadTextAssets(byte[] d)
    {
        var found = new System.Collections.Generic.List<System.Collections.Generic.KeyValuePair<string, string>>();
        if (d.Length < 64 || BigEndian32(d, 8) != 22 || d[16] != 0) return found;
        long dataOffset = ((long)BigEndian32(d, 32) << 32) | (uint)BigEndian32(d, 36);
        int p = 48;
        while (d[p] != 0) p++;
        p += 1 + 4;
        if (d[p++] != 0) return found;
        int typeCount = BitConverter.ToInt32(d, p); p += 4;
        var classes = new int[typeCount];
        for (int i = 0; i < typeCount; i++)
        {
            classes[i] = BitConverter.ToInt32(d, p);
            p += 4 + 1 + 2 + (classes[i] == 114 ? 16 : 0) + 16;
        }
        int objectCount = BitConverter.ToInt32(d, p); p += 4;
        for (int i = 0; i < objectCount; i++)
        {
            p = (p + 3) & ~3;
            long start = BitConverter.ToInt64(d, p + 8);
            int type = BitConverter.ToInt32(d, p + 20);
            p += 24;
            if (type < 0 || type >= typeCount || classes[type] != 49) continue;
            int o = (int)(dataOffset + start);
            string name = ReadAligned(d, ref o);
            string text = ReadAligned(d, ref o);
            found.Add(new System.Collections.Generic.KeyValuePair<string, string>(name, text));
        }
        return found;
    }

    static string ReadAligned(byte[] d, ref int o)
    {
        int n = BitConverter.ToInt32(d, o);
        string s = Encoding.UTF8.GetString(d, o + 4, n);
        o = (o + 4 + n + 3) & ~3;
        return s;
    }

    static int BigEndian32(byte[] d, int p) { return (d[p] << 24) | (d[p + 1] << 16) | (d[p + 2] << 8) | d[p + 3]; }

    static int IndexOf(byte[] hay, byte[] needle)
    {
        int end = hay.Length - needle.Length;
        for (int i = 0; i <= end; i++)
        {
            int j = 0;
            while (j < needle.Length && hay[i + j] == needle[j]) j++;
            if (j == needle.Length) return i;
        }
        return -1;
    }

    sealed class ZipDataSource : IPlayerDataSource
    {
        readonly ZipArchive _zip;
        public ZipDataSource(ZipArchive zip) { _zip = zip; }
        public byte[] Read(string name)
        {
            var e = _zip.GetEntry("assets/bin/Data/" + name);
            if (e == null) return null;
            using (var s = e.Open()) { var ms = new MemoryStream((int)Math.Max(e.Length, 16)); s.CopyTo(ms); return ms.ToArray(); }
        }
    }
}
