using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Text;
using UnityEngine;

// Custom Arena ("custom_arena") client state & helper for Museum Edition two-step team picker.
// Step 1 picks player's 3-bot team; Step 2 reuses EditTeamScreen to pick opponent's 3-bot squad (allowing mirrors)
// and POSTs them to local Go server /pvp/set-custom-opponents before FindMatch.
public static class TftfCustomArena
{
    public const string CustomArenaId = "custom_arena";

    public static bool IsPickingOpponents;
    public static TeamData PendingPlayerTeam;

    public static bool IsCustomArena(string arenaId)
    {
        return string.Equals(arenaId, CustomArenaId, StringComparison.Ordinal);
    }

    public static void Reset()
    {
        IsPickingOpponents = false;
        PendingPlayerTeam = null;
        TftfArenaOnline.IsCustomArenaMode = false;
    }

    public static bool PostCustomOpponents(List<string> oppHeroIds)
    {
        if (oppHeroIds == null || oppHeroIds.Count == 0)
            return false;
        try
        {
            StringBuilder sb = new StringBuilder("{\"opponents\":[");
            for (int i = 0; i < oppHeroIds.Count && i < 3; i++)
            {
                if (i > 0) sb.Append(',');
                string id = oppHeroIds[i] ?? string.Empty;
                sb.Append('"').Append(id.Replace("\\", "\\\\").Replace("\"", "\\\"")).Append('"');
            }
            sb.Append("]}");
            byte[] body = Encoding.UTF8.GetBytes(sb.ToString());
            string url = "http://127.0.0.1:" + TftfServer.Port + "/pvp/set-custom-opponents";
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
            req.Method = "POST";
            req.ContentType = "application/json";
            req.Timeout = 3000;
            req.ReadWriteTimeout = 3000;
            req.ContentLength = body.Length;
            using (Stream s = req.GetRequestStream())
                s.Write(body, 0, body.Length);
            using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
            {
                Debug.Log("[TFTF][CustomArena] set-custom-opponents status=" + (int)resp.StatusCode + " opps=" + sb.ToString());
                return resp.StatusCode == HttpStatusCode.OK;
            }
        }
        catch (Exception ex)
        {
            Debug.LogWarning("[TFTF][CustomArena] set-custom-opponents failed: " + ex.Message);
            return false;
        }
    }
}
